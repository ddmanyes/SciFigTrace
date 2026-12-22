# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy>=1.26,<3", "Pillow>=10.3,<13", "opencv-python-headless>=4.10,<6", "PyMuPDF>=1.24.10,<1.29"]
# ///
"""Compare a target only against dated, linked, publicly available prior papers."""

import argparse
import hashlib
import json
import os
import re
import sys
import warnings
from html import escape as esc
from pathlib import Path
from xml.etree.ElementTree import ParseError

import audit
import cross_geometry
import cross_review
import reader
from discover import arguments, collect
from PIL import Image
from public_records import LookupFailure
from render import HEAD

STATES = {
    "possible_self": "本機首頁出現相同 DOI，暫排除並請核對",
    "same_pdf": "排除相同檔案",
    "no_open_pmc_pdf": "未列為可取得的開放 PDF",
    "self": "同篇文獻",
    "date_excluded": "日期不符或缺失",
    "no_linked_affiliation": "作者與單位未同時確認",
    "duplicate": "重複紀錄",
    "eligible": "符合下載條件",
    "unavailable": "無法驗證或下載",
    "limit_excluded": "超出本次下載數量",
    "downloaded": "已取得，未形成可比對項目",
    "compared": "已比對",
    "cache_error": "本機檔案無法驗證",
}


def checked_path(parent, x, target=None):
    if x.get("local") and target:
        p = target.resolve()
    else:
        key = x.get("version_key", "")
        if not re.fullmatch(r"PMC[0-9]+\.[0-9]+", key):
            raise ValueError("無法核對版本或缺少原始 --target")
        base = (parent / "papers").resolve()
        p = (base / (key + ".pdf")).resolve()
        if p.parent != base or base.parent != parent.resolve():
            raise ValueError("PDF 路徑與紀錄不符")
    with p.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != x["sha256"]:
            raise ValueError("PDF 與先前下載不同，請重新取得")
    return p


def summary_html(r):
    head = HEAD.split("<main>")[0].replace("影像核對報告", "既往文獻比對")
    s = r["summary"]
    sc = r["scope"]
    target = r["target"]
    html = [
        head,
        '<main><nav><b class="brand">SciFigTrace　/　先前發表</b><a href="index.en.html">English</a><a href="history.json">檢索與證據紀錄</a></nav>',
        "<header><small>文獻來源　Europe PMC　·　PubMed Central</small><h1>既往文獻圖像比對</h1>",
        "<b>"
        + esc(target.get("title") or "本機稿件")
        + "</b><br>"
        + esc(target.get("doi", ""))
        + "</header>",
        "<p>單位關鍵詞　"
        + esc(" / ".join(sc["units"]))
        + "<br>作者條件　"
        + esc(sc["orcid"] or sc["author"] or "單位內任一作者")
        + "<br>出版範圍　"
        + esc(sc["from"])
        + " 起，早於 "
        + esc(sc["before"])
        + "</p>",
    ]
    if sc["selection"] != "specified":
        html.append(
            "<aside>單位由公開署名的第一個機構欄位推定，請核對後再採用。</aside>"
        )
    html.append("<section>")
    for key, title in [
        ("hits", "資料庫命中"),
        ("fetched", "取回紀錄"),
        ("eligible", "可嘗試取得"),
        ("downloaded", "取得既往全文"),
        ("compared", "實際比較篇數"),
        ("image_pairs", "整圖對數"),
        ("local_pairs", "局部對數"),
        ("trace_pairs", "折線對數"),
        ("candidates", "核對項目"),
    ]:
        html.append(f"<div><b>{s[key]}</b>{title}</div>")
    if "review_type" in s:
        for field, title in (
            ("review_pairs", "追加複核對數"),
            ("review_hits", "新增警示"),
            ("review_refined", "既有警示補定位"),
            ("review_over_limit", "超過複核上限"),
            ("review_ineligible", "複核條件不足"),
            ("review_failed", "複核失敗"),
            ("review_extra_pairs", "最後補查"),
            ("review_extra_hits", "最後補查新增"),
            ("review_extra_candidates", "細紋不足，未列警示"),
            ("review_extra_masked", "遮罩後排除"),
            ("review_extra_failed", "最後補查失敗"),
            ("review_extra_ineligible", "最後補查尺寸排除"),
            ("review_extra_over_limit", "最後補查超額"),
            ("review_extra_limit", "最後補查上限"),
            ("review_lane_pairs", "泳道補查"),
            ("review_lane_hits", "泳道補查新增"),
            ("review_lane_rejected", "排除過寬結果"),
            ("review_lane_failed", "泳道補查失敗"),
            ("review_reverse_pairs", "交換輸入複核"),
            ("review_reverse_hits", "交換輸入新增"),
            ("review_reverse_failed", "交換輸入失敗"),
            ("review_western_pairs", "Western blot 專項"),
            ("review_western_hits", "Western blot 新增警示"),
            ("review_western_ineligible", "Western blot 尺寸不足"),
        ):
            if field in s:
                html.append(f"<div><b>{s[field]}</b>{title}</div>")
    html.append(
        "</section><p>逐篇只與目標文獻比較。局部檢查是整圖對數的子集。授權、索引、署名拼法與日期可能限制涵蓋範圍。共同署名無法確認同一實驗室或同一批樣本。</p>"
    )
    for text in r["notices"]:
        html.append("<aside>" + esc(text) + "</aside>")
    if r.get("detail"):
        html.append(
            '<article><a href="review/index.html">開啟圖像、頁碼與核對框</a>　<a href="review/report.json">逐對機器紀錄</a></article>'
        )
    html.append("<h2>逐篇處理紀錄</h2>")
    for x in r["records"]:
        counts = x.get("pairs", {})
        note = STATES.get(x["state"], x["state"])
        doi = esc(x.get("doi") or x.get("pmcid") or "")
        html.append(
            f"<article><mark>{esc(note)}</mark>　{esc(x.get('source_id', ''))}　{esc(x.get('date', ''))}<h3>{esc(x.get('title', ''))}</h3>{doi} · {esc(x.get('license') or '未取得授權資訊')}"
        )
        if x.get("affiliation_evidence"):
            a = x["affiliation_evidence"][0]
            html.append(
                '<p class="sub">'
                + esc(a["name"])
                + " · "
                + esc(a["affiliation"])
                + "</p>"
            )
        if counts:
            html.append(
                f"<p>整圖 {counts['images']} 對 · 局部 {counts['local']} 對 · 折線 {counts['traces']} 對 · 核對項目 {x['findings']} 筆</p>"
            )
        if x.get("reason"):
            html.append("<p>" + esc(x["reason"]) + "</p>")
        html.append("</article>")
    return "".join(html) + "</main></html>"


