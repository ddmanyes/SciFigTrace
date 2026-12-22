"""Printable, network-free evidence index. Only generated filenames become links."""

from html import escape as e

import reader

TITLES = {
    "identical_file": "相同檔案內容",
    "identical_pixels": "解碼像素一致",
    "similar": "整體外觀相似",
    "region": "跨圖局部重疊",
    "within": "圖內局部重疊",
    "trace": "折線形狀相同或接近",
    "seam": "垂直接縫線索",
    "band": "同張膠片的條帶紋理相似",
}
HEAD = """<!doctype html><html lang="zh-Hant"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data: file:; style-src 'unsafe-inline'">
<title>SciFigTrace · 影像核對報告</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f6;color:#173445;font:16px/1.65 system-ui,sans-serif}
main{margin:auto;max-width:1080px;padding:24px}nav{display:flex;gap:20px;flex-wrap:wrap;border-bottom:1px solid #bed0d5;padding-bottom:14px}
b.brand{font-weight:850;letter-spacing:.08em;margin-right:auto}a{color:#006c72;text-underline-offset:4px}
header{margin:30px 0}h1{font-size:clamp(26px,4vw,38px);letter-spacing:.02em;margin:8px 0}
h2{font-size:22px;margin:40px 0 12px}h3{font-size:19px;margin:0 0 7px}small,.sub{font-size:14px;color:#445f6e}
article,details,section{background:white;border:1px solid #d6e2e7;border-radius:10px;padding:20px;margin:12px 0;overflow-wrap:anywhere}
section{background:#10384a;color:white;display:grid;grid-template-columns:repeat(auto-fit,minmax(108px,1fr));gap:18px}
section b{font-size:28px;display:block;font-variant-numeric:tabular-nums}summary{cursor:pointer;font-weight:700}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(265px,100%),1fr));gap:18px;align-items:start}
figure{margin:5px 0;min-width:0}figcaption{font-size:14px;margin:6px 0;overflow-wrap:anywhere}
svg,.plate{width:100%;max-height:390px;display:block;object-fit:contain;background:#e8eff1}
aside{border-left:4px solid #bf6c2a;background:#ffeedc;padding:15px;color:#623813}
code{font-size:13px;overflow-wrap:anywhere}p{margin:6px 0 12px}
mark{background:#d6f1eb;color:#0f5c50;padding:4px 9px;border-radius:4px;font:600 13px system-ui}
@media print{article,figure{break-inside:avoid}nav{display:none}body{background:white}section{background:white;color:#102a3b}}
</style><main><nav><b class="brand">SciFigTrace</b><a href="index.en.html" lang="en">English</a><a href="#pairs">核對項目</a><a href="#pages">原文與圖表</a><a href="#assets">影像</a><a href="report.json">JSON</a><a href="review.csv" download>覆核 CSV</a><a href="manifest.json">檔案校驗</a></nav>"""


HEAD = HEAD.replace("</style>", reader.STYLES + "</style>")


