"""Translation and reflection fallback for otherwise unmatched image pairs."""

import cv2 as cv
import numpy as np
from patches import stats

PAIR_LIMIT = 512


def eligible(gray):
    return min(gray.shape) >= 14 and gray.size >= 360 and np.ptp(gray) >= 18


def anchors(span, length, count):
    return sorted(set(np.linspace(0, span - length, count, dtype=int).tolist()))


def support(a, b):
    """Require signal beyond the edges of a label, lane or repeated flat shape."""
    a, b = a.astype("float32"), b.astype("float32")
    contrast, similarity = stats(a, b)
    if contrast < 5 or similarity < 0.94:
        return

    def residual(x):
        return (x - cv.GaussianBlur(x, (5, 5), 1.0))[1:-1, 1:-1]

    left, right = residual(a), residual(b)
    grain, texture = stats(left, right)
    if grain < 1.15 or texture < 0.72:
        return
    # A blank surrounding field and sparse type can have identical outlines.
    if min(np.median(abs(t)) for t in (left, right)) < 0.7:
        return
    # Repeated circular objects have matching edges in otherwise independent
    # fields. Require agreement away from the dominant edges as well.
    quiet = abs(left) <= np.percentile(abs(left), 60)
    noise, concordance = stats(left[quiet], right[quiet])
    if noise < 0.65 or concordance < 0.48:
        return
    smooth = (
        cv.morphologyEx(a, cv.MORPH_GRADIENT, np.ones((3, 3), "uint8"))[1:-1, 1:-1] < 9
    )
    if smooth.mean() > 0.18 and stats(left[smooth], right[smooth])[1] < 0.48:
        return
    if min(np.median(abs(t)) / t.std() for t in (left, right)) < 0.31:
        return
    h, w = left.shape
    votes = 0
    for y in (slice(None, h // 2), slice(h // 2, None)):
        for x in (slice(None, w // 2), slice(w // 2, None)):
            variation, coefficient = stats(left[y, x], right[y, x])
            votes += int(variation >= 0.9 and coefficient >= 0.62)
    if votes >= 3:
        return votes, round(similarity, 5), round(texture, 5)


def locate(a, b):
    """Report a verified tile, not a guess at the extent of the shared area."""
    reverse = a["gray"].size > b["gray"].size
    left, right = (b["gray"], a["gray"]) if reverse else (a["gray"], b["gray"])
    height, width = (min(x, y, 24) for x, y in zip(left.shape, right.shape))
    # Sample fewer windows on large previews to bound time on ordinary CPUs.
    cols, rows = (3, 2) if right.size > 260_000 else (7, 4)
    candidates = []
    for y in anchors(left.shape[0], height, rows):
        for x in anchors(left.shape[1], width, cols):
            tile = left[y : y + height, x : x + width]
            if tile.std() < 5:
                continue
            for flip in (False, True):
                needle = tile[:, ::-1] if flip else tile
                _, score, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(right, needle, cv.TM_CCOEFF_NORMED)
                )
                if score < 0.939:
                    continue
                result = support(needle, right[v : v + height, u : u + width])
                if result:
                    votes, corr, grain = result
                    box_a = [x, y, x + width, y + height]
                    box_b = [u, v, u + width, v + height]
                    if reverse:
                        box_a, box_b = box_b, box_a
                    candidates.append((votes, grain, corr, flip, box_a, box_b))
    if candidates:
        votes, grain, corr, flip, box_a, box_b = max(candidates, key=lambda t: t[:3])
        return {
            "kind": "region",
            "method": "cross_texture",
            "a": a["id"],
            "b": b["id"],
            "box_a": box_a,
            "box_b": box_b,
            "mirror": flip,
            "correlation": corr,
            "texture_correlation": grain,
            "supported_quadrants": votes,
        }
