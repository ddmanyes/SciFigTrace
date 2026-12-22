# SciFigTrace 使用手冊

[1.5 條帶細紋與多倍率複核 / Texture and scale](v15.md) · [1.4　貼邊泳道與反向搜尋 / Deep review](v14.md) · [流式圖、一般補查與原始 FCS / Flow cytometry, image review and FCS](v12.md)

[1.0 升級、補查與人工覆核](v1.md) · [PDF、OCR 與圖庫](v05.md)

[回到專案首頁](../README.md) · [小鼠照片練習](../samples/README.md) · [新版模式](modes.md) · [基準測試](../benchmarks/v04.md)

Codex 和 Claude Code 共用兩個技能。`screen-figures` 只讀本機檔案，`compare-publications` 在使用者要求時才連線查找既往公開論文。無需 lcdda、帳號、API 金鑰或資料庫服務。可讀 PDF 文字、圖說與表格，並將重複影像線索連回出處。本機分析用於研究影像初篩。判讀時仍須回到圖說、原始影像與實驗紀錄。

## 安裝

解壓整包，保留隱藏的兩個市集目錄。把解壓後含 `install.py` 的 SciFigTrace 專案資料夾放在固定的本機位置，在該資料夾開啟終端機。

```sh
python3 install.py both --check
python3 install.py both
```

