"""Run local BioFors positive-only and KOMP validation panels. Never unpack arbitrary paths."""

import argparse
import contextlib
import hashlib
import io
import json
import re
import tarfile
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from .corpus import prepare
from .evaluate import audit

BIO = "53ab6110c414616be56f4e870192781bdba9671eec48b043e26ad2da83aa10d5"
IDD = "fa392906bf60f7d9103aaeb61534ee5dd8aff4a7ffa2f4af46209de8a1a4031b"
CLS = "c1d4c640c9e58df7f11bb982f242838d2545d2d8a5f941370ce863f44e8bff3d"


def checked(path, sha):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError("Archive or label version differs")
    return path


def entries(path, wanted):
    with tarfile.open(path, mode="r|") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if member.isfile() and wanted(name):
                if member.size > 32 * 1024**2:
                    raise ValueError("Input exceeds permitted panel size")
                yield name, tar.extractfile(member).read()


def digest(source):
    with Image.open(source) as image:
        h = hashlib.sha256(str(image.size).encode())
        h.update(image.convert("RGB").tobytes())
        return h.digest()


def localized(hit, size, preview, gt):
    assigned = []
    for side in ("a", "b"):
        l, t, r, b = hit["box_" + side]
        x = (l + r) * size[0] / (2 * preview[0])
        y = (t + b) * size[1] / (2 * preview[1])
        assigned.append(
            {
                i
                for i, (x1, y1, x2, y2) in enumerate(gt)
                if x1 <= x < x2 and y1 <= y < y2
            }
        )
    return any(i != j for i in assigned[0] for j in assigned[1])


def score(blob, gt, kind, mode):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        photo = root / "panel.png"
        photo.write_bytes(blob)
        out = root / "run"
        with contextlib.redirect_stdout(io.StringIO()):
            status = audit.run(
                argparse.Namespace(
                    inputs=[photo],
                    out=out,
                    max_assets=1,
                    mode=mode,
                    blot=kind == "Blot/Gel",
                    extract_only=False,
                )
            )
        report = json.loads((out / "report.json").read_text(encoding="utf8"))
    if status or report["coverage"]["prepared"] != 1:
        raise ValueError(report["warnings"])
    hits = [x for x in report["findings"] if x["kind"] in ("within", "band")]
    a = report["assets"][0]
    return {
        "detected": bool(hits),
        "located": any(localized(x, a["size"], a["preview_size"], gt) for x in hits),
        "band": any(x["kind"] == "band" for x in hits),
        "alerts": len(hits),
        "seam": any(x["kind"] == "seam" for x in report["findings"]),
    }


def bio(folder, dev):
    gt = json.loads(checked(folder / "idd_gt.json", IDD).read_bytes())
    categories = json.loads(checked(folder / "classification.json", CLS).read_bytes())
    expect = {
        f"biofors_images/{paper}/{key}": (paper, key)
        for paper in gt
        for key in gt[paper]
    }
    photos = dict(
        entries(checked(folder / "biofors_images.tar", BIO), expect.__contains__)
    )
    if len(photos) != 102 or expect.keys() != photos.keys():
        raise ValueError("Incomplete BioFors archive")
    with contextlib.redirect_stdout(io.StringIO()):
        rows = prepare(dev, 800)
    previous = {digest(dev / "train" / (r["case_id"] + ".png")) for r in rows}
    excluded = {
        expect[k][0] for k, v in photos.items() if digest(io.BytesIO(v)) in previous
    }
    result = {
        "source": "BioFors IDD",
        "papers": len(gt),
        "panels": len(photos),
        "excluded_papers": len(excluded),
    }
    for mode in ("enhanced", "detailed"):
        cases = []
        for name, (paper, key) in sorted(expect.items()):
            if paper in excluded:
                continue
            kind = categories[paper][key]
            item = score(photos[name], gt[paper][key], kind, mode)
            cases.append(dict(item, paper=paper, kind=kind))
        result[mode] = {}
        for cat in ["all", *sorted({x["kind"] for x in cases})]:
            sub = [x for x in cases if cat in ("all", x["kind"])]
            result[mode][cat] = {
                "panels": len(sub),
                "papers": len({x["paper"] for x in sub}),
                "papers_flagged": len({x["paper"] for x in sub if x["detected"]}),
                **{
                    k: sum(x[k] for x in sub)
                    for k in ("detected", "located", "band", "seam", "alerts")
                },
            }
    return result


