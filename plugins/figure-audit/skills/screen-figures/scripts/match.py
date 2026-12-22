"""Local feature reuse proposals. Coordinates use the 1200 px preview frame."""

from itertools import combinations

import bands
import cross_focus
import cross_geometry
import cross_review
import cross_texture
import cv2 as cv
import deep
import detail
import feature_index
import numpy as np
from patches import native_patches, patches
from PIL import Image
from reproimage.analysis import compare, fingerprint
from splice import seams


def features(gray, fine=False):
    if min(gray.shape) < 40:
        return None
    kp, d = cv.SIFT_create(
        nfeatures=3200 if fine else 1100, contrastThreshold=0.012 if fine else 0.035
    ).detectAndCompute(gray, None)
    if d is None or len(kp) < 10:
        return None
    return np.float32([k.pt for k in kp]), d


def roi(pts, shape):
    p = np.maximum(0, np.floor(pts.min(axis=0) - 9)).astype(int)
    q = np.minimum(shape[::-1], np.ceil(pts.max(axis=0) + 9)).astype(int)
    return [int(v) for v in (*p, *q)]


def register(a, b, same=False, mirrored_width=None, fine=False):
    if a is None or b is None:
        return
    p, da = a
    q, db = b
    # For self-matches, measure separation and choose a canonical direction
    # in the original image even when fitting the transform on a flipped copy.
    physical = q
    if same and mirrored_width is not None:
        physical = q.copy()
        physical[:, 0] = mirrored_width - 1 - physical[:, 0]
    hits = cv.BFMatcher(cv.NORM_L2).knnMatch(da, db, k=5 if same else 2)
    pairs = []
    for i, opts in enumerate(hits):
        if same:
            opts = [m for m in opts if np.linalg.norm(p[i] - physical[m.trainIdx]) > 25]
        if len(opts) < 2 or opts[0].distance >= 0.72 * opts[1].distance:
            continue
        j = opts[0].trainIdx
        if same and tuple(p[i]) >= tuple(physical[j]):
            continue
        pairs.append((i, j))
    required = 5 if fine else 9
    if len(pairs) < required:
        return
    ai, bi = np.array(pairs).T
    x, y = p[ai], q[bi]
    m, mask = cv.estimateAffinePartial2D(
        x,
        y,
        method=cv.RANSAC,
        ransacReprojThreshold=2.5,
        maxIters=1800,
        confidence=0.995,
    )
    if m is None or not np.isfinite(m).all():
        return
    inside = mask.ravel().astype(bool)
    u, v = x[inside], y[inside]
    n = min(len(np.unique(np.rint(z), axis=0)) for z in (u, v))
    if n < required or n / len(x) < (0.12 if fine else 0.22):
        return
    if min(cv.contourArea(cv.convexHull(z)) for z in (u, v)) < (95 if fine else 550):
        return
    if same and np.linalg.norm(np.median(u - physical[bi[inside]], axis=0)) < 25:
        return
    return u, v, m, n, len(x)


