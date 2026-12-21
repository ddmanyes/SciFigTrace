"""Draw the boxes recorded in expected.json over the shipped PDF for GitHub."""

import json
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).resolve().parent


def build():
    ref = json.loads((ROOT / "expected.json").read_text(encoding="utf-8"))
    assets = {a["id"]: a for a in ref["assets"]}
    with pdf.open(ROOT / "mice.pdf") as original, pdf.open() as doc:
        page = doc.new_page(width=900, height=420)
        ink = (0.07, 0.18, 0.24)
        page.draw_rect(page.rect, color=None, fill=(0.97, 0.98, 0.99))
        page.insert_text(
            (32, 39),
            "FIGURE AUDIT    /    REVIEW KEY",
            fontsize=11,
            fontname="hebo",
            color=ink,
        )
        page.insert_text(
            (32, 81),
            "Image reuse or shared background?",
            fontsize=28,
            fontname="hebo",
            color=ink,
        )
        page.show_pdf_page(
            pdf.Rect(0, 100, 900, 316), original, 0, clip=pdf.Rect(0, 132, 900, 348)
        )
        locations = {
            a["id"]: pdf.Rect(i["bbox"])
            for a, i in zip(ref["assets"], original[0].get_image_info())
        }
        for j, hit in enumerate(ref["findings"]):
            color = (0.25, 0.96, 0.86) if hit["mirror"] else (1, 0.65, 0.15)
            for side in ("a", "b"):
                key = hit[side]
                w, h = assets[key]["preview_size"]
                r = locations[key] + (0, -32, 0, -32)
                rect = pdf.Rect(hit["box_" + side]) * pdf.Rect(0, 0, w, h).torect(r)
                page.draw_rect(rect, color=ink, width=4)
                page.draw_rect(rect, color=color, width=2.3)
            y = 352 + j * 31
            page.draw_rect((32, y - 12, 46, y + 2), fill=color, color=ink, width=0.6)
            caption = (
                "A + B     Mirrored crop. The same features align across the ear, fur and background."
                if hit["mirror"]
                else "A + C     Background match. Less than 1% of each frame. No injected reuse here."
            )
            page.insert_text((60, y), caption, fontsize=14, color=ink, fontname="hebo")
        page.get_pixmap(matrix=pdf.Matrix(1.5, 1.5)).save(
            ROOT / "answer.jpg", jpg_quality=92
        )


if __name__ == "__main__":
    build()
