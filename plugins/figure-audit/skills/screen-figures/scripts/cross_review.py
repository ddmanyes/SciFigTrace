"""Opt-in tertiary checks. Never replace an existing localized result."""

import cross_focus
import cross_geometry as geo
import cv2 as cv
import flow_review
import numpy as np
import western

MODES = ("facs", "facs-deep", "general", "blot", "microscopy", "western")
LIMIT = 128
DEEP_LIMIT = 16


def tier(mode, geometry, focus):
    if mode is None:
        return geometry
    if mode not in MODES or geometry not in (None, "guarded") or focus:
        raise ValueError(
            "--cross-review includes guarded geometry and cannot combine with another tier or --cross-focus"
        )
    return "guarded"


def interior(hit):
    return hit and hit["interior"]["passed"] and hit["interior"]["independent"] >= 3


def refit(a, b, flip, left, right):
    """Try similarity with and without aspect correction, then the residual set."""
    if left is None or right is None:
        return
    u, d = left
    v, e = right
    forward, reverse = geo.ratio(d, e), geo.ratio(e, d)
    pts = [(i, j) for i, j in forward.items() if reverse.get(j) == i]
    if len(pts) < 5:
        return
    x, y = u[[i for i, j in pts]], v[[j for i, j in pts]]
    aspect = np.array(b.shape[::-1], "float32") / a.shape[::-1]
    for turn in (1, 2):
        remove = None
        for name, weights in (
            ("similarity", np.ones(2, "float32")),
            ("aspect", aspect),
        ):
            if weights.max() / weights.min() > 1.65:
                continue
            mat, ok = cv.estimateAffinePartial2D(
                np.float32(x * weights),
                y,
                method=cv.RANSAC,
                ransacReprojThreshold=1.8,
                confidence=0.997,
                maxIters=2000,
            )
            if mat is None or not np.isfinite(mat).all():
                continue
            mat[:, :2] *= weights
            valid = ok.ravel().astype(bool)
            if remove is None:
                remove = valid
            q, p = x[valid], y[valid]
            n = min(len(np.unique(np.round(w), axis=0)) for w in (q, p))
            if n < 5 or n / len(x) < 0.28:
                continue
            high, low = np.linalg.svd(mat[:, :2], compute_uv=False)
            if low < 0.38 or high > 2.7 or high / low > 1.65:
                continue
            if min(cv.contourArea(cv.convexHull(w)) for w in (q, p)) < 100:
                continue
            hit = geo.check(
                a, b, (mat, q, p, n, [round(float(t), 4) for t in (high, low)]), flip
            )
            if interior(hit):
                yield dict(hit, model=name, fit_round=turn)
        if remove is None or len(x) - remove.sum() < 5:
            break
        x, y = x[~remove], y[~remove]


def geometry(search, a, b, proposal):
    if interior(proposal):
        return dict(proposal, model="interior")
    candidates = []
    left = search.get(a["id"], False)
    for flip in (False, True):
        image = b["gray"]
        if flip:
            image = np.ascontiguousarray(image[:, ::-1])
        candidates.extend(
            refit(a["gray"], image, flip, left, search.get(b["id"], flip))
        )
    return max(candidates, key=lambda h: h["alignment_score"], default=None)


