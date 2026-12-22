"""Test the incremental Western component on 2,700 synthesized pairs (no audit prefilters)."""

import argparse
import json
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
import cv2 as cv
import numpy as np
from .western_stress import synthetic, located
import western as w
import western_extra as we
import western_texture


def cases(i):
    for k, a, b, t in synthetic(i + 300):
        if k in ("same_shape", "rulers"):
            yield k, a, b, t
    gen = np.random.default_rng(53071 + i)
    y, x = np.mgrid[:44, :278]
    # Long continuous band, limited width fluctuations shared even by negative examples.
    row = (
        21
        + 1.4 * np.sin(0.084 * x + gen.uniform(0, 6))
        + 0.7 * np.sin(0.231 * x + gen.uniform(0, 6))
    )
    depth = 118 + 8 * np.cos(x * 0.172) + 5 * np.sin(x * 0.092)
    field = 197 - depth * np.exp(-(((y - row) / 5) ** 2))

    def render(f):
        return f.round().clip(0, 255).astype("uint8")

    def sample(std):
        return render(field + gen.normal(0, std, field.shape))

    a = sample(7)
    yield "curve", a, sample(7), None
    yield "smooth", sample(1.7), sample(1.7), None
    yield (
        "smooth_grid",
        cv.GaussianBlur(a, (7, 7), 1.3),
        cv.GaussianBlur(sample(7), (7, 7), 1.3),
        None,
    )
    b = cv.resize(a[:, 24:260], (176, 52), interpolation=cv.INTER_AREA)
    yield (
        "shared",
        a,
        render(b.astype(float) + gen.normal(0, 1.5, b.shape)),
        [[[24, 0, 260, 44]], [[0, 0, 176, 52]]],
    )


def sample(i):
    gen = np.random.default_rng(43711 + i)
    y, x = np.mgrid[:46, :255]
    center = (
        gen.uniform(20, 26)
        + gen.uniform(0.5, 2) * np.cos(x * gen.uniform(0.05, 0.17))
        + gen.uniform(0.15, 1) * np.sin(x * 0.27)
    )
    width = gen.uniform(3.8, 6.9) + 0.32 * np.sin(x / 7)
    field = gen.uniform(166, 223) - (gen.uniform(85, 136) + 6 * np.cos(x / 5)) * np.exp(
        -(((y - center) / width) ** 2)
    )

    def draw():
        return (
            (field + gen.normal(0, gen.uniform(4, 10), field.shape))
            .round()
            .clip(0, 255)
            .astype("uint8")
        )

    a, b = draw(), draw()
    sigma = gen.uniform(0.7, 1.9)

    def blur(im):
        return cv.GaussianBlur(im, (9, 9), sigma)

    def enlarged(z):
        return (
            (
                cv.resize(z[:, 12:238], (183, 53), interpolation=cv.INTER_AREA).astype(
                    float
                )
                + gen.normal(0, 1.7, (53, 183))
            )
            .round()
            .clip(0, 255)
            .astype("uint8")
        )

    yield "smoothed", blur(a), blur(b)
    yield "smoothed_rescaled", blur(a), enlarged(blur(b))
    yield "shared_variable", a, enlarged(a)


def run(i):
    cv.setNumThreads(1)
    rows = {}
    extra = [
        (
            name,
            a,
            b,
            [[[12, 0, 238, 46]], [[0, 0, 183, 53]]]
            if name == "shared_variable"
            else None,
        )
        for name, a, b in sample(i)
    ]
    for kind, a, b, t in [*cases(i), *extra]:
        old = w.locate(a, b) or we.locate(a, b)[0] or w.locate(b, a)
        hit, candidate = (None, None) if old else western_texture.locate(a, b)
        rows[kind] = dict(
            pairs=1,
            prior=int(bool(old)),
            added=int(bool(hit)),
            insufficient=int(bool(candidate)),
        )
        if t:
            rows[kind].update(
                added_located=int(located(hit, t)), prior_located=int(located(old, t))
            )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    summary = defaultdict(Counter)
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, range(300), chunksize=2):
            for name, counts in row.items():
                summary[name].update(counts)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
