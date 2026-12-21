"""Find repeated local texture by displacement voting and multi-scale verification."""

from collections import defaultdict
from itertools import chain

import cv2 as cv
import numpy as np


def normalize(z):
    z = z - z.mean(1, keepdims=True)
    return z / np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-6)


def corners(gray, fine=False):
    """Build normalized descriptors of local neighborhoods, including low contrast ones."""
    hp = gray.astype("float32") - cv.GaussianBlur(gray.astype("float32"), (0, 0), 2.0)
    std = np.sqrt(np.maximum(cv.blur(hp * hp, (17, 17)), 0))
    texture = np.clip(hp / (std + 1), -3, 3)
    seeds = cv.goodFeaturesToTrack(texture, 3000, 0.002, 3, blockSize=3)
    if seeds is None:
        return
    h, w = gray.shape
    pts = seeds[:, 0].astype("int32")
    pts = pts[((pts >= 7) & (pts < [w - 7, h - 7])).all(1)]
    if len(pts) < 4:
        return
    y, x = pts[:, 1, None], pts[:, 0, None]
    u, v = np.mgrid[-6:7:2, -6:7:2].reshape(2, -1)
    smooth = cv.GaussianBlur(gray.astype("float32"), (5, 5), 0.8)
    if fine:
        u, v = np.mgrid[-4:5:1, -4:5:1].reshape(2, -1)
        smooth = cv.GaussianBlur(hp, (3, 3), 0.60)
    return pts, normalize(smooth[y + u, x + v])


def orient(a, code):
    """Views 0..3 are rotations. 4..7 also apply a source x reflection."""
    return np.rot90(a[..., ::-1] if code >= 4 else a, code % 4, axes=(-2, -1))


def transform(shape, code):
    h, w = shape
    rot = np.eye(2, dtype=np.int32)
    if code >= 4:
        rot[0, 0] = -1
    for _ in range(code % 4):
        rot = np.array([[0, 1], [-1, 0]], dtype=np.int32) @ rot
    offset = np.maximum(0, -rot @ np.array([w - 1, h - 1], dtype=np.int32))
    return rot, offset


def neighbors(pts, desc, min_sim, code=0, frame=None):
    """Match to the strongest other descriptor, dropping nearby responses."""
    targets = desc
    if code:
        side = int(np.sqrt(desc.shape[1]))
        targets = np.ascontiguousarray(
            orient(desc.reshape(-1, side, side), code).reshape(desc.shape)
        )
        rot, offset = transform(frame, code)
    for start in range(0, len(pts), 768):
        sub = desc[start : start + 768]
        scores = cv.gemm(sub, targets, 1, None, 0, flags=cv.GEMM_2_T)
        ii = np.arange(len(sub))
        scores[ii, ii + start] = -2
        j = scores.argmax(axis=1)
        vals = scores[ii, j]
        a = pts[ii + start]
        b = pts[j]
        keep = (vals >= min_sim) & (np.max(abs(a - b), axis=1) >= 14)
        for x, y, s in zip(a[keep], b[keep], vals[keep]):
            if tuple(x) > tuple(y):
                if code:
                    continue
                x, y = y, x
            if code:
                y = rot @ y + offset
            yield tuple(x), tuple(y), float(s)


def proposals(matches):
    # A reverse match is not a second vote.
    shifts = defaultdict(dict)
    for a, b, s in matches:
        shifts[(b[0] - a[0], b[1] - a[1])][a] = s
    ranked = []
    for (dx, dy), votes in shifts.items():
        # Allow a one-pixel drift of corner positions.
        if len(votes) < 15:
            spread = dict(votes)
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    for pos, val in shifts.get((dx + a, dy + b), {}).items():
                        spread.setdefault(pos, val - 0.05)
            votes = spread
        if len(votes) < 2:
            continue
        ordered = sorted(votes, key=votes.get, reverse=True)
        for x, y in ordered[:4]:
            pts = [(p, q) for p, q in ordered[:60] if max(abs(x - p), abs(y - q)) <= 38]
            if len(pts) < 2:
                continue
            cx, cy = np.rint(np.mean(pts, axis=0)).astype(int)
            ranked.append(
                (len(pts) + votes[x, y], (int(cx), int(cy), int(dx), int(dy)), len(pts))
            )
            ranked.append(
                (
                    len(pts) - 0.1 + votes[x, y],
                    (int(x), int(y), int(dx), int(dy)),
                    len(pts),
                )
            )
    seen = set()
    for _, key, n in sorted(ranked, reverse=True):
        if key not in seen:
            seen.add(key)
            yield key, n
        if len(seen) >= 55:
            return


