"""Reproduce the synthetic cross-image exercise in a fresh directory."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def build(out):
    out.mkdir(exist_ok=False)
    rng = np.random.default_rng(1011)
    a, b, c = [
        rng.normal(163, 14, (32, 176)).clip(40, 220).astype("uint8") for _ in range(3)
    ]
    y, x = np.indices(a.shape)
    for frame in [a, b, c]:
        for lane in range(5):
            dx = rng.integers(12, 21) + lane * 34
            dy = rng.integers(13, 19)
            mask = ((x - dx) / 11) ** 2 + ((y - dy) / 5) ** 2 < 1
            frame[mask] -= np.minimum(frame[mask], int(rng.integers(70, 110)))
    b[2:30, 98:160] = a[2:30, 15:77][:, ::-1] + 8
    for name, frame in zip("ABC", (a, b, c), strict=True):
        Image.fromarray(frame).save(out / (name + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
