"""Paired BioFors EDD comparison with paper exclusions and mismatched controls."""

import argparse
import contextlib
import io
import json
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .external import BIO, CLS, IDD, audit, checked, digest, entries, prepare

EDD = "1bc06485970bde36567f65f4e14dbacd3782d9ee07b99dcdb66610ebf927e59d"


def panel_names(folder):
    edd = json.loads(checked(folder / "edd_gt.json", EDD).read_bytes())
    idd = json.loads(checked(folder / "idd_gt.json", IDD).read_bytes())
    labels = json.loads(checked(folder / "classification.json", CLS).read_bytes())
    pairs = []
    for paper in sorted(set(edd) - set(idd)):
        for key, regions in sorted(edd[paper].items()):
            x, y = key.split()
            kind = labels[paper][x]
            if labels[paper][y] != kind or len(regions) != 2:
                raise ValueError("Unknown category or annotation format")
            pairs.append((kind, paper, x, y, regions))
    return sorted(pairs)


def dataset(folder, dev):
    with contextlib.redirect_stdout(io.StringIO()):
        rows = prepare(dev, 1000)
    seen = {digest(dev / "train" / (r["case_id"] + ".png")) for r in rows}
    pairs = panel_names(folder)
    wanted = {
        f"biofors_images/{p}/{n}": (p, n) for _, p, x, y, _ in pairs for n in (x, y)
    }
    data = {
        wanted[k]: v
        for k, v in entries(
            checked(folder / "biofors_images.tar", BIO), wanted.__contains__
        )
    }
    if len(data) != len(wanted):
        raise ValueError("Incomplete panel collection")
    hashes = {k: digest(io.BytesIO(v)) for k, v in data.items()}
    exclude = {p for (p, n), h in hashes.items() if h in seen}
    cases = [x for x in pairs if x[1] not in exclude]
    for i, (kind, p, x, y, gt) in enumerate(cases):
        yield (kind, p, data[p, x], data[p, y], gt)
        # Prefer a distant source. Controls can share images and are not known negatives.
        for j in range(len(cases)):
            k, q, _, z, _ = cases[(i + len(cases) // 2 + j) % len(cases)]
            if k == kind and p != q and hashes[p, x] != hashes[q, z]:
                yield (kind, p, data[p, x], data[q, z], None)
                break
        else:
            raise ValueError("Missing comparison")


def inside(asset, box, regions):
    x, y = [
        (box[i] + box[i + 2]) * asset["size"][i] / (2 * asset["preview_size"][i])
        for i in (0, 1)
    ]
    return any(l <= x < r and t <= y < b for l, t, r, b in regions)


def run(case):
    category, paper, left, right, truth = case
    result = {"category": category, "paper": paper, "positive": truth is not None}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        a, b = root / "a.png", root / "b.png"
        a.write_bytes(left)
        b.write_bytes(right)
        original = []
        for variant, option in (("base", False), ("extended", True)):
            out = root / variant
            with contextlib.redirect_stdout(io.StringIO()):
                rc = audit.run(
                    argparse.Namespace(
                        inputs=[a, b],
                        out=out,
                        max_assets=2,
                        blot=False,
                        extract_only=False,
                        target_only=True,
                        cross_detail=option,
                    )
                )
            data = json.loads((out / "report.json").read_bytes())
            if rc or data["coverage"]["whole_pairs"] != 1:
                raise ValueError(data["warnings"])
            hit = data["findings"]
            if len(hit) > 1 or (original and hit != original):
                raise ValueError("Original results changed")
            original = hit
            result[variant] = bool(hit)
            if truth:
                result[variant + "_localized"] = bool(
                    hit
                    and "box_a" in hit[0]
                    and all(
                        inside(asset, hit[0]["box_" + s], regions)
                        for asset, s, regions in zip(data["assets"], "ab", truth)
                    )
                )
        result["extra_checked"] = data["coverage"]["texture_pairs"]
    return result


def evaluate(folder, dev, jobs):
    cases = list(dataset(folder, dev))
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        records = list(pool.map(run, cases, chunksize=4))
    result = {
        "source": "BioFors EDD",
        "schema": "paired/1",
        "idd_excluded_papers": 29,
        "other_exclusions": 279 - len({r["paper"] for r in records}),
    }
    for group, positive in (("labeled", True), ("mismatched", False)):
        result[group] = {}
        for key in ["all", *sorted({r["category"] for r in records})]:
            subset = [
                r
                for r in records
                if r["positive"] == positive and key in {"all", r["category"]}
            ]
            result[group][key] = dict(
                pairs=len(subset),
                source_papers=len({r["paper"] for r in subset}),
                **{
                    k: sum(r[k] for r in subset)
                    for k in subset[0]
                    if k not in ("category", "paper", "positive")
                },
            )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("dev", type=Path)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    print(json.dumps(evaluate(a.folder, a.dev, a.jobs), indent=2))