def normalized_fields(a, b):
    """Search interior patches after local gain correction, verify in four quadrants."""

    def normalize(g):
        g = g.astype("float32")
        center = g - cv.GaussianBlur(g, (0, 0), 6)
        rms = np.sqrt(cv.GaussianBlur(center * center, (0, 0), 6))
        return center / np.maximum(rms, 6)

    left, right = normalize(a), normalize(b)
    k = min(48, min(*a.shape, *b.shape) // 2)
    half = k // 2
    # Include the center and don't let high-gradient fields disappear as axes.
    for y in np.linspace(6, len(a) - k - 6, 5, dtype=int).tolist():
        for x in np.linspace(6, a.shape[1] - k - 6, 5, dtype=int).tolist():
            tile = left[y : y + k, x : x + k]
            if tile.std() < 0.55:
                continue
            for flip in (False, True):
                query = tile[:, ::-1] if flip else tile
                _, peak, _, (u, v) = cv.minMaxLoc(
                    cv.matchTemplate(right, query, cv.TM_CCORR_NORMED)
                )
                if peak < 0.9 or min(u, v, b.shape[1] - u - k, b.shape[0] - v - k) < 5:
                    continue
                other = right[v : v + k, u : u + k]
                good = 0
                for i in (0, half):
                    for j in (0, half):
                        part = np.s_[i : i + half, j : j + half]
                        if (
                            min(query[part].std(), other[part].std()) >= 0.5
                            and geo.normcorr(query[part], other[part]) >= 0.8
                        ):
                            good += 1
                if good == 4:
                    yield [x, y, x + k, y + k], [u, v, u + k, v + k], flip, peak


def specialized(a, b, mode):
    """Check lane profiles or locally normalized fields only for a named type."""
    detector = cross_focus.lanes if mode == "blot" else normalized_fields
    proposals = detector(a["gray"], b["gray"])

    def crop(g, box):
        x, y, u, v = box
        return g[y:v, x:u].astype("float32")

    for box_a, box_b, flip, score in sorted(proposals, key=lambda h: -h[-1]):
        left, right = crop(a["gray"], box_a), crop(b["gray"], box_b)
        if flip:
            left = left[:, ::-1]
        if (
            mode == "blot"
            and geo.normcorr(left.mean(axis=1), right.mean(axis=1)) < 0.88
        ):
            continue
        corr = geo.normcorr(left, right)
        if (
            corr >= 0.84
            and geo.normcorr(geo.bandpass(left), geo.bandpass(right)) >= 0.78
        ):
            return {
                "kind": "region",
                "method": "cross_focus",
                "focus": mode,
                "box_a": box_a,
                "box_b": box_b,
                "correlation": round(corr, 5),
                "mirror": flip,
                "detail_score": round(score, 5),
                "additional_regions": [],
            }


class Queue:
    """Limit both queued and evaluated work, including whole-image refinement."""

    def __init__(self, mode, coverage, warn):
        self.mode = mode
        self.flow = mode.startswith("facs")
        self.tasks = []
        self.c = coverage
        self.warn = warn
        self.limit = DEEP_LIMIT if mode == "facs-deep" else LIMIT
        coverage.update(
            review_type=mode,
            review_pairs=0,
            review_hits=0,
            review_refined=0,
            review_ineligible=0,
            review_over_limit=0,
            review_failed=0,
            review_limit=self.limit,
        )

        if mode == "western":
            coverage.update(
                review_western_pairs=0,
                review_western_ineligible=0,
                review_western_hits=0,
            )

    def add(self, a, b, proposal=None, whole=None):
        if whole is not None and (not self.flow or whole["kind"] != "similar"):
            return
        dims = (*a["gray"].shape, *b["gray"].shape)
        if self.flow and (
            min(dims) < 48 or min(dims) * flow_review.MAX_EDGE / max(dims) < 24
        ):
            self.c["review_ineligible"] += 1
        elif len(self.tasks) >= self.limit:
            self.c["review_over_limit"] += 1
            self.warn(
                "cross-review", "Review budget exhausted / 複核已達上限，請分批執行"
            )
        else:
            self.tasks.append((a, b, proposal, whole))

    def finish(self, search, counts, record):
        for a, b, proposal, whole in self.tasks:
            try:
                if self.flow:
                    hit = flow_review.locate(
                        a["gray"], b["gray"], self.mode == "facs-deep"
                    )
                else:
                    hit = geometry(search, a, b, proposal)
                    if (
                        not hit
                        and self.mode in ("blot", "microscopy")
                        and min(*a["gray"].shape, *b["gray"].shape)
                        >= (18 if self.mode == "blot" else 48)
                    ):
                        hit = specialized(a, b, self.mode)
                    if not hit and self.mode == "western":
                        if western.eligible(a["gray"], b["gray"]):
                            hit = western.locate(a["gray"], b["gray"])
                            self.c["review_western_pairs"] += 1
                            self.c["review_western_hits"] += int(bool(hit))
                        else:
                            self.c["review_western_ineligible"] += 1
                self.c["review_pairs"] += 1
                if counts:
                    row = counts[b["source"]]
                    row["review"] = row.get("review", 0) + 1
                if not hit:
                    continue
                if whole is not None:
                    whole["local_evidence"] = hit
                    self.c["review_refined"] += 1
                else:
                    record(dict(hit, a=a["id"], b=b["id"], review_mode=self.mode))
                    self.c["review_hits"] += 1
            except Exception as exc:  # noqa: BLE001 - retain other pairs and expose the failure
                self.c["review_failed"] += 1
                self.warn(a["id"] + " / " + b["id"], "review " + str(exc))
