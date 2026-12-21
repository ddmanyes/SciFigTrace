"""Deterministic Western blot software fixtures. No experimental images."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def panels(seed=1218):
    rng = np.random.default_rng(seed)
    y, x = np.indices((46, 300))

    def strip():
        field = rng.normal(191, 8, x.shape)
        for cx in range(30, 300, 48):
            row = rng.uniform(20, 26) + rng.uniform(-0.06, 0.06) * (x - cx)
            band = ((x - cx) / rng.uniform(13, 16)) ** 6 + (
                (y - row) / rng.uniform(3.2, 5)
            ) ** 2
            field -= rng.uniform(85, 160) * np.exp(-band)
        return field.round().clip(0, 255).astype("uint8")

    a, b, c, within = (strip() for _ in range(4))
    # Across images, lane 2 in A reappears in lane 5 in B.
    noise = np.random.default_rng(2207).normal(0, 6, (22, 40))
    b[12:34, 202:242] = (a[12:34, 58:98] + noise).round().clip(0, 255)
    # Within one image, lane 1 reappears in lane 4.
    within[12:34, 154:194] = within[12:34, 10:50]
    return {"across/A": a, "across/B": b, "across/C": c, "within": within}


def build(out):
    out.mkdir(exist_ok=False)
    (out / "across").mkdir()
    for name, panel in panels().items():
        Image.fromarray(panel).save(out / (name + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
