"""Strip alignment, paired patch fallback, then a separate low-gradient detail check."""

import cv2 as cv
import numpy as np
import western as w
import cross_geometry as g
from western_patches import double, flip, search, unit


def envelope(img):
    h, width = img.shape
    if not (18 <= h <= 145 and width >= max(68, h * 1.55)):
        return
    t = max(2, round(h * 0.12))
    l = max(4, round(width * 0.035))
    full = img.astype("float32")
    roi = full[t : h - t, l : width - l]
    mid = cv.GaussianBlur(roi, (5, 5), 0.94)
    # Emphasize rows with most of the area occupied by band signal
    sign = (
        1
        if np.median(mid) - np.percentile(mid, 6)
        >= np.percentile(mid, 94) - np.median(mid)
        else -1
    )
    v = sign * mid
    prof = np.percentile(v, 65, axis=0) - np.percentile(v, 12, axis=0)
    if np.median(prof) < 7:
        return
    response = np.clip((np.percentile(v, 85, axis=0) - v) / np.maximum(prof, 10), 0, 1)
    rows = response.mean(axis=1)
    peak = rows.max()
    if peak < 0.38:
        return
    start, end = max(
        w.ranges(rows >= 0.48 * peak), key=lambda b: sum(rows[b[0] : b[1]])
    )
    if end - start < 3:
        return
    dist = min((end - start) * 1.1, h * 0.37)
    cy = (start + end) / 2 + t
    y0, y1 = max(2, round(cy - dist)), min(h - 2, round(cy + dist))
    if y1 - y0 < 9:
        return
    return sign, full[y0:y1, l : width - l], (l, y0, y1)


def layers(a):
    blur = cv.GaussianBlur(a, (0, 0), 0.75)
    mid = unit(blur - cv.GaussianBlur(blur, (0, 0), 4.2, sigmaY=0.01), 11, 1.8)
    sm = cv.GaussianBlur(a, (0, 0), 1.5)
    broad = unit(sm - cv.GaussianBlur(sm, (0, 0), 10, sigmaY=0.01), 13, 3.0)
    dx = unit(a - cv.GaussianBlur(a, (7, 1), 1.32), 7, 1.3)
    return np.stack([0.58 * mid + 0.42 * broad, mid, broad, dx, a])


def similarity(q, p):
    def cor(x, y):
        u = x - x.mean(axis=(-1, -2), keepdims=True)
        v = y - y.mean(axis=(-1, -2), keepdims=True)
        return (u * v).sum(axis=(-1, -2)) / np.sqrt(
            (u * u).sum(axis=(-1, -2)) * (v * v).sum(axis=(-1, -2)) + 1e-7
        )

    total = cor(q, p)
    h = q.shape[1] // 2
    vertical = np.minimum(cor(q[:, :h], p[:, :h]), cor(q[:, h:], p[:, h:]))

    def split(z):
        return z.reshape(5, z.shape[1], 4, -1).transpose(0, 2, 1, 3)

    quarters = cor(split(q), split(p))
    support = np.sort(quarters[0])[1]
    score = 0.36 * total[1] + 0.19 * total[3] + 0.22 * vertical[0] + 0.23 * support
    return dict(
        score=round(float(score), 5),
        horiz=round(float(total[1]), 4),
        wide=round(float(total[2]), 4),
        fine=round(float(total[3]), 4),
        level=round(float(total[4]), 4),
        vertical=round(float(vertical[0]), 4),
        quarter=round(float(support), 4),
    )


