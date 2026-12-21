"""SciFigTrace 1.2 paired comparison. Only aggregate data leave the local run."""

import argparse
import contextlib
import io
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from .extra_geometry import supplement
from .geometry import (
    BIO,
    CLS,
    EDD,
    IDD,
    TEST,
    audit,
    cases,
    checked,
    controls,
    digest,
    entries,
    inside,
    panel_names,
    prepare,
)

# benchmarks.evaluate imports the plugin's scripts.
# isort: split
import flow_review


def check(hit, assets, truth):
    if not truth:
        return 0
    box = hit.get("local_evidence", hit)
    return int(
        "box_a" in box
        and all(
            inside(a, box["box_" + k], regions)
            for a, k, regions in zip(assets, "ab", truth)
        )
    )


def run(case, flow_mode="facs"):
    group, kind, p, a, b, truth = case
    mode = flow_mode if kind == "FACS" else "general"
    row = {"group": group, "kind": kind, "paper": p}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = [root / "a.png", root / "b.png"]
        for path, data in zip(paths, (a, b)):
            path.write_bytes(data)
        baseline = {}
        for name in ["guarded", mode]:
            out = root / name
            cfg = argparse.Namespace(
                inputs=paths,
                out=out,
                max_assets=2,
                blot=False,
                extract_only=False,
                target_only=True,
                cross_geometry="guarded",
                cross_review=None if name == "guarded" else mode,
            )
            with contextlib.redirect_stdout(io.StringIO()):
                rc = audit.run(cfg)
            doc = json.loads((out / "report.json").read_bytes())
            hits = doc["findings"]
            coverage = doc["coverage"]
            if rc or coverage["whole_pairs"] != 1 or len(hits) > 1:
                raise RuntimeError((group, kind, p, doc["warnings"]))
            result = hits[0] if hits else {}
            located = check(result, doc["assets"], truth)
            if name == "guarded":
                baseline = result
                row.update(old=int(bool(result)), old_located=located)
            else:
                if (
                    baseline
                    and {k: v for k, v in result.items() if k != "local_evidence"}
                    != baseline
                ):
                    raise RuntimeError("Changed original finding")
                if coverage["review_hits"] != int(bool(result) and not baseline):
                    raise RuntimeError("Extra alert accounting")
                row.update(
                    alerts=int(bool(result)),
                    located=located,
                    added=coverage["review_hits"],
                    added_located=int(not baseline and located),
                    refined=coverage["review_refined"],
                    refined_located=int("local_evidence" in result and located),
                    ineligible=coverage["review_ineligible"],
                )
    return row


def extended(case):
    # Only a positive window proposal can add a finding. Verify every such
    # proposal through both pipelines, including precedence of older hits.
    group, kind, p, left, right, _ = case
    cv.setNumThreads(1)
    images = []
    for blob in (left, right):
        with Image.open(io.BytesIO(blob)) as original:
            if max(original.size) > 1200:
                raise ValueError("Requires preview conversion")
            images.append(np.array(original.convert("RGB").convert("L")))
    dims = (*images[0].shape, *images[1].shape)
    eligible = min(dims) >= 48 and min(dims) * flow_review.MAX_EDGE / max(dims) >= 24
    hit = flow_review.locate(*images) if eligible else None
    row = {
        "group": group,
        "kind": kind,
        "paper": p,
        "proposals": int(bool(hit)),
        "ineligible": int(not eligible),
        "added": 0,
        "refined": 0,
    }
    if hit:
        data = run(case)
        row.update(added=data["added"], refined=data["refined"])
    return row


def flow_sources(folder, test_path):
    test = json.loads(checked(test_path, TEST).read_bytes())
    edd = json.loads(checked(folder / "edd_gt.json", EDD).read_bytes())
    keys = {
        (p, *sorted([x, y]))
        for k, p, x, y in controls(panel_names(folder), test, edd)
        if k == "FACS"
    }
    known = {p for k, p, *_ in panel_names(folder) if k == "FACS"}
    pool = []
    for p, k in sorted(test.items()):
        excluded = {tuple(sorted(z.split())) for z in edd.get(p, {})}
        for x, y in sorted(
            {tuple(sorted(z.split())) for z in k.get("FACS", [])} - excluded
        ):
            if (p, x, y) not in keys:
                pool.append((p, x, y))
    if len(pool) != 5707 or len(known) != 23:
        raise ValueError("Unexpected FACS comparison set")
    return pool, known


def images(folder, panels):
    wanted = {f"biofors_images/{p}/{f}": (p, f) for p, x, y in panels for f in (x, y)}
    return {
        wanted[name]: blob
        for name, blob in entries(
            checked(folder / "biofors_images.tar", BIO), wanted.__contains__
        )
    }


