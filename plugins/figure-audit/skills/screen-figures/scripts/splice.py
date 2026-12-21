"""Adapted from Audit Science (MIT). Only the vertical seam rule, on user-selected blots."""
import cv2 as cv
import numpy as np

def highpass(a):
    a = a.astype(np.float32)
    return a - cv.GaussianBlur(a, (0, 0), 1.25)


def seams(gray):
    # A sharp edge alone is common at lane boundaries. Require a persistent
    # signed step and a coincident change in background grain away from the edge.
    h, w = gray.shape
    if h < 20:
        return
    diff = np.diff(gray.astype("f"), axis=1)
    profile = np.median(diff, axis=0)
    noise = highpass(gray)
    for k in np.flatnonzero(abs(profile) > max(12, 7 * np.median(abs(profile)))):
        x = int(k + 1)
        if min(x, w - x) < max(18, w * 0.10):
            continue
        # Check the transition across several columns on both sides. A
        # thin stroke or tick returns to its original background immediately.
        step = np.sign(profile[k]) * (
            gray[:, x : x + 4].astype("f") - gray[:, x - 4 : x]
        )
        if (step > 4).mean(axis=0).min() < 0.80 or (
            np.sign(profile[k]) * diff[:, k] > 4
        ).mean() < 0.82:
            continue

        def grain(block):
            # Robust scale ignores sparse band edges.
            return float(np.median(abs(block - np.median(block))) * 1.4826)

        a, b = grain(noise[:, x - 13 : x - 3]), grain(noise[:, x + 3 : x + 13])
        ratio = max(a, b) / max(0.5, min(a, b))
        if min(a, b) > 0.6 and ratio >= 2.6:
            yield {
                "rule": "vertical_splice",
                "x": x,
                "step": float(profile[k]),
                "noise": [a, b],
                "variance_ratio": ratio**2,
            }
