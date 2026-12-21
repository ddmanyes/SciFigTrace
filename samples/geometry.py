"""Synthetic short strips. B is a resized, reflected crop of A with changed contrast."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps


def build(out):
    out.mkdir(exist_ok=False)
    rng = np.random.default_rng(1100)

    def field():
        noise = rng.normal(148, 35, (34, 256)).clip(30, 220)
        y, x = np.indices(noise.shape)
        for i in range(7):
            dx = 18 + i * 36 + rng.integers(-5, 6)
            dy = rng.integers(10, 24)
            noise -= rng.uniform(65, 105) * np.exp(
                -(((x - dx) / 11) ** 2) - ((y - dy) / 4) ** 2
            )
        return Image.fromarray(noise.clip(0, 255).astype("uint8")).filter(
            ImageFilter.GaussianBlur(0.8)
        )

    a, c = field(), field()
    b = (
        ImageOps.mirror(a.crop((44, 2, 201, 32)))
        .resize((210, 34), Image.Resampling.BICUBIC)
        .point(lambda v: 0.8 * v + 35)
    )
    for name, panel in zip("ABC", (a, b, c), strict=True):
        panel.save(out / (name + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
