"""Synthetic algorithm fixtures only. No study or patient data."""

import sys
from pathlib import Path

import numpy as np
import pymupdf as pdf
from PIL import Image


def fixture(where):
    where = Path(where)
    where.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(808)
    # Synthetic fluorescent fields with distinct nonperiodic landmarks.
    import cv2

    def field():
        a = rng.normal(14, 4, (350, 430, 3)).clip(0, 255).astype("uint8")
        for j in range(370):
            x, y = rng.integers([5, 5], [425, 345])
            cv2.circle(
                a,
                (int(x), int(y)),
                int(rng.integers(2, 10)),
                tuple(int(q) for q in rng.integers([20, 50, 20], [125, 245, 150])),
                -1,
            )
        return cv2.GaussianBlur(a, (5, 5), 1.1)

    a, b = field(), field()
    c = b.copy()
    c[20:165, 20:179] = a[50:195, 80:239]
    clone = field()
    clone[176:320, 220:382] = clone[26:170, 20:182]
    for name, arr in [
        ("field", a),
        ("independent", b),
        ("overlap", c),
        ("copy", a),
        ("rotated", np.rot90(a)),
        ("flip", a[:, ::-1]),
        ("within", clone),
    ]:
        Image.fromarray(arr).save(where / (name + ".png"))
    # Test the edge rule with and without a simultaneous change of grain.
    for name, noise in [("edge", 2), ("grain", 11)]:
        g = np.hstack(
            (rng.normal(150, 2, (128, 160)), rng.normal(196, noise, (128, 160)))
        )
        Image.fromarray(g.astype("uint8")).save(where / (name + ".png"))
    doc = pdf.open()
    page = doc.new_page(width=560, height=680)
    for x, name, lab in [(47, "field", "A"), (279, "independent", "B")]:
        page.insert_text((x, 73), lab, fontsize=13)
        page.insert_image(
            pdf.Rect(x, 80, x + 225, 263), filename=str(where / (name + ".png"))
        )
    page.insert_text(
        (47, 282), "Figure 1. Two simulated fields, panels A and B.", fontsize=11
    )
    page.insert_text(
        (47, 540), "This page and every value in this file are synthetic.", fontsize=10
    )

    def chart(n, delta, data):
        page = doc.new_page(width=560, height=680)
        r = pdf.Rect(71, 90, 480, 305)
        page.draw_rect(r, color=(0.2, 0.23, 0.3), width=1)
        page.insert_text((80, 75), "Signal (arbitrary units)", fontsize=12)
        page.insert_text((250, 322), "Time", fontsize=10)
        page.draw_polyline(
            [(90 + j * 17, 275 - y - delta) for j, y in enumerate(data)],
            color=(0.05, 0.45, 0.75),
            width=2,
        )
        page.insert_text(
            (65, 347), f"Figure {n}. Synthetic trace for group {n}.", fontsize=11
        )

    data = [
        32,
        41,
        29,
        66,
        59,
        100,
        80,
        129,
        121,
        85,
        110,
        65,
        100,
        52,
        102,
        85,
        127,
        140,
        113,
        121,
        134,
        81,
    ]
    chart(2, 0, data)
    chart(3, 22, data)
    chart(4, 10, data[::-1])
    page = doc.new_page(width=560, height=680)
    for i, row in enumerate(
        [
            "Table 1. Synthetic observations by group",
            "Group             Count             Fraction",
            "Sample A          128                0.61",
            "Sample B          105                0.39",
            "Sample C          134                0.52",
            "Sample D          180                0.64",
        ]
    ):
        page.insert_text((60, 80 + i * 20), row, fontsize=11, fontname="cour")
    page = doc.new_page(width=560, height=680)
    page.insert_text(
        (60, 135), "A text-only control with no embedded figures.", fontsize=11
    )
    doc.save(where / "fixture.pdf")
    doc.close()


if __name__ == "__main__":
    fixture(sys.argv[1])
