"""Deterministic Western blot software fixtures. No experimental images."""

import argparse
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image


def strips(seed):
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

    return tuple(strip() for _ in range(4))


def transformed(seed, scaled):
    """Independently generated control C, unrelated background on B."""
    a, _, b, _ = strips(seed)
    c = strips(seed + 101)[2]
    rng = np.random.default_rng(812 + seed)

    def noisy(patch, shape, sigma):
        # Bit-exact interpolation keeps fixture pixels identical on ARM and x86.
        resized = cv.resize(patch, shape, interpolation=cv.INTER_LINEAR_EXACT)
        noise = rng.normal(0, sigma, resized.shape)
        return (resized + noise).clip(0, 255).round().astype("uint8")

    if scaled:
        # Two separated patches share a 1.25x transformation.
        for x in (60, 108):
            u = 150 + (x - 60) * 5 // 4
            b[10:35, u : u + 45] = noisy(a[12:32, x : x + 36], (45, 25), 5)
    else:
        # Lane 2 becomes lane 5 after reflection and unequal width/height changes.
        b[10:34, 195:249] = noisy(a[8:36, 56:100][:, ::-1], (54, 24), 3)
    return a, b, c


def edge(seed):
    """A copied lane touches the upper border of both tightly cropped strips."""
    a, b, c, _ = strips(seed)
    a, b, c = (im[14:40].copy() for im in (a, b, c))
    # Different x/y scales keep the earlier general affine pass from taking
    # this fixture on platforms where SIFT detects more interior keypoints.
    noise = np.random.default_rng(seed + 319).normal(0, 2, (16, 64))
    tile = cv.resize(a[:21, 56:100], (64, 16), interpolation=cv.INTER_LINEAR_EXACT)
    b[:16, 190:254] = (tile + noise).clip(0, 255).round().astype("uint8")
    return a, b, c


def reverse(seed):
    """Place the enlarged copies on the left input. Search from the smaller right input."""
    a, b, c = transformed(seed, True)
    return np.hstack([strips(seed + 213)[0], b]), a[:, :160], c


def texture(i, weak):
    """Unequal horizontal/vertical changes. The weak example shares the curve only."""
    rng = np.random.default_rng(800 + i)
    y, x = np.mgrid[:44, :278]
    row = (
        21
        + 1.4 * np.sin(0.084 * x + rng.uniform(0, 6))
        + 0.7 * np.sin(0.231 * x + rng.uniform(0, 6))
    )
    depth = 118 + 8 * np.cos(x * 0.172) + 5 * np.sin(x * 0.092)
    field = 197 - depth * np.exp(-(((y - row) / 5) ** 2))

    def draw(sd):
        return (
            (field + rng.normal(0, sd, field.shape))
            .clip(0, 255)
            .round()
            .astype("uint8")
        )

    a = draw(7)
    if weak:

        def blur(z):
            return cv.GaussianBlur(z, (7, 7), 1.3)

        b = cv.resize(
            blur(draw(7))[:, 24:260], (153, 63), interpolation=cv.INTER_LINEAR_EXACT
        )
        a = blur(a)
    else:
        copy = cv.resize(a[:, 24:260], (176, 66), interpolation=cv.INTER_LINEAR_EXACT)
        b = (copy + rng.normal(0, 1.5, copy.shape)).clip(0, 255).round().astype("uint8")
    return a, b, strips(i + 507)[2]


def panels(seed=1218):
    a, b, c, within = strips(seed)
    # Across images, lane 2 in A reappears in lane 5 in B.
    noise = np.random.default_rng(2207).normal(0, 6, (22, 40))
    b[12:34, 202:242] = (a[12:34, 58:98] + noise).round().clip(0, 255)
    # Within one image, lane 1 reappears in lane 4.
    within[12:34, 154:194] = within[12:34, 10:50]
    images = {"across/A": a, "across/B": b, "across/C": c, "within": within}
    for name, batch in (
        ("mirrored", transformed(1311, False)),
        ("scaled", transformed(1336, True)),
        ("edge", edge(1578)),
        ("reverse", reverse(1375)),
        ("texture", texture(0, False)),
        ("insufficient", texture(9, True)),
    ):
        for letter, image in zip("ABC", batch, strict=True):
            images[f"{name}/{letter}"] = image
    return images


def build(out):
    out.mkdir(exist_ok=False)
    for folder in (
        "across",
        "mirrored",
        "scaled",
        "edge",
        "reverse",
        "texture",
        "insufficient",
    ):
        (out / folder).mkdir()
    for name, panel in panels().items():
        Image.fromarray(panel).save(out / (name + ".png"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
