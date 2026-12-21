"""Bounded raster matching for user-selected cytometry plots.

Coordinates refer to previews. A window locates evidence, not a cell count or a
segmentation. Candidate selection never sees annotations, file names or IDs.
"""

import cv2 as cv
import numpy as np

MAX_EDGE = 400
SCALES = (0.8, 0.9, 1.1, 1.2)


def residual(gray):
    """Keep local contrast inside dense populations. Mask likely plot furniture."""
    h, w = gray.shape
    ink = 255.0 - gray.astype("float32")
    rules = np.maximum(
        cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((1, max(17, w // 5)), np.uint8)),
        cv.morphologyEx(ink, cv.MORPH_OPEN, np.ones((max(17, h // 5), 1), np.uint8)),
    )
    mask = rules >= np.maximum(25, cv.GaussianBlur(ink, (0, 0), 3.5) * 0.85)
    # Dark connected strokes. Also reject thin diagonal gates and rows of
    # similarly sized glyphs, including non-black percentage labels.
    for cutoff in (70, 174):
        _, cc, stats, _ = cv.connectedComponentsWithStats(np.uint8(gray < cutoff))
        x, y, width, height, n = stats.T
        extent = np.maximum(width, height)
        if cutoff == 70:
            remove = (extent >= 7) & (n >= 9)
        else:
            remove = (extent >= 22) & (n >= extent * 0.7) & (n < extent * 2.6)
            letters = np.flatnonzero(
                (width >= 2) & (width <= 16) & (height >= 6) & (height <= 18) & (n >= 9)
            )
            if 3 <= len(letters) <= 160:
                for i in letters:
                    aligned = letters[
                        (abs(y[letters] + height[letters] - y[i] - height[i]) <= 2)
                        & (abs(x[letters] - x[i]) <= 30)
                        & (abs(height[letters] - height[i]) <= 3)
                    ]
                    if len(aligned) >= 3:
                        remove[aligned] = True
        remove[0] = False
        mask |= remove[cc]
    mask = cv.dilate(mask.astype("uint8"), np.ones((3, 3), "uint8"))
    dy, dx = max(2, int(h * 0.03)), max(2, int(w * 0.03))
    mask[:dy, :] = mask[-dy:, :] = 1
    mask[:, :dx] = mask[:, -dx:] = 1
    dy, dx = max(4, round(0.127 * h)), max(4, round(0.305 * w))
    for i in (slice(0, dy), slice(-dy, None)):
        for j in (slice(0, dx), slice(-dx, None)):
            mask[i, j] = 1
    signal = np.clip((ink - cv.GaussianBlur(ink, (0, 0), 1.45)) / 60.0, -1.0, 1.0)
    signal[mask != 0] = 0
    return signal


def quadrants(tile):
    half = len(tile) // 2
    return tile.reshape(2, half, 2, half).transpose(0, 2, 1, 3).reshape(4, -1)


def score_tiles(a, b):
    left, right = quadrants(a), quadrants(b)
    e, f = [np.sum(t * t, axis=1) for t in (left, right)]
    if min(e.sum(), f.sum()) < 14:
        return
    mass = np.minimum(*(np.count_nonzero(t > 0.32, axis=1) for t in (left, right)))
    corr = np.sum(left * right, axis=1) / np.sqrt(e * f + 1e-9)
    if mass.sum() < 18 or np.count_nonzero((mass >= 3) & (corr >= 0.38)) < 3:
        return
    return round(float(np.sum(a * b) / np.sqrt(e.sum() * f.sum() + 1e-8)), 5)


def windows(a, b, k, step, minimum):
    for y in range(3, a.shape[0] - k - 1, step):
        for x in range(3, a.shape[1] - k - 1, step):
            tile = a[y : y + k, x : x + k]
            if np.count_nonzero(tile > 0.32) < 12 or np.sum(tile * tile) < 8:
                continue
            _, peak, _, (u, v) = cv.minMaxLoc(
                cv.matchTemplate(b, tile, cv.TM_CCORR_NORMED)
            )
            if peak < minimum - 0.00001:
                continue
            score = score_tiles(tile, b[v : v + k, u : u + k])
            if score is not None and score >= minimum:
                yield score, x, y, u, v


def consistent(left, right, small=False):
    k, step, radius, minimum, primary, secondary = (
        (12, 3, 1, 0.54, 0.63, 0.57) if small else (16, 6, 2, 0.50, 0.55, 0.50)
    )
    pool = sorted(windows(left, right, k, step, minimum), key=lambda v: -v[0])
    best = None
    for peak, s, t, u, v in pool[: 25 if small else 15]:
        if peak < primary:
            break
        dx, dy = u - s, v - t
        sites = [(peak, s, t, u, v)]
        votes = 0
        for score, x, y, i, j in pool:
            if max(abs(i - x - dx), abs(j - y - dy)) > radius:
                continue
            votes += 1
            if (
                score >= secondary
                and len(sites) < 4
                and all(
                    max(abs(x - a), abs(y - b)) >= k
                    and max(abs(i - c), abs(j - d)) >= k
                    for _, a, b, c, d in sites
                )
            ):
                sites.append((score, x, y, i, j))
        if votes >= 6 and len(sites) >= 2:
            key = peak + sites[1][0] if small else peak
            if best is None or key > best[0]:
                best = key, sites, votes
            if not small:
                break
    return best


def locate(left, right, deep=False):
    # Bound the number of full-field template searches, preserving aspect.
    def resize(image, ratio):
        if ratio == 1:
            return image
        return cv.resize(
            image,
            None,
            fx=ratio,
            fy=ratio,
            interpolation=cv.INTER_AREA if ratio < 1 else cv.INTER_CUBIC,
        )

    base = min(1.0, MAX_EDGE / max(*left.shape, *right.shape))
    a, b = resize(left, base), resize(right, base)
    if min(*a.shape, *b.shape) < 24:
        raise ValueError("Flow plot too narrow at search resolution")
    x, y = residual(a), residual(b)
    result = consistent(x, y)
    scale = 1.0
    small = False
    if not result and deep:
        result = consistent(x, y, True)
        small = bool(result)
        if not result:
            for factor in SCALES:
                other = consistent(residual(resize(a, factor)), y)
                if other and (not result or other[0] > result[0]):
                    result, scale = other, factor
    if not result:
        return
    _, sites, votes = result
    k = 12 if small else 16

    def box(x, y, img, factor):
        return [
            round(x / factor),
            round(y / factor),
            min(img.shape[1], round((x + k) / factor)),
            min(img.shape[0], round((y + k) / factor)),
        ]

    boxes = [
        {
            "box_a": box(i, j, left, base * scale),
            "box_b": box(u, v, right, base),
            "score": score,
        }
        for score, i, j, u, v in sites
    ]
    return dict(
        **boxes[0],
        method="flow_windows",
        kind="region",
        mirror=False,
        window=k,
        scale=scale,
        preview_scale=round(base, 7),
        votes=votes,
        support=boxes[1:],
    )
