"""Bounded second pass for pairs unresolved by the v1.0 pipeline."""

from functools import lru_cache

import cv2 as cv
import numpy as np

MODES = ("guarded", "strict", "explore")
PAIR_LIMIT = 512


def options(parser):
    import cross_review

    parser.add_argument(
        "--cross-review",
        choices=cross_review.MODES,
        help="Include guarded geometry, then review unresolved pairs. western-texture, general-multiscale and facs-multiscale add a final check to the corresponding deep mode (up to 16 more pair checks). western checks Western blot lanes and shared texture. western-deep adds lane recovery and a reverse search. general-deep adds the reverse search only. facs also locates evidence on whole-image alerts. facs-deep adds extra scales and smaller windows.",
    )
    parser.add_argument(
        "--cross-geometry",
        choices=MODES,
        help="After --cross-detail, check unmatched pairs for rescaling, rotation or reflection",
    )
    parser.add_argument(
        "--cross-focus",
        choices=("blot", "microscopy", "scatter"),
        help="Experimental secondary search inside unmatched pairs of one known type. Requires --cross-geometry",
    )


def normcorr(a, b):
    a, b = a.astype("float32"), b.astype("float32")
    x, y = a - a.mean(), b - b.mean()
    return float(np.sum(x * y) / max(1e-6, np.sqrt(np.sum(x * x) * np.sum(y * y))))


def features(gray):
    """Points use preview coordinates even when SIFT runs at a different scale."""
    h, w = gray.shape
    scale = min(2.5, 850 / max(h, w))
    scaled = cv.resize(gray, None, fx=scale, fy=scale, interpolation=cv.INTER_CUBIC)
    enhanced = cv.createCLAHE(clipLimit=2.0, tileGridSize=(6, 6)).apply(scaled)
    detector = cv.SIFT_create(nfeatures=1250, contrastThreshold=0.018, edgeThreshold=13)
    keys, d = detector.detectAndCompute(enhanced, None)
    if d is None or len(keys) < 6:
        return None
    ratio = np.float32([scaled.shape[1] / w, scaled.shape[0] / h])
    xy = (np.float32([k.pt for k in keys]) + 0.5) / ratio - 0.5
    return xy, np.sqrt(d / (d.sum(axis=1, keepdims=True) + 1.0e-8))


def ratio(a, b):
    return {
        s.queryIdx: s.trainIdx
        for s, t in cv.BFMatcher().knnMatch(a, b, k=2)
        if s.distance < 0.81 * t.distance
    }


def fitted(left, right):
    x, d = left
    y, e = right
    forward, reverse = ratio(d, e), ratio(e, d)
    pairs = [(i, j) for i, j in forward.items() if reverse.get(j) == i]
    if len(pairs) < 5:
        return None
    u, v = x[[i for i, _ in pairs]], y[[j for _, j in pairs]]
    matrix, ok = cv.estimateAffine2D(
        u,
        v,
        method=cv.RANSAC,
        ransacReprojThreshold=1.8,
        confidence=0.997,
        maxIters=2000,
    )
    if matrix is None or not np.isfinite(matrix).all():
        return None
    major, minor = np.linalg.svd(matrix[:, :2], compute_uv=False)
    if (
        minor < 0.38
        or major > 2.7
        or major / minor > 1.65
        or np.linalg.det(matrix[:, :2]) < 0
    ):
        return None
    good = ok.ravel().astype(bool)
    q, p = u[good], v[good]
    unique = min(len(np.unique(np.round(k), axis=0)) for k in (q, p))
    if unique < 5 or unique / len(pairs) < 0.28:
        return None
    if min(cv.contourArea(cv.convexHull(k)) for k in (q, p)) < 100:
        return None
    return matrix, q, p, unique, [round(float(z), 4) for z in (major, minor)]


def bandpass(t):
    return cv.GaussianBlur(t, (0, 0), 0.65) - cv.GaussianBlur(t, (0, 0), 2.0)


def inner_mask(shape):
    mask = np.zeros(shape, "uint8")
    dy, dx = (max(4, round(0.055 * n)) for n in shape)
    mask[dy:-dy, dx:-dx] = 1
    return mask


