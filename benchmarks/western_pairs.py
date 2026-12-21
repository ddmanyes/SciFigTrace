"""Replay SciFigTrace Western blot screening. Emit aggregate counts only."""

import argparse
import contextlib
import io
import json
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from .geometry import (
    CLS,
    EDD,
    IDD,
    TEST,
    audit,
    cases,
    checked,
    digest,
    panel_names,
    prepare,
)
from .review_pairs import check, images

BLOT = "Blot/Gel"
GROUPS = ("edd", "same", "mismatched")
EXPECTED = {"paired": 3662, "additional": 1852, "separate": 1376}


def paired(folder, dev):
    for item in cases(folder, dev, folder / "edd_test_pairs.json"):
        if item[0] in GROUPS:
            yield item


def additional(folder):
    """Select up to 20 unadjudicated pairs per other paper from the test list."""
    used = {row[1] for row in panel_names(folder)}
    test = json.loads(checked(folder / "edd_test_pairs.json", TEST).read_bytes())
    truth = json.loads(checked(folder / "edd_gt.json", EDD).read_bytes())
    rng = random.Random(20261221)
    same = []
    for p, x in sorted(test.items()):
        if p in used or not x.get(BLOT):
            continue
        exclude = {tuple(sorted(k.split())) for k in truth.get(p, {})}
        pool = sorted({tuple(sorted(k.split())) for k in x[BLOT]} - exclude)
        same.extend((p, u, v) for u, v in rng.sample(pool, min(20, len(pool))))
    return same


def separate(folder, dev, prior):
    """Select the first pair from each remaining paper before scoring any matches."""
    labels = json.loads(checked(folder / "classification.json", CLS).read_bytes())
    used = {p for p, _, _ in prior}
    for filename, sha in [("edd_gt.json", EDD), ("idd_gt.json", IDD)]:
        used.update(json.loads(checked(folder / filename, sha).read_bytes()))
    pool = []
    for p in sorted(set(labels) - used):
        names = sorted(k for k, v in labels[p].items() if v == BLOT)
        if len(names) >= 2:
            pool.append((p, *names[:2]))
    with contextlib.redirect_stdout(io.StringIO()):
        train = prepare(dev, 1000)
    seen = {digest(dev / "train" / (r["case_id"] + ".png")) for r in train}
    for _, _, _, a, b, _ in paired(folder, dev):
        seen.update(digest(io.BytesIO(blob)) for blob in (a, b))
    seen.update(digest(io.BytesIO(blob)) for blob in images(folder, prior).values())
    blobs = images(folder, pool)
    pairs = []
    for p, a, b in pool:
        hashes = {digest(io.BytesIO(blobs[p, f])) for f in (a, b)}
        if len(hashes) == 2 and not hashes & seen:
            seen.update(hashes)
            pairs.append((p, a, b))
    return pairs, blobs


def controls(folder, dev, suite):
    """Match sizes across papers. Only the separate split uses each right image once."""
    prior = additional(folder)
    if suite == "additional":
        pairs, blobs = prior, images(folder, prior)
    else:
        pairs, blobs = separate(folder, dev, prior)
    files = sorted(blobs)
    sizes = np.log(np.float32([Image.open(io.BytesIO(blobs[k])).size for k in files]))
    sizes_by_key = {
        k: np.log(np.float64(Image.open(io.BytesIO(data)).size))
        for k, data in blobs.items()
    }
    available = {(p, b) for p, _, b in pairs}
    used = set()
    for p, a, b in pairs:
        left = (p, a)
        yield "same", BLOT, p, blobs[left], blobs[p, b], None
        if suite == "additional":
            cost = np.abs(sizes - sizes[files.index(left)]).sum(axis=1)
            right = next(
                files[j]
                for j in np.argsort(cost, kind="stable")
                if files[j][0] != p and frozenset((left, files[j])) not in used
            )
            used.add(frozenset((left, right)))
        else:
            right = min(
                (k for k in available if k[0] != p),
                key=lambda k: (
                    np.abs(sizes_by_key[left] - sizes_by_key[k]).sum(),
                    k[0] + "_" + k[1],
                ),
            )
            available.remove(right)
        yield "mismatched", BLOT, p, blobs[left], blobs[right], None