def fixed_camera(path, dark=False):
    from mouse import dark_subject, foreground, reference

    end = 1000 if dark else 231
    start = 232 if dark else 32
    chosen = "dark" if dark else "background"

    checked(path, "9ce2fea1ea095f3b526574a19b96a95ccbf704465801d1ce59c594395581c66b")

    def wanted(name):
        if re.fullmatch("Ref/Validation_[0-9]+.png", name):
            return True
        m = re.fullmatch("(Ref|Seg)/Training_([0-9]+).png", name)
        return m and 1 <= int(m[2]) <= end

    samples = dict(entries(path, wanted))
    seen = {
        digest(io.BytesIO(blob))
        for k, blob in samples.items()
        if k.startswith("Ref/Validation_")
    }
    rows = []
    scores = {"single": [], chosen: []}
    counts = {"single": 0, chosen: 0}
    for i in range(1, end + 1):
        key = f"Training_{i}.png"
        data = samples["Ref/" + key]
        signature = digest(io.BytesIO(data))
        with Image.open(io.BytesIO(data)) as img:
            rgb = img.convert("RGB")
            rgb.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            gray = np.asarray(rgb.convert("L"))
        if dark and i < start:
            seen.add(signature)
            continue
        if i <= 31:
            rows.append(gray)
            seen.add(signature)
            if i == 31:
                bg = np.median(np.stack(rows), axis=0).astype("uint8")
            continue
        if signature in seen:
            continue
        seen.add(signature)
        with Image.open(io.BytesIO(samples["Seg/" + key])) as im:
            truth = np.array(im.resize(rgb.size, Image.Resampling.NEAREST)) > 0
            if truth.ndim == 3:
                truth = truth[:, :, :3].any(axis=2)
        for label, mask in (
            ("single", foreground(gray)),
            (chosen, dark_subject(gray) if dark else reference(gray, bg)),
        ):
            counts[label] += int(mask is not None)
            scores[label].append(
                float((mask & truth).sum() / (mask | truth).sum())
                if mask is not None
                else 0.0
            )
    amount = len(scores["single"])
    return {
        "source": f"KOMP Training {start}–{end}",
        "references": 0 if dark else 31,
        "frames": amount,
        "duplicates_excluded": end - start + 1 - amount,
        **{
            k: {
                "returned": counts[k],
                "abstain": amount - counts[k],
                "mean_iou_all": sum(v) / amount,
                "iou_at_least_half": sum(t >= 0.5 for t in v),
            }
            for k, v in scores.items()
        },
    }


def komp(path):
    from mouse import broad_foreground, foreground

    samples = dict(
        entries(path, lambda name: re.fullmatch(r"(Ref|Seg)/Validation_\d+\.png", name))
    )
    refs = sorted(key for key in samples if key.startswith("Ref/"))
    if len(refs) != 83 or len(samples) != 166:
        raise ValueError("Incomplete KOMP Validation set")
    result = {"source": "KOMP Validation", "frames": len(refs)}
    with path.open("rb") as stream:
        result["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    for label, method in [("previous", broad_foreground), ("refined", foreground)]:
        iou = []
        for key in refs:
            with Image.open(io.BytesIO(samples[key.replace("Ref/", "Seg/")])) as img:
                truth = np.asarray(img) > 0
                if truth.ndim == 3:
                    truth = truth[:, :, :3].any(axis=2)
            with Image.open(io.BytesIO(samples[key])) as img:
                rgb = img.convert("RGB")
                rgb.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
                mask = method(np.array(rgb.convert("L")))
            if mask is not None:
                if mask.shape != truth.shape:
                    mask = np.asarray(
                        Image.fromarray(mask).resize(
                            truth.shape[::-1], Image.Resampling.NEAREST
                        )
                    )
                iou.append(float((mask & truth).sum() / (mask | truth).sum()))
        result[label] = {
            "returned": len(iou),
            "abstain": len(refs) - len(iou),
            "mean_iou_when_returned": float(np.mean(iou)) if iou else None,
            "mean_iou_all": sum(iou) / len(refs),
            "iou_at_least_half": sum(v >= 0.5 for v in iou),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=["bio", "komp", "camera", "dark"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--dev", type=Path)
    a = parser.parse_args()
    if a.dataset == "bio" and not a.dev:
        parser.error("Supply --dev with the frozen copy-move cache")
    result = (
        bio(a.path, a.dev)
        if a.dataset == "bio"
        else komp(a.path)
        if a.dataset == "komp"
        else fixed_camera(a.path, a.dataset == "dark")
    )
    print(json.dumps({"version": audit.VERSION, **result}, indent=2, allow_nan=False))