def local(a, b, same=False, within_mirror=True, fine=False):
    if not a["features"] or not b["features"]:
        return
    trials = [(False, b["features"])]
    if not same or within_mirror:
        trials.append((True, b["mirror"]))
    for flip, fb in trials:
        ans = register(
            a["features"], fb, same, b["gray"].shape[1] if flip else None, fine
        )
        if ans is None:
            continue
        u, v, m, n, total = ans
        target = b["gray"]
        if flip:
            target = target[:, ::-1]
        # Compare texture in the geometric inlier hull, excluding blank warp borders.
        sh = target.shape
        mask = np.zeros(sh, "uint8")
        cv.fillConvexPoly(mask, cv.convexHull(v.astype("int32")), 1)
        img = cv.warpAffine(a["gray"], m, sh[::-1], flags=cv.INTER_LINEAR)
        valid = cv.warpAffine(
            np.ones_like(a["gray"]), m, sh[::-1], flags=cv.INTER_NEAREST
        )
        keep = (valid * mask) > 0
        if keep.sum() < (95 if fine else 500):
            continue
        s, t = img[keep], target[keep]
        if min(s.std(), t.std()) < 8:
            continue
        corr = float(np.corrcoef(s, t)[0, 1])
        if not np.isfinite(corr) or corr < 0.84:
            continue
        if fine:
            # Avoid support confined to a thin stroke or straight border.
            if min(np.ptp(z, axis=0).min() for z in (u, v)) < 14:
                continue
            if corr < 0.93 or not 0.55 <= np.linalg.norm(m[0, :2]) <= 1.85:
                continue

            def fine_detail(z, keep=keep):
                z = z.astype("float32")
                return (z - cv.GaussianBlur(z, (5, 5), 1.0))[keep]

            aa, bb = fine_detail(img), fine_detail(target)
            if min(aa.std(), bb.std()) < 1.25 or detail.stats(aa, bb)[1] < 0.75:
                continue
            if min(np.median(abs(t)) / t.std() for t in (aa, bb)) < 0.34:
                continue
        if flip:
            v = v.copy()
            v[:, 0] = sh[1] - 1 - v[:, 0]
            m[0] *= -1
            m[0, 2] += sh[1] - 1
        return {
            "kind": "within" if same else "region",
            "a": a["id"],
            "b": b["id"],
            "box_a": roi(u, a["gray"].shape),
            "box_b": roi(v, b["gray"].shape),
            "matrix_preview_a_to_b": m.round(6).tolist(),
            "correlation": round(corr, 4),
            "unique_inliers": n,
            "ratio_matches": total,
            "mirror": flip,
        }


