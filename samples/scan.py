"""Make a one-page raster-only copy of the bundled exercise without overwriting files."""

import argparse
from pathlib import Path

import pymupdf

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (
        pymupdf.open(str(Path(__file__).with_name("mice.pdf"))) as source,
        pymupdf.open() as doc,
    ):
        page = source[0]
        dst = doc.new_page(width=page.rect.width, height=page.rect.height)
        dst.insert_image(
            dst.rect, stream=page.get_pixmap(dpi=180, annots=False).tobytes("png")
        )
        with args.output.open("xb") as stream:
            stream.write(doc.tobytes())