def review(
    d,
    folder,
    out,
    target=None,
    index_dir=None,
    cross_detail=False,
    cross_geometry=None,
    cross_focus=None,
    cross_review=None,
):
    # Only process records verified at fetch time. Recheck each file at replay.
    if d.get("schema") != "figure-audit-search/1" or d.get("state") not in (
        "complete",
        "search_only",
    ):
        raise ValueError("檢索尚未完成，請查看 search.json")
    import copy

    r = copy.deepcopy(d)
    for rec in r["records"]:
        for link in rec.get("affiliation_evidence", []):
            link["affiliation"] = re.sub(r"\S+@\S+", "", link["affiliation"]).strip()
    r.update(schema="figure-audit-history/1", notices=[], version=audit.VERSION)
    records = r["records"]
    notices = r["notices"]
    summary = {
        "hits": d["total_hits"],
        "fetched": len(records),
        "eligible": sum(
            x["state"]
            in {"downloaded", "same_pdf", "eligible", "limit_excluded", "unavailable"}
            for x in records
        ),
        "downloaded": sum(x["state"] in {"downloaded", "same_pdf"} for x in records),
        "compared": 0,
        "image_pairs": 0,
        "local_pairs": 0,
        "trace_pairs": 0,
        "candidates": 0,
    }
    r["summary"] = summary
    if any(x["state"] == "possible_self" for x in records):
        notices.append("本機首頁出現先前論文的 DOI，已保守排除，請核對是否為引用。")
    if d["truncated"]:
        notices.append("檢索僅涵蓋部分紀錄。下載順序依已取回資料的出版日由新到舊。")
    if d["scope"]["selection"] != "specified":
        notices.append(
            "推定機構可能有不同署名或歷史名稱，建議核對公開隸屬關係並指定別名。"
        )
    if not d["scope"]["orcid"] and not d["scope"]["author"]:
        notices.append("僅依單位搜尋，不能解讀為同一研究團隊。")
    if any(x["state"] == "limit_excluded" for x in records):
        notices.append("本次限制下載篇數，仍有符合條件的文章未取得。")
    if any(x["state"] == "unavailable" for x in records):
        notices.append("部分候選無法驗證或下載，詳見逐篇紀錄。")
    if d["state"] == "search_only":
        notices.append("本次只查書目，尚未比對圖片。")
    else:
        paths = [checked_path(folder, d["target"], target)]
        sources = {}
        for rec in records:
            if rec["state"] != "downloaded":
                continue
            try:
                p = checked_path(folder, rec)
                if p in paths or rec["sha256"] == d["target"]["sha256"]:
                    rec["state"] = "same_pdf"
                    continue
                paths.append(p)
                k = f"D{len(paths):03d}"
                rec["source_id"] = k
                sources[k] = rec
            except (OSError, ValueError) as exc:
                rec.update(state="cache_error", reason=str(exc))
                notices.append("檔案未能重新驗證 " + rec["pmcid"])
        if sources:
            detail = out / "review"
            cfg = argparse.Namespace(
                out=detail,
                inputs=paths,
                max_assets=300,
                blot=False,
                extract_only=False,
                target_only=True,
                cross_detail=cross_detail,
                cross_geometry=cross_geometry,
                cross_focus=cross_focus,
                cross_review=cross_review,
                index_dir=index_dir,
            )
            audit.run(cfg)
            result = json.loads((detail / "report.json").read_text(encoding="utf8"))
            r["detail"] = "review/report.json"
            if cross_geometry or cross_review:
                summary.update(
                    {
                        k: v
                        for k, v in result["coverage"].items()
                        if k.startswith(("geometry_", "focus_", "review_"))
                    }
                )
            if cross_detail or cross_geometry or cross_review:
                summary["texture_pairs"] = result["coverage"]["texture_pairs"]
            if result["warnings"]:
                notices.append(
                    f"拆圖與涵蓋範圍有 {len(result['warnings'])} 項提醒，請開啟詳細報告。"
                )
            m = {a["id"]: a["source"] for a in result["assets"]}
            m.update({t["id"]: t["page"].split("-")[0] for t in result["traces"]})
            for k, metrics in result["coverage"]["against"].items():
                if not metrics["images"] and not metrics["traces"]:
                    continue
                x = sources[k]
                x.update(state="compared", pairs=metrics, findings=0)
                summary["compared"] += 1
                for a, b in [
                    ("image_pairs", "images"),
                    ("local_pairs", "local"),
                    ("trace_pairs", "traces"),
                ]:
                    summary[a] += metrics[b]
            for hit in result["findings"]:
                if m[hit["a"]] != "D001" or m[hit["b"]] not in sources:
                    raise ValueError("跨文獻範圍核對失敗")
                sources[m[hit["b"]]]["findings"] += 1
                summary["candidates"] += 1
        if not summary["compared"]:
            notices.append("沒有形成可比對的文獻對，無法判斷圖像重複。")
        elif summary["compared"] < summary["downloaded"]:
            notices.append("部分已取得的論文沒有可與目標配對的圖像或折線。")
    (out / "history.json").write_text(
        json.dumps(r, ensure_ascii=False, indent=2), encoding="utf8"
    )
    (out / "index.html").write_text(summary_html(r), encoding="utf8")
    (out / "index.en.html").write_text(reader.history(r, HEAD), encoding="utf8")
    print(
        json.dumps(
            {"summary": summary, "notices": notices, "index": str(out / "index.html")},
            ensure_ascii=False,
        )
    )
    return 2 if notices and d["state"] != "search_only" else 0


