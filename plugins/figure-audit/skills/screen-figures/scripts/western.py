"""Local evidence for selected Western blot pairs. All boxes use preview pixels."""

import cv2 as cv
import numpy as np
from cross_geometry import normcorr

SCALES = (1.0, 0.8, 1.25, 0.67, 1.5, 0.91, 1.1)
ORIENTATIONS = ("direct", "flip_x", "flip_y", "rotate_180")
WIDTH, HEIGHT = 26, 14
MIN_JOINT = 0.70
MIN_LANE = 0.65
LANE_LIMIT = 16


def eligible(a, b):
    return min(a.shape[0], b.shape[0]) >= 18 and min(a.shape[1], b.shape[1]) >= 32


def normalize(signal, floor, sigma=2.5):
    energy = cv.GaussianBlur(signal * signal, (0, 0), sigma)
    return signal / np.maximum(floor, np.sqrt(np.maximum(0, energy)))


def horizontal(gray):
    return gray - cv.GaussianBlur(gray, (11, 1), 1.45)


def views(data):
    """Reflect the first image for matching only. Output coordinates never flip."""
    return data, data[:, :, ::-1], data[:, ::-1], data[:, ::-1, ::-1]


def ranges(mask):
    changes = np.diff(np.r_[0, mask.astype(int), 0])
    return zip(
        np.flatnonzero(changes == 1).tolist(),
        np.flatnonzero(changes == -1).tolist(),
        strict=True,
    )


def bands(gray, *, edges=None):
    """Propose dark and light lanes from a robust column intensity profile."""
    h, w = gray.shape
    if h > 160 or w < h * 1.5:
        return
    top, left = max(3, round(0.12 * h)), max(4, round(0.023 * w))
    roi = gray[top:-top, left:-left].astype("float32")
    for sign in (1, -1):
        smooth = cv.GaussianBlur(roi * sign, (5, 5), 1.1)
        high, low = np.percentile(smooth, [80, 3])
        if high - low < 14:
            continue
        response = np.maximum(0, high - smooth)
        profile = np.percentile(response, 85, axis=0)
        peak = float(np.percentile(profile, 95))
        if peak < 12:
            continue
        for x, u in ranges(profile > max(0.29 * peak, 10)):
            if not 10 <= u - x <= min(130, w * 0.55):
                continue
            row = response[:, x:u].mean(axis=1)
            span = max(
                ranges(row >= max(0.35 * row.max(), 9)),
                key=lambda z: row[z[0] : z[1]].sum(),
                default=None,
            )
            if span is None:
                continue
            y, v = span
            if v - y < 3 or not 1.35 <= (u - x) / (v - y) <= 14:
                continue
            cx, cy = left + (u + x) / 2, top + (v + y) / 2
            dx, dy = 0.61 * (u - x), min((v - y) * 0.96, h * 0.38)
            box = [round(cx - dx), round(cy - dy), round(cx + dx), round(cy + dy)]
            if box[0] >= 2 and box[1] >= 2 and box[2] <= w - 2 and box[3] <= h - 2:
                yield sign, box
            elif edges is not None:
                # Keep the original extent, even at a tightly cropped border.
                sx = max(1 - box[0], min(0, w - 1 - box[2]))
                sy = max(1 - box[1], min(0, h - 1 - box[3]))
                edges.append(
                    (sign, [box[0] + sx, box[1] + sy, box[2] + sx, box[3] + sy])
                )


def lane_features(gray, candidates=None):
    """Normalize width and height independently while retaining original boxes."""
    items = []
    for sign, box in bands(gray) if candidates is None else candidates:
        x, y, u, v = box
        patch = cv.resize(
            gray[y:v, x:u].astype("float32"), (50, 26), interpolation=cv.INTER_CUBIC
        )
        fine = normalize(horizontal(patch), 1.25)
        coarse = normalize(
            cv.GaussianBlur(patch, (0, 0), 0.75) - cv.GaussianBlur(patch, (0, 0), 3),
            2,
            3,
        )
        items.append(
            (sign, box, np.stack([patch, fine, coarse, 0.56 * fine + 0.44 * coarse]))
        )
        if len(items) == LANE_LIMIT:
            break
    return items


