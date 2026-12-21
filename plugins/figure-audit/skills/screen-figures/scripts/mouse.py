"""Opt-in foreground evidence for high-contrast photographs. No animal ID inference."""

import cv2 as cv
import numpy as np
from PIL import Image


def broad_foreground(gray):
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


def arena(gray):
    """A single small, compact high-contrast silhouette away from arena walls."""
    if min(gray.shape) < 96:
        return
    h, w = gray.shape
    mode = gray.astype("float32")
    center = float(np.median(mode))
    mad = float(np.median(abs(mode - center)))
    if mad > 24:
        return
    distance = abs(cv.GaussianBlur(mode, (5, 5), 1) - center)
    binary = np.uint8(distance > max(37, 4 * mad))
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
    binary = cv.morphologyEx(binary, cv.MORPH_CLOSE, kernel)
    _, labels, stats, _ = cv.connectedComponentsWithStats(binary)
    options = []
    for idx, (x, y, bw, bh, area) in enumerate(stats.tolist()[1:], 1):
        if not 0.0015 * h * w <= area <= 0.16 * h * w:
            continue
        if (
            min(x, y, w - x - bw, h - y - bh) < 2
            or min(bw, bh) < 7
            or area < 0.13 * bw * bh
        ):
            continue
        if max(bw, bh) > 6 * min(bw, bh):
            continue
        options.append((area, idx))
    options.sort(reverse=True)
    if not options or len(options) > 1 and options[1][0] > 0.38 * options[0][0]:
        return
    return labels == options[0][1]


def foreground(gray):
    mask = broad_foreground(gray)
    return mask if mask is not None else arena(gray)


def annotate(out, report, background=None, warn=None):
    masks = {}
    for a in report["assets"]:
        with Image.open(out / a["preview"]) as im:
            gray = np.array(im.convert("L"))
            if report["settings"].get("mouse_dark"):
                mask = dark_subject(gray)
                a["mouse_method"] = "dark" if mask is not None else "abstain"
            elif background is not None:
                size, ref = background
                mask = None
                if tuple(a["size"]) != size or gray.shape != ref.shape:
                    warn(a["id"], "Reference dimensions differ / 參考背景尺寸不一致")
                else:
                    mask = reference(gray, ref)
                a["mouse_method"] = "reference" if mask is not None else "abstain"
            else:
                mask = broad_foreground(gray)
                a["mouse_method"] = "contrast"
                if mask is None:
                    mask = arena(gray)
                    a["mouse_method"] = "arena" if mask is not None else "abstain"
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


def reference(gray, background):
    """Fixed camera only. Reject broad scene changes and ambiguous subjects."""
    delta = gray.astype("float32") - background.astype("float32")
    delta -= np.median(delta)
    distance = cv.GaussianBlur(np.abs(delta), (5, 5), 1.1)
    noise = float(np.median(distance))
    if noise > 20:
        return
    otsu, _ = cv.threshold(
        np.uint8(np.clip(distance, 0, 255)), 0, 1, cv.THRESH_BINARY + cv.THRESH_OTSU
    )
    binary = np.uint8(distance >= max(16.0, noise * 3, otsu * 0.82))
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))
    binary = cv.morphologyEx(binary, cv.MORPH_CLOSE, kernel)
    _, labels, stats, _ = cv.connectedComponentsWithStats(binary)
    options = []
    for idx, (_, _, w, h, area) in enumerate(stats.tolist()[1:], 1):
        if (
            0.0008 * gray.size < area < 0.28 * gray.size
            and min(w, h) >= 6
            and max(w, h) < 7 * min(w, h)
            and area > 0.12 * w * h
        ):
            options.append((area, idx))
    options.sort(reverse=True)
    if not options or len(options) > 1 and options[1][0] > 0.48 * options[0][0]:
        return
    return labels == options[0][1]


def load_background(paths):
    images = []
    size = None
    for path in paths:
        if path.stat().st_size > 100 * 1024**2:
            raise ValueError("Reference exceeds 100 MiB")
        with Image.open(path) as raw:
            if (
                raw.width * raw.height > 40_000_000
                or getattr(raw, "n_frames", 1) != 1
                or size
                and size != raw.size
            ):
                raise ValueError("Use same-sized single-frame references up to 40 MP")
            size = raw.size
            rgb = raw.convert("RGB")
            rgb.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            images.append(np.array(rgb.convert("L")))
    return size, np.median(np.stack(images), axis=0).astype("uint8")


def dark_subject(gray):
    """A compact dark body on lighter bedding, with a thin attached tail allowed."""
    h, w = gray.shape
    if min(h, w) < 96:
        return
    smooth = cv.GaussianBlur(gray, (3, 3), 0.75)
    level = float(np.median(smooth))
    if level < 60:
        return
    # A multilevel dark component must have a thick core, local contrast and
    # spatial separation from the outer frame. A tail need not fill its box.
    proposals = []
    for threshold in sorted(
        {min(cap, round(level * f)) for f, cap in ((0.35, 55), (0.50, 78), (0.65, 98))}
    ):
        binary = np.uint8(smooth < threshold)
        binary = cv.morphologyEx(binary, cv.MORPH_CLOSE, np.ones((3, 3), dtype="uint8"))
        _, labels, stats, _ = cv.connectedComponentsWithStats(binary)
        for i, (x, y, bw, bh, area) in enumerate(stats.tolist()[1:], 1):
            if (
                not 0.0012 * h * w < area < 0.19 * h * w
                or min(x, y, w - x - bw, h - y - bh) < 1
            ):
                continue
            if min(bw, bh) < 7 or max(bw, bh) > min(h, w) * 0.64:
                continue
            padding = max(4, int(area**0.5 * 0.45))
            roi = np.s_[
                max(0, y - padding) : y + bh + padding,
                max(0, x - padding) : x + bw + padding,
            ]
            mask = labels[roi] == i
            rad = float(cv.distanceTransform(mask.astype("uint8"), cv.DIST_L2, 5).max())
            core = np.pi * rad**2 / area
            if rad < max(3.5, min(h, w) * 0.009) or core < 0.18:
                continue
            ring = (
                cv.dilate(
                    mask.astype("uint8"),
                    cv.getStructuringElement(
                        cv.MORPH_ELLIPSE, (padding * 2 + 1, padding * 2 + 1)
                    ),
                )
                > 0
            ) & ~mask
            sample = smooth[roi]
            if not ring.any():
                continue
            contrast = float(np.median(sample[ring])) - float(np.median(sample[mask]))
            if contrast < 38:
                continue
            score = rad * contrast * min(1.0, core / 0.45)
            proposals.append((score, roi, mask))
    if not proposals:
        return
    proposals.sort(key=lambda item: -item[0])
    strength, roi, mask = proposals[0]
    result = np.zeros_like(gray, dtype=bool)
    result[roi] = mask
    for score, r, m in proposals[1:]:
        if score > 0.75 * strength and not np.any(result[r] & m):
            return
    return result
