"""Two report languages with offline, script-free navigation and evidence controls."""

from html import escape as esc

STYLES = """
html{scroll-padding-top:16px}body{border-top:5px solid #087b79}
nav{align-items:center}b.brand{letter-spacing:-.03em;font-size:22px;color:#076c69}
.filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:16px 0}
.filters label{padding:6px 12px;border-radius:6px;cursor:pointer;background:#e0ebec;font-size:14px}
.filters input{position:absolute;opacity:0;width:1px;height:1px}
.filters input:focus-visible+label{outline:3px solid #bc6a00;outline-offset:2px}
.filters input:checked+label{color:#fff;background:#106760}
.filters label:last-child{margin-left:auto}
.filters:has(#expand:checked)~article .row{grid-template-columns:1fr}
.filters:has(#expand:checked)~article .row .zoom{max-width:none!important}
.filters:has(#expand:checked)~article .row svg{max-height:90vh}
.stats{padding:12px 16px;background:#e4f2ef;border-radius:6px}
@media print{.filters{display:none}article.finding{display:block!important}a{color:inherit}}
"""


def controls(rows, english):
    families = {
        "whole": ("整圖", "Whole images"),
        "parts": ("局部", "Regions"),
        "blot": ("膠片", "Blots"),
        "plot": ("折線", "Traces"),
    }
    groups = [family(r["kind"]) for r in rows]
    if not rows:
        return ""
    start = ['<div class="filters">']
    for key, labels in {"all": ("全部", "All"), **families}.items():
        total = groups.count(key) if key != "all" else len(groups)
        if total:
            start.append(
                f'<input type="radio" id="show-{key}" name="view" {"checked" if key == "all" else ""}><label for="show-{key}">{labels[int(english)]} · {total}</label>'
            )
    start.append(
        '<input type="checkbox" id="expand"><label for="expand">'
        + ("Enlarge evidence" if english else "放大核對")
        + "</label></div>"
    )
    return "".join(start)


def family(k):
    return {
        "band": "blot",
        "seam": "blot",
        "region": "parts",
        "within": "parts",
        "trace": "plot",
    }.get(k, "whole")


for category in ("whole", "parts", "blot", "plot"):
    STYLES += f"@media screen{{.filters:has(#show-{category}:checked)~article.finding:not(.{category}){{display:none}}}}"


def english_header(head, title="Image review"):
    return (
        head.split("<main>")[0]
        .replace('lang="zh-Hant"', 'lang="en"')
        .replace("影像核對報告", title)
        + '<main><nav><b class="brand">SciFigTrace</b><a href="index.html" lang="zh-Hant">繁體中文</a>'
    )


def links(p, english):
    text = []
    if p.get("ocr_text"):
        text.append(
            f'<a href="{p["ocr_text"]}">OCR · '
            + ("Verify against page" if english else "請對照原頁")
            + "</a>"
        )
    for a in p.get("panels", []):
        text.append(
            f'<a href="originals/{a["asset"]}.png">'
            + ("Panel " if english else "子圖 ")
            + a["asset"]
            + "</a>"
        )
    return (" · " + " · ".join(text)) if text else ""


def scope_status(c, english):
    label = {
        "no_comparisons": (
            "未形成有效比對，請人工核對原圖。",
            "No eligible comparison. Inspect the original files.",
        ),
        "limited": (
            "部分檢查受限，請查閱下方涵蓋範圍。",
            "Some checks were limited. Review the coverage below.",
        ),
        "extraction_only": (
            "僅拆圖，沒有執行比對。",
            "Extraction only. No comparisons were run.",
        ),
    }.get(c.get("scope"))
    if not label:
        return ""
    ids = ", ".join(c["unchecked_images"])
    suffix = ""
    if ids and c.get("scope") != "extraction_only":
        suffix = (
            " No eligible image checks for " if english else " 未執行影像比對的項目　"
        ) + esc(ids)
    return f"<aside><strong>{label[int(english)]}</strong>{suffix}</aside>"