只裝一邊可將 `both` 改為 `codex` 或 `claude`。請使用支援 plugin 命令的 Codex CLI 或 Claude Code。安裝器會向選定主機註冊本機市集並安裝外掛，請勿移走來源資料夾。只使用一個來源。若已從 GitHub 直接安裝，無需執行此本機安裝器。執行 `--check` 時會驗證查圖、文獻比對、本機圖庫和覆核四個程式能啟動，並查詢市集來源。首次執行 uv 可能下載依賴。若同名市集來自另一個路徑，先以 `codex plugin marketplace list` 或 `claude plugin marketplace list` 確認，回原資料夾更新。詳見[首頁](../README.md#安裝外掛)。

執行引擎需 Python 3.11 以上、NumPy、Pillow、opencv-python-headless 及 PyMuPDF。已有依賴就能直接執行。若缺套件，可用 [uv](https://docs.astral.sh/uv/) 依腳本內的版本範圍準備隔離環境。先在無研究資料的情況執行一次，初次下載需要網路。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py --version
```

參考 [Codex 外掛封裝](https://developers.openai.com/plugins/build/plugins) 和 [Claude Code 本機市集](https://code.claude.com/docs/en/plugins/create-marketplace)。本包沒有常駐服務、hooks 或 MCP 連線，未在一般 Claude 網頁聊天介面測試。

## 使用

安裝後開一個新工作階段，附上可讀的本機路徑。兩邊也可直接用自然語言描述需求。

- Codex 可輸入「用 $screen-figures 讀取 paper.pdf 和 figures/，標出可能重複的區域，附上頁碼與圖說。」
- Claude Code 可輸入「/figure-audit:screen-figures 只拆解 paper.pdf，逐圖解釋座標軸、組別與分母，標示無法辨識的地方。」
- 檢查接縫時可輸入「請只對 blots/ 裡的原始膠片用 --blot 檢查垂直接縫，列出需要找回未裁切原圖的地方。」

純本機操作可直接執行以下命令。輸出必須是輸入目錄之外的新資料夾。路徑有空格時請使用引號。

```sh
engine=plugins/figure-audit/skills/screen-figures/scripts/audit.py
python3 -B "$engine" paper.pdf figures/ --out report-01
python3 -B "$engine" paper.pdf --extract-only --out read-01
python3 -B "$engine" blots/ --cross-review western --out western-01
python3 -B "$engine" blots/ --cross-review western-deep --out western-02
python3 -B "$engine" blots/ --blot --out blot-01
```

也可以將 `python3 -B` 換成 `uv run --no-project --script`。安裝後想移除可使用 `codex plugin remove figure-audit@lab-figure-tools` 或 `claude plugin uninstall figure-audit@lab-figure-tools`。如不再使用此市集，再執行相應主機的 `plugin marketplace remove lab-figure-tools`。

## 自動搜尋先前文章

在 Codex 可說「用 $compare-publications 以公開 DOI 10.1371/journal.pbio.3001783 為起點，搜尋同一作者與單位先前的文章，列出取回與無法比對的篇數。」在 Claude Code 使用 `/figure-audit:compare-publications` 加上同樣的任務。

```sh
history_engine=plugins/figure-audit/skills/screen-figures/scripts/history.py

# 僅依公開 DOI，預覽檢索範圍
python3 -B "$history_engine" --doi 10.1371/journal.pbio.3001783 --search-only --out shortlist

# 用公開署名與自訂機構詞彙查重
python3 -B "$history_engine" --doi 10.1371/journal.pbio.3001783 \
  --orcid 0000-0002-7490-2600 --institution "QUEST Center" \
  --since 2018-01-01 --limit 15 --out history-run

# 本機稿件使用明確指定的公開搜尋條件與不含當日的截止日期
python3 -B "$history_engine" --target paper.pdf --institution "QUEST Center" \
  --orcid 0000-0002-7490-2600 --before 2022-09-12 --out local-run

# 從完整執行的本機資料夾離線重跑。使用本機稿件者另加原本的 --target
python3 -B "$history_engine" --replay history-run --out replay
```

- 搜尋使用 [Europe PMC](https://www.ebi.ac.uk/europepmc/webservices/rest/fields?format=json) 的 MED 索引。只送公開 DOI 或使用者指定的單位、作者與日期條件。公開 DOI 未指定單位時，採末位作者 ORCID 和其首筆署名的第一段作為候選範圍。沒有足夠資料就請使用者指定。末位作者不能直接視作通訊作者。
- 同一機構可能有名稱變動。可重複指定 `--institution` 涵蓋不同寫法。指定機構後若要鎖定個人，請另外給 `--orcid` 或 `--author "Surname AB"`，外掛會檢查署名與機構是否連在同一作者上。只填機構會納入同機構其他作者。缺 ORCID、異體字、日期不準確及署名未索引都可能造成漏查。
- 截止點為索引首次出版日或使用者指定的更早日期，不納入當日。預設從截止年份往前五年的 1 月 1 日起算。最多檢視前 100 筆中繼資料，取回範圍內按日期由新到舊嘗試 5 篇既往全文，可用 `--max-records` 與 `--limit` 調整至 500 筆及 20 篇。若超額，這是已取回子集的排序，涵蓋範圍受索引限制。
- 從 [PMC Open Data](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) 取得有明確 CC 授權、非撤稿、非作者手稿、身分相符且只有一個合格版本的 PDF，單份最多 64 MiB。核對 PMC 版本、可用的 DOI 與 PMID、檔案校驗值，並記錄 SHA-256。沒有合格目標 PDF 時可使用本機稿件模式。稿件的本機路徑、摘要值、內容與圖片不會由查詢程式送出。僅在本機用首頁 DOI 做保守排除，可能排除首頁引用或漏掉不同版本。
- 先開啟 `index.html` 查看範圍，`history.json` 記載每篇的署名證據、版本及排除原因。完整執行另保留 `search.json` 和 `papers/` 供離線重跑。日後重跑只比對當時的快照。原本的本機 PDF 需自行保留。請依原始授權處理下載資料，不要轉寄未檢查的全文資料夾。
- 詳細圖像結果在 `review/`。只比對目標 D001 與既往文章，沒有互相比對既往文章，也不做單圖內查重。對於含多個內嵌項目或遮罩的區域另建版面合成圖，同一來源的重複命中保留在 `other_views`。最多 300 個影像項目。可比較的局部對數包含於整圖對數。報告包含候選與已查範圍，無法對未取得的文獻作結論。

## 如何讀報告

- 在本機瀏覽器開啟 `index.html`。每個候選附來源與對照圖，框線標示匹配特徵的分布。使用「檢視影像檔」可開啟原圖。比對框占圖比例只代表框的面積。
- `report.json` 記錄來源 SHA-256、環境版本、頁碼、區塊與比對參數。頁面座標使用未旋轉頁面的左上角為原點，單位 pt。局部框採預覽圖像素，接縫採原圖像素。PDF 中重複引用相同 xref 會列出每次出現的位置，同一份資源只比對一次。
- `pages/` 包括整頁預覽、文字、含圖說的圖表截圖。PDF 內嵌圖可被遮罩、裁切或旋轉，應與頁面核對。`originals/` 保存獨立來源或 PDF 解碼器取出的影像，內嵌圖不等於儀器原檔。`preview/` 保存比對用 RGB 預覽。
- 正常結束回傳 0。回傳 2 時若有 report.json，請檢查 warnings 及涵蓋範圍。沒有報告的參數或執行錯誤應先排除。不要把未能檢查解釋成沒有問題。
- 影像比對引擎離線運算。網路搜尋是另一個入口，無需外接文獻系統。報告包含原圖與全文，分享前需確認授權。使用 AI 主機解讀時，交給模型的圖文受該主機資料政策約束。機敏資料可單獨用 Python 執行並在本機閱讀。

## 方法和邊界

| 層次 | 實作與注意事項 |
|---|---|
| 論文版面 | 取自 lcdda geom-9 的幾何解析，整合頁面圖像、向量和文字，加入圖說靠下緣與跨頁候選規則。每頁保留預覽。掃描頁可指定本機 OCR，合成單張的多子圖不保證能逐格切出。 |
| 整體重複 | 原檔、解碼像素、八種方向的 dHash 與 pHash。高位深灰階的預覽按各自最小最大值顯示，不能跨圖比較強度。 |
| 局部比對 | 自製 OpenCV SIFT、RANSAC 和灰階對齊相關。每對跨圖取一個通過門檻的區域，圖內以 detailed 最多列八個候選。使用 `--mode enhanced` 可額外檢查同圖多尺度區塊。整圖相似命中優先顯示。classic 與 enhanced 每張最多列一個圖內候選。低紋理和小面積變更仍可能漏報。 |
| 深入複核 | [`western-deep` 或 `general-deep`](v14.md) 保留先前結果，再對未命中圖對補查。 |
| 跨圖膠片 | 先選出同類膠片，再用 [`--cross-review western`](v13.md) 比對不同泳道寬高、翻轉及共同位移。 |
| 單圖膠片 | 僅在指定 --blot 時，對獨立單幀 8-bit 灰階或 RGB 類檔案執行亮度跳變與背景顆粒檢查。另在預覽圖檢查橫向條帶重複。無標記不排除拼接。 |
| 圖表 | 比對 PDF 中連續、單調向右、至少 12 個頂點且至少 4 次轉折的向量折線，要求頂點數相同，檢查同向與橫軸反向。座標形狀相近無法證明數值重用。長條圖、點陣圖與表格可讀圖文，數值需人工確認。 |
| 使用範圍 | 只比較指定的輸入或查詢取得的全文，沒有全球反向搜圖索引或 AI 生成分類器。請特別排除共同對照、同一視野的放大、比例尺與圖表模板。 |

支援 PDF、PNG、JPEG、TIFF、BMP、WebP。目錄會遞迴處理，排除隱藏項和檔案符號連結。單檔上限 512 MiB，單張影像 4,000 萬像素，多幀只檢查第一幀。略過過小圖件與部分頁首頁尾裝飾，幾何分析仍會檢視這些圖件。預設最多檢查 80 份影像資源，可調 `--max-assets 1..300`，成對比對耗時約隨影像數平方增加。每次比較前 500 條符合條件的折線，列出前 500 項線索。跨批資料不會互相比較。

公開檢索與方法出處見[歷次驗證](../VALIDATION.md)。執行 `python3 -B -m unittest discover -s tests -v` 可在專案根目錄重跑離線測試。
