"""Geometry, displayed raster resources and line paths stay separate."""

import math
import re

import numpy as np
import panels
import pymupdf as fitz
from layout import _detect_figures_geometric, _page_is_scan


def box(rect):
    return [round(float(x), 2) for x in rect]


def snapshot(page, rect, path, dpi=180):
    zoom = min(dpi / 72.0, 2400 / max(rect.width, rect.height, 1))
    page.get_pixmap(
        matrix=fitz.Matrix(zoom, zoom), clip=rect, alpha=False, annots=False
    ).save(str(path))


def text_file(out, name, text):
    f = "pages/" + name + ".txt"
    (out / f).write_text(text, encoding="utf-8")
    return f


def polyline(draw):
    # Ignore axes, borders, bars, Beziers, repeating ticks and broken paths.
    items = draw["items"]
    if not (11 <= len(items) <= 10000 and draw.get("type") == "s"):
        return
    points = []
    for part in items:
        if part[0] != "l" or (points and points[-1] != part[1]):
            return
        if not points:
            points.append(part[1])
        points.append(part[2])
    a = np.array([list(p) for p in points], dtype=float)
    if not np.isfinite(a).all() or not (np.diff(a[:, 0]) > 0).all():
        return
    extent = np.ptp(a, axis=0)
    if extent[0] < 40 or extent[1] < 8:
        return
    norm = (a - a.min(axis=0)) / extent
    dy = np.diff(norm[:, 1])
    if int((dy[:-1] * dy[1:] < 0).sum()) < 4:
        return
    return a.round(4).tolist()


# Prefer complete numbered legends over short panel cross-references.
HEAD = re.compile(
    r"^(?:(?:extended data|supplementary)\s+)?fig(?:ure)?\.?\s*s?\d+\s*[.:|–—]\s*\S",
    re.IGNORECASE,
)


def repair_legends(doc, page, det):
    blocks = [
        (fitz.Rect(b[:4]), " ".join(b[4].split()))
        for b in page.get_text("blocks")
        if b[6] == 0 and HEAD.match(b[4].strip())
    ]
    for d in det:
        r = d["rect"]
        caption = d["caption"]
        if caption and not re.match(
            r"(?i)^(?:fig|supplementary fig|extended data fig)", caption
        ):
            continue
        if HEAD.match(caption):
            continue
        # A caption should be near the lower boundary, and span the same column.
        near = [
            (abs(b.y0 - r.y1), b, t)
            for b, t in blocks
            if -16 <= b.y0 - r.y1 <= 48
            and min(b.x1, r.x1) - max(b.x0, r.x0) > 0.4 * min(b.width, r.width)
        ]
        if near:
            _, b, t = min(near, key=lambda q: q[0])
            d["caption"] = t
            d["caption_method"] = "lower_edge"
            d["rect"] = (r | (b + (-3, -3, 3, 3))) & page.rect
        elif (
            not caption
            and r.y1 > page.rect.height * 0.78
            and page.number + 1 < len(doc)
            and sum(
                not q["caption"] and q["rect"].y1 > page.rect.height * 0.78 for q in det
            )
            == 1
        ):
            nxt = doc[page.number + 1]
            tops = [
                b
                for b in nxt.get_text("blocks")
                if b[6] == 0
                and b[1] < nxt.rect.height * 0.18
                and HEAD.match(b[4].strip())
            ]
            if len(tops) == 1:
                d["caption"] = " ".join(tops[0][4].split())
                d["caption_method"] = "next_page_candidate"
                d["caption_page"] = page.number + 2