def texture_status(c, english):
    if "texture_pairs" not in c:
        return ""
    n, hits = c["texture_pairs"], c["texture_hits"]
    small, limit = c["texture_ineligible"], c["texture_over_limit"]
    if english:
        body = f"Cross-image texture · {n} pairs checked, {hits} flagged. {small} too small or flat, {limit} beyond budget. Only unmatched pairs and sampled same-scale patches, including horizontal reflections."
    else:
        body = f"跨圖紋理補查 {n} 組，命中 {hits} 組。尺寸或對比不足 {small} 組，超出上限 {limit} 組。僅抽查先前未命中配對的同尺度區塊，包含水平鏡像。"
    if "geometry_pairs" in c:
        for key, field, zh, en in (
            ("geometry", "mode", "跨圖幾何補查", "Cross-image geometry"),
            ("focus", "type", "實驗性專項補查", "Experimental focus"),
            ("review", "type", "追加複核", "Additional review"),
        ):
            if key + "_pairs" not in c:
                continue
            label = esc(c[key + "_" + field])
            n, hits, skip, limit, failed = [
                c[key + "_" + k]
                for k in ("pairs", "hits", "ineligible", "over_limit", "failed")
            ]
            if english:
                body += f"<br>{en} · {label} · {n} pairs checked, {hits} flagged, {skip} ineligible, {limit} beyond budget, {failed} failed."
            else:
                body += f"<br>{zh} {label}，檢查 {n} 組，命中 {hits} 組，條件不足 {skip} 組，超出上限 {limit} 組，失敗 {failed} 組。"
    if "review_western_pairs" in c:
        n = c["review_western_pairs"]
        hits = c["review_western_hits"]
        small = c["review_western_ineligible"]
        body += (
            f"<br>Western blot · {n} pairs checked after general review, {hits} flagged, {small} too small. Review budget {c['review_limit']} pairs."
            if english
            else f"<br>Western blot · 一般補查後另查 {n} 組，新增 {hits} 組，尺寸不足 {small} 組。複核總上限 {c['review_limit']} 組。"
        )
    if "review_lane_pairs" in c:
        n, hits, wide, failed = (
            c["review_lane_" + k] for k in ("pairs", "hits", "rejected", "failed")
        )
        body += (
            f"<br>Additional lanes · {n} pairs checked, {hits} flagged, {wide} wide matches excluded, {failed} failed."
            if english
            else f"<br>泳道補查 {n} 組，新增 {hits} 組，排除過寬結果 {wide} 組，失敗 {failed} 組。"
        )
    if "review_reverse_pairs" in c:
        n, hits, failed = (
            c["review_reverse_" + k] for k in ("pairs", "hits", "failed")
        )
        body += (
            f"<br>Reverse search · {n} pairs checked, {hits} flagged, {failed} failed. Each pair counts once in the review total."
            if english
            else f"<br>交換輸入順序再查 {n} 組，新增 {hits} 組，失敗 {failed} 組。複核總數每組只計一次。"
        )
    if "review_extra_pairs" in c:
        n, h, candidates, masked, skipped, over, failed, limit = (
            c["review_extra_" + k]
            for k in (
                "pairs",
                "hits",
                "candidates",
                "masked",
                "ineligible",
                "over_limit",
                "failed",
                "limit",
            )
        )
        body += (
            f"<br>Final pass · {n}/{limit} attempted, {h} flagged, {candidates} insufficient, {masked} rejected after masking, {skipped} outside size range, {over} over limit, {failed} failed."
            if english
            else f"<br>最後補查 · 已試 {n}/{limit} 組，新增 {h} 組，證據不足 {candidates} 組，遮罩後未通過 {masked} 組，尺寸排除 {skipped} 組，超額 {over} 組，失敗 {failed} 組。"
        )
    if "review_refined" in c:
        n = c["review_refined"]
        body += (
            f"<br>Local evidence added to {n} existing alerts. These are counted separately."
            if english
            else f"<br>另有 {n} 組既有整圖警示補上局部位置，未重複計入新增警示。"
        )
    return f'<p class="stats">{body}</p>'


