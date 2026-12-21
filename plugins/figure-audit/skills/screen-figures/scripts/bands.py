"""Candidate band reuse within a single user-identified blot, in preview pixels."""

from itertools import combinations

import cv2 as cv
import numpy as np
from patches import stats


def candidates(gray):
    """Find elongated bright or dark islands against a locally smooth background."""
    smooth = cv.GaussianBlur(gray, (5, 5), 1.0)
    kernel = cv.getStructuringElement(cv.MORPH_RECT, (3, 31))
    regions = []
    for op in (cv.MORPH_BLACKHAT, cv.MORPH_TOPHAT):
        response = cv.morphologyEx(smooth, op, kernel)
        binary = np.uint8(
            response >= max(20, float(np.percentile(response, 99.9)) * 0.32)
        )
        _, _, boxes, _ = cv.connectedComponentsWithStats(binary)
        for x, y, w, h, area in boxes[1:].tolist():
            if w >= 15 and 3 <= h <= 30 and 2.2 <= w / h <= 15 and area > 0.44 * w * h:
                regions.append((x + w // 2, y + h // 2, w, h, op))
    return sorted(regions, key=lambda r: r[2] * r[3], reverse=True)


def pairs(gray, key, regions):
    """Require aligned short-range texture, since lane profiles often look alike."""
    residual = gray.astype("float32") - cv.GaussianBlur(
        gray.astype("float32"), (5, 5), 0.9
    )
    h, w = gray.shape
    found = []
    for (x, y, aw, ah, op), (u, v, bw, bh, mode) in combinations(regions[:100], 2):
        if (
            op != mode
            or abs(aw - bw) > max(3, 0.15 * aw)
            or abs(ah - bh) > max(2, 0.25 * ah)
        ):
            continue
        rx, ry = min(aw, bw) // 2 + 2, min(ah, bh) // 2 + 3
        if abs(x - u) < 2 * rx + 1 and abs(y - v) < 2 * ry + 1:
            continue
        if min(x, u - 1, w - x, w - u - 1) < rx or min(y, v - 1, h - y, h - v - 1) < ry:
            continue
        a = np.s_[y - ry : y + ry, x - rx : x + rx]
        search = np.s_[v - ry - 1 : v + ry + 1, u - rx - 1 : u + rx + 1]
        _, score, _, (i, j) = cv.minMaxLoc(
            cv.matchTemplate(gray[search], gray[a], cv.TM_CCOEFF_NORMED)
        )
        if score < 0.97:
            continue
        xx, yy = u + i - 1, v + j - 1
        b = np.s_[yy - ry : yy + ry, xx - rx : xx + rx]
        noise, corr = stats(residual[a], residual[b])
        if noise < 1 or corr < 0.88:
            continue
        found.append(
            {
                "kind": "band",
                "a": key,
                "b": key,
                "box_a": [x - rx, y - ry, x + rx, y + ry],
                "box_b": [xx - rx, yy - ry, xx + rx, yy + ry],
                "correlation": round(float(score), 5),
                "texture_correlation": round(corr, 5),
            }
        )
    return sorted(found, key=lambda pair: -pair["texture_correlation"])
