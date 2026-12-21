"""Evaluate isolated single-image screens against a fixed copy-move sample."""

import argparse
import contextlib
import io
import json
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

import numpy as np

from .corpus import REVISION, SIZE, prepare

SCRIPTS = (
    Path(__file__).resolve().parents[1]
    / "plugins/figure-audit/skills/screen-figures/scripts"
)
sys.path.insert(0, str(SCRIPTS))
import audit


def summarize(cases):
    def rate(x, total):
        return x / total if total else None

    pos = sum(c["positive"] for c in cases)
    neg = len(cases) - pos
    tp = sum(c["positive"] and c["detected"] for c in cases)
    fp = sum(not c["positive"] and c["detected"] for c in cases)
    return {
        "n": len(cases),
        "positives": pos,
        "negatives": neg,
        "eligible": sum(c["eligible"] for c in cases),
        "eligible_positives": sum(c["eligible"] and c["positive"] for c in cases),
        "tp": tp,
        "fp": fp,
        "fn": pos - tp,
        "tn": neg - fp,
        "recall": rate(tp, pos),
        "fnr": rate(pos - tp, pos),
        "fpr": rate(fp, neg),
        "specificity": rate(neg - fp, neg),
        "precision": rate(tp, tp + fp),
        "f1": rate(2 * tp, pos + tp + fp),
        "localized": sum(c["localized"] for c in cases),
    }


def overlaps(annotation, shape, preview, boxes):
    """Best same-instance min(box coverage), using half-open preview coordinates."""
    h, w = shape
    pw, ph = preview
    regions = []
    for x, y, right, bottom in boxes:
        if not (0 <= x < right <= pw and 0 <= y < bottom <= ph):
            raise ValueError("Out-of-image box")
        regions.append(
            np.s_[
                y * h // ph : (bottom * h + ph - 1) // ph,
                x * w // pw : (right * w + pw - 1) // pw,
            ]
        )
    best = 0.0
    for event in annotation.split(";"):
        mask = np.zeros(h * w, dtype=bool)
        runs = json.loads(event)
        if not runs or len(runs) % 2:
            raise ValueError("Invalid annotation")
        end = 0
        for start, size in zip(runs[::2], runs[1::2]):
            if start <= end or size <= 0 or start - 1 + size > h * w:
                raise ValueError("Invalid run")
            end = start - 1 + size
            mask[start - 1 : end] = True
        image = mask.reshape((h, w), order="F")
        best = max(best, min(float(image[r].mean()) for r in regions))
    return best


def area_group(annotation, shape):
    """Count each annotated pixel once across all events."""
    total = shape[0] * shape[1]
    mask = np.zeros(total, dtype=bool)
    for event in annotation.split(";"):
        runs = json.loads(event)
        if not runs or len(runs) % 2:
            raise ValueError("Invalid annotation")
        end = 0
        for start, size in zip(runs[::2], runs[1::2]):
            if start <= end or size <= 0 or start - 1 + size > total:
                raise ValueError("Invalid run")
            end = start - 1 + size
            mask[start - 1 : end] = True
    amount = int(mask.sum()) * 100
    return "lt5" if amount < 5 * total else "5to20" if amount < 20 * total else "ge20"


def score(path, row, baseline=False, mode="classic", model=None):
    """Do not expose labels to the detector or pool other cases in its report."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report"
        args = argparse.Namespace(
            inputs=[path],
            out=out,
            no_within_mirror=baseline,
            mode=mode,
            xfeat_dir=model,
            max_assets=1,
            extract_only=False,
            blot=False,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            status = audit.run(args)
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    if status or report["coverage"]["prepared"] != 1:
        raise ValueError(f"Incomplete case {path.name}: {report['warnings']}")
    (asset,) = report["assets"]
    shape = json.loads(row["shape"])
    if asset["size"][::-1] != shape:
        raise ValueError(f"Label size mismatch for {path.name}")
    found = report["findings"]
    if any(f["kind"] != "within" for f in found) or (
        len(found) > 1 and mode != "detailed"
    ):
        raise ValueError("Unexpected single-image prediction")
    positive = row["annotation"] != "authentic"
    category = ("tp" if positive else "fp") if found else ("fn" if positive else "tn")
    boxes = [found[0]["box_a"], found[0]["box_b"]] if found else []
    overlap = None
    if positive and found:
        overlap = max(
            overlaps(
                row["annotation"],
                shape,
                asset["preview_size"],
                [f["box_a"], f["box_b"]],
            )
            for f in found
        )
    return {
        "case_id": row["case_id"],
        "area_group": area_group(row["annotation"], shape) if positive else None,
        "method": found[0].get("method", "sift") if found else None,
        "sift_eligible": bool(report["coverage"]["sift_eligible"]),
        "native_checked": bool(report["coverage"]["native_checked"]),
        "xfeat_checked": bool(report["coverage"]["xfeat_checked"]),
        "sha256": asset["sha256"],
        "positive": positive,
        "detected": bool(found),
        "eligible": bool(report["coverage"]["within_eligible"]),
        "category": category,
        "preview": asset["preview_size"],
        "boxes": boxes,
        "all_boxes": [[f["box_a"], f["box_b"]] for f in found],
        "joint_coverage": overlap,
        "localized": overlap is not None and overlap >= 0.5,
        "environment": report["environment"],
        "settings": report["settings"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--per-class", type=int, default=SIZE)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Disable the new within-image mirror pass",
    )
    parser.add_argument(
        "--mode", choices=["classic", "enhanced", "detailed"], default="classic"
    )
    parser.add_argument("--xfeat-dir", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=2)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.baseline and (args.mode != "classic" or args.xfeat_dir):
        parser.error("--baseline is the pre-v0.3 check, not the v0.3 reference")
    rows = prepare(args.cache, args.per_class, offset=args.offset)
    paths = [args.cache / "train" / (row["case_id"] + ".png") for row in rows]
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    cases = []
    started = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for case in pool.map(
            partial(
                score, baseline=args.baseline, mode=args.mode, model=args.xfeat_dir
            ),
            paths,
            rows,
        ):
            environment = case.pop("environment")
            settings = case.pop("settings")
            cases.append(case)
            if len(cases) % 20 == 0:
                print(f"Screened {len(cases)}/{len(rows)}", flush=True)
    result = {
        "version": audit.VERSION,
        "source": "Emulated-Inc/copymove",
        "revision": REVISION,
        "split": "train",
        "offset_per_class": args.offset,
        "baseline": args.baseline,
        "ranking": "sha256(figure-audit-v1/<case_id>)",
        "environment": environment,
        "settings": settings,
        "box_min_coverage": 0.5,
        "summary": summarize(cases),
        "positive_regions": {
            k: summarize([c for c in cases if c["area_group"] == k])
            for k in ("lt5", "5to20", "ge20")
        },
        "checked": {
            k: sum(c[k] for c in cases)
            for k in ("sift_eligible", "native_checked", "xfeat_checked")
        },
        "hits": {
            group: dict(Counter(c["method"] for c in cases if c["category"] == group))
            for group in ("tp", "fp")
        },
        "jobs": args.jobs,
        "alerts": sum(len(row["all_boxes"]) for row in cases),
        "seconds": round(time.monotonic() - started, 2),
    }
    for name, data in [("cases", cases), ("summary", result)]:
        (args.out / f"{name}.json").write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