def match(a, b):
    A = envelope(a)
    B = envelope(b)
    if not A or not B or A[0] != B[0]:
        return []
    # Search in the narrower image, no prior about the fraction reused.
    if A[1].shape[1] > B[1].shape[1]:
        return [flip(h) for h in match(b, a)]
    (_, left, (x0, top, bot)), (_, right, (u0, y0, y1)) = A, B
    na = left.shape[1]
    nb = right.shape[1]
    H = min(36, max(20, right.shape[0]))
    target = layers(cv.resize(right, (nb, H), interpolation=cv.INTER_CUBIC))
    found = []
    sizes = []
    for s in [
        1,
        nb / na,
        0.57,
        0.65,
        0.75,
        0.83,
        0.92,
        1.09,
        1.2,
        1.32,
        1.46,
        1.61,
        1.78,
        1.95,
        2.15,
    ]:
        if s > 2.5 or any(abs(s - y) < 0.024 for y in sizes):
            continue
        sizes.append(s)
        ww = round(s * na)
        if ww < 60:
            continue
        src = layers(cv.resize(left, (ww, H), interpolation=cv.INTER_CUBIC))
        W = min(88, ww // 4 * 4, nb // 4 * 4)
        for l in np.unique(
            np.linspace(0, ww - W, min(10, 2 + int((ww - W) / (W / 3)))).astype(int)
        ).tolist():
            window = src[:, 2:-2, l : l + W]
            if window[1].std() < 0.24:
                continue
            for d, tile in enumerate(w.views(window)):
                _, peak, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(target[0], tile[0], cv.TM_CCOEFF_NORMED)
                )
                if peak < 0.58:
                    continue
                other = target[:, v : v + H - 4, u : u + W]
                if other[1].std() < 0.24:
                    continue
                sc = similarity(tile, other)
                if sc["level"] < 0.64 or sc["score"] < 0.38:
                    continue
                found.append(
                    dict(
                        sc,
                        orientation=d,
                        scale=round(s, 4),
                        box_a=[
                            x0 + round(l * na / ww),
                            top,
                            x0 + round((l + W) * na / ww),
                            bot,
                        ],
                        box_b=[u0 + u, y0, u0 + u + W, y1],
                    )
                )
    return sorted(found, key=lambda v: -v["score"])


def verify(a, b, h):
    def crop(x, box):
        l, t, u, v = box
        return x[t:v, l:u].astype("float32")

    X, Y = crop(a, h["box_a"]), crop(b, h["box_b"])
    H, W = np.minimum(X.shape, Y.shape)

    def make(im):
        z = cv.resize(np.ascontiguousarray(im), (W, H), interpolation=cv.INTER_AREA)
        # Remove the shared band and estimate local texture at the finer scale.
        detail = z - cv.GaussianBlur(z, (7, 1), 0.9)
        low = cv.GaussianBlur(z, (0, 0), 1.25)
        slope = cv.magnitude(
            cv.Sobel(low, cv.CV_32F, 1, 0), cv.Sobel(low, cv.CV_32F, 0, 1)
        )
        return np.stack(
            [detail, low, detail / np.sqrt(cv.blur(detail**2, (7, 7)) + 1), slope]
        )

    X = make(w.views(X[None])[h["orientation"]][0])
    Y = make(Y)
    # Choose local offsets using low frequencies only.
    query = X[1, 2:-2, 2:-2]
    _, _, _, (u, v) = cv.minMaxLoc(cv.matchTemplate(Y[1], query, cv.TM_CCOEFF_NORMED))
    x = X[:, 2:-2, 2:-2]
    y = Y[:, v : v + H - 4, u : u + W - 4]
    mask = x[3] + y[3]
    mask = mask <= np.percentile(mask, 60)
    dx, dy = x[0][mask], y[0][mask]
    return dict(
        flat=round(g.normcorr(dx, dy), 5),
        sd=round(float(min(dx.std(), dy.std())), 4),
        corr=round(g.normcorr(x[2], y[2]), 5),
        count=len(dx),
    )


def validate(a, b, h):
    return [verify(a, b, u) for u in (h, *h.get("support", []))]


def enough(verification):
    return any(
        t["sd"] >= 0.5 and t["flat"] >= 0.25 and t["count"] >= 150 for t in verification
    )


def propose(a, b):
    # At most one hypothesis is sent to texture verification. Do not shop for a passing patch.
    for h in match(a, b)[:10]:
        if (
            h["score"] >= 0.65
            and h["level"] >= 0.97
            and h["fine"] >= 0.25
            and h["wide"] >= 0.90
        ):
            return dict(h, method="western_strip")
    pair = double(sorted(search(a, b), key=lambda h: -h["score"])[:20])
    if pair:
        return dict(pair, method="western_patches")


def locate(a, b):
    """Return a finding or an unconfirmed candidate, never both."""
    h = propose(a, b)
    if not h:
        return None, None
    checks = validate(a, b, h)
    h["texture_checks"] = checks
    for box in [h, *h.get("support", [])]:
        box["orientation"] = w.ORIENTATIONS[box["orientation"]]
        if box.pop("reverse", False):
            box["search_order"] = "b_to_a"
    if enough(checks):
        return dict(h, kind="region"), None
    return None, dict(h, reason="insufficient_texture")
