"""Reproduce the 1.4 development comparison. Output only aggregate counts."""

import argparse
import io
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from . import western_pairs as prev
from .review_pairs import check, images

SIZES = {**prev.EXPECTED, "next": 1332}


def next_panels(folder, dev, *, start=2):
    """Two different panels from each qualifying paper in the separate suite."""
    prior = prev.additional(folder)
    papers, old = prev.separate(folder, dev, prior)
    labels = json.loads(
        prev.checked(folder / "classification.json", prev.CLS).read_bytes()
    )
    # Also support the next unused pair of panels for the 1.5 workload check.
    if start not in (2, 4):
        raise ValueError("Expected the third or fifth panel")
    choices = []
    for p, _, _ in papers:
        names = sorted(n for n, g in labels[p].items() if g == prev.BLOT)
        if len(names) >= start + 2:
            choices.append((p, *names[start : start + 2]))
    data = images(folder, choices)
    seen = (
        {prev.digest(io.BytesIO(old[p, n])) for p, a, b in papers for n in (a, b)}
        if start == 4
        else {prev.digest(io.BytesIO(blob)) for blob in old.values()}
    )
    if start == 4:
        for group, _, _, a, b, _ in next_panels(folder, dev):
            if group == "same":
                seen.update(prev.digest(io.BytesIO(blob)) for blob in (a, b))
    seen.update(
        prev.digest(io.BytesIO(blob)) for blob in images(folder, prior).values()
    )
    seen.update(prev.digest(file) for file in (dev / "train").glob("*.png"))
    for _, _, _, a, b, _ in prev.paired(folder, dev):
        seen.update(prev.digest(io.BytesIO(blob)) for blob in (a, b))
    pairs = []
    for p, a, b in choices:
        hashes = {prev.digest(io.BytesIO(data[p, f])) for f in (a, b)}
        if len(hashes) == 2 and not hashes & seen:
            seen.update(hashes)
            pairs.append((p, a, b))
    dims = {
        k: np.log(np.float64(Image.open(io.BytesIO(blob)).size))
        for k, blob in data.items()
    }
    rights = {(p, b) for p, _, b in pairs}
    chosen = []
    for p, a, b in pairs:
        options = rights - {(p, b)}
        if options:
            other = min(
                options,
                key=lambda k: (
                    np.sum((dims[p, a] - dims[k]) ** 2),
                    k if start == 4 else "_".join(k),
                ),
            )
            rights.remove(other)
        else:
            # Avoid a last self-pair without using any right image twice.
            other = chosen[-1]
            chosen[-1] = (p, b)
            rights.remove((p, b))
        chosen.append(other)
    if len(set(chosen)) != len(pairs):
        raise ValueError("Reused a right image")
    for (p, a, b), other in zip(pairs, chosen, strict=True):
        if p == other[0]:
            raise ValueError("Expected different papers")
        yield "same", prev.BLOT, p, data[p, a], data[p, b], None
        yield "mismatched", prev.BLOT, p, data[p, a], data[other], None


def suite(name, folder, dev):
    if name == "paired":
        return prev.paired(folder, dev)
    if name == "next":
        return next_panels(folder, dev)
    return prev.controls(folder, dev, name)


def run(case):
    group, kind, paper, _, _, truth = case
    mode = {prev.BLOT: "western-deep", "FACS": "facs-deep"}.get(kind, "general-deep")
    doc = prev.screen_pair(case, mode)
    c = doc["coverage"]
    if any(
        c.get(key)
        for key in ("review_lane_failed", "review_reverse_failed", "review_over_limit")
    ):
        raise RuntimeError("Incomplete deep review")
    h = next(iter(doc["findings"]), {})
    return row(group, kind, paper, h, check(h, doc["assets"], truth), c)


def row(group, kind, paper, h, located, coverage):
    stage = h.get("lane_proposal") or h.get("search_order")
    if h.get("method") == "flow_windows" and (h["window"] == 12 or h["scale"] != 1):
        stage = "flow"
    if int(bool(stage) and stage != "flow") != sum(
        coverage.get(key, 0) for key in ("review_reverse_hits", "review_lane_hits")
    ):
        raise ValueError("Inconsistent per-pair review counters")
    return dict(
        group=group,
        kind=kind,
        paper=paper,
        hit=bool(h),
        located=located,
        stage=stage,
        wide=coverage.get("review_lane_rejected", 0),
        reverse=coverage.get("review_reverse_pairs", 0),
    )


def summarize(rows):
    def stats(seq):
        add = [r for r in seq if r["stage"]]
        result = dict(
            pairs=len(seq),
            papers=len({r["paper"] for r in seq}),
            alerts=sum(r["hit"] for r in seq),
            added=len(add),
            added_papers=len({r["paper"] for r in add}),
            stages=dict(Counter(r["stage"] for r in add)),
            wide_excluded=sum(r["wide"] for r in seq),
            reverse_checked=sum(r["reverse"] for r in seq),
        )
        if seq[0]["group"] == "edd":
            result.update(
                located=sum(r["located"] for r in seq),
                added_located=sum(r["located"] for r in add),
            )
        return result

    out = {}
    for group in prev.GROUPS:
        seq = [r for r in rows if r["group"] == group]
        if not seq:
            continue
        out[group] = {"all": stats(seq)}
        for kind in sorted({r["kind"] for r in seq}):
            subset = [r for r in seq if r["kind"] == kind]
            out[group][kind] = stats(subset)
            if kind == prev.BLOT and group == "edd":
                out[group]["without_961"] = stats(
                    [r for r in subset if r["paper"] != "961"]
                )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SIZES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(
            pool.map(run, suite(args.suite, args.folder, args.dev), chunksize=3)
        )
    if len(rows) != SIZES[args.suite]:
        raise ValueError("Incomplete comparison")
    data = summarize(rows)
    if args.suite != "next":
        old = json.loads(
            (
                Path(__file__).parent / "results/v13" / (args.suite + ".json")
            ).read_bytes()
        )
        for group, subsets in data.items():
            for key, entry in subsets.items():
                prior = old[group][key]
                if (
                    prior["pairs"] != entry["pairs"]
                    or entry["alerts"] - entry["added"] != prior["alerts"]
                ):
                    raise ValueError("Original coverage or alert count changed")
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