def stats(a, b):
    x = a - a.mean()
    y = b - b.mean()
    sa, sb = np.sqrt((x * x).mean()), np.sqrt((y * y).mean())
    return float(min(sa, sb)), float((x * y).mean() / max(sa * sb, 1e-8))


def verify(gray, proposed, key, method="patch", code=0, collect=None):
    h, w = gray.shape
    g = gray.astype("float32")
    high = g - cv.GaussianBlur(g, (0, 0), 1.25)
    rot, offset = transform(gray.shape, code)
    other = orient(g, code)
    other_high = orient(high, code)
    H, W = other.shape
    best = None
    for (x, y, dx, dy), n in proposed:
        delta = rot.T @ (np.array([dx, dy]) - offset)
        move = rot.T @ np.array([x, y]) + delta - np.array([x, y])
        for r in (24, 16, 11, 8, 6):
            if min(
                x, y, x + dx, y + dy, w - x, W - x - dx, h - y, H - y - dy
            ) < r or max(abs(move)) < 2 * r + int(bool(code)):
                continue
            a = np.s_[y - r : y + r, x - r : x + r]
            b = np.s_[y + dy - r : y + dy + r, x + dx - r : x + dx + r]
            std, c = stats(g[a], other[b])
            if std < 0.5 or c < 0.93:
                continue
            detail, d = stats(high[a], other_high[b])
            if detail < 0.3 or d < 0.74:
                continue
            # Axis-aligned repetitions and strong edges often come from labels.
            aligned = min(abs(move)) <= 6
            if (
                (aligned or detail > 8)
                and d < 0.999
                and (detail > 8 or d < 0.95 or n < 7)
            ):
                continue
            if (r < 8 or n < 5) and (d < 0.96 or detail > 7 and d < 0.999):
                continue
            if (r < 11 and d < 0.89) or (n < 10 and d < 0.86):
                continue
            if c < 0.96 and d < 0.9:
                continue
            density = min(
                float((abs(block) > 0.6).mean()) for block in (high[a], other_high[b])
            )
            if density < 0.17:
                continue
            spread = min(
                float(np.median(abs(block)) / (block.std() + 1e-6))
                for block in (high[a], other_high[b])
            )
            if spread < 0.30 and d < 0.995:
                continue
            lap = stats(cv.Laplacian(g[a], -1), cv.Laplacian(other[b], -1))[1]
            if lap < 0.48 and d < 0.94:
                continue
            # Repeated typography and smooth lane boundaries may agree along
            # a single line. Require distributed texture in a shared patch.
            if spread < 0.25:
                continue
            if d < 0.985 and (min(abs(move)) < 12 or std > 45 or n < 7):
                # Require texture away from a lone stroke or a sharp boundary.
                support = sum(
                    stats(
                        high[a][i : i + r, j : j + r],
                        other_high[b][i : i + r, j : j + r],
                    )[1]
                    > 0.75
                    for i in (0, r)
                    for j in (0, r)
                )
                if support < 3:
                    continue
            if n < 3 and (r < 8 or d < 0.985):
                continue
            if min(abs(move)) <= min(r, 12) and d < 0.95:
                continue
            if r <= 6 and (spread < 0.40 or d < 0.975):
                continue
            if code and (d < 0.86 or c < 0.965):
                continue
            rank = min(r, 16) * 0.005 + min(n, 20) * 0.005 + 0.4 * c + 0.6 * d
            if collect is not None or best is None or rank > best[0]:
                ends = np.array([[x - r, y - r], [x + r - 1, y + r - 1]]) @ rot + delta
                lo, hi = ends.min(0), ends.max(0) + 1
                best = (
                    rank,
                    {
                        "kind": "within",
                        "method": method,
                        "a": key,
                        "b": key,
                        "box_a": [x - r, y - r, x + r, y + r],
                        "box_b": [*lo.tolist(), *hi.tolist()],
                        "correlation": round(c, 5),
                        "texture_correlation": round(d, 5),
                        "lap": lap,
                        "detail": detail,
                        "spread": spread,
                        "unique_inliers": n,
                        "mirror": bool(code >= 4),
                        "rotation_steps": code % 4,
                        "matrix_preview_a_to_b": np.column_stack(
                            (rot.T, delta)
                        ).tolist(),
                    },
                )
                if collect is not None:
                    collect.append(best[1])
    return best[1] if best else None


