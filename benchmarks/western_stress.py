"""Exercise the component matchers on synthetic input, outside the full audit pipeline."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import cv2 as cv
import numpy as np

from .evaluate import audit  # noqa: F401 - puts the plugin scripts on the import path

# isort: split
import cross_review
import western


def synthetic(i):
    """Each seed defines one strip, two controls and four positive transformations."""
    rng = np.random.default_rng(139700 + i)
    y, x = np.mgrid[:40, :270]
    centers = np.arange(27, 270, 43)
    clean = np.full(x.shape, 197.0)
    for c in centers:
        clean -= rng.uniform(75, 160) * np.exp(
            -(
                ((x - c) / rng.uniform(11, 17)) ** 6
                + ((y - rng.uniform(18, 22)) / rng.uniform(3, 6)) ** 2
            )
        )

    def render(field):
        return (
            np.clip(field + rng.normal(0, 1.8, field.shape), 0, 255)
            .round()
            .astype("uint8")
        )

    def grain():
        return rng.normal(0, 7, clean.shape)

    noise = grain()
    left = render(clean + noise)
    yield "same_shape", left, render(clean + grain()), None
    grid = clean.copy()
    grid[5:7, :] = 22
    grid[33:35, :] = 22
    grid[:, 5:7] = 22
    yield "rulers", render(grid + noise), render(grid + grain()), None
    # Opposite side gets two consecutive synthetic lanes; center coordinates are known.
    for kind in ("two", "reversed", "rescaled", "single"):
        box = [48, 6, 134 if kind != "single" else 91, 34]
        l, t, u, v = box
        band = (clean + noise)[t:v, l:u]
        if kind == "reversed":
            band = band[:, ::-1]
        if kind == "rescaled":
            band = cv.resize(band, (108, 35), interpolation=cv.INTER_CUBIC)
        c = clean + grain()
        x0, y0 = 133, 2 if kind == "rescaled" else 6
        u0, v0 = x0 + band.shape[1], y0 + band.shape[0]
        c[y0:v0, x0:u0] = band
        yield kind, left, render(c), [[box], [[x0, y0, u0, v0]]]


def located(hit, truth):
    if not hit or not truth:
        return False
    for side, boxes in zip("ab", truth, strict=True):
        x, y, u, v = hit["box_" + side]
        if not any(
            l <= (x + u) / 2 < r and t <= (y + v) / 2 < b for l, t, r, b in boxes
        ):
            return False
    return True


def run(i):
    cv.setNumThreads(1)
    results = {}
    for name, a, b, truth in synthetic(i):
        old = cross_review.specialized({"gray": a}, {"gray": b}, "blot")
        new = western.locate(a, b)
        counts = dict(cases=1, original=int(bool(old)), western=int(bool(new)))
        if truth:
            counts.update(
                original_located=int(located(old, truth)),
                western_located=int(located(new, truth)),
            )
        results[name] = counts
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    result = defaultdict(Counter)
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, range(100), chunksize=3):
            for k, counts in row.items():
                result[k].update(counts)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
