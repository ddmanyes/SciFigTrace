"""Bounded multiscale field and flow checks for unresolved pairs."""

import cv2 as cv
import numpy as np
import western as w
from western_patches import flip
import flow_review as flow


def ink(im):
    """Approximate overlaid lines, arrows and high contrast glyphs of either polarity."""
    z = im.astype("float32")
    delta = z - cv.GaussianBlur(z, (0, 0), 2.5)
    mask = np.zeros(im.shape, np.uint8)
    for sign in (-1, 1):
        binary = np.uint8(delta * sign > 32)
        for shape in ((1, 8), (8, 1)):
            mask |= cv.morphologyEx(binary, cv.MORPH_OPEN, np.ones(shape, np.uint8))
        _, labels, stats, _ = cv.connectedComponentsWithStats(binary)
        _, _, width, height, n = stats.T
        size = np.maximum(width, height)
        select = (size >= 4) & (n >= 5) & (n <= size * 3.5)
        select[0] = False
        mask |= np.uint8(select[labels])
    return cv.dilate(mask, np.ones((5, 5), np.uint8))


def unmarked(a, b, x, y):
    keep = (ink(a) | ink(b)) == 0
    remaining = float(keep.mean())
    score = 0.0
    if remaining >= 0.45:
        score = evaluate(x, y, keep)[0]
    return dict(unmasked_fraction=round(remaining, 4), unmasked_score=round(score, 5))


def contrast(a):
    a = a.astype("float32")
    blur = cv.GaussianBlur(a, (0, 0), 0.7)
    mid = blur - cv.GaussianBlur(a, (0, 0), 4.5)
    fine = a - cv.GaussianBlur(a, (0, 0), 1.05)
    norm = mid / np.sqrt(cv.blur(mid * mid, (11, 11)) + 2.5**2)
    return np.stack([norm, mid, fine])


def grid(a, k):
    mm = 5
    scores = cv.blur(a * a, (k, k), anchor=(0, 0))[
        mm : a.shape[0] - k - mm + 1, mm : a.shape[1] - k - mm + 1
    ].copy()
    for _ in range(7):
        _, score, _, (x, y) = cv.minMaxLoc(scores)
        if score < 0.045:
            return
        yield x + mm, y + mm
        scores[max(0, y - k) : y + k + 1, max(0, x - k) : x + k + 1] = 0


def corr(a, b):
    x = a - a.mean(axis=(-1, -2), keepdims=True)
    y = b - b.mean(axis=(-1, -2), keepdims=True)
    return (x * y).sum(axis=(-1, -2)) / np.sqrt(
        (x * x).sum(axis=(-1, -2)) * (y * y).sum(axis=(-1, -2)) + 1e-7
    )


def evaluate(a, b, keep=None):
    k = a.shape[1] // 2

    def parts(x):
        return x.reshape(3, 2, k, 2, k).transpose(0, 1, 3, 2, 4).reshape(3, 4, k, k)

    if keep is None:
        cc = corr(a, b)
        subcorr = corr(parts(a), parts(b))
    else:
        # Fill excluded pixels with their channel mean independently in each quadrant.
        # Their centered contribution to covariance and variance is then zero.
        def centered(x, mask):
            n = mask.sum(axis=(-2, -1), keepdims=True)
            mean = (x * mask).sum(axis=(-2, -1), keepdims=True) / np.maximum(n, 1)
            return (x - mean) * mask

        mask = parts(np.broadcast_to(keep, a.shape))
        cc = corr(centered(a, keep), centered(b, keep))
        subcorr = corr(centered(parts(a), mask), centered(parts(b), mask))
        subcorr[mask.mean(axis=(-2, -1)) < 0.25] = 0

    good = np.sort(0.62 * subcorr[0] + 0.38 * subcorr[2])[1]
    score = 0.48 * cc[0] + 0.24 * cc[2] + 0.28 * good
    return [round(float(x), 5) for x in (score, *cc, good)]


def eligible(a, b):
    scale = min(1.0, 300 / max(*a.shape, *b.shape))
    return (
        min(*a.shape, *b.shape) * scale >= 34
        and max(min(a.shape), 0.93 * min(b.shape)) * scale >= 38
    )