def review_note(f, english):
    if f.get("search_order") == "b_to_a":
        return (
            "Reverse search B → A. Boxes follow the original input order. Search scales and angles describe B → A."
            if english
            else "交換順序比對 B → A。方框按原圖順序顯示，搜尋倍率與角度以 B → A 為準。"
        )
    labels = {
        "edge": ("邊界泳道平移", "Shifted border lane"),
        "component": ("二維連通區", "Connected components"),
        "profile": ("多門檻輪廓", "Multi-threshold profile"),
    }
    return labels.get(f.get("lane_proposal"), ("", ""))[int(english)]


def western_text(f, english):
    direction = {
        "direct": ("原向", "direct"),
        "flip_x": ("左右翻轉", "horizontal flip"),
        "flip_y": ("上下翻轉", "vertical flip"),
        "rotate_180": ("旋轉 180°", "180° rotation"),
    }[f["orientation"]][int(english)]
    if f["method"] == "field_multiscale":
        if english:
            return f"Multiscale field · {direction} · {f['scale']:.3g}× · score {f['score']:.3f}. After masking possible markings, {f['unmasked_fraction']:.0%} remains with score {f['unmasked_score']:.3f}. Check for labels and scale bars."
        return f"多倍率區塊 · {direction} · {f['scale']:.3g} 倍 · 分數 {f['score']:.3f}。遮蔽疑似標記後剩餘 {f['unmasked_fraction']:.0%}，分數 {f['unmasked_score']:.3f}。請排除文字及比例尺。"
    if f["method"] in ("western_strip", "western_patches"):
        strip = f["method"] == "western_strip"
        name = (
            ("Strip" if strip else "Two patches (width, height)")
            if english
            else ("整排條帶" if strip else "雙區塊（寬、高）")
        )
        stats = " / ".join(
            f"n={c['count']}, SD={c['sd']:.2f}, r={c['flat']:.3f}"
            for c in f["texture_checks"]
        )
        method = (
            f"{name} · {f['scale']}× · "
            + ("Low-gradient detail" if english else "平坦區細紋")
            + f" ({stats})"
        )
    elif f["method"] == "western_windows":
        method = (
            f"Two patches · {f['scale']}× · dashed boxes support the same shift"
            if english
            else f"雙區塊 · {f['scale']} 倍 · 虛線框支持相同位移"
        )
    else:
        method = (
            "Lane comparison with width and height adjusted separately"
            if english
            else "泳道比對，分別校正寬度與高度"
        )
    if english:
        return f"Western blot · {method} · {direction} · match score {f['score']:.3f}. Boxes show local evidence. Check the uncropped exposure, lane labels and shared controls."
    return f"Western blot · {method} · {direction} · 比對分數 {f['score']:.3f}。框線標出局部線索，請核對未裁切曝光圖、泳道標記及共用對照。"


def candidate_section(r, assets, image, english):
    if not r.get("review_candidates"):
        return ""
    title = (
        "Insufficient texture · excluded from findings"
        if english
        else "細紋證據不足 · 未列入警示"
    )
    caution = (
        "Similar structure only. Inspect the original images before interpreting."
        if english
        else "僅結構相似，請先查看原圖。"
    )
    parts = [f"<h2>{title}</h2><p>{caution}</p>"]
    for i, h in enumerate(r["review_candidates"], 1):
        views = "".join(
            image(
                assets[h[k]],
                h["box_" + k],
                colour=colour,
                support=[q["box_" + k] for q in h.get("support", [])],
            )
            for k, colour in (("a", "#ffe36d"), ("b", "#48e0e7"))
        )
        parts.append(
            f'<article id="C{i:03d}"><h3>C{i:03d} · {title} · {h["a"]} / {h["b"]}</h3><p>{review_note(h, english)} {western_text(h, english)}</p><div class="row">{views}</div></article>'
        )
    return "".join(parts)


def flow_text(f, english):
    k, n, score, scale = f["window"], f["votes"], f["score"], f["scale"]
    if english:
        return f"Flow cytometry · {k} px · {scale}× · {n} agreeing windows · local score {score:.3f}. Solid boxes locate a patch. Dashed boxes support the shift. Verify labels, gates and original FCS files."
    return f"流式圖 · {k} px · {scale} 倍 · {n} 個視窗位移一致 · 局部分數 {score:.3f}。實線為主框，虛線為支持區。請排除文字及門線並核對原始 FCS 檔。"


