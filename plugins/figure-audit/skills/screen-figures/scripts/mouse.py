"""Opt-in foreground evidence for high-contrast photographs. No animal ID inference."""

import cv2 as cv
import numpy as np
from PIL import Image


def foreground(gray):
    if min(gray.shape) < 48:
        return
    h, w = gray.shape
    _, mask = cv.threshold(
        cv.GaussianBlur(gray, (7, 7), 1.5), 0, 1, cv.THRESH_BINARY + cv.THRESH_OTSU
    )
    edge = np.concatenate([mask[0], mask[-1], mask[:, 0], mask[:, -1]]).mean()
    # In a tight crop, one class can own half the border yet almost none
    # of the interior. Require both enrichment and a contrasting center.
    background_light = edge > 0.5
    if 0.27 < edge < 0.73:
        center = mask[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4].mean()
        if abs(edge - mask.mean()) < 0.18 or abs(edge - center) < 0.32:
            return
        background_light = edge > center
    if background_light:
        mask = 1 - mask
    _, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    ids = 1 + np.flatnonzero(stats[1:, cv.CC_STAT_AREA] >= 0.035 * h * w)
    body = np.isin(labels, ids)
    if not 0.06 <= body.mean() <= 0.80:
        return
    if abs(float(np.median(gray[body])) - float(np.median(gray[~body]))) < 40:
        return
    return body


def annotate(out, report):
    masks = {}
    for a in report["assets"]:
        with Image.open(out / a["preview"]) as im:
            mask = foreground(np.array(im.convert("L")))
        masks[a["id"]] = mask
        a["mouse_region"] = "unknown"
        if mask is not None:
            name = f"preview/{a['id']}-foreground.png"
            Image.fromarray(mask.astype("uint8") * 255).save(out / name)
            a["mouse_region"] = name
    for f in report["findings"]:
        if f["kind"] not in ("region", "within"):
            continue
        fractions = []
        for side in ("a", "b"):
            x, y, r, b = f["box_" + side]
            mask = masks[f[side]]
            fractions.append(
                None if mask is None else round(float(mask[y:b, x:r].mean()), 4)
            )
        label = "unknown"
        if None not in fractions:
            if max(fractions) < 0.12:
                label = "background"
            elif min(fractions) >= 0.5:
                label = "foreground"
            else:
                label = "mixed"
        f["mouse_hint"] = {"area": label, "foreground_fractions": fractions}
