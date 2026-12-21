"""Deterministic synthetic chart fixtures. No biological samples or FCS events."""

import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image


def plots():
    rng = np.random.default_rng(1210)

    def panel(centers):
        p = np.full((192, 192, 3), 255, np.uint8)
        for cx, cy in centers:
            points = rng.normal((cx, cy), (13, 15), (900, 2)).round().astype(int)
            for x, y in points:
                if 6 < x < 186 and 6 < y < 186:
                    p[y, x] = [int(rng.integers(45, 170)), 70, 180]
        return p

    left = panel([(53, 64), (64, 150)])
    right = panel([(141, 127), (49, 148)])
    independent = panel([(74, 130), (137, 56)])
    # Copy exactly 40 x 40 px. Source and destination are inside different quadrants.
    right[28:68, 108:148] = left[43:83, 33:73]
    # Partial dropout models independent rendering of points.
    right[28:68, 108:148][rng.random((40, 40)) < 0.28] = 255
    for i, p in enumerate((left, right, independent)):
        cv.rectangle(p, (3, 3), (188, 188), (40, 40, 40))
        cv.line(p, (96, 3), (96, 188), (125, 125, 125))
        cv.line(p, (3, 96), (188, 96), (125, 125, 125))
        cv.line(p, (14, 165), (80, 126), (55, 55, 55))
        cv.putText(
            p,
            ("Q1 12.8%", "Q1 65.2%", "Q1 39.4%")[i],
            (10 + i * 5, 20),
            cv.FONT_HERSHEY_SIMPLEX,
            0.4,
            (45, 45, 45),
        )
    return left, right, independent


def build(out):
    out.mkdir(exist_ok=False)
    for name, p in zip("ABC", plots(), strict=True):
        Image.fromarray(p).save(out / (name + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