def lane_matches(left, right):
    for sign, box_a, a in left:
        for other, box_b, b in right:
            if sign != other:
                continue
            for direction, image in zip(ORIENTATIONS, views(a), strict=True):
                query = image[:, 3:-3, 4:-4]
                _, peak, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(b[3], query[3], cv.TM_CCORR_NORMED)
                )
                if peak < 0.48:
                    continue
                target = b[:, v : v + 20, u : u + 42]
                level = normcorr(query[0], target[0])
                fine = normcorr(query[1], target[1])
                if level < 0.70 or fine < 0.28:
                    continue
                coarse = normcorr(query[2], target[2])
                flank = min(
                    normcorr(query[1, z], target[1, z])
                    for z in (slice(0, 6), slice(-6, None))
                )
                score = round(0.50 * fine + 0.35 * coarse + 0.15 * flank, 5)
                if score >= MIN_LANE:
                    yield dict(
                        kind="region",
                        method="western_lane",
                        box_a=box_a,
                        box_b=box_b,
                        orientation=direction,
                        score=score,
                        correlation=round(level, 5),
                        horizontal_correlation=round(fine, 5),
                        flank_correlation=round(flank, 5),
                        normalized_offset=[u - 4, v - 3],
                        support=[],
                    )


def resize(gray, scale):
    if scale == 1:
        return gray
    h, w = gray.shape
    return cv.resize(
        gray,
        (round(w * scale), round(h * scale)),
        interpolation=cv.INTER_CUBIC if scale > 1 else cv.INTER_AREA,
    )


def details(gray):
    field = gray.astype("float32")
    coarse = normalize(
        cv.GaussianBlur(field, (0, 0), 0.62) - cv.GaussianBlur(field, (0, 0), 2.5), 1.6
    )
    fine = normalize(field - cv.GaussianBlur(field, (0, 0), 1.08), 1.25)
    return np.stack([field, coarse, fine, 0.60 * coarse + 0.40 * fine])


def windows(data):
    """Rank at most twelve patches per scale, away from strip borders."""

    def mean(field):
        return cv.boxFilter(field, -1, (WIDTH, HEIGHT))[
            2 + HEIGHT // 2 : field.shape[0] - HEIGHT // 2 - 1,
            3 + WIDTH // 2 : field.shape[1] - WIDTH // 2 - 2,
        ]

    ranks = mean(data[2] ** 2) * np.clip(
        (mean(data[0] ** 2) - mean(data[0]) ** 2) / 200, 0, 1
    )
    for _ in range(12):
        _, peak, _, (x, y) = cv.minMaxLoc(ranks)
        if peak < 0.09:
            break
        ranks[max(0, y - 8) : y + 9, max(0, x - 15) : x + 16] = 0
        yield x + 3, y + 2


def tile_score(a, b):
    """Verify level, detail and the third strongest of four quadrants."""
    if (
        min(a[0].std(), b[0].std()) < 5
        or min(a[2].std(), b[2].std()) < 0.30
        or normcorr(a[0], b[0]) < 0.70
    ):
        return 0

    def split(t):
        parts = (
            t[1:3]
            .reshape(2, 2, HEIGHT // 2, 2, WIDTH // 2)
            .transpose(0, 1, 3, 2, 4)
            .reshape(2, 4, -1)
        )
        return parts - parts.mean(2, keepdims=True)

    x, y = split(a), split(b)
    scores = (x * y).sum(2) / np.sqrt((x * x).sum(2) * (y * y).sum(2) + 1e-8)
    quadrant = float(np.sort(0.5 * scores[0] + 0.5 * scores[1])[1])
    return round(
        0.35 * normcorr(a[1], b[1]) + 0.40 * normcorr(a[2], b[2]) + 0.25 * quadrant, 5
    )


def proposals(a, b):
    right = details(b)
    target = np.ascontiguousarray(right[-1, 2:-2, 3:-3])
    for scale in SCALES:
        source = resize(a, scale)
        if not eligible(source, b):
            continue
        sy, sx = source.shape[0] / a.shape[0], source.shape[1] / a.shape[1]
        left = details(source)
        for x, y in windows(left):
            tile = left[:, y : y + HEIGHT, x : x + WIDTH]
            for direction, query in enumerate(views(tile)):
                _, peak, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(target, query[3], cv.TM_CCORR_NORMED)
                )
                if peak < 0.59:
                    continue
                u += 3
                v += 2
                score = tile_score(query, right[:, v : v + HEIGHT, u : u + WIDTH])
                if score >= 0.53:
                    yield dict(
                        box_a=[
                            round(x / sx),
                            round(y / sy),
                            round((x + WIDTH) / sx),
                            round((y + HEIGHT) / sy),
                        ],
                        box_b=[u, v, u + WIDTH, v + HEIGHT],
                        source_xy=(x, y),
                        scale=scale,
                        direction=direction,
                        score=score,
                    )