def composite_assets(page, row, src, add):
    """A mixed display can be a better reference than its hidden PDF resources."""
    blocks = page.get_text("blocks")
    for reg in row["regions"]:
        if reg["kind"] != "figure":
            continue
        embedded = [x for x in row["placements"] if x.get("region") == reg["id"]]
        if len(embedded) < 2 and not any(x.get("mask_xref") for x in embedded):
            continue
        rect = fitz.Rect(reg["rect_pt"])
        for b in blocks:
            if b[6] != 0 or b[2] < rect.x0 or b[0] > rect.x1:
                continue
            if (
                HEAD.match(b[4].strip())
                and rect.y0 + rect.height * 0.55 < b[1] < rect.y1
            ):
                rect.y1 = b[1] - 1
            elif (
                0 <= rect.y0 - b[3] <= 18
                and b[1] > page.rect.height * 0.06
                and len(b[4]) < 90
                and b[2] - b[0] > 0.45 * rect.width
            ):
                rect.y0 = b[1]
        if rect.is_empty or min(rect.width, rect.height) < 30:
            continue
        zoom = min(2.5, 1700 / max(rect.width, rect.height))
        pix = page.get_pixmap(
            matrix=fitz.Matrix(zoom, zoom), clip=rect, alpha=False, annots=False
        )
        entry = {
            "page": row["id"],
            "region": reg["id"],
            "rect_pt": box(rect),
            "rendered": True,
            "layer": "composite",
            "contains": [q.get("asset") for q in embedded],
        }
        reg["composite"] = add(pix.tobytes("png"), "png", src, entry)


def pdf_source(path, src, out, report, add, warn, ocr=None):
    with fitz.open(str(path)) as doc:
        if doc.needs_pass or not doc.is_pdf:
            raise ValueError("加密或非 PDF 文件，無法讀取")
        src["total_pages"] = len(doc)
        by_xref = {}
        for i, page in enumerate(doc):
            label = f"{src['id']}-p{i + 1:03d}"
            row = {
                "source": src["id"],
                "page": i + 1,
                "id": label,
                "status": "pending",
                "regions": [],
                "placements": [],
                "skipped_small": 0,
            }
            report["pages"].append(row)
            try:
                if page.rotation:
                    row["rotation_original"] = page.rotation
                    page.set_rotation(
                        0
                    )  # in-memory only, PDF coordinates before rotation
                pr = page.rect
                if (
                    pr.is_empty
                    or max(pr.width, pr.height) > 4000
                    or not math.isfinite(pr.get_area())
                ):
                    raise ValueError("版面大小超出限制")
                row["size_pt"] = box(pr)
                row["text"] = text_file(out, label, page.get_text("text", sort=True))
                scan = _page_is_scan(page)
                det = [] if scan else _detect_figures_geometric(page, i)
                repair_legends(doc, page, det)
                row["status"] = "scan" if scan else "ok"
                for j, d in enumerate(det):
                    name = label + f"-f{j + 1:02d}"
                    clip = d["rect"]
                    f = "pages/" + name + ".png"
                    caption = d["caption"] or ""
                    kind = (
                        "table"
                        if re.match(
                            r"(?i)^(?:table|supplementary table|extended data table)",
                            caption,
                        )
                        else "figure"
                    )
                    snapshot(page, clip, out / f)
                    row["regions"].append(
                        {
                            "id": name,
                            "kind": kind,
                            "rect_pt": box(clip),
                            "image": f,
                            "caption": caption,
                            "caption_method": d.get("caption_method", "geometry"),
                            "caption_page": d.get("caption_page", i + 1),
                            "text": text_file(
                                out, name, page.get_text("text", clip=clip, sort=True)
                            ),
                        }
                    )

                def parent(rect, row=row):
                    scores = [
                        ((fitz.Rect(r["rect_pt"]) & rect).get_area(), r["id"])
                        for r in row["regions"]
                    ]
                    s, key = max(scores, default=(0, None))
                    return key if s > 0 else None

                for k, d in enumerate(page.get_drawings()):
                    coords = polyline(d)
                    if coords:
                        r = fitz.Rect(d["rect"])
                        report["traces"].append(
                            {
                                "id": label + f"-t{k}",
                                "page": label,
                                "region": parent(r),
                                "rect_pt": box(r),
                                "points_pt": coords,
                            }
                        )
                placements = page.get_image_info(xrefs=True)
                for k, info in enumerate(placements):
                    r = fitz.Rect(info["bbox"]) & pr
                    if r.is_empty:
                        continue
                    if (
                        min(info["width"], info["height"]) < 40
                        or min(r.width, r.height) < 10
                        or (
                            r.height < 60
                            and (r.y1 < pr.height * 0.075 or r.y0 > pr.height * 0.945)
                        )
                    ):
                        row["skipped_small"] += 1
                        continue
                    x = info.get("xref", 0)
                    obj = {
                        "page": label,
                        "region": parent(r),
                        "rect_pt": box(r),
                        "xref": x,
                        "transform": [round(n, 5) for n in info["transform"]],
                    }
                    row["placements"].append(obj)
                    if x and x in by_xref:
                        obj["asset"] = by_xref[x]
                        obj["repeated_resource"] = True
                        continue
                    if info["width"] * info["height"] > 40_000_000:
                        warn(label, "內嵌影像超過 4000 萬像素，略過")
                        continue
                    try:
                        if x:
                            data = doc.extract_image(x)
                            if not data:
                                raise ValueError("無法取得內嵌影像")
                            raw = data["image"]
                            ext = data["ext"]
                            obj["mask_xref"] = data.get("smask", 0)
                            if obj["mask_xref"]:
                                obj["mask_note"] = (
                                    "原始像素不含 PDF 透明遮罩，請核對頁面"
                                )
                        else:
                            raw = page.get_pixmap(
                                clip=r, dpi=180, alpha=False, annots=False
                            ).tobytes("png")
                            ext = "png"
                            obj["rendered"] = True
                        item = add(raw, ext, src, obj)
                        if item:
                            obj["asset"] = item
                            if x:
                                by_xref[x] = item
                    except Exception as e:  # noqa: BLE001 - Preserve all other inputs and report per-item failures.
                        warn(label, "讀取內嵌影像失敗 " + str(e))
                if report["settings"].get("target_only"):
                    composite_assets(page, row, src, add)
                if report["settings"].get("panels"):
                    panels.subdivide(page, row, src, add)
                row["preview"] = "pages/" + label + ".png"
                snapshot(page, pr, out / row["preview"], 105)
                if scan:
                    if ocr:
                        try:
                            text = panels.recognize(page, ocr)
                            if not text:
                                raise ValueError("No text recognized")
                            row["ocr_text"] = text_file(out, label + "-ocr", text)
                            warn(label, "OCR 文字僅供參考，請核對掃描原頁及所有數字")
                        except Exception as exc:  # noqa: BLE001 - OCR failure must preserve the page.
                            warn(label, "OCR 未完成 / OCR incomplete: " + str(exc))
                    else:
                        warn(label, "疑似掃描頁，保留頁面供人工檢視，未做 OCR")
                elif not det and (
                    row["placements"]
                    or any(t["page"] == label for t in report["traces"])
                ):
                    warn(label, "本頁有圖形但未定位完整圖說，請對照頁面")
            except Exception as e:  # noqa: BLE001 - Preserve all other inputs and report per-item failures.
                row["status"] = "error"
                warn(label, str(e))
        for p in report["pages"]:
            if p["source"] != src["id"]:
                continue
            for reg in p["regions"]:
                if reg["caption_method"] == "next_page_candidate":
                    warn(p["id"], "圖說可能位於下一頁，請人工確認圖號")
                elif not reg["caption"]:
                    warn(p["id"], "部分區塊未配對圖說，請人工確認")