def main():
    p = arguments()
    p.description = __doc__
    p.add_argument(
        "--replay", type=Path, help="Run offline using a completed result folder"
    )
    p.add_argument("--index-dir", type=Path, help="Optional private local SIFT index")
    p.add_argument(
        "--cross-detail",
        action="store_true",
        help="Sample unmatched pairs for same-scale texture overlap",
    )
    cross_geometry.options(p)
    a = p.parse_args()
    a.cross_geometry = cross_review.tier(
        a.cross_review, a.cross_geometry, a.cross_focus
    )
    if a.cross_focus and not a.cross_geometry:
        raise ValueError("--cross-focus requires --cross-geometry")
    if a.search_only and a.cross_geometry:
        raise ValueError("--cross-geometry requires comparison")
    if a.search_only and a.cross_detail:
        raise ValueError("--cross-detail requires comparison")
    os.umask(0o077)
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    out = a.out.resolve()
    if out.exists():
        raise ValueError("請指定未使用的輸出目錄")
    if a.replay:
        if any(
            (a.doi, a.institution, a.orcid, a.author, a.before, a.since, a.search_only)
        ):
            raise ValueError("離線重跑沿用原本的搜尋條件")
        folder = a.replay.resolve()
        d = json.loads((folder / "search.json").read_text(encoding="utf8"))
        out.mkdir(parents=True, mode=0o700)
    else:
        folder = out
        d = collect(a)
    return review(
        d,
        folder,
        out,
        a.target,
        index_dir=a.index_dir,
        cross_detail=a.cross_detail,
        cross_geometry=a.cross_geometry,
        cross_focus=a.cross_focus,
        cross_review=a.cross_review,
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (LookupFailure, ValueError, OSError, ParseError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