def consistent(a, b):
    if a["direction"] != b["direction"] or a["scale"] != b["scale"]:
        return False
    dx, dy = [(t - s) * a["scale"] for s, t in zip(a["box_a"][:2], b["box_a"][:2])]
    u, v = [t - s for s, t in zip(a["box_b"][:2], b["box_b"][:2])]
    if (abs(u) < WIDTH and abs(v) < HEIGHT) or (abs(dx) < WIDTH and abs(dy) < HEIGHT):
        return False
    if a["direction"] & 1:
        dx = -dx
    if a["direction"] & 2:
        dy = -dy
    return max(abs(dx - u), abs(dy - v)) <= 2.5


def paired(candidates):
    ordered = sorted(candidates, key=lambda q: -q["score"])
    for first in ordered:
        if first["score"] < 0.61:
            break
        second = next((q for q in ordered if consistent(first, q)), None)
        if second and second["score"] <= first["score"]:
            yield round((first["score"] + second["score"]) / 2, 5), first, second


def texture(gray):
    field = gray.astype("float32")
    dx = horizontal(field)
    dy = field - cv.GaussianBlur(field, (1, 11), 1.45)
    return np.stack([normalize(dx, 1.25), dx, dy])


def verify(left, right, hit):
    """Reject straight rules and changes confined to a horizontal edge."""
    x, y = hit["source_xy"]
    u, v, w, h = hit["box_b"]
    patch = views(left[:, y : y + HEIGHT, x : x + WIDTH])[hit["direction"]]
    other = right[:, v:h, u:w]
    corr = round(normcorr(patch[0], other[0]), 4)
    ratio = round(
        min(float(t[1].std() / (t[2].std() + 0.01)) for t in (patch, other)), 4
    )
    return corr, ratio


def dual(a, b):
    best = max(paired(proposals(a, b)), key=lambda t: t[0], default=None)
    if not best or best[0] < MIN_JOINT:
        return None
    joint, first, second = best
    left, right = texture(resize(a, first["scale"])), texture(b)
    checks = [verify(left, right, q) for q in (first, second)]
    score = 0.55 * joint + 0.225 * (checks[0][0] + checks[1][0])
    if score < MIN_JOINT or any(c < 0.30 or ratio < 0.14 for c, ratio in checks):
        return None
    return dict(
        kind="region",
        method="western_windows",
        orientation=ORIENTATIONS[first["direction"]],
        scale=first["scale"],
        score=round(score, 5),
        joint_score=joint,
        box_a=first["box_a"],
        box_b=first["box_b"],
        horizontal_correlation=checks[0][0],
        support=[
            dict(
                box_a=second["box_a"],
                box_b=second["box_b"],
                score=second["score"],
                horizontal_correlation=checks[1][0],
            )
        ],
    )


def locate(a, b):
    if not eligible(a, b):
        return None
    return dual(a, b) or max(
        lane_matches(lane_features(a), lane_features(b)),
        key=lambda h: h["score"],
        default=None,
    )