def screen_pair(case, mode):
    group, kind, paper, a, b, truth = case
    cv.setNumThreads(1)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [root / "a.png", root / "b.png"]
        for path, blob in zip(paths, (a, b), strict=True):
            path.write_bytes(blob)
        args = argparse.Namespace(
            inputs=paths,
            out=root / "out",
            max_assets=2,
            blot=False,
            extract_only=False,
            target_only=True,
            cross_review=mode,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            rc = audit.run(args)
        doc = json.loads((args.out / "report.json").read_bytes())
    coverage = doc["coverage"]
    hits = doc["findings"]
    if (
        rc
        or len(hits) > 1
        or coverage["whole_pairs"] != 1
        or coverage["review_failed"]
        or coverage["geometry_failed"]
    ):
        raise RuntimeError((group, kind, paper, doc["warnings"]))
    return doc


def run(case):
    group, kind, paper, _, _, truth = case
    mode = {BLOT: "western", "FACS": "facs"}.get(kind, "general")
    doc = screen_pair(case, mode)
    coverage = doc["coverage"]
    h = next(iter(doc["findings"]), {})
    new = h.get("method") in ("western_windows", "western_lane")
    if int(new) != coverage.get("review_western_hits", 0):
        raise RuntimeError("Western evidence accounting differs")
    return dict(
        group=group,
        kind=kind,
        paper=paper,
        hit=bool(h),
        located=check(h, doc["assets"], truth),
        added=new,
        lane=h.get("method") == "western_lane",
        checked=coverage.get("review_western_pairs", 0),
        small=coverage.get("review_western_ineligible", 0),
        ineligible=coverage["review_ineligible"],
    )


def summarize(rows):
    def stats(seq):
        add = [r for r in seq if r["added"]]
        info = dict(
            pairs=len(seq),
            papers=len({r["paper"] for r in seq}),
            alerts=sum(r["hit"] for r in seq),
            added=len(add),
            added_papers=len({r["paper"] for r in add}),
            western_checks=sum(r["checked"] for r in seq),
            western_small=sum(r["small"] for r in seq),
            review_ineligible=sum(r["ineligible"] for r in seq),
            lanes=sum(r["lane"] for r in add),
            windows=sum(not r["lane"] for r in add),
        )
        if seq[0]["group"] == "edd":
            info.update(
                located=sum(r["located"] for r in seq),
                added_located=sum(r["located"] for r in add),
            )
        return info

    out = {}
    for group in GROUPS:
        group_rows = [r for r in rows if r["group"] == group]
        if not group_rows:
            continue
        out[group] = {"all": stats(group_rows)}
        for kind in sorted({r["kind"] for r in group_rows}):
            subset = [r for r in group_rows if r["kind"] == kind]
            out[group][kind] = stats(subset)
            if kind == BLOT and group == "edd":
                out[group]["without_961"] = stats(
                    [r for r in subset if r["paper"] != "961"]
                )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=EXPECTED)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    data = (
        paired(args.folder, args.dev)
        if args.suite == "paired"
        else controls(args.folder, args.dev, args.suite)
    )
    rows = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for r in pool.map(run, data, chunksize=3):
            rows.append(r)
            if len(rows) % 250 == 0:
                print(len(rows), file=sys.stderr, flush=True)
    if len(rows) != EXPECTED[args.suite]:
        raise RuntimeError("Incomplete comparison")
    result = summarize(rows)
    if args.suite == "paired":
        baseline = json.loads(
            (Path(__file__).parent / "results/v12/paired.json").read_bytes()
        )
        for g, subsets in result.items():
            for kind, row in subsets.items():
                if kind == "without_961":
                    continue
                old = baseline[g][kind]
                if (
                    row["alerts"] - row["added"] != old["alerts"]
                    or row["pairs"] != old["pairs"]
                ):
                    raise RuntimeError("Baseline detection count differs")
                if (
                    g == "edd"
                    and row["located"] - row["added_located"] != old["located"]
                ):
                    raise RuntimeError("Baseline localization count differs")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