def field(a, b):
    scale = min(1.0, 300 / max(*a.shape, *b.shape))

    def resize(image, f):
        return (
            image
            if f == 1
            else cv.resize(image, None, fx=f, fy=f, interpolation=cv.INTER_AREA)
        )

    def box(im, res, x, y, k):
        return [
            round(v * im.shape[i] / res.shape[i])
            for v, i in [(x, 1), (y, 0), (x + k, 1), (y + k, 0)]
        ]

    if not eligible(a, b):
        return []
    trials = []
    for rev, (p, t) in enumerate(((a, b), (b, a))):
        z = resize(t, scale)
        features = contrast(z)
        for f in (1, 0.93, 0.8, 0.67, 0.5, 0.4, 1 / 3, 0.28, 0.25, 0.22):
            if rev and f == 1:
                continue
            if f * scale * min(p.shape) < 38:
                continue
            k = min(
                40, (min(min(z.shape), int(f * scale * min(p.shape))) - 10) // 2 * 2
            )
            if k < 24:
                continue
            y = resize(p, scale * f)
            left = contrast(y)
            for x0, y0 in grid(left[0], k):
                tile = left[:, y0 : y0 + k, x0 : x0 + k]
                for direction, q in enumerate(w.views(tile)):
                    _, peak, _, (u, v) = cv.minMaxLoc(
                        cv.matchTemplate(
                            features[0, 5:-5, 5:-5], q[0], cv.TM_CCOEFF_NORMED
                        )
                    )
                    if peak < 0.66:
                        continue
                    u += 5
                    v += 5
                    sc = evaluate(q, features[:, v : v + k, u : u + k])
                    if sc[0] < 0.45:
                        continue
                    if sc[0] < 0.7:
                        continue
                    raw = w.views(y[None, y0 : y0 + k, x0 : x0 + k])[direction][0]
                    details = unmarked(
                        raw,
                        z[v : v + k, u : u + k],
                        q,
                        features[:, v : v + k, u : u + k],
                    )
                    h = dict(
                        score=sc[0],
                        quadrant=sc[-1],
                        **details,
                        box_a=box(p, y, x0, y0, k),
                        box_b=box(t, z, u, v, k),
                        orientation=direction,
                        scale=f,
                    )
                    trials.append(flip(h) if rev else h)
    return sorted(trials, key=lambda k: -k["score"])


def locate(a, b):
    trials = field(a, b)
    if not trials:
        return None, False
    h = trials[0]
    if h["unmasked_score"] < 0.70:
        return None, True
    if h.pop("reverse", False):
        h["search_order"] = "b_to_a"
    h["orientation"] = w.ORIENTATIONS[h["orientation"]]
    return dict(h, kind="region", method="field_multiscale"), False


def tryflow(a, b, scales=(1, 0.95, 1.05, 0.85, 1.15, 0.8, 1.2)):
    # 12 px existing displacement test across extra scales, both directions.
    scale = min(1.0, flow.MAX_EDGE / max(*a.shape, *b.shape))

    def res(g, s):
        return (
            g
            if s == 1
            else cv.resize(
                g,
                None,
                fx=s,
                fy=s,
                interpolation=cv.INTER_AREA if s < 1 else cv.INTER_CUBIC,
            )
        )

    aa, bb = res(a, scale), res(b, scale)
    if min(*aa.shape, *bb.shape) < 24:
        return None
    trials = []
    for rev, (p, t) in enumerate(((aa, bb), (bb, aa))):
        tar = flow.residual(t)
        for factor in scales:
            if not rev and factor == 1:
                continue
            left = res(p, factor)
            result = flow.consistent(flow.residual(left), tar, True)
            if result is None:
                continue
            score, sites, votes = result

            def box(x, y, img, f):
                return [
                    min(round(s / (scale * f)), img.shape[i])
                    for s, i in zip((x, y, x + 12, y + 12), (1, 0, 1, 0))
                ]

            def pair(s):
                corr, x, y, u, v = s
                h = dict(
                    box_a=box(x, y, b if rev else a, factor),
                    box_b=box(u, v, a if rev else b, 1),
                    score=corr,
                )
                return flip(h) if rev else h

            trials.append(
                dict(
                    pair(sites[0]),
                    support=[pair(s) for s in sites[1:]],
                    joint_score=score,
                    scale=factor,
                    votes=votes,
                )
            )
    if not trials:
        return
    h = max(trials, key=lambda k: k["joint_score"])
    for boxdata in [h, *h["support"]]:
        if boxdata.pop("reverse", False):
            boxdata["search_order"] = "b_to_a"
    return dict(
        h,
        kind="region",
        method="flow_windows",
        window=12,
        mirror=False,
        preview_scale=round(scale, 7),
    )