def extra(folder, test_path):
    pool, known = flow_sources(folder, test_path)
    data = images(folder, pool)
    for p, x, y in pool:
        yield (
            "previous_papers" if p in known else "other_papers",
            "FACS",
            p,
            data[p, x],
            data[p, y],
            None,
        )


def png(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def stress(a, b):
    """Three variants share one high-variance crop. No annotation-assisted scoring."""
    left = Image.open(io.BytesIO(a)).convert("RGB")
    right = Image.open(io.BytesIO(b)).convert("RGB")
    g = np.array(left.convert("L"), dtype=np.float32)
    local = g - cv.GaussianBlur(g, (0, 0), 1.5)
    energy = cv.boxFilter(local * local, -1, (40, 40), normalize=False)
    y, x = np.unravel_index(
        energy[25:-25, 25:-25].argmax(), energy[25:-25, 25:-25].shape
    )
    x, y = int(x + 5), int(y + 5)
    rect = (x, y, x + 40, y + 40)
    for mode, size in [("shift", 40), ("jpeg", 40), ("resize", 48)]:
        panel = right.copy()
        i, j = (right.width - size) // 2, (right.height - size) // 2
        panel.paste(
            left.crop(rect).resize((size, size), Image.Resampling.BICUBIC), (i, j)
        )
        if mode == "jpeg":
            buf = io.BytesIO()
            panel.save(buf, format="JPEG", quality=85)
            panel = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        yield mode, png(panel), [[rect], [(i, j, i + size, j + size)]]


def fresh(folder, dev, test_path):
    pool, known = flow_sources(folder, test_path)
    used = {p for p, _, _ in pool} | known
    for name, sha in (("edd", EDD), ("idd", IDD)):
        used.update(json.loads(checked(folder / (name + "_gt.json"), sha).read_bytes()))
    seen = set()
    with contextlib.redirect_stdout(io.StringIO()):
        for r in prepare(dev, 1000):
            seen.add(digest(dev / "train" / (r["case_id"] + ".png")))
        for source in (cases, supplement):
            for _, _, p, a, b, _ in source(folder, dev, test_path):
                used.add(p)
                seen.update(digest(io.BytesIO(image)) for image in (a, b))
    seen.update(digest(io.BytesIO(image)) for image in images(folder, pool).values())
    labels = json.loads(checked(folder / "classification.json", CLS).read_bytes())
    available = []
    for p in sorted(set(labels) - used):
        names = sorted(f for f, k in labels[p].items() if k == "FACS")
        if len(names) >= 2:
            available.append((p, *names[:2]))
    data = images(folder, available)
    count = 0
    for p, x, y in available:
        a, b = data[p, x], data[p, y]
        hashes = {digest(io.BytesIO(t)) for t in (a, b)}
        if (
            len(hashes) != 2
            or seen & hashes
            or min(min(Image.open(io.BytesIO(t)).size) for t in (a, b)) < 80
        ):
            continue
        seen.update(hashes)
        yield "unaltered", "FACS", p, a, b, None
        for mode, changed, truth in stress(a, b):
            yield mode, "FACS", p, a, changed, truth
        count += 1
        if count == 40:
            break


def summarize(rows):
    result = {}

    def stats(seq):
        counts = Counter()
        for r in seq:
            counts.update({k: v for k, v in r.items() if isinstance(v, int)})
        return dict(pairs=len(seq), papers=len({r["paper"] for r in seq}), **counts)

    for k in sorted({r["group"] for r in rows}):
        group = [r for r in rows if r["group"] == k]
        result[k] = {"all": stats(group)}
        if k in ("edd", "same", "mismatched"):
            for kind in sorted({r["kind"] for r in group}):
                subset = [r for r in group if r["kind"] == kind]
                result[k][kind] = stats(subset)
                if k == "edd" and kind == "FACS":
                    result[k]["FACS_without_621"] = stats(
                        [r for r in subset if r["paper"] != "621"]
                    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=("paired", "extended", "fresh"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    folder, dev = args.folder, args.dev
    test = folder / "edd_test_pairs.json"
    if args.test == "extended":
        data = extra(folder, test)
    elif args.test == "fresh":
        data = fresh(folder, dev, test)
    else:
        data = (
            r for r in cases(folder, dev, test) if r[0] in ("edd", "same", "mismatched")
        )
    rows = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for i, r in enumerate(
            pool.map(extended if args.test == "extended" else run, data, chunksize=4)
        ):
            rows.append(r)
            if i % 500 == 0:
                print(i, file=sys.stderr, flush=True)
    if args.test == "paired" and len(rows) != 3662:
        raise RuntimeError("Incomplete paired regression")
    print(json.dumps(summarize(rows), indent=2))


if __name__ == "__main__":
    main()