def geometry_text(f, english):
    mirror = (
        ("mirror" if english else "鏡像")
        if f["mirror"]
        else ("direct" if english else "原向")
    )
    if f["method"] == "cross_focus":
        n = 1 + len(f["additional_regions"])
        if english:
            return f"Experimental {f['focus']} check · {mirror} · {n} regions. First region shown. Detail correlation {f['detail_score']:.3f}. Inspect labels, gates, lanes and the original files. All boxes in report.json."
        return f"實驗性專項補查 {f['focus']}，{mirror}，共 {n} 區，圖示第一區，細節相關 {f['detail_score']:.3f}。完整框見 report.json，請核對標記、門線、泳道與原圖。"
    n = f["unique_inliers"]
    u = f["interior"]["independent"]
    x, y = f["scales"]
    if english:
        caution = (
            "" if f["guarded"] else " Exploratory only. Below the guarded criteria."
        )
        return (
            f"Affine alignment · {mirror} · {n} supporting positions · scales {x} / {y} · grayscale {f['correlation']:.3f} · band-pass {f['texture_correlation']:.3f} · {u} separate interior windows agree. Boxes cover matched points. Check captions, scales and background."
            + caution
        )
    caution = "" if f["guarded"] else "僅供探索，未通過保守條件。"
    return (
        f"仿射對齊，{mirror}，{n} 個支持位置，主尺度 {x} / {y}，灰階相關 {f['correlation']:.3f}，帶通相關 {f['texture_correlation']:.3f}。內部有 {u} 個分離區域一致。框線涵蓋配對點，請核對圖說、比例尺與背景。"
        + caution
    )


