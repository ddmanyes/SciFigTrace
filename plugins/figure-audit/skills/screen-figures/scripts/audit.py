# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26,<3", "Pillow>=10.3,<13", "opencv-python-headless>=4.10,<6", "PyMuPDF>=1.24.10,<1.29"]
# ///
"""Local-only scientific figure screening. No calls to services or language models."""

import argparse
import hashlib
import io
import itertools
import json
import os
import platform
import re
import sys
import warnings
from pathlib import Path

import cross_geometry
import cross_review
import cv2
import deep
import detail
import mouse
import numpy
import panels
import PIL
import pymupdf
import review
from match import screen
from pdf_parts import pdf_source, trace_pairs
from PIL import Image
from render import html_report

VERSION = "1.3.0"
EXT = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".bmp", ".webp", ".pdf"}
MAX_FINDINGS = 500
MAX_TRACES = 500


def digest(data):
    return hashlib.sha256(data).hexdigest()


def gather(paths):
    seen = set()
    for p in paths:
        if not p.exists():
            raise ValueError(f"找不到 {p}")
        if p.is_dir():
            listed = sorted(
                x
                for x in p.rglob("*")
                if x.is_file()
                and not x.is_symlink()
                and x.suffix.lower() in EXT
                and not any(k.startswith(".") for k in x.relative_to(p).parts)
            )
        elif p.is_file() and p.suffix.lower() in EXT:
            listed = [p]
        else:
            raise ValueError(f"不支援的輸入 {p}")
        for f in listed:
            k = f.resolve()
            if k not in seen:
                seen.add(k)
                yield k


