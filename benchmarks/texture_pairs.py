"""Reproduce aggregate 1.5 workloads using local, checksum-checked BioFors inputs."""

import argparse
import json
from statistics import median
from pathlib import Path
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from . import deep_pairs as deep, western_pairs as prev
from .review_pairs import check

SIZES = {**deep.SIZES, "further": 1270}


def suite(name, folder, dev):
    if name == "further":
        return deep.next_panels(folder, dev, start=4)
    return deep.suite(name, folder, dev)


def overlap(hit, assets, truth):
    """Best annotation IoU on each side, taking the weaker of the two."""

    def best(box, asset, regions):
        x, y, u, v = [
            z * asset["size"][i % 2] / asset["preview_size"][i % 2]
            for i, z in enumerate(box)
        ]

        def iou(region):
            l, t, r, b = region
            intersection = max(0, min(r, u) - max(l, x)) * max(0, min(b, v) - max(t, y))
            return intersection / ((r - l) * (b - t) + (u - x) * (v - y) - intersection)

        return max(map(iou, regions), default=0.0)

    return min(
        best(hit["box_" + key], asset, regions)
        for key, asset, regions in zip("ab", assets, truth, strict=True)
    )


def run(case):
    group, kind, paper, _, _, truth = case
    mode = {prev.BLOT: "western-texture", "FACS": "facs-multiscale"}.get(
        kind, "general-multiscale"
    )
    doc = prev.screen_pair(case, mode)
    h = next(iter(doc["findings"]), {})
    return row(
        group,
        kind,
        paper,
        h,
        check(h, doc["assets"], truth),
        doc["coverage"],
        len(doc.get("review_candidates", [])),
        doc["assets"],
        truth,
    )


def row(group, kind, paper, h, located, c, n, assets, truth):
    if any(
        c.get("review_" + k, 0)
        for k in (
            "extra_failed",
            "extra_over_limit",
            "lane_failed",
            "reverse_failed",
            "over_limit",
            "failed",
        )
    ):
        raise RuntimeError("Incomplete review")
    stage = h.get("method") if c["review_extra_hits"] else None
    if (
        bool(stage) != bool(c["review_extra_hits"])
        or n != c["review_extra_candidates"]
        or (n and h)
    ):
        raise ValueError("Inconsistent finding or candidate")
    return dict(
        group=group,
        kind=kind,
        paper=str(paper),
        hit=bool(h),
        located=located,
        stage=stage,
        iou=overlap(h, assets, truth) if stage and truth else None,
        insufficient=n,
        masked=c["review_extra_masked"],
        attempted=c["review_extra_pairs"],
        size_excluded=c["review_extra_ineligible"],
    )


def summarize(rows):
    def stats(seq):
        add = [v for v in seq if v["stage"]]
        result = dict(
            pairs=len(seq),
            papers=len({v["paper"] for v in seq}),
            alerts=sum(v["hit"] for v in seq),
            added=len(add),
            added_papers=len({v["paper"] for v in add}),
            stages=dict(Counter(v["stage"] for v in add)),
        )
        for key in ("attempted", "insufficient", "masked", "size_excluded"):
            result[key] = sum(v[key] for v in seq)
        if seq[0]["group"] == "edd":
            result.update(
                located=sum(v["located"] for v in seq),
                added_located=sum(v["located"] for v in add),
                added_both_iou_50=sum(v["iou"] >= 0.50 for v in add),
                added_median_min_iou=round(median(v["iou"] for v in add), 4)
                if add
                else None,
            )
        return result

    out = {}
    for group in prev.GROUPS:
        seq = [v for v in rows if v["group"] == group]
        if not seq:
            continue
        out[group] = {"all": stats(seq)}
        for kind in sorted({v["kind"] for v in seq}):
            subset = [v for v in seq if v["kind"] == kind]
            out[group][kind] = stats(subset)
            if kind == prev.BLOT and group == "edd":
                out[group]["without_961"] = stats(
                    [v for v in subset if v["paper"] != "961"]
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
    if args.suite != "further":
        old = json.loads(
            (
                Path(__file__).parent / "results/v14" / (args.suite + ".json")
            ).read_bytes()
        )
        for group, subsets in data.items():
            for key, entry in subsets.items():
                prior = old[group][key]
                if (
                    prior["pairs"] != entry["pairs"]
                    or entry["alerts"] - entry["added"] != prior["alerts"]
                    or (
                        group == "edd"
                        and entry["located"] - entry["added_located"]
                        != prior["located"]
                    )
                ):
                    raise ValueError("Original coverage or alert count changed")
    print(json.dumps(data, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
