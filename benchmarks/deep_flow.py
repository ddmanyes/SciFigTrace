"""Measure the optional FACS deep pass separately from the main evaluation."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .geometry import cases
from .review_pairs import fresh, run, summarize


def compare(case):
    basic = run(case)
    deep = run(case, flow_mode="facs-deep")
    if basic["alerts"] > deep["alerts"] or basic["located"] > deep["located"]:
        raise ValueError("Deep review lost an existing alert or changed a localization")
    return deep


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Post-hoc sensitivity on the same held-out source stress cases",
    )
    args = parser.parse_args()
    data = (
        r
        for r in cases(args.folder, args.dev, args.folder / "edd_test_pairs.json")
        if r[0] in ("edd", "same", "mismatched") and r[1] == "FACS"
    )
    if args.fresh:
        data = fresh(args.folder, args.dev, args.folder / "edd_test_pairs.json")
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(compare, data, chunksize=2))
    if not args.fresh and len(rows) != 328:
        raise ValueError("Incomplete FACS controls")
    print(json.dumps(summarize(rows), indent=2))
