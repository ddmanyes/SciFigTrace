"""Reproduce the 1.1 paired regression and a separate controlled transformation exercise."""

import argparse
import contextlib
import io
import json
import random
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

from .cross import EDD, dataset, inside, panel_names
from .external import BIO, CLS, IDD, audit, checked, digest, entries, prepare

TEST = "680d13e74bda9fed3db245b464c927a0637396e6652f956f47bf257bb7ebcb91"
FOCUS = {"Blot/Gel": "blot", "Microscopy": "microscopy", "FACS": "scatter"}


def controls(names, test, edd):
    groups = defaultdict(list)
    for k, p, x, y, _ in names:
        groups[p, k].append((x, y))
    for (p, k), pairs in sorted(groups.items()):
        skip = {tuple(sorted(s.split())) for s in edd[p]}
        pool = {tuple(sorted(s.split())) for s in test[p][k]} - skip
        for mode in ("shared_first", "random"):
            for i, (x, y) in enumerate(pairs):
                if not pool:
                    break
                sample = sorted(pool)
                if mode == "shared_first":
                    sample = [s for s in sample if x in s or y in s] or sample
                selected = random.Random(f"v1-diagnosis/{p}/{k}/{i}/{mode}").choice(
                    sample
                )
                pool.remove(selected)
                yield k, p, *selected


def transform(blob, flip):
    image = Image.open(io.BytesIO(blob)).convert("RGB")
    w, h = image.size
    rect = (w // 5, h // 7, 4 * w // 5, 6 * h // 7)
    part = image.crop(rect)
    part = part.resize(
        (round(part.width * 1.32), round(part.height * 1.12)), Image.Resampling.BICUBIC
    )
    if flip:
        part = ImageOps.mirror(part)
    part = ImageEnhance.Contrast(part).enhance(0.78)
    out = io.BytesIO()
    part.save(out, format="PNG")
    return out.getvalue(), [[rect], [(0, 0, *part.size)]]


def cases(folder, dev, test_file):
    def read(file, sha):
        return json.loads(checked(file, sha).read_bytes())

    edd = read(folder / "edd_gt.json", EDD)
    idd = read(folder / "idd_gt.json", IDD)
    labels = read(folder / "classification.json", CLS)
    known = list(dataset(folder, dev))
    if len(known) != 1832:
        raise ValueError("Unexpected regression split")
    for case in known:
        yield ("edd" if case[-1] else "mismatched", *case)
    same = list(controls(panel_names(folder), read(test_file, TEST), edd))
    if len(same) != 1830:
        raise ValueError("Unexpected control split")
    # Old pairs are fixed. Pick one same-class pair per other paper before scoring.
    fresh = []
    for p in sorted(set(labels) - set(edd) - set(idd)):
        by_class = defaultdict(list)
        for filename, k in sorted(labels[p].items()):
            by_class[k].append(filename)
        for k in sorted(by_class):
            if len(by_class[k]) >= 2:
                fresh.append((k, p, *by_class[k][:2]))
                break
    wanted = {
        f"biofors_images/{p}/{n}": (p, n) for k, p, x, y in same + fresh for n in (x, y)
    }
    images = {
        wanted[name]: blob
        for name, blob in entries(
            checked(folder / "biofors_images.tar", BIO), wanted.__contains__
        )
    }
    if len(images) != len(wanted):
        raise ValueError("Missing image")
    with contextlib.redirect_stdout(io.StringIO()):
        rows = prepare(dev, 1000)
    seen = {digest(dev / "train" / (r["case_id"] + ".png")) for r in rows}
    seen.update(digest(io.BytesIO(blob)) for _, _, a, b, _ in known for blob in (a, b))
    for k, p, x, y in same:
        if labels[p][x] != k or labels[p][y] != k:
            raise ValueError("Unexpected control type")
        a, b = images[p, x], images[p, y]
        seen.update(digest(io.BytesIO(blob)) for blob in (a, b))
        yield "same", k, p, a, b, None
    count = 0
    for k, p, x, y in fresh:
        a, b = images[p, x], images[p, y]
        hashes = {digest(io.BytesIO(blob)) for blob in (a, b)}
        if len(hashes) != 2 or hashes & seen:
            continue
        if any(min(Image.open(io.BytesIO(blob)).size) < 24 for blob in (a, b)):
            continue
        seen.update(hashes)
        yield "new_unlabeled", k, p, a, b, None
        changed, truth = transform(a, count % 2 == 1)
        yield "new_transformed", k, p, a, changed, truth
        count += 1
        if count == 200:
            break


def run(case, tier="guarded"):
    group, k, p, a, b, truth = case
    result = {"group": group, "category": k, "paper": p}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root / "a.png", root / "b.png"]
        for path, data in zip(paths, (a, b)):
            path.write_bytes(data)
        baseline = []
        for mode in ("v1", tier):
            out = root / mode
            cfg = argparse.Namespace(
                inputs=paths,
                out=out,
                max_assets=2,
                blot=False,
                extract_only=False,
                target_only=True,
                cross_detail=True,
                cross_geometry=None if mode == "v1" else mode,
                cross_focus=None if mode == "v1" else FOCUS.get(k),
            )
            with contextlib.redirect_stdout(io.StringIO()):
                rc = audit.run(cfg)
            d = json.loads((out / "report.json").read_bytes())
            hits = d["findings"]
            c = d["coverage"]
            if (
                rc
                or c["whole_pairs"] != 1
                or len(hits) > 1
                or (baseline and hits != baseline)
            ):
                raise RuntimeError((group, k, p, d["warnings"], hits))
            if mode == "v1":
                baseline = hits
            else:
                for key in (
                    "geometry_pairs",
                    "geometry_hits",
                    "geometry_ineligible",
                    "focus_pairs",
                    "focus_hits",
                    "focus_ineligible",
                ):
                    result[key] = c.get(key, 0)
            hit = hits[0] if hits else {}
            stage = "focus" if hit.get("method") == "cross_focus" else mode
            result[mode] = int(bool(hits) and stage == mode)
            if truth:
                found = bool(
                    "box_a" in hit
                    and all(
                        inside(asset, hit["box_" + side], boxes)
                        for asset, side, boxes in zip(d["assets"], "ab", truth)
                    )
                )
                result[mode + "_localized"] = int(found and stage == mode)
                if mode == tier:
                    result["focus_localized"] = int(found and stage == "focus")
    return result


def evaluate(records):
    out = {}
    for name in sorted({r["group"] for r in records}):
        group = [r for r in records if r["group"] == name]
        out[name] = {}
        for k in ["all", *sorted({r["category"] for r in group})]:
            sample = [r for r in group if k in ("all", r["category"])]
            out[name][k] = dict(
                pairs=len(sample),
                papers=len({r["paper"] for r in sample}),
                **{
                    field: sum(r[field] for r in sample)
                    for field in sample[0]
                    if field not in ("group", "paper", "category")
                },
            )
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("test_file", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument(
        "--tier", choices=("guarded", "strict", "explore"), default="guarded"
    )
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(
            pool.map(
                partial(run, tier=args.tier),
                cases(args.folder, args.dev, args.test_file),
                chunksize=4,
            )
        )
    print(json.dumps(evaluate(rows), indent=2))