def english(r, head, image, line):
    c = r["coverage"]
    settings = r["settings"]
    names = {s["id"]: esc(s["file"]) for s in r["sources"]}
    assets = {a["id"]: a for a in r["assets"]}
    traces = {t["id"]: t for t in r["traces"]}
    title = (
        "Prior publication comparison"
        if settings["target_only"]
        else "Document extraction"
        if settings["extract_only"]
        else "Research image review"
    )
    parts = [
        english_header(head),
        '<a href="#pairs">Findings</a><a href="#pages">Pages</a><a href="#assets">Images</a><a href="report.json">JSON</a><a href="review.csv" download>Review CSV</a><a href="manifest.json">Checksums</a></nav>',
        f"<header><small>LOCAL REPORT · {r['version']}</small><h1>{title}</h1>",
        "<p>Check captions, common controls, magnified views and original data. No result proves misconduct or authenticity. This report contains source material. Keep it private.</p></header><section>",
    ]
    for field, label in [
        ("sources", "Files"),
        ("pages", "Pages"),
        ("regions", "Figure or table regions"),
        ("assets", "Images"),
        ("traces", "Traces"),
        ("candidates", "Findings"),
    ]:
        parts.append(f"<div><b>{c[field]}</b>{label}</div>")
    parts.append(
        f"</section><p>{c['panels']} panel crops · {c['ocr_pages']} OCR pages · {c['small_skipped']} small placements skipped. Read the original page to verify OCR and layout.</p>"
    )
    parts.append(scope_status(c, True))
    parts.append(texture_status(c, True))
    if not settings["extract_only"]:
        parts.append(
            f'<p class="stats">{c["whole_pairs"]} whole-image pairs · {c["local_pairs"]} local comparisons · {c["within_eligible"]} eligible within-image screens · {c["seam_checked"]} seam checks</p>'
        )
        if settings["target_only"]:
            parts.append(
                "<p>Only D001 versus prior papers. No within-image checks. Embedded images and composites can show the same event.</p>"
            )
        else:
            parts.append(
                f"<p>Mode <b>{settings['mode']}</b> · up to {settings['matching_limit']} within-image findings per image. {c['truncated_assets']} images reached a reporting limit. Patches checked on {c['patch_checked']} images, native resolution on {c['native_checked']} and XFeat on {c['xfeat_checked']}. These counts can overlap. Repeated dots and labels may trigger false matches.</p>"
            )
        if settings.get("mouse"):
            parts.append(
                "<aside>White masks estimate foreground only. Check bedding and equipment. These results cannot identify animals.</aside>"
            )
    if settings.get("reference_sha256"):
        parts.append(
            "<aside>Experimental background subtraction. Confirm identical camera and lighting. It performed poorly on the KOMP challenge.</aside>"
        )
    if settings.get("mouse_dark"):
        parts.append(
            "<p>Dark-subject mode is intended for one dark mouse against a lighter background. Mask coverage does not establish animal identity or image reuse.</p>"
        )
    if r["warnings"]:
        parts.append(
            "<aside><b>Limited coverage</b> · Check skipped pages, unsupported data and OCR against the originals. Diagnostic messages are preserved verbatim."
        )
        parts.extend(
            "<div>" + esc(w["id"]) + " · " + esc(w["reason"]) + "</div>"
            for w in r["warnings"]
        )
        parts.append("</aside>")
    parts.append('<h2 id="pairs">Review findings</h2>')
    if not r["findings"]:
        parts.append(
            "<article>"
            + (
                "Extraction only. No comparisons requested."
                if settings["extract_only"]
                else "No candidates from completed checks. Small or altered regions can be missed."
            )
            + "</article>"
        )
    parts.append(controls(r["findings"], True))
    titles = {
        "within": "Within-image overlap",
        "region": "Cross-image overlap",
        "seam": "Vertical seam",
        "band": "Similar band texture",
        "trace": "Similar line shapes",
        "similar": "Similar appearance",
        "identical_pixels": "Identical decoded pixels",
        "identical_file": "Identical image bytes",
    }
    if r["findings"]:
        parts.append(
            '<p>Save <a href="review.csv" download>the worksheet</a> outside the report. Edit only decision and note in your copy. Rows correspond to the finding IDs below.</p>'
        )
    for i, f in enumerate(r["findings"], 1):
        k = f["kind"]
        parts.append(
            f'<article id="F{i:03d}" class="finding {family(k)}"><h3><mark>F{i:03d}</mark>　{titles[k]}</h3>'
        )
        if k == "trace":
            direction = (
                "Reversed horizontal direction"
                if f["direction"] == "reverse_x"
                else "Same horizontal direction"
            )
            parts.append(
                f"<p>{direction} · {f['points']} vertices · maximum normalized deviation {f['max_delta']}. Check axes and source values.</p>"
            )
            views = line(traces[f["a"]]) + line(traces[f["b"]])
        elif k == "seam":
            parts.append(
                f"<p>x = {f['x']} px on the original. Inspect splice marks and the uncropped blot.</p>"
            )
            views = image(assets[f["a"]], seam=f["x"])
        else:
            left, right = assets[f["a"]], assets[f["b"]]
            if "box_a" in f:
                orientation = (
                    "Mirror alignment" if f.get("mirror") else "Direct alignment"
                )
                if f.get("rotation_steps"):
                    orientation += (
                        f" · rotate second patch by {90 * f['rotation_steps']}°"
                    )
                if f.get("method") == "flow_windows":
                    parts.append("<p>" + esc(flow_text(f, True)) + "</p>")
                elif f.get("method") in (
                    "western_lane",
                    "western_windows",
                    "western_strip",
                    "western_patches",
                    "field_multiscale",
                ):
                    parts.append("<p>" + esc(western_text(f, True)) + "</p>")
                elif f.get("method") in ("cross_geometry", "cross_focus"):
                    parts.append("<p>" + esc(geometry_text(f, True)) + "</p>")
                else:
                    parts.append(
                        f"<p>{orientation} · {esc(f.get('method', 'band' if k == 'band' else 'SIFT'))} · grayscale correlation {f['correlation']:.3f}. Verify background, labels and scale bars.</p>"
                    )
                if h := f.get("mouse_hint"):
                    parts.append(
                        f"<p><mark>Mouse photo · {h['area']}</mark> · foreground fractions {h['foreground_fractions']}</p>"
                    )
            elif k == "similar":
                parts.append(
                    f"<p>{f['orientation']} · dHash {f['dhash_distance']} · pHash {f['phash_distance']}. Layout alone may match.</p>"
                )
            evidence = f.get("local_evidence", f)
            if evidence is not f:
                parts.append("<p>" + esc(flow_text(evidence, True)) + "</p>")
            if note := review_note(f, True):
                parts.append("<p>" + esc(note) + "</p>")
            if f.get("review_mode"):
                parts.append("<p>Additional review · " + esc(f["review_mode"]) + "</p>")
            views = image(
                left,
                evidence.get("box_a"),
                support=[v["box_a"] for v in evidence.get("support", [])],
            ) + image(
                right,
                evidence.get("box_b"),
                colour="#48e0e7",
                support=[v["box_b"] for v in evidence.get("support", [])],
            )
        parts.append('<div class="row">' + views + "</div></article>")
    parts.append(candidate_section(r, assets, image, True))
    parts.append('<h2 id="pages">Pages and captions</h2>')
    for p in r["pages"]:
        parts.append(
            f'<article id="{p["id"]}"><h3>{names[p["source"]]} · Page {p["page"]} · {p["status"]}</h3>'
        )
        for key, label in (("text", "Page text"), ("preview", "Full page")):
            if p.get(key):
                parts.append(f'<a href="{p[key]}">{label}</a> ')
        parts.append(links(p, True))
        parts.append('<div class="row">')
        for reg in p["regions"]:
            parts.append(
                f'<figure><a href="{reg["image"]}"><img class="plate" loading="lazy" alt="{reg["id"]}" src="{reg["image"]}"></a><figcaption>{esc(reg["caption"]) or "No linked caption"} · <a href="{reg["text"]}">Region text</a></figcaption></figure>'
            )
        parts.append("</div></article>")
    parts.append(
        '<h2 id="assets">Source images</h2><details><summary>Show all images</summary><div class="row">'
    )
    for a in assets.values():
        parts.append(image(a))
        if a.get("mouse_region") and a["mouse_region"] != "unknown":
            parts.append(
                f'<a href="{a["mouse_region"]}">{a["id"]} · Estimated foreground</a>'
            )
    parts.append("</div></details><details><summary>Source files and SHA-256</summary>")
    for src in r["sources"]:
        parts.append(
            f"<p>{src['id']} · {names[src['id']]}<br><code>{src.get('sha256', '—')}</code></p>"
        )
    return "".join(parts) + "</details></main></html>"


