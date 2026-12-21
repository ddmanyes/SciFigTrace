"""Compare Western component stages on six synthetic conditions, outside the audit pipeline."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import cv2 as cv

from .western_stress import located, synthetic, western

# isort: split
import western_extra


def run(i):
    cv.setNumThreads(1)
    results = {}
    for name, a, b, truth in synthetic(i):
        base = western.locate(a, b)
        extra, rejected = (None, False) if base else western_extra.locate(a, b)
        reverse = None if base or extra else western.locate(b, a)
        counts = dict(
            cases=1,
            western=int(bool(base)),
            lane_added=int(bool(extra)),
            wide_rejected=int(rejected),
            reverse_added=int(bool(reverse)),
        )
        if truth:
            counts.update(
                western_located=int(located(base, truth)),
                lane_located=int(located(extra, truth)),
                reverse_located=int(located(reverse, truth[::-1])),
            )
        results[name] = counts
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    result = defaultdict(Counter)
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, range(300), chunksize=3):
            for k, counts in row.items():
                result[k].update(counts)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
