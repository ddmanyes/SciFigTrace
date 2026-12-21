"""Split displayed PDF raster placements along continuous, near-white gutters."""

import re

import cv2 as cv
import numpy as np
import pymupdf as pdf


def ocr_settings(args):
    folder = getattr(args, "ocr_dir", None)
    lang = getattr(args, "ocr_lang", None)
    if not folder:
        if lang:
            raise ValueError("--ocr-lang requires --ocr-dir")
        return None
    lang = lang or "eng"
    if not re.fullmatch(r"[A-Za-z0-9_]{1,30}(?:\+[A-Za-z0-9_]{1,30}){0,3}", lang):
        raise ValueError("Invalid OCR language")
    for code in lang.split("+"):
        name = code + ".traineddata"
        if not (folder / name).is_file():
            raise ValueError("Missing local OCR language / 缺少語言檔 " + name)
    return (str(folder.resolve()), lang)


def recognize(page, settings):
    folder, lang = settings
    dpi = min(240, int(3200 * 72 / max(page.rect.width, page.rect.height)))
    tp = page.get_textpage_ocr(language=lang, dpi=dpi, full=True, tessdata=folder)
    return page.get_text("text", textpage=tp, sort=True).strip()


def segments(binary):
    """Reject sparse text strips and require substantive content on both sides."""

    # Dense photo blocks often share a page with a full-width heading.
    # Locate them before splitting across gutters interrupted by caption text.
    dense=cv.morphologyEx(binary.astype("uint8"),cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
    _,_,stats,_=cv.connectedComponentsWithStats(dense)
    blocks=[]
    for x,y,w,h,n in stats[1:].tolist():
        if min(w,h)>=70 and n>=.52*w*h and w*h>=.018*binary.size:
            blocks.append((x,y,x+w,y+h))
    if 2<=len(blocks)<=16:
        return sorted(blocks,key=lambda box:(box[1],box[0]))

    def divide(x, y, w, h, depth):
        area = binary[y : y + h, x : x + w]
        if min(w, h) < 70 or area.mean() < 0.14:
            return []
        if depth < 4:
            candidates = []
            for axis in (0, 1):
                dense = np.flatnonzero(area.mean(axis=axis) > 0.015)
                if len(dense) < 2:
                    continue
                for gap in np.flatnonzero(np.diff(dense) >= max(7, len(area) // 105)):
                    a, b = int(dense[gap] + 1), int(dense[gap + 1])
                    if min(a, (w if axis == 0 else h) - b) >= 70:
                        candidates.append((b - a, a, b, axis))
            for _, a, b, axis in sorted(candidates, reverse=True)[:4]:
                left, right = (
                    ((x, y, a, h), (x + b, y, w - b, h))
                    if axis == 0
                    else ((x, y, w, a), (x, y + b, w, h - b))
                )
                first = divide(*left, depth + 1)
                second = divide(*right, depth + 1)
                if first and second:
                    return first + second
        xx = np.flatnonzero(area.mean(axis=0) > 0.04)
        yy = np.flatnonzero(area.mean(axis=1) > 0.04)
        if len(xx) < 70 or len(yy) < 70:
            return []
        return [
            (int(x + xx[0]), int(y + yy[0]), int(x + xx[-1] + 1), int(y + yy[-1] + 1))
        ]

    return sorted(
        divide(0, 0, binary.shape[1], binary.shape[0], 0), key=lambda p: (p[1], p[0])
    )


def subdivide(page, row, src, add):
    row["panels"] = []
    for placement in row["placements"]:
        if not placement.get("asset") or placement.get("repeated_resource"):
            continue
        rect = pdf.Rect(placement["rect_pt"])
        if min(rect.width, rect.height) < 50:
            continue
        zoom = min(2, 2000 / max(rect.width, rect.height))
        pix = page.get_pixmap(
            matrix=pdf.Matrix(zoom, zoom), clip=rect, alpha=False, annots=False
        )
        pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
            pix.height, pix.width, 3
        )
        groups = segments(np.min(pixels, axis=2) < 241)
        if len(groups) < 2:
            continue
        for x, y, r, b in groups:
            clip = (
                pdf.Rect(
                    (x + pix.x) / zoom,
                    (y + pix.y) / zoom,
                    (r + pix.x) / zoom,
                    (b + pix.y) / zoom,
                )
                & rect
            )
            info = {
                "page": row["id"],
                "layer": "panel",
                "region": placement.get("region"),
                "contains": [placement["asset"]],
                "rect_pt": [round(z, 3) for z in clip],
                "rendered": True,
            }
            patch = page.get_pixmap(
                clip=clip, matrix=pdf.Matrix(zoom, zoom), alpha=False, annots=False
            )
            key = add(patch.tobytes("png"), "png", src, info)
            if not key:
                return
            row["panels"].append(dict(asset=key, **info))
