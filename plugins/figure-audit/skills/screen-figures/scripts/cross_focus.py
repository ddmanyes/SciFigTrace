"""Extra local checks for a user-specified panel type. Never infer type or sample identity."""

import bands
import cv2 as cv
import numpy as np
from cross_geometry import bandpass, normcorr

LIMIT = 128


def content(gray, kind):
    """Suppress margins, long straight rules and small edge annotations before comparing."""
    h, w = gray.shape
    keep = np.zeros_like(gray)
    dy, dx = max(2, h // 14), max(2, w // 14)
    keep[dy:-dy, dx:-dx] = 1
    high = cv.morphologyEx(gray, cv.MORPH_GRADIENT, np.ones((3, 3), "uint8"))
    edges = np.uint8(high > max(30, 0.5 * float(np.percentile(high, 95))))
    lines = np.zeros_like(gray)
    for k in ((max(13, w // 5), 1), (1, max(13, h // 5))):
        lines |= cv.morphologyEx(
            edges, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_RECT, k)
        )
    keep[cv.dilate(lines, np.ones((5, 5), "uint8")) > 0] = 0
    if kind == "scatter":
        # Isolated, small dark components only. Reject connected lettering or gate lines.
        ink = np.uint8(gray < max(20, float(np.percentile(gray, 80)) - 35))
        _, labels, stats, _ = cv.connectedComponentsWithStats(ink)
        dots = (stats[:, 2] <= 7) & (stats[:, 3] <= 7) & (stats[:, 4] <= 32)
        dots[0] = False
        return cv.GaussianBlur((dots[labels] * keep).astype("float32"), (3, 3), 0.7)
    # Keep only textured interior after removing high-contrast annotations at the edges.
    _, labels, stats, _ = cv.connectedComponentsWithStats(edges)
    x, y, width, height, _ = stats.T
    marginal = (
        (x < w * 0.18)
        | (x + width > w * 0.82)
        | (y < h * 0.18)
        | (y + height > h * 0.82)
    )
    small = marginal & (width <= w * 0.25) & (height <= h * 0.15)
    small[0] = False
    keep[cv.dilate(np.uint8(small[labels]), np.ones((3, 3), "uint8")) > 0] = 0
    return bandpass(gray.astype("float32")) * keep


def lanes(a, b):
    """Independently align local band neighbourhoods, allowing a different shift per lane."""
    regions = [bands.candidates(image)[:16] for image in (a, b)]
    residual = [bandpass(t.astype("float32")) for t in (a, b)]
    for x, y, w, h, op in regions[0]:
        for u, v, r, s, mode in regions[1]:
            if op != mode or abs(w - r) > max(3, w * 0.15) or abs(h - s) > 3:
                continue
            dx, dy = min(w, r) // 2 + 3, min(h, s) // 2 + 5
            if (
                min(x, u, a.shape[1] - x, b.shape[1] - u) < dx
                or min(y, v, a.shape[0] - y, b.shape[0] - v) < dy
            ):
                continue
            left = [x - dx, y - dy, x + dx, y + dy]
            right = [u - dx, v - dy, u + dx, v + dy]
            for flip in (False, True):
                l = residual[0][y - dy : y + dy, x - dx : x + dx]
                rb = residual[1][v - dy : v + dy, u - dx : u + dx]
                rb = rb[:, ::-1] if flip else rb
                if min(l.std(), rb.std()) < 1.4:
                    continue
                # Independent background support on both sides of the band.
                if (
                    min(
                        normcorr(l[sl], rb[sl]) for sl in (slice(0, 4), slice(-4, None))
                    )
                    < 0.72
                ):
                    continue
                score = normcorr(l, rb)
                if score >= 0.88:
                    yield left, right, flip, score


def windows(a, b, kind):
    """Find a translated interior patch. Verify several subregions independently."""
    l, r = [content(img, kind) for img in (a, b)]
    k = min(60, min(*a.shape, *b.shape) // 2)
    scatter = kind == "scatter"
    size = k // 2
    patches = []
    for y in np.linspace(0, a.shape[0] - k, 5, dtype=int):
        for x in np.linspace(0, a.shape[1] - k, 5, dtype=int):
            tile = l[y : y + k, x : x + k]
            if tile.std() > (0.04 if scatter else 1.2):
                patches.append((float(tile.std()), int(x), int(y)))
    for _, x, y in sorted(patches, reverse=True)[:8]:
        tile = l[y : y + k, x : x + k]
        for flip in (False, True):
            t = tile[:, ::-1] if flip else tile
            _, score, _, (u, v) = cv.minMaxLoc(
                cv.matchTemplate(r, t, cv.TM_CCORR_NORMED)
            )
            if score < 0.90:
                continue
            other = r[v : v + k, u : u + k]
            votes = 0
            for i in (0, size):
                for j in (0, size):
                    p, q = [z[i : i + size, j : j + size] for z in (t, other)]
                    if scatter and min(p.sum(), q.sum()) < 6:
                        continue
                    if not scatter and min(p.std(), q.std()) < 1.2:
                        continue
                    votes += int(normcorr(p, q) >= 0.80)
            if votes >= 3 and normcorr(t, other) >= 0.90:
                yield (
                    [x, y, x + k, y + k],
                    [u, v, u + k, v + k],
                    flip,
                    normcorr(t, other),
                )


def locate(a, b, kind):
    left, right = a["gray"], b["gray"]
    options = lanes(left, right) if kind == "blot" else windows(left, right, kind)
    matches = []
    for x, y, flip, score in sorted(options, key=lambda v: -v[-1]):
        if any(
            max(abs(m["box_a"][j] - x[j]) for j in (0, 1)) < max(5, (x[2] - x[0]) // 2)
            or max(abs(m["box_b"][j] - y[j]) for j in (0, 1))
            < max(5, (y[2] - y[0]) // 2)
            for m in matches
        ):
            continue

        def crop(img, box):
            l, t, r, bot = box
            return img[t:bot, l:r]

        p, q = crop(left, x), crop(right, y)
        corr = normcorr(p[:, ::-1] if flip else p, q)
        if kind == "blot" and corr < 0.84:
            continue
        matches.append(
            {
                "box_a": x,
                "box_b": y,
                "mirror": flip,
                "correlation": round(corr, 5),
                "detail_score": round(score, 5),
            }
        )
        if len(matches) == 4:
            break
    if matches:
        return dict(
            kind="region",
            method="cross_focus",
            focus=kind,
            a=a["id"],
            b=b["id"],
            **matches[0],
            additional_regions=matches[1:],
        )