def interior(shape, matrix, points, warped, orig, wa, wb):
    """Require agreement away from captions and frames in separated 12 px windows."""
    x, y, w, h = cv.boundingRect(points)
    safe = inner_mask(orig.shape) & cv.warpAffine(
        inner_mask(shape), matrix, orig.shape[::-1], flags=cv.INTER_NEAREST
    )
    count = ok = 0
    sites = []
    for j in np.unique(np.linspace(y, y + h - 1, min(8, 1 + h // 9), dtype=int)):
        for i in np.unique(np.linspace(x, x + w - 1, min(9, 1 + w // 9), dtype=int)):
            if j < 6 or i < 6 or j + 6 > orig.shape[0] or i + 6 > orig.shape[1]:
                continue
            ix = np.s_[j - 6 : j + 6, i - 6 : i + 6]
            if not safe[ix].all() or max(warped[ix].std(), orig[ix].std()) < 4:
                continue
            count += 1
            if min(wa[ix].std(), wb[ix].std()) < 1.0:
                continue
            if normcorr(wa[ix], wb[ix]) < 0.62 or normcorr(warped[ix], orig[ix]) < 0.72:
                continue
            ok += 1
            if all(max(abs(i - u), abs(j - v)) >= 12 for u, v in sites):
                sites.append((i, j))
    return {
        "cells": count,
        "agree": ok,
        "independent": len(sites),
        "passed": len(sites) >= 2 and ok >= 0.25 * count,
    }


def bounds(points, image):
    low = np.maximum(0, np.floor(points.min(axis=0) - 3))
    high = np.minimum(image.shape[::-1], np.ceil(points.max(axis=0) + 4))
    return [int(z) for z in (*low, *high)]


def check(a, b, fit, flip):
    matrix, q, p, n, scales = fit
    warped = cv.warpAffine(
        a.astype("float32"), matrix, b.shape[::-1], borderMode=cv.BORDER_REFLECT
    )
    mask = np.zeros_like(b)
    cv.fillConvexPoly(mask, cv.convexHull(np.int32(p)), 1)
    mask = mask > 0
    orig = b.astype("float32")
    if min(warped[mask].std(), orig[mask].std()) < 5:
        return None
    wa, wb = bandpass(warped), bandpass(orig)
    c, g = normcorr(wa[mask], wb[mask]), normcorr(warped[mask], orig[mask])
    if c < 0.58 or g < 0.67:
        return None
    mapped = p.copy()
    if flip:
        mapped[:, 0] = b.shape[1] - 1 - mapped[:, 0]
    boxes = [bounds(q, a), bounds(mapped, b)]
    score = round((g + c) / 2, 5)
    guarded = (
        score >= 0.80
        and n >= 8
        and all(
            (r - l) * (bot - t) >= 0.07 * img.size
            for (l, t, r, bot), img in zip(boxes, (a, b))
        )
    )
    votes = interior(a.shape, matrix, p, warped, orig, wa, wb)
    return {
        "kind": "region",
        "method": "cross_geometry",
        "box_a": boxes[0],
        "box_b": boxes[1],
        "mirror": flip,
        "unique_inliers": n,
        "correlation": round(g, 5),
        "texture_correlation": round(c, 5),
        "alignment_score": score,
        "scales": scales,
        "angle_deg": round(
            float(np.degrees(np.arctan2(matrix[1, 0], matrix[0, 0]))), 1
        ),
        "guarded": guarded,
        "interior": votes,
    }


def accepts(hit, mode):
    return mode == "explore" or (
        hit["guarded"] and (mode == "guarded" or hit["interior"]["passed"])
    )


class Search:
    """Cache descriptors within a single report, never across user files."""

    def __init__(self, items):
        self.images = {i["id"]: i["gray"] for i in items}
        images = self.images
        self.get = lru_cache(maxsize=12)(
            lambda key, flip: features(
                np.ascontiguousarray(images[key][:, ::-1]) if flip else images[key]
            )
        )

    def best(self, a, b):
        left = self.get(a, False)
        if left is None:
            return None
        hits = []
        for flip in (False, True):
            right = self.get(b, flip)
            if right is None:
                continue
            fit = fitted(left, right)
            if fit is not None:
                gray = self.images[b]
                candidate = check(
                    self.images[a],
                    np.ascontiguousarray(gray[:, ::-1]) if flip else gray,
                    fit,
                    flip,
                )
                if candidate:
                    hits.append(dict(candidate, a=a, b=b))
        # One winner per pair, before applying the tier. Never choose using labels.
        return max(hits, key=lambda h: h["alignment_score"], default=None)
