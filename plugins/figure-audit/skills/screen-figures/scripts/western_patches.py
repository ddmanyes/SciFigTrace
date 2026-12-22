"""Match two non-overlapping blot patches at a shared scale and displacement."""

import cv2 as cv
import numpy as np
import western as w


def flip(hit):
    if not hit:
        return
    return dict(
        hit,
        box_a=hit["box_b"],
        box_b=hit["box_a"],
        reverse=True,
        support=[flip(h) for h in hit.get("support", [])],
    )


def unit(t, r, minimum):
    return t / np.sqrt(cv.blur(t * t, (r, r)) + minimum * minimum)


def layers(a):
    a = a.astype("float32")
    blur = cv.GaussianBlur(a, (0, 0), 1.10)
    mid = unit(
        cv.GaussianBlur(a, (0, 0), 0.75) - cv.GaussianBlur(a, (0, 0), 3.6), 11, 2.0
    )
    x = unit(blur - cv.GaussianBlur(blur, (0, 0), 2.8, sigmaY=0.01), 9, 1.6)
    fine = unit(a - cv.GaussianBlur(a, (0, 0), 0.70), 7, 1.4)
    dx = unit(a - cv.GaussianBlur(a, (7, 1), 1.10), 7, 1.4)
    mix = 0.50 * x + 0.20 * dx + 0.30 * mid
    return np.stack([mix, x, mid, fine, dx, a])


def boxes(data):
    a = data[0]
    h, w = a.shape
    m = max(3, round(0.055 * min(h, w)))
    W = min(44, w - 2 * m)
    H = min(24, h - 2 * m)
    if W < 21 or H < 12:
        return []
    # Dense interior, weighted by local horizontal contrast.
    ims = cv.boxFilter(a**2, -1, (W, H), normalize=True, anchor=(0, 0))
    region = ims[m : h - H - m + 1, m : w - W - m + 1].copy()
    out = []
    for _ in range(9):
        _, v, _, (x, y) = cv.minMaxLoc(region)
        if v < 0.016:
            break
        out.append((x + m, y + m))
        region[
            max(0, y - H // 2) : y + H // 2 + 1, max(0, x - W // 2) : x + W // 2 + 1
        ] = 0
    return [(x, y, x + W, y + H) for x, y in out]


def factors(a, b):
    h, w = a.shape
    t, u = b.shape
    rx, ry = u / w, t / h
    scales = [(1.0, 1.0), (rx, ry), (rx, rx), (ry, ry), (rx, 1.0), (1.0, ry)]
    scales.extend((s, s) for s in [0.55, 0.67, 0.8, 0.9, 1.1, 1.25, 1.5, 1.8, 2.2])
    scales.extend(
        (s, t)
        for s, t in [
            (1.3, 0.9),
            (0.75, 1.05),
            (0.9, 1.3),
            (1.05, 0.75),
            (1.65, 0.95),
            (0.61, 1.0),
        ]
    )
    seen = []
    for x, y in scales:
        if min(x, y) < 0.42 or max(x, y) > 2.4 or max(x / y, y / x) > 2.2:
            continue
        if any(abs(x / X - 1) < 0.035 and abs(y / Y - 1) < 0.05 for X, Y in seen):
            continue
        seen.append((x, y))
        yield (x, y)


def corr(q, p):
    a = q.reshape(6, -1)
    b = p.reshape(6, -1)
    a = a - a.mean(1, keepdims=True)
    b = b - b.mean(1, keepdims=True)
    return (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1) + 1e-7)


def evaluate(q, p):
    cc = corr(q, p)
    mid = q.shape[-1] // 2
    sides = np.minimum(
        corr(q[:, :, :mid], p[:, :, :mid]), corr(q[:, :, mid:], p[:, :, mid:])
    )

    part = min(cc[1], cc[2])
    fine = 0.5 * cc[3] + 0.5 * cc[4]
    half = 0.65 * sides[0] + 0.35 * sides[4]
    score = 0.36 * part + 0.35 * fine + 0.29 * half
    return dict(
        score=round(float(score), 5),
        fine=round(float(fine), 5),
        half=round(float(half), 5),
        structure=round(float(part), 5),
    )


def search(a, b):
    if min(a.shape[0], b.shape[0]) < 18 or min(a.shape[1], b.shape[1]) < 30:
        return []
    # Keep the search bounded on large images.
    if max(a.shape[0], b.shape[0]) > 210:
        return []
    if a.size > b.size:
        return [flip(v) for v in search(b, a)]
    z = layers(b)
    bm = max(3, round(0.055 * min(b.shape)))
    target = z[0, bm:-bm, bm:-bm].copy()
    th, tw = target.shape
    results = []
    for sx, sy in factors(a, b):
        nh, nw = round(a.shape[0] * sy), round(a.shape[1] * sx)
        if nh < 18 or nw < 30 or nh > 340:
            continue
        y = cv.resize(a, (nw, nh), interpolation=cv.INTER_CUBIC)
        left = layers(y)
        for x0, y0, x1, y1 in boxes(left):
            W, H = x1 - x0, y1 - y0
            if W > tw or H > th:
                continue
            for d, tile in enumerate(w.views(left[:, y0:y1, x0:x1])):
                _, peak, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(target, tile[0], cv.TM_CCOEFF_NORMED)
                )
                if peak < 0.62:
                    continue
                u += bm
                v += bm
                hit = evaluate(tile, z[:, v : v + H, u : u + W])
                if hit["score"] < 0.34:
                    continue
                box_a = [
                    round(x0 * a.shape[1] / nw),
                    round(y0 * a.shape[0] / nh),
                    round(x1 * a.shape[1] / nw),
                    round(y1 * a.shape[0] / nh),
                ]
                results.append(
                    dict(
                        hit,
                        box_a=box_a,
                        box_b=[u, v, u + W, v + H],
                        scale=[round(sx, 3), round(sy, 3)],
                        orientation=d,
                    )
                )
    return results


def consistent(a, b):
    if a["scale"] != b["scale"] or a["orientation"] != b["orientation"]:
        return False
    if a.get("reverse"):
        a, b = [dict(v, box_a=v["box_b"], box_b=v["box_a"]) for v in (a, b)]

    def center(v):
        return np.float32([(v[0] + v[2]) * 0.5, (v[1] + v[3]) * 0.5])

    def dist(v):
        return center(v["box_b"]) - center(v["box_a"]) * np.array(
            v["scale"]
        ) * np.array([-1 if v["orientation"] & k else 1 for k in (1, 2)])

    if np.max(abs(dist(a) - dist(b))) > 3:
        return False

    def sep(s, t):
        return s[2] <= t[0] or t[2] <= s[0] or s[3] <= t[1] or t[3] <= s[1]

    return all(sep(a[s], b[s]) for s in ("box_a", "box_b"))


def double(hits, first=0.63, other=0.55, mean=0.62):
    for i, v in enumerate(hits):
        if v["score"] < first:
            break
        for s in hits[i + 1 :]:
            if s["score"] < other or (s["score"] + v["score"]) / 2 < mean:
                break
            if consistent(v, s):
                return dict(v, support=[s])