def html_report(r, english=False):
    c = r["coverage"]
    src = {s["id"]: e(s["file"]) for s in r["sources"]}
    pages = {p["id"]: p for p in r["pages"]}
    regions = {f["id"]: f for p in r["pages"] for f in p["regions"]}
    assets = {a["id"]: a for a in r["assets"]}
    traces = {t["id"]: t for t in r["traces"]}

    def origin(a):
        page = a.get("page")
        tag = a["source"] + " · " + src[a["source"]]
        if a.get("layer") == "composite":
            tag += " · Composite" if english else " · 版面合成圖"
        if page:
            pg = pages[page]["page"]
            caption = f"Page {pg}" if english else f"第 {pg} 頁"
            tag += f' · <a href="#{page}">{caption}</a>'
        return tag

    def image(a, box=None, seam=None, colour="#ffe36d", support=()):
        w, h = a["preview_size"]
        marks = ""
        if box:
            x, y, X, Y = box
            marks = f'<span style="position:absolute;left:{100 * x / w}%;top:{100 * y / h}%;width:{100 * (X - x) / w}%;height:{100 * (Y - y) / h}%;outline:3px solid {colour};box-shadow:0 0 0 4px #18253588"></span>'
        for x, y, X, Y in support:
            marks += f'<span style="position:absolute;left:{100 * x / w}%;top:{100 * y / h}%;width:{100 * (X - x) / w}%;height:{100 * (Y - y) / h}%;outline:2px dashed #b846de"></span>'
        if seam:
            marks = f'<span style="position:absolute;left:{100 * seam / a["size"][0]}%;top:0;height:100%;border-left:3px dashed #e04718"></span>'
        open_label = "Open image" if english else "檢視影像檔"
        img = f'<div class="zoom" style="position:relative;width:100%;max-width:{400 * w / h:.2f}px;margin:auto"><img alt="{a["id"]}" style="display:block;width:100%;height:auto" src="{a["preview"]}">{marks}</div>'
        return f'<figure>{img}<figcaption><b>{a["id"]}</b> · {origin(a)}<br>{a["size"][0]} × {a["size"][1]} · <a href="{a["raw"]}">{open_label}</a></figcaption></figure>'

    def box_fraction(asset, box):
        w, h = asset["preview_size"]
        left, top, right, bottom = box
        return (right - left) * (bottom - top) / (w * h)

    def line(t):
        p = pages[t["page"]]
        reg = regions.get(t["region"])
        x, y, X, Y = t["rect_pt"]
        page_tag = f"Page {p['page']}" if english else f"第 {p['page']} 頁"
        pts = " ".join(f"{a},{b}" for a, b in t["points_pt"])
        return f"""<figure><svg viewBox="{x - 6} {y - 6} {X - x + 12} {Y - y + 12}"><polyline points="{pts}" fill="none" stroke="#13717a" stroke-width="2"/></svg><figcaption><a href="#{t["page"]}">{src[p["source"]]} · {page_tag}</a><br>{e(reg["caption"]) if reg else t["id"]}</figcaption></figure>"""

    if english:
        return reader.english(r, HEAD, image, line)
    mode = "僅拆圖與讀取" if r["settings"]["extract_only"] else "科研圖像初篩"
    if r["settings"].get("target_only"):
        mode = "目標文獻與先前文章比對"
    items = [
        HEAD,
        f"<header><small>本機報告 · v{r['version']}</small><h1>{mode}</h1>",
        "<p>核對圖說、共用對照、局部放大與原始檔後再判讀。偵測結果無法證明造假或保證真實。報告含原始內容，請妥善保存。</p></header><section>",
    ]
    items += [
        f"<div><b>{c[k]}</b>{v}</div>"
        for k, v in [
            ("sources", "來源檔案"),
            ("pages", "PDF 頁數"),
            ("regions", "圖表區域"),
            ("assets", "影像項目"),
            ("traces", "可比較折線"),
            ("candidates", "待核對項目"),
        ]
    ]
    items.append("</section>")
    items.append(reader.scope_status(c, False))
    items.append(reader.texture_status(c, False))
    if c["panels"] or c["ocr_pages"]:
        items.append(
            f'<p class="stats">分面裁切 {c["panels"]} 張 · OCR {c["ocr_pages"]} 頁。請對照原頁核對邊界與數字。子圖與整圖可能重複呈現同一事件。</p>'
        )
    if r["settings"].get("target_only"):
        items.append(
            "<p>只比較 D001 和其他來源。同一張圖可能有內嵌影像及版面合成圖，候選數量不代表獨立事件數。未執行單圖內查重。</p>"
        )
    if r["settings"].get("mouse"):
        links = "　".join(
            f'<a href="{a["mouse_region"]}">{a["id"]} 前景</a>'
            if a["mouse_region"] != "unknown"
            else a["id"] + " 無法區分"
            for a in assets.values()
        )
        items.append(
            "<aside>小鼠照片按亮度估計前景（白色），可能包含手套或器材。請人工核對，無法由此辨認個體。<br>"
            + links
            + "</aside>"
        )
    if r["settings"].get("reference_sha256"):
        items.append(
            "<aside>參考背景相減仍屬實驗功能。KOMP 測試表現不佳，請核對相機、照明和實際前景。</aside>"
        )
    if r["settings"].get("mouse_dark"):
        items.append(
            "<p>深色小鼠模式僅適合較淺背景中的單隻深色鼠。遮罩相符不代表同一隻動物或照片重用。</p>"
        )
    if r["warnings"]:
        items.append(
            "<aside><b>涵蓋範圍受限</b>"
            + "".join(
                f"<div>{e(w['id'])} · {e(w['reason'])}</div>" for w in r["warnings"]
            )
            + "</aside>"
        )
    if not r["settings"]["extract_only"]:
        if not r["settings"].get("target_only"):
            if r["settings"]["mode"] in ("enhanced", "detailed"):
                items.append(
                    "<aside>增強模式可能將相似圓點、重複標記或規律紋理誤判為複製。請同時核對周圍紋理、原始視野與圖說。</aside>"
                )
            limit = r["settings"].get("matching_limit", 1)
            truncated = c.get("truncated_assets", 0)
            choice = (
                "多區域細查"
                if r["settings"]["mode"] == "detailed"
                else "多尺度補查"
                if r["settings"]["mode"] in ("enhanced", "detailed")
                else "經典比對"
            )
            items.append(
                f"<p>圖內模式　{choice}。每張至多列出 {limit} 組圖內重複線索，達上限而截斷的影像共 {truncated} 張。未命中仍可能有重複，請人工檢查小區域。</p>"
            )
            items.append(
                f'<p class="sub">多尺度區塊檢查 {c["patch_checked"]} 張，原始尺寸複查 {c["native_checked"]} 張，XFeat 檢查 {c["xfeat_checked"]} 張。各階段可能涵蓋同一張圖。</p>'
            )
        if "index_hits" in c:
            items.append(
                f'<p class="sub">本機索引重用 {c["index_hits"]} 項，重建 {c["index_rebuilt"]} 項，寫入失敗 {c["index_write_failed"]} 項。</p>'
            )
        items.append(
            f'<p class="sub">整圖比較 {c["whole_pairs"]} 對，局部跨圖比較 {c["local_pairs"]} 對，可做圖內比對 {c["within_eligible"]} 張，接縫檢查 {c["seam_checked"]} 張。略過 {c["small_skipped"]} 個小型 PDF 圖件。</p>'
        )
        items.append(
            '<p class="sub">只比對本次輸入。向量圖檢查具足夠轉折的折線。表格保留文字與圖像供人工閱讀。點陣圖中的軸線、字樣與圖例也可能相似。未做數據重算或 AI 生成判別。</p>'
        )
    items.append('<h2 id="pairs">待人工核對</h2>')
    if not r["findings"]:
        items.append(
            "<article>"
            + (
                "本次只拆圖，未執行比對。"
                if r["settings"]["extract_only"]
                else "在已執行的檢查範圍內未產生候選。請查看下方原文及覆蓋範圍。"
            )
            + "</article>"
        )
    if r["findings"]:
        items.append(
            '<p>請將<a href="review.csv" download>覆核表</a>另存到報告目錄外，在副本填寫 decision 和 note。F001 對應第 1 項。請保留原報告與校驗清單。</p>'
        )
    items.append(reader.controls(r["findings"], False))
    for i, f in enumerate(r["findings"]):
        k = f["kind"]
        items.append(
            f'<article id="F{i + 1:03d}" class="finding {reader.family(k)}"><h3><mark>F{i + 1:03d}</mark>　{TITLES[k]}</h3>'
        )
        if k == "trace":
            order = "橫軸反向後相似" if f["direction"] == "reverse_x" else "橫軸同向"
            text = f"{order}。每條 {f['points']} 個頂點，正規化最大座標差 {f['max_delta']}。請核對圖例、刻度與原始數值。下圖依各自範圍重繪。"
            views = line(traces[f["a"]]) + line(traces[f["b"]])
        else:
            a = assets[f["a"]]
            if k == "seam":
                text = f"原圖 x = {f['x']} px，同時出現亮度及背景紋理差異。請核對拼接標記與未裁切原圖。"
                views = image(a, seam=f["x"])
            else:
                b = assets[f["b"]]
                if k in ("region", "within"):
                    orientation = "鏡像對齊" if f.get("mirror") else "一般對齊"
                    if steps := f.get("rotation_steps"):
                        orientation += f"（第二區域旋轉 {steps * 90}° 以對齊）"
                    ra = box_fraction(a, f["box_a"])
                    rb = box_fraction(b, f["box_b"])
                    method = {
                        "exact_texture": "等像素區塊",
                        "patch": "多尺度區塊",
                        "micro": "微區塊等差紋理",
                        "fine": "微區塊局部相關",
                        "fine_sift": "高密度 SIFT",
                        "xfeat": "XFeat 深度特徵",
                    }.get(f.get("method"), "SIFT")
                    if f.get("native_size"):
                        method += "（原始尺寸）"
                    if f.get("method") == "flow_windows":
                        text = reader.flow_text(f, False)
                    elif f.get("method") in (
                        "western_lane",
                        "western_windows",
                        "western_strip",
                        "western_patches",
                        "field_multiscale",
                    ):
                        text = reader.western_text(f, False)
                    elif f.get("method") in ("cross_geometry", "cross_focus"):
                        text = reader.geometry_text(f, False)
                    elif f.get("method") == "cross_texture":
                        text = f"跨圖紋理補查，{orientation}。灰階相關 {f['correlation']:.3f}，細節相關 {f['texture_correlation']:.3f}，四個分區有 {f['supported_quadrants']} 個相符。方框只標示確認過的區塊。請排除共用背景、標記或對照組。"
                    else:
                        text = f"{method}，{orientation}。框占各圖 {ra:.1%} 與 {rb:.1%}。有 {f['unique_inliers']} 個支持配對位置，對齊後灰階相關係數 {f['correlation']:.3f}。框線只表示特徵分布範圍。請先排除相同的背景物件、標題文字、圖例或比例尺。"
                elif k == "band":
                    text = f"灰階相關 {f['correlation']:.3f}，局部紋理相關 {f['texture_correlation']:.3f}。請核對未裁切原圖、泳道標記與共同對照。圖內查重可能指向同一處。"
                elif k == "similar":
                    text = f"比對方向 {f['orientation']}，dHash 距離 {f['dhash_distance']}、pHash 距離 {f['phash_distance']}。相似版面也會入選。"
                else:
                    text = "請核對是否為同一影像的合理引用、不同裁切顯示或標籤誤置。"
                evidence = f.get("local_evidence", f)
                if evidence is not f:
                    text += " " + reader.flow_text(evidence, False)
                if note := reader.review_note(f, False):
                    text = note + "　" + text
                if f.get("review_mode"):
                    text = "追加複核 " + f["review_mode"] + "。" + text
                views = image(
                    a,
                    evidence.get("box_a"),
                    support=[v["box_a"] for v in evidence.get("support", [])],
                ) + image(
                    b,
                    evidence.get("box_b"),
                    colour="#48e0e7",
                    support=[v["box_b"] for v in evidence.get("support", [])],
                )
        if f.get("mouse_hint"):
            hint = f["mouse_hint"]
            label = {
                "foreground": "主要落在估計前景",
                "background": "主要落在背景，請先排除共同場景",
                "mixed": "前景與背景混合",
                "unknown": "前景不明",
            }[hint["area"]]
            text += " 小鼠照片核對提示　" + label + "。"
        if f.get("other_views"):
            text += f" 另有 {len(f['other_views'])} 組對應合成圖，詳見 JSON。"
        items.append(f'<p>{text}</p><div class="row">{views}</div></article>')
    items.append(reader.candidate_section(r, assets, image, False))
    items.append('<h2 id="pages">PDF 原文與圖表</h2>')
    for key, p in pages.items():
        textlink = (
            f'<a href="{p["text"]}">讀取頁面文字</a>' if "text" in p else "無頁面文字"
        )
        items.append(
            f'<article id="{key}"><h3>{src[p["source"]]} · 第 {p["page"]} 頁</h3>{textlink}'
        )
        if p.get("preview"):
            items.append(f' · <a href="{p["preview"]}">查看整頁</a>')
        items.append(reader.links(p, False))
        if p.get("placements"):
            keys = [
                v["asset"]
                + ("（同一 PDF 資源再次出現）" if v.get("repeated_resource") else "")
                for v in p["placements"]
                if "asset" in v
            ]
            items.append('<p class="sub">嵌入影像　' + "、".join(keys) + "</p>")
        items.append('<div class="row">')
        for reg in p["regions"]:
            link = reg["image"]
            hint = (
                f"【圖說候選在第 {reg['caption_page']} 頁】"
                if reg["caption_method"] == "next_page_candidate"
                else ""
            )
            items.append(
                f"""<figure><a href="{link}"><img class="plate" loading="lazy" alt="{reg["id"]}" src="{link}"></a><figcaption>{hint}{e(reg["caption"]) or "未配對圖說"} · <a href="{reg["text"]}">圖表文字</a></figcaption></figure>"""
            )
        items.append("</div></article>")
    items.append(
        '<h2 id="assets">比對影像與來源</h2><p>PDF 內嵌資源可能在頁面上被裁切、遮罩或重複引用。請以完整圖表確認實際呈現。</p><details><summary>展開全部影像</summary><div class="row">'
    )
    items.extend(image(a) for a in assets.values())
    items.append(
        "</div></details><details><summary>比對方式及門檻</summary><p>整圖以預覽圖計算，dHash 和 pHash 的距離各需 ≤ 10。每對影像另核對檔案與解碼像素。高位深灰階預覽會依各自最小與最大值拉伸，請勿用來比較訊號強弱。經典 SIFT 局部比對需至少 9 個相符位置、22% 幾何內點及 0.84 灰階相關。細查的額外 SIFT 採至少 5 個相符位置，另核對紋理與分布。特徵不足、同圖鏡射或大幅裁切可能漏報。</p><p>向量折線至少 12 點、4 次轉折，正規化最大座標差 ≤ 0.002。支援橫軸反向比對。接縫規則只適用於指定單張凝膠影像。</p></details><details><summary>來源檔案與 SHA-256</summary>"
    )
    items.extend(
        f"<p>{s['id']} · {src[s['id']]}<br><code>{s.get('sha256', '—')}</code></p>"
        for s in r["sources"]
    )
    items.append("</details></main></html>")
    return "".join(items)