def patches(gray, key):
    if min(gray.shape) < 20 or not np.ptp(gray):
        return
    strong = exact_texture(gray, key)
    if strong:
        return strong
    coarse = corners(gray)
    for fine, limit in ((False, 0.87), (True, 0.78)):
        pts = corners(gray, True) if fine else coarse
        if pts is not None:
            found = verify(gray, proposals(neighbors(*pts, limit)), key)
            if found:
                return found
    if coarse is not None:
        pts, desc = coarse
        for code in range(1, 8):
            cand = proposals(neighbors(pts[:1800], desc[:1800], 0.90, code, gray.shape))
            first = next(cand, None)
            if first is None:
                continue
            found = verify(gray, chain([first], cand), key, code=code)
            if found:
                return found


def exact_texture(gray, key):
    """Use extrema of an integer projection to propose identical fine texture.
    Recheck full pixels. Windows repeated three or more times are ambiguous.
    """
    if min(gray.shape) < 20 or gray.size > 5_000_000:
        return
    kernel = (
        np.random.default_rng(132).integers(-500, 501, size=(9, 9)).astype("float32")
    )
    proj = cv.filter2D(gray, cv.CV_32F, kernel)
    yy, xx = np.nonzero(proj == cv.dilate(proj, np.ones((3, 3), "uint8")))
    if len(xx) > 400000:
        return
    # A second projection disambiguates low dynamic range images.
    aux = cv.filter2D(gray, cv.CV_32F, kernel.T.copy())
    keys = (np.rint(proj[yy, xx]).astype(np.int64) << 25) + np.rint(aux[yy, xx]).astype(
        np.int64
    )
    idx = keys.argsort()
    same = np.diff(keys[idx]) == 0
    # Exactly two occurrences of this projection.
    sel = np.flatnonzero(same & ~np.r_[False, same[:-1]] & ~np.r_[same[1:], False])
    i, j = idx[sel], idx[sel + 1]
    a, b = xx[i], yy[i]
    dx, dy = xx[j] - a, yy[j] - b
    valid = np.maximum(abs(dx), abs(dy)) >= 18
    vec = np.abs(dx + dy * (gray.shape[1] * 2 + 1))
    if not valid.any():
        return
    values, counts = np.unique(vec[valid], return_counts=True)
    for k in np.argsort(-counts)[:8]:
        if counts[k] < 3:
            break
        group = np.flatnonzero(vec == values[k])
        for q in group[:18]:
            x, y, u, v = map(int, (a[q], b[q], dx[q], dy[q]))
            for r in (14, 10, 8, 6):
                if (
                    min(
                        x,
                        y,
                        x + u,
                        y + v,
                        gray.shape[1] - x,
                        gray.shape[1] - x - u,
                        gray.shape[0] - y,
                        gray.shape[0] - y - v,
                    )
                    < r
                    or max(abs(u), abs(v)) < 2 * r
                ):
                    continue
                l = gray[y - r : y + r, x - r : x + r]
                t = gray[y + v - r : y + v + r, x + u - r : x + u + r]
                if not np.array_equal(l, t):
                    continue
                if max(np.bincount(l.ravel())) > 0.8 * l.size:
                    continue
                if min(np.mean(np.diff(l, axis=z) != 0) for z in (0, 1)) < 0.23:
                    continue
                return {
                    "kind": "within",
                    "method": "exact_texture",
                    "a": key,
                    "b": key,
                    "box_a": [x - r, y - r, x + r, y + r],
                    "box_b": [x + u - r, y + v - r, x + u + r, y + v + r],
                    "matrix_preview_a_to_b": [[1, 0, u], [0, 1, v]],
                    "mirror": False,
                    "correlation": 1.0,
                    "unique_inliers": int(counts[k]),
                }


def native_patches(raw, asset):
    """Project a full-resolution transform back into the common preview frame."""
    g = np.array(raw.convert("RGB").convert("L"))
    match = patches(g, asset["id"])
    if not match:
        return
    sx, sy = np.array(asset["preview_size"]) / np.array(asset["size"])
    for name in ("box_a", "box_b"):
        x, y, r, b = match[name]
        match[name] = [
            int(np.floor(x * sx)),
            int(np.floor(y * sy)),
            min(asset["preview_size"][0], int(np.ceil(r * sx))),
            min(asset["preview_size"][1], int(np.ceil(b * sy))),
        ]
    # Pixel centers and half-open box edges use different origins.
    m = np.vstack((match["matrix_preview_a_to_b"], [0, 0, 1]))
    scale = np.array([[sx, 0, (sx - 1) / 2], [0, sy, (sy - 1) / 2], [0, 0, 1]])
    match["matrix_preview_a_to_b"] = (
        (scale @ m @ np.linalg.inv(scale))[:2].round(6).tolist()
    )
    match["native_size"] = asset["size"]
    return match
