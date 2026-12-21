"""Additional lane proposals for selected, unresolved blot strips only."""

from itertools import chain

import cv2 as cv
import numpy as np
import western as w

MAX_NEW = 10
MIN_EXTRA = 0.70
MAX_WIDTH_FRACTION = 0.75


def near_duplicate(sign, box, existing):
    return any(
        sign == other and max(abs(u - v) for u, v in zip(box, prev)) <= 1
        for other, prev in existing
    )


def components(im):
    """Find separate bands even when the column profile merges adjacent lanes."""
    h, width = im.shape
    if h > 192 or width < h * 0.92 or min(h, width) < 18:
        return []
    top, left = max(2, round(0.08 * h)), max(2, round(0.02 * width))
    roi = im[top:-top, left:-left].astype("float32")
    items = []
    for sign in (1, -1):
        s = cv.GaussianBlur(roi * sign, (5, 5), 1.0)
        high, low = np.percentile(s, [80, 3])
        if high - low < 12:
            continue
        for frac in (0.50, 0.72):
            mask = (s < high - frac * (high - low)).astype("uint8")
            _, _, stats, _ = cv.connectedComponentsWithStats(mask)
            for x, y, a, b, area in stats[1:].tolist():
                if (
                    a < 10
                    or b < 3
                    or area < 42
                    or area < 0.32 * a * b
                    or not 1.2 <= a / b <= 28
                    or b > h * 0.7
                ):
                    continue
                cx = left + x + a / 2
                cy = top + y + b / 2
                dx, dy = min(0.59 * a, (width - 2) / 2), min(0.94 * b, 0.41 * h)
                cx = min(max(cx, dx + 1), width - dx - 1)
                cy = min(max(cy, dy + 1), h - dy - 1)
                box = [round(cx - dx), round(cy - dy), round(cx + dx), round(cy + dy)]
                if near_duplicate(sign, box, ((s, old) for _, s, old in items)):
                    continue
                items.append((area, sign, box))
    return [(sign, box) for n, sign, box in sorted(items, reverse=True)[:10]]


def profiles(g):
    """Try two column thresholds and a smaller margin on short strips."""
    h, width = g.shape
    if h > 160 or width < h * 1.5 or min(g.shape) < 18:
        return
    top, left = max(2, round(0.08 * h)), max(2, round(0.015 * width))
    roi = g[top:-top, left:-left].astype("float32")
    for sign in (1, -1):
        s = cv.GaussianBlur(roi * sign, (5, 5), 1.1)
        high, low = np.percentile(s, [83, 3])
        if high - low < 10:
            continue
        field = np.maximum(0, high - s)
        col = np.percentile(field, 87, axis=0)
        peak = np.percentile(col, 95)
        if peak < 10:
            continue
        for f in [0.48, 0.30]:
            for x, u in w.ranges(col > max(f * peak, 8)):
                if not 9 <= u - x <= min(156, width * 0.73):
                    continue
                profile = field[:, x:u].mean(1)
                span = max(
                    w.ranges(profile >= max(0.45 * profile.max(), 7)),
                    key=lambda z: profile[z[0] : z[1]].sum(),
                    default=None,
                )
                if not span:
                    continue
                y, v = span
                if v - y < 3 or not 1.05 <= (u - x) / (v - y) <= 18:
                    continue
                cx = left + (u + x) / 2
                cy = top + (y + v) / 2
                dx, dy = 0.59 * (u - x), min(h * 0.4, (v - y) * 1.03)
                dx = min(dx, width * 0.48)
                cx = min(max(cx, dx + 1), width - dx - 1)
                cy = min(max(cy, dy + 1), h - dy - 1)
                yield (
                    sign,
                    [round(cx - dx), round(cy - dy), round(cx + dx), round(cy + dy)],
                )


def candidates(image, base, edges, stage):
    if stage == "edge":
        return edges
    if stage == "component":
        return components(image)
    extra = []
    for sign, box in profiles(image):
        if not near_duplicate(sign, box, chain(base, extra)):
            extra.append((sign, box))
            if len(extra) >= MAX_NEW:
                break
    return extra


def locate(a, b):
    """Return the first winning stage or a wide-box exclusion, never both."""
    if not w.eligible(a, b):
        return None, False
    images = (a, b)
    edges = ([], [])
    base = [
        list(w.bands(img, edges=border))[: w.LANE_LIMIT]
        for img, border in zip(images, edges)
    ]
    original = [w.lane_features(img, boxes) for img, boxes in zip(images, base)]
    for stage, minimum in (
        ("edge", w.MIN_LANE),
        ("component", MIN_EXTRA),
        ("profile", MIN_EXTRA),
    ):
        additions = []
        for img, boxes, border in zip(images, base, edges):
            room = w.LANE_LIMIT - len(boxes)
            proposals = candidates(img, boxes, border, stage)[:room] if room else []
            additions.append(w.lane_features(img, proposals))
        left, right = original
        extra_left, extra_right = additions
        hits = chain(
            w.lane_matches(extra_left, right + extra_right),
            w.lane_matches(left, extra_right),
        )
        winner = max(hits, key=lambda k: k["score"], default=None)
        if not winner or winner["score"] < minimum:
            continue
        # A shared border can otherwise look like one very wide lane.
        for side, img in zip(("box_a", "box_b"), images):
            x, _, u, _ = winner[side]
            if u - x > MAX_WIDTH_FRACTION * img.shape[1]:
                return None, True
        return dict(winner, lane_proposal=stage), False
    return None, False
