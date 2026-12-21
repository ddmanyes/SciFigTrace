"""Opt-in multi-hit verification, in the same half-open coordinate frame as SIFT."""

import cv2 as cv
import numpy as np
from patches import corners, neighbors, proposals, stats, verify

LIMIT = 8


def overlap(a, b):
    x, y, r, s = a
    i, j, k, l = b
    common = max(0, min(r, k) - max(x, i)) * max(0, min(s, l) - max(y, j))
    return common / max(1, min((r - x) * (s - y), (k - i) * (l - j)))


def repeated(hit, prior):
    for left, right in (("box_a", "box_b"), ("box_b", "box_a")):
        a, b = hit["box_a"], hit["box_b"]
        u, v = prior[left], prior[right]
        if min(overlap(a, u), overlap(b, v)) >= 0.35:
            return True
        if (
            hit["kind"] == "within"
            and not (
                hit.get("mirror")
                or prior.get("mirror")
                or hit.get("rotation_steps")
                or prior.get("rotation_steps")
            )
            and (
                max(abs((a[i] - b[i]) - (u[i] - v[i])) for i in (0, 1)) <= 2
                and max(abs(a[i] - u[i]) for i in (0, 1)) < 72
            )
        ):
            return True
    return False


def independent(rows, limit=LIMIT):
    kept = []
    for hit in rows:
        if any(repeated(hit, r) for r in kept):
            continue
        kept.append(hit)
        if len(kept) >= limit:
            return kept
    return kept


def micro(gray, key):
    """Propose brightness-offset copies from pairs of unique 7x7 gradient signatures.
    Confirm on a larger neighborhood and reject flat, clipped or repetitive labels.
    """
    if min(gray.shape) < 12 or gray.size > 5_000_000:
        return
    g = gray.astype("float32")
    kernel = np.random.default_rng(739).integers(-31, 32, (7, 7)).astype("float32")
    kernel[3, 3] -= kernel.sum()
    response = cv.filter2D(g, -1, kernel)
    h, w = g.shape
    y, x = np.nonzero(
        (response == cv.dilate(response, np.ones((3, 3), "uint8"))) & (response > 0)
    )
    if not 2 < len(x) < 500000:
        return
    aux = cv.filter2D(g, -1, kernel.T.copy())
    codes = (np.rint(response[y, x]).astype(np.int64) << 24) + np.rint(
        aux[y, x]
    ).astype(np.int64)
    order = codes.argsort()
    same = np.diff(codes[order]) == 0
    loc = np.flatnonzero(same & ~np.r_[False, same[:-1]] & ~np.r_[same[1:], False])
    if not len(loc):
        return
    i, j = order[loc], order[loc + 1]
    dx, dy = x[j] - x[i], y[j] - y[i]
    shift = abs(dx + (2 * w + 1) * dy)
    keys, counts = np.unique(shift, return_counts=True)
    for k in np.argsort(-counts)[:32]:
        if counts[k] < 2:
            break
        group = np.flatnonzero(shift == keys[k])
        used = []
        for q in group[:96]:
            X, Y, u, v = map(int, (x[i[q]], y[i[q]], dx[q], dy[q]))
            if max(abs(u), abs(v)) < 12:
                continue
            for r in (10, 7, 5):
                if (
                    min(X, Y, w - X, h - Y, X + u, Y + v, w - X - u, h - Y - v) < r
                    or max(abs(u), abs(v)) < 2 * r
                ):
                    continue
                a = g[Y - r : Y + r, X - r : X + r]
                b = g[Y + v - r : Y + v + r, X + u - r : X + u + r]
                if np.ptp(a - b) or a.std() < 2 or np.unique(a).size < 12:
                    continue
                if min(np.mean(np.diff(a, axis=axis) != 0) for axis in (0, 1)) < 0.5:
                    continue
                if (
                    min(
                        block.std()
                        for half in np.split(a, 2)
                        for block in np.split(half, 2, axis=1)
                    )
                    < 1
                ):
                    continue
                # One vote cluster per displacement and spatial neighborhood.
                if any(max(abs(X - p), abs(Y - t)) <= 36 for p, t in used):
                    break
                used.extend([(X, Y), (X + u, Y + v)])
                yield {
                    "kind": "within",
                    "method": "micro",
                    "a": key,
                    "b": key,
                    "box_a": [X - r, Y - r, X + r, Y + r],
                    "box_b": [X + u - r, Y + v - r, X + u + r, Y + v + r],
                    "correlation": 1.0,
                    "mirror": False,
                    "unique_inliers": int(counts[k]),
                    "matrix_preview_a_to_b": [[1, 0, u], [0, 1, v]],
                }
                break


def extra(gray, key, first):
    """Preserve the original hit and look for other supported displacements."""
    hits = [first] if first else []
    if min(gray.shape) < 12 or not np.ptp(gray):
        return hits
    hits = independent([*hits, *micro(gray, key)], LIMIT + 1)
    if len(hits) > LIMIT or min(gray.shape) < 20:
        return hits
    # Exclude a globally periodic test pattern only on the opt-in pass.
    for period in range(2, min(33, min(gray.shape) // 3)):
        if np.array_equal(gray[:-period], gray[period:]) and np.array_equal(
            gray[:, :-period], gray[:, period:]
        ):
            return []
    pts = corners(gray, True)
    if pts is None:
        return hits
    votes = list(proposals(neighbors(*pts, 0.78)))
    others = []
    verify(gray, votes, key, collect=others)
    hits = independent(
        [*hits, *sorted(others, key=lambda z: -z["texture_correlation"])], LIMIT + 1
    )
    if len(hits) > LIMIT:
        return hits
    # Tiny near-copies where the local feature count is insufficient for SIFT.
    # Verify four textured quadrants and residual detail independently.
    hp = gray.astype("float32")
    hp -= cv.GaussianBlur(hp, (5, 5), 1.1)
    h, w = gray.shape
    for (x, y, u, v), n in votes:
        if n < 2 or min(abs(u), abs(v)) < 8:
            continue
        for r in (12, 9, 7):
            if (
                min(x, y, w - x, h - y, x + u, y + v, w - x - u, h - y - v) < r
                or max(abs(u), abs(v)) < 2 * r
            ):
                continue
            left = np.s_[y - r : y + r, x - r : x + r]
            right = np.s_[y + v - r : y + v + r, x + u - r : x + u + r]
            a, b = hp[left], hp[right]
            sd, corr = stats(a, b)
            if corr < 0.96 or sd < 1 or np.median(abs(a)) < 0.43 * a.std():
                continue
            if (
                min(
                    stats(a[j : j + r, i : i + r], b[j : j + r, i : i + r])[1]
                    for i in (0, r)
                    for j in (0, r)
                )
                < 0.83
            ):
                continue
            c = stats(gray[left], gray[right])[1]
            if c < 0.963:
                continue
            hits = independent(
                [
                    *hits,
                    {
                        "kind": "within",
                        "method": "fine",
                        "a": key,
                        "b": key,
                        "mirror": False,
                        "box_a": [int(x - r), int(y - r), int(x + r), int(y + r)],
                        "box_b": [
                            int(x + u - r),
                            int(y + v - r),
                            int(x + u + r),
                            int(y + v + r),
                        ],
                        "unique_inliers": n,
                        "correlation": round(c, 5),
                        "texture_correlation": round(corr, 5),
                        "matrix_preview_a_to_b": [[1, 0, int(u)], [0, 1, int(v)]],
                    },
                ],
                LIMIT + 1,
            )
            break
        if len(hits) > LIMIT:
            break
    return hits
