"""Generate the fixed training handout from the bundled public-domain photos."""

import io
from pathlib import Path

import pymupdf as pdf
from PIL import Image, ImageOps

BASE = Path(__file__).resolve().parent
PHOTOS = BASE / "mice"
DARK = (0.07, 0.18, 0.24)
TEAL = (0.01, 0.41, 0.4)
MUTED = (0.27, 0.37, 0.41)


def reflected_crop(image):
    w, h = image.size
    return ImageOps.mirror(
        image.crop((w * 8 // 100, h * 24 // 100, w * 64 // 100, h * 80 // 100))
    )


def build():
    doc = pdf.open()
    page = doc.new_page(width=900, height=452)

    def text(x, y, s, size, color=DARK, font="helv"):
        page.insert_text((x, y), s, fontname=font, fontsize=size, color=color)

    page.draw_rect(page.rect, fill=(0.975, 0.98, 0.985), color=None)
    page.draw_rect((0, 0, 900, 5), fill=TEAL, color=None)
    text(32, 38, "FIGURE AUDIT    /    OFFLINE SAMPLE", 11, TEAL, "hebo")
    text(685, 38, "TRAINING ONLY     /     01", 11, MUTED, "cour")
    text(32, 82, "Which panels share the same pixels?", 28, DARK, "hebo")
    text(
        32,
        107,
        "One photograph is cropped and reflected. Another shows a similar scene. Compare the fur, ears and background.",
        13,
        MUTED,
    )
    a = Image.open(PHOTOS / "Black_6_mouse_drinking.jpg").convert("RGB")
    c = Image.open(PHOTOS / "Black_6_mouse_eating.jpg").convert("RGB")
    for i, image in enumerate((a, reflected_crop(a), c)):
        x = 32 + 284 * i
        image.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=91)
        frame = pdf.Rect(x, 132, x + 268, 348)
        page.draw_rect(frame, fill=(0.91, 0.94, 0.94), color=None)
        page.insert_image(frame, stream=buf.getvalue())
        page.draw_rect((x, 132, x + 32, 162), fill=DARK, color=None)
        text(x + 10, 153, "ABC"[i], 16, (1, 1, 1), "hebo")
    text(
        32,
        374,
        "Figure 1. Mouse photographs arranged for a reuse test. Panel labels do not identify animals or experimental groups.",
        12,
    )
    page.draw_line((32, 394), (868, 394), color=(0.78, 0.83, 0.84))
    text(
        32,
        421,
        "Photography by Wualex via Wikimedia Commons. Public domain. Training transformations by Figure Audit.",
        10,
        MUTED,
    )
    text(751, 421, "SAMPLE  /  01", 11, TEAL, "cour")
    doc.set_metadata(
        {
            "title": "Figure Audit | Mouse photo reuse exercise",
            "author": "Figure Audit contributors",
        }
    )
    doc.save(BASE / "mice.pdf", deflate=True, no_new_id=True)
    page.get_pixmap(matrix=pdf.Matrix(1.5, 1.5)).save(
        BASE / "preview.jpg", jpg_quality=90
    )
    doc.close()


if __name__ == "__main__":
    build()