def run(args):
    geometry = getattr(args, "cross_geometry", None)
    focus = getattr(args, "cross_focus", None)
    review_mode = getattr(args, "cross_review", None)
    geometry = cross_review.tier(review_mode, geometry, focus)
    if geometry and (geometry not in cross_geometry.MODES or args.extract_only):
        raise ValueError("--cross-geometry requires comparison and a valid tier")
    if focus and (not geometry or focus not in ("blot", "microscopy", "scatter")):
        raise ValueError("--cross-focus requires --cross-geometry and a valid type")
    if getattr(args, "cross_detail", False) and args.extract_only:
        raise ValueError("--cross-detail requires comparison")
    ocr = panels.ocr_settings(args)
    paths = list(gather(args.inputs))
    if not paths:
        raise ValueError("無支援的圖片或 PDF")
    refs = getattr(args, "mouse_background", None)
    dark = getattr(args, "mouse_dark", False)
    if dark and (not args.mouse or refs):
        raise ValueError("--mouse-dark requires --mouse without --mouse-background")
    background = None
    if refs:
        if not args.mouse or not refs.exists():
            raise ValueError(
                "--mouse-background needs --mouse and a local image or folder"
            )
        refs = list(gather([refs]))
        if not 1 <= len(refs) <= 31 or any(
            f.suffix.lower() == ".pdf" or f in paths for f in refs
        ):
            raise ValueError("Use 1–31 separate reference frames outside the input")
        background = mouse.load_background(refs)
    out = args.out.resolve()
    if out.exists():
        raise ValueError("輸出位置已存在，請指定新的目錄")
    if any(p.is_dir() and p.resolve() in out.parents for p in args.inputs):
        raise ValueError("請將報告放在輸入資料夾之外，以免下次重複讀入")
    model = getattr(args, "xfeat_dir", None)
    if model:
        if args.extract_only:
            raise ValueError("拆圖模式無需 XFeat")
        deep.load(model)
    index = getattr(args, "index_dir", None)
    if index is not None:
        index = index.resolve()
        if (
            args.extract_only
            or index == out
            or out in index.parents
            or any(
                p.is_dir() and (index == p.resolve() or p.resolve() in index.parents)
                for p in args.inputs
            )
        ):
            raise ValueError(
                "請使用輸入與報告資料夾以外的獨立索引目錄，拆圖模式不需要索引。"
            )
        index.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.mkdir(parents=True, mode=0o700)
    for name in ("pages", "originals", "preview"):
        (out / name).mkdir()
    report = {
        "schema": "figure-audit/1",
        "version": VERSION,
        "environment": {
            "python": platform.python_version(),
            "numpy": numpy.__version__,
            "opencv": cv2.__version__,
            "pillow": PIL.__version__,
            "pymupdf": pymupdf.VersionBind,
            "geometry": "bundled geom-9",
            "whole": "ReproImage 0.1.0",
            "seam": "Audit Science 6d42d38",
        },
        "settings": {
            "panels": getattr(args, "panels", False),
            "ocr_language": ocr[1] if ocr else None,
            "extract_only": args.extract_only,
            "cross_detail": bool(geometry or getattr(args, "cross_detail", False)),
            "cross_geometry": geometry,
            "cross_focus": focus,
            "cross_review": review_mode,
            "target_only": getattr(args, "target_only", False),
            "blot": args.blot,
            "mouse_dark": dark,
            "mouse": getattr(args, "mouse", False),
            "mode": getattr(args, "mode", "classic"),
            "xfeat": deep.REVISION if model else None,
            "within_mirror": not (
                args.extract_only
                or getattr(args, "target_only", False)
                or getattr(args, "no_within_mirror", False)
            ),
            "max_assets": args.max_assets,
            "thresholds": {
                "hash_max_distance": 10,
                "sift_ratio": 0.72,
                "min_unique": 9,
                "min_share": 0.22,
                "min_hull_area": 550,
                "min_correlation": 0.84,
                "trace_max_delta": 0.002,
            },
            "max_trace_paths": MAX_TRACES,
            "max_findings": MAX_FINDINGS,
            "matching_limit": detail.LIMIT
            if getattr(args, "mode", "classic") == "detailed"
            else 1,
            "preview_edge": 1200,
        },
        "sources": [],
        "pages": [],
        "assets": [],
        "traces": [],
        "findings": [],
        "warnings": [],
        "coverage": {"trace_pairs": 0},
    }
    if refs:
        report["settings"]["reference_sha256"] = [
            digest(path.read_bytes()) for path in refs
        ]
    assets = report["assets"]

    def warn(key, reason):
        w = {"id": key, "reason": reason}
        if w not in report["warnings"]:
            report["warnings"].append(w)

    def emit(row):
        if len(report["findings"]) >= MAX_FINDINGS:
            warn("report", "候選超過 500 筆，僅列前 500 筆。請縮小範圍複查")
        else:
            report["findings"].append(row)

    def add(data, ext, src, placement=None):
        if len(assets) >= args.max_assets:
            warn(src["id"], "超過影像上限，請分批執行或指定 --max-assets")
            return
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 40_000_000:
                raise ValueError("超過 4000 萬像素，請使用分區檔")
            if getattr(im, "n_frames", 1) > 1:
                warn(src["id"], "多頁或多影格影像僅檢查第一幀")
            im.load()
            key = f"I{len(assets) + 1:03d}"
            ext = ext.lower() if re.fullmatch("[a-zA-Z0-9]{1,8}", ext) else "bin"
            raw = "originals/" + key + "." + ext
            prev = "preview/" + key + ".png"
            (out / raw).write_bytes(data)
            px = im.convert("RGBA") if im.mode in ("P", "PA") else im
            h = hashlib.sha256(str((px.size, px.mode)).encode())
            h.update(px.tobytes())
            levels = None
            if im.mode.startswith("I;16") or im.mode in ("I", "F"):
                plane = numpy.array(im, dtype="float64")
                if not numpy.isfinite(plane).all():
                    raise ValueError("高位深圖中含非有限值")
                low, high = float(plane.min()), float(plane.max())
                levels = [low, high]
                gray = (
                    (plane - low) * (255.0 / (high - low))
                    if high > low
                    else numpy.zeros_like(plane)
                )
                rgb = Image.fromarray(
                    numpy.rint(gray).clip(0, 255).astype("uint8")
                ).convert("RGB")
            else:
                rgb = im.convert("RGB")
                if getattr(im, "tag_v2", {}).get(258, (8,))[0] > 8:
                    warn(src["id"], "高位深彩色 TIFF 可能經解碼器降位，請核對原檔")
                    h.update(data)
            rgb.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            rgb.save(out / prev)
            a = {
                "id": key,
                "source": src["id"],
                "sha256": digest(data),
                "pixel_digest": h.hexdigest(),
                "size": list(im.size),
                "mode": im.mode,
                "preview_minmax": levels,
                "preview_size": list(rgb.size),
                "raw": raw,
                "preview": prev,
            }
            if placement:
                a.update(placement)
            assets.append(a)
            return key

    for i, path in enumerate(paths):
        key = f"D{i + 1:03d}"
        src = {"id": key, "file": path.name, "input_order": i + 1}
        report["sources"].append(src)
        try:
            if path.stat().st_size > 512 * 1024**2:
                raise ValueError("超過單檔 512 MiB 限制")
            with path.open("rb") as f:
                src["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
            if path.suffix.lower() == ".pdf":
                pdf_source(path, src, out, report, add, warn, ocr)
            else:
                add(path.read_bytes(), path.suffix[1:], src)
        except Exception as e:  # noqa: BLE001 - Preserve all other inputs and report per-item failures.
            warn(key, str(e))
    if not args.extract_only:
        finish_review = screen(
            out, report, args.blot, emit, warn, model=model, index=index
        )
        if len(report["traces"]) > MAX_TRACES:
            warn("trace", "折線已超過 500 條，只比對前 500 條")
        for row in itertools.islice(
            trace_pairs(
                report["traces"][:MAX_TRACES],
                report["coverage"].get("against"),
                report["coverage"],
            ),
            MAX_FINDINGS + 1,
        ):
            emit(row)
        if finish_review:
            finish_review()
        if report["settings"]["mouse"]:
            mouse.annotate(out, report, background, warn)
        if not assets and not report["traces"]:
            warn("coverage", "沒有可自動比對的影像或折線，請人工閱讀表格和頁面")
        if args.blot and not any(a.get("seam_checked") for a in assets):
            warn("blot", "沒有適合接縫分析的獨立原圖")
    report["coverage"].update(
        panels=sum(len(p.get("panels", [])) for p in report["pages"]),
        ocr_pages=sum(bool(p.get("ocr_text")) for p in report["pages"]),
        truncated_assets=sum(
            bool(a.get("detail_truncated") or a.get("band_truncated")) for a in assets
        ),
        sources=len(paths),
        pages=len(report["pages"]),
        regions=sum(len(p["regions"]) for p in report["pages"]),
        small_skipped=sum(p["skipped_small"] for p in report["pages"]),
        reused_placements=sum(
            bool(v.get("repeated_resource"))
            for p in report["pages"]
            for v in p["placements"]
        ),
        assets=len(assets),
        traces=len(report["traces"]),
        candidates=len(report["findings"]),
        seam_checked=sum(bool(a.get("seam_checked")) for a in assets),
    )
    c = report["coverage"]
    unchecked = []
    for asset in assets:
        within = not report["settings"]["target_only"] and any(
            asset.get(key)
            for key in (
                "features",
                "patch_checked",
                "detail_checked",
                "native_checked",
                "xfeat_checked",
            )
        )
        asset["within_eligible"] = within
        if not (asset.get("whole_pairs") or within or asset.get("seam_checked")):
            unchecked.append(asset["id"])
    c["unchecked_images"] = unchecked
    if args.extract_only:
        c["scope"] = "extraction_only"
    elif len(unchecked) == len(assets) and not c["trace_pairs"]:
        c["scope"] = "no_comparisons"
    elif (
        report["warnings"]
        or unchecked
        or c["truncated_assets"]
        or c["small_skipped"]
        or c.get("texture_ineligible")
        or c.get("geometry_ineligible")
        or c.get("focus_ineligible")
        or c.get("review_ineligible")
        or c.get("review_western_ineligible")
    ):
        c["scope"] = "limited"
    else:
        c["scope"] = "screened"
    report["status"] = (
        "review_coverage"
        if report["warnings"]
        else ("extracted" if args.extract_only else "screened")
    )
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    (out / "index.html").write_text(html_report(report), encoding="utf-8")
    (out / "index.en.html").write_text(
        html_report(report, english=True), encoding="utf8"
    )
    review.worksheet(out, report)
    checksum = review.seal(out)
    print(
        json.dumps(
            {
                "manifest_sha256": checksum,
                "status": report["status"],
                "coverage": report["coverage"],
                "warnings": len(report["warnings"]),
                "report": str(out / "index.html"),
            },
            ensure_ascii=False,
        )
    )
    return 2 if report["warnings"] else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--panels", action="store_true", help="Split PDF rasters on white gutters"
    )
    p.add_argument(
        "--ocr-dir", type=Path, help="Local Tesseract tessdata folder for scanned pages"
    )
    p.add_argument("--ocr-lang", help="e.g. eng or eng+chi_tra")
    p.add_argument(
        "--cross-detail",
        action="store_true",
        help="Check remaining pairs for same-scale overlapping texture",
    )
    cross_geometry.options(p)
    p.add_argument("--version", action="version", version=VERSION)
    p.add_argument(
        "--mode", choices=("classic", "enhanced", "detailed"), default="classic"
    )
    p.add_argument(
        "--xfeat-dir",
        type=Path,
        help="Use local pinned XFeat ONNX files for an extra pass",
    )
    p.add_argument("--index-dir", type=Path, help="Optional private local SIFT index")
    p.add_argument("inputs", type=Path, nargs="+")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument(
        "--max-assets", type=int, default=80, choices=range(1, 301), metavar="1..300"
    )
    p.add_argument(
        "--mouse-background",
        type=Path,
        help="A separate local frame or 1–31 frames from the same fixed camera",
    )
    p.add_argument(
        "--mouse-dark",
        action="store_true",
        help="Single dark subject against lighter background",
    )
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--mouse", action="store_true", help="Add tentative foreground/background hints"
    )
    mode.add_argument("--extract-only", action="store_true")
    mode.add_argument(
        "--blot",
        action="store_true",
        help="Check vertical seams and repeated bands on standalone blot images.",
    )
    args = p.parse_args()
    os.umask(0o077)
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    try:
        return run(args)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