def screen(out, report, blot, emit, warn, model=None, index=None):
    cv.setNumThreads(1)
    cv.setRNGSeed(712)
    items = []
    if index is not None:
        report["coverage"].update(
            index_hits=0, index_rebuilt=0, index_writes=0, index_write_failed=0
        )
    cross = report["settings"].get("target_only", False)
    counts = report["coverage"].setdefault("against", {}) if cross else {}
    for a in report["assets"]:
        try:
            img = np.array(Image.open(out / a["preview"]).convert("L"))
            # Identical-file SHA covers the raw stream. Orientations and perceptual
            # fingerprints refer to the documented RGB preview, not a 16-bit master.
            fp = fingerprint(out / a["preview"])
            fp["file_sha256"] = a["sha256"]
            fp["pixel_sha256"] = a["pixel_digest"]
            a["hashes"] = {k: fp[k] for k in ("dhash", "phash")}
            feat, mirror = feature_index.lookup(
                index, img, features, report["coverage"], report["version"]
            )
            a["features"] = len(feat[0]) if feat else 0
            obj = {
                "id": a["id"],
                "source": a["source"],
                "fp": fp,
                "gray": img,
                "features": feat,
                "mirror": mirror,
            }
            items.append(obj)
            if not cross:
                hit = local(obj, obj, True, report["settings"]["within_mirror"])
                if not hit and report["settings"]["mode"] in ("enhanced", "detailed"):
                    if min(img.shape) >= 20 and np.ptp(img):
                        a["patch_checked"] = True
                        hit = patches(img, a["id"])
                    w, h = a["size"]
                    if (
                        not hit
                        and max(w, h) > 1200
                        and w * h <= 5000000
                        and min(w, h) >= 20
                        and a["preview_minmax"] is None
                    ):
                        with Image.open(out / a["raw"]) as raw:
                            a["native_checked"] = True
                            hit = native_patches(raw, a)
                if not hit and model and min(img.shape) >= 32:
                    a["xfeat_checked"] = True
                    hit = deep.match(img, a["id"], model)
                if report["settings"]["mode"] == "detailed":
                    more = detail.extra(img, a["id"], hit)
                    if len(more) <= detail.LIMIT and min(img.shape) >= 40:
                        dense = dict(
                            obj,
                            features=features(img, True),
                            mirror=features(img[:, ::-1], True),
                        )
                        if refined := local(dense, dense, True, True, True):
                            refined["method"] = "fine_sift"
                            more = detail.independent(
                                [*more, refined], detail.LIMIT + 1
                            )
                    a["detail_checked"] = bool(min(img.shape) >= 12 and np.ptp(img))
                    if len(more) > detail.LIMIT:
                        a["detail_truncated"] = True
                    for region in more[: detail.LIMIT]:
                        emit(region)
                elif hit:
                    emit(hit)
            if blot and not a.get("page"):
                with Image.open(out / a["raw"]) as raw:
                    if (
                        raw.mode not in ("L", "RGB", "RGBA")
                        or getattr(raw, "n_frames", 1) > 1
                    ):
                        warn(a["id"], "接縫與條帶僅檢查單張 8-bit 灰階或 RGB 影像")
                    else:
                        regions = bands.candidates(img)
                        a["band_candidates"] = len(regions)
                        if len(regions) > 100:
                            warn(a["id"], "條帶超過上限，只比較面積最大的 100 個候選。")
                        limit = report["settings"]["matching_limit"]
                        found = detail.independent(
                            bands.pairs(img, a["id"], regions), limit + 1
                        )
                        a["band_truncated"] = len(found) > limit
                        for pair in found[:limit]:
                            emit(pair)
                        a["seam_checked"] = True
                        for s in seams(np.asarray(raw.convert("L"))):
                            emit(dict(kind="seam", a=a["id"], **s))
        except Exception as e:  # noqa: BLE001 - Preserve all other inputs and report per-item failures.
            warn(a["id"], "影像比對未完成 " + str(e))
    c = report["coverage"]
    c.update(
        prepared=len(items),
        whole_pairs=0,
        local_pairs=0,
        within_eligible=0
        if cross
        else sum(
            bool(
                a.get("features")
                or a.get("patch_checked")
                or a.get("detail_checked")
                or a.get("native_checked")
                or a.get("xfeat_checked")
            )
            for a in report["assets"]
        ),
        sift_eligible=sum(i["features"] is not None for i in items),
        patch_checked=sum(bool(a.get("patch_checked")) for a in report["assets"]),
        native_checked=sum(bool(a.get("native_checked")) for a in report["assets"]),
        xfeat_checked=sum(bool(a.get("xfeat_checked")) for a in report["assets"]),
    )
    # PDF composites follow their embedded resources in the extraction order.
    # Keep the second view as evidence without counting the same relation twice.
    members = {
        a["id"]: set(a.get("contains", [])) | {a["id"]} for a in report["assets"]
    }
    primary = {}

    def record_pair(hit):
        left, right = hit["a"], hit["b"]
        if cross and (len(members[left]) > 1 or len(members[right]) > 1):
            prior = [
                primary[k]
                for k in sorted(primary)
                if k[0] in members[left] and k[1] in members[right]
            ]
            if prior:
                prior[0].setdefault("other_views", []).append(hit)
                c["extra_views"] = c.get("extra_views", 0) + 1
                return
        primary[(left, right)] = hit
        emit(hit)

    mode = report["settings"].get("cross_geometry")
    focus = report["settings"].get("cross_focus")
    review_mode = report["settings"].get("cross_review")
    review = cross_review.Queue(review_mode, c, warn) if review_mode else None
    pending = []
    if mode:
        c.update(
            geometry_mode=mode,
            geometry_pairs=0,
            geometry_hits=0,
            geometry_ineligible=0,
            geometry_over_limit=0,
            geometry_rejected=0,
            geometry_failed=0,
        )
        if focus:
            c.update(
                focus_type=focus,
                focus_pairs=0,
                focus_ineligible=0,
                focus_over_limit=0,
                focus_hits=0,
                focus_failed=0,
            )
    fallback = report["settings"].get("cross_detail")
    if fallback:
        c.update(
            texture_pairs=0, texture_ineligible=0, texture_over_limit=0, texture_hits=0
        )
        for obj in items:
            obj["can_search"] = cross_texture.eligible(obj["gray"])
    asset_by_id = {a["id"]: a for a in report["assets"]}
    for row in asset_by_id.values():
        row.update(whole_pairs=0, local_pairs=0)
    for a, b in combinations(items, 2):
        if a["id"] in members[b["id"]] or b["id"] in members[a["id"]]:
            continue
        if cross and (a["source"] != "D001" or b["source"] == "D001"):
            continue
        try:
            hit = compare(a["fp"], b["fp"])
            c["whole_pairs"] += 1
            for row in (a, b):
                asset_by_id[row["id"]]["whole_pairs"] += 1
            if cross:
                bucket = counts.setdefault(
                    b["source"], {"images": 0, "local": 0, "traces": 0}
                )
                bucket["images"] += 1
            if (
                hit
                and hit["category"] == "similar"
                and min(a["gray"].std(), b["gray"].std()) < 2
            ):
                hit = None
            if hit:
                whole = dict(kind=hit.pop("category"), a=a["id"], b=b["id"], **hit)
                record_pair(whole)
                if review:
                    review.add(a, b, whole=whole)
                if hit.get("orientation") is None:
                    continue
            if a["features"] and b["features"]:
                region = local(a, b)
                c["local_pairs"] += 1
                for row in (a, b):
                    asset_by_id[row["id"]]["local_pairs"] += 1
                if cross:
                    bucket["local"] += 1
                if region and not hit:
                    record_pair(region)
                    continue
            if fallback and not hit:
                h, w = (min(x, y, 24) for x, y in zip(a["gray"].shape, b["gray"].shape))
                if not (a["can_search"] and b["can_search"]) or h * w < 320:
                    c["texture_ineligible"] += 1
                elif c["texture_pairs"] >= cross_texture.PAIR_LIMIT:
                    c["texture_over_limit"] += 1
                    warn(
                        "cross-detail",
                        "Cross-image texture check limited to 512 eligible pairs / 跨圖紋理補查限前 512 組合格配對",
                    )
                else:
                    result = cross_texture.locate(a, b)
                    c["texture_pairs"] += 1
                    for row in (a, b):
                        asset_by_id[row["id"]]["local_pairs"] += 1
                    if cross:
                        bucket["texture"] = bucket.get("texture", 0) + 1
                    if result:
                        c["texture_hits"] += 1
                        record_pair(result)
                        continue
                if mode:
                    if min(*a["gray"].shape, *b["gray"].shape) < 14 or not (
                        a["can_search"] and b["can_search"]
                    ):
                        c["geometry_ineligible"] += 1
                        if review:
                            if review.flow:
                                review.add(a, b)
                            else:
                                c["review_ineligible"] += 1
                    elif len(pending) >= cross_geometry.PAIR_LIMIT:
                        c["geometry_over_limit"] += 1
                        warn(
                            "cross-geometry",
                            "Geometry budget exhausted / 已達幾何補查上限",
                        )
                    else:
                        pending.append((a, b))
        except Exception as e:  # noqa: BLE001 - Preserve all other inputs and report per-item failures.
            warn(a["id"] + " / " + b["id"], str(e))

    # Finish v1.0 comparisons first, so geometry cannot displace an older finding.
    if not pending and not review:
        return
    search = cross_geometry.Search(items)
    for a, b in pending:
        stage = "geometry"
        try:
            candidate = search.best(a["id"], b["id"])
            c["geometry_pairs"] += 1
            for row in (a, b):
                asset = asset_by_id[row["id"]]
                asset["geometry_pairs"] = asset.get("geometry_pairs", 0) + 1
            if cross:
                bucket = counts[b["source"]]
                bucket["geometry"] = bucket.get("geometry", 0) + 1
            if candidate:
                if cross_geometry.accepts(candidate, mode):
                    c["geometry_hits"] += 1
                    record_pair(candidate)
                    continue
                c["geometry_rejected"] += 1
            if review:
                review.add(a, b, proposal=candidate)
            if not focus:
                continue
            stage = "focus"
            if min(*a["gray"].shape, *b["gray"].shape) < (
                18 if focus == "blot" else 48
            ):
                c["focus_ineligible"] += 1
            elif c["focus_pairs"] >= cross_focus.LIMIT:
                c["focus_over_limit"] += 1
                warn("cross-focus", "Focus budget exhausted / 已達專項補查上限")
            else:
                result = cross_focus.locate(a, b, focus)
                c["focus_pairs"] += 1
                if cross:
                    bucket["focus"] = bucket.get("focus", 0) + 1
                if result:
                    c["focus_hits"] += 1
                    record_pair(result)
        except Exception as exc:
            c[stage + "_failed"] += 1
            warn(a["id"] + " / " + b["id"], stage + " " + str(exc))

    # New alerts follow original image and trace findings, even near the report cap.
    if review:
        if review_mode == "western-texture":
            report["review_candidates"] = review.candidates
        return lambda: review.finish(search, counts, record_pair, local)