def history(r, head):
    s = r["summary"]
    scope = r["scope"]
    parts = [
        english_header(head, "Prior publications"),
        '<a href="history.json">JSON</a></nav><h1>Prior publications</h1>',
        "<h2>"
        + esc(r["target"].get("title") or "Local manuscript")
        + "</h2><p>"
        + esc(" / ".join(scope["units"]))
        + " · "
        + esc(scope.get("orcid") or scope.get("author") or "Any author")
        + " · "
        + esc(scope["from"])
        + " to before "
        + esc(scope["before"])
        + "</p><section>",
    ]
    for k, v in s.items():
        parts.append(f"<div><b>{v}</b>{esc(k.replace('_', ' '))}</div>")
    parts.append(
        "</section><p>Only the target is compared to each prior article. Index coverage, licensing and affiliation ambiguity affect retrieval. Check common controls and citations before interpreting a match.</p>"
    )
    if r["notices"]:
        parts.append(
            "<aside>Coverage notes · Original messages<br>"
            + "<br>".join(esc(n) for n in r["notices"])
            + "</aside>"
        )
    if r.get("detail"):
        parts.append('<p><a href="review/index.en.html">Open image evidence</a></p>')
    for x in r["records"]:
        parts.append(
            "<details><summary>"
            + esc(x["state"].replace("_", " "))
            + " · "
            + esc(x.get("title", ""))
            + "</summary><p>"
            + esc(x.get("doi") or x.get("pmcid") or "")
            + " · "
            + esc(x.get("date", ""))
            + "</p>"
        )
        if x.get("pairs"):
            parts.append(
                "<p>" + esc(str(x["pairs"])) + f" · {x['findings']} findings</p>"
            )
        parts.append(esc(x.get("reason") or "") + "</details>")
    return "".join(parts) + "</main></html>"