def trace_pairs(traces, against=None, coverage=None):
    # Same number of points, same x progression and detailed y shape, up to
    # translation and independent positive scales. Compare geometry, not data.
    from collections import defaultdict

    groups = defaultdict(list)
    for t in traces:
        a = np.asarray(t["points_pt"])
        n = (a - a.min(axis=0)) / np.ptp(a, axis=0)
        reverse = n[::-1].copy()
        reverse[:, 0] = 1 - reverse[:, 0]
        for other, b in groups[len(a)]:
            if against is not None:
                if not other["page"].startswith("D001-") or t["page"].startswith(
                    "D001-"
                ):
                    continue
                bucket = against.setdefault(
                    t["page"].split("-")[0], {"images": 0, "local": 0, "traces": 0}
                )
                bucket["traces"] += 1
            if coverage is not None:
                coverage["trace_pairs"] += 1
            dev = float(np.max(np.abs(n - b)))
            backwards = float(np.max(np.abs(reverse - b)))
            if min(dev, backwards) <= 0.002:
                yield {
                    "kind": "trace",
                    "a": other["id"],
                    "b": t["id"],
                    "points": len(a),
                    "direction": "reverse_x" if backwards < dev else "same_x",
                    "max_delta": round(min(dev, backwards), 7),
                }
        groups[len(a)].append((t, n))
