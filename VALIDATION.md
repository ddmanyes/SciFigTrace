# SciFigTrace 驗證紀錄

## 1.5.0　膠片細紋與多倍率比對

2026-12-22　以 `8b8388d` 為基準，固定引擎 `50026a4`。macOS arm64，Python 3.12.8、NumPy 2.5.5、OpenCV 5.1.0。沿用原預設與既有模式。

- 正式 `audit.run` 逐對驗證 9,492 次。前 8,222 筆的舊警示逐欄比對（忽略模式名稱），另 1,270 筆核對警示有無。保留 1,135 筆，無先前定位遺失、複核失敗或超額。標註圖對新增 18 筆、同篇對照新增 21 筆。18 筆及另列的 5 筆細紋不足，兩側主框均重現先前原型。四筆顯微圖原型未通過遮罩後驗證。
- [五批輸入與彙總、2,700 組合成壓力測試](benchmarks/v15.md)。首次另外檢查新增主框和標註的交並比，僅用於事後解讀。對照未經人工裁決。[文章分組、雙人盲審與分歧清單](docs/v15.md)已用測試資料驗證。
- 本機 115 項測試通過，包括 OCR、FCS、離線文獻重放、失敗及超額、舊結果保留、主框與支持框方向、遮罩和候選分流。`uv` 執行兩組合成圖，`review.py verify` 驗證檔案。離線 Chromium 在 390 和 1240 像素檢查中英文報告的圖片與方框。
- Codex CLI 0.179.0 和 Claude Code 2.1.353 以隔離設定安裝、重裝及由 1.4.0 升級，驗證快取與執行範例。Claude 一般嚴格驗證通過，另行申請官方目錄仍缺授權，並有圖示提示。延續原授權決定。三平台狀態見 [GitHub Actions](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)。研究影像及各筆輸出只留本機。

## 1.4.0　貼邊泳道、反向搜尋與原始座標

2026-12-22　以 `e3898e5` 為基準，固定引擎 `81a2a0c`。明示選用 `western-deep`、`general-deep` 和既有 `facs-deep`。模式與預算見[選項說明](docs/v14.md)。

- 本機 Python 3.12.8、NumPy 2.5.5、OpenCV 5.1.0。正式 `audit.run` 逐對重跑 8,222 筆，保留 1,004 筆既有警示。前 6,890 筆逐欄核對舊結果，忽略模式名稱後只有兩個流式整圖警示補定位，一個標註正例、一個同篇對照。其餘 1,332 筆對照核對警示有無。無失敗或超量。34 組新增正例警示的雙側主框座標均重現開發原型。
- [分組結果與重跑指令](benchmarks/v14.md)。公開腳本以相同輸入重新組對，彙總與逐對檔相符。合成條件各 300 組，單道與放大各定位 298 組。共同框線排除 13 筆過寬候選，獨立紋理及共同框線各 0/300 警示。
- 本機 107 項測試涵蓋舊模式、額外候選、共同上限、失敗計數、矩陣反轉、主框與支持框、離線文獻重放、OCR、FCS 及範例重建。`uv` 執行兩組新範例，原 `western` 均無警示，深入模式各只報 A/B。Chromium 離線檢查雙語 HTML 在 390 與 1240 像素下的圖片載入、框位與頁面寬度。
- Codex 與 Claude Code 使用隔離設定執行安裝、快取內容驗證、範例、重裝及 1.3.0 原地升級。三平台結果可在 [GitHub Actions](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml) 依提交查詢。樣本均為合成測試或先前已附之素材。真實研究圖與逐對資料留在本機。

初版貼邊範例在 Ubuntu 與 Windows 先由一般仿射比對找到，因此未進入預期的貼邊分支。將合成條帶從 44 × 21 縮放為 64 × 16，使寬高變化足以區分兩種檢查。保留引擎、門檻及測試斷言，更新範例座標與截圖。此調整未使用研究圖像。

## 1.3.0　Western blot 偵測、離線重放與安裝

2026-12-21　macOS arm64，Python 3.12.8、NumPy 2.5.5、OpenCV 5.1.0、Pillow 12.3.0、PyMuPDF 1.28.2。100 項測試通過，包含 OCR、另裝 FlowIO 1.4.0、兩個新範例、舊版單圖與跨圖範例、水平與垂直翻轉、180° 旋轉、無效尺寸、失敗計數、超量與文獻離線重放。

- 以 v1.2 的引擎及凍結的 1.3 引擎逐對檢查 3,662 列。舊版 824 筆警示均保留，核對時排除所選模式名稱。另檢查 1,852 列、1,376 列額外對照與 600 組合成輸入。[結果與限制](benchmarks/v13.md)
- 在隔離設定檔使用 Codex CLI 0.179.0-alpha.5.1 和 Claude Code 2.1.288。安裝前檢查、實裝、重裝、原目錄從 1.2.0 升級、兩個快取內的腳本及範例均通過。Claude 的市集及外掛嚴格檢查通過。[三平台 CI](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml) 另驗證公開 CLI 版本。
- [首次跨平台測試](https://github.com/ddmanyes/SciFigTrace/actions/runs/50810793696)發現 Ubuntu 和 Windows 重建範例時部分像素相差 1 階，放大案例也未呈現預期的雙框。示範圖改用位元精確的線性插值，並選用在多種縮放實作下都能重現雙框的合成種子。未更動引擎、門檻、測試條件、600 組機制測試或 BioFors 評估。兩組教學範例不計入命中率。
- README 的兩條 uv 範例指令以本機快取離線執行，輸出與虛擬環境的比對結果相同。兩個範例在兩種語言的 390 px 和 1,240 px 寬度均核對原圖載入、主框及支持框，並校驗報告清單。[鏡像泳道](samples/blot-mirrored.png) · [雙區塊](samples/blot-scaled.png)

## 1.2.0　流式圖補查、安裝與回歸

2026-12-21。macOS arm64，Python 3.12.8，完整 89 項測試通過，含英文 OCR 及另裝的 FlowIO 1.4.0。離線重放、跨圖預算、失敗揭露、相同門線及文字、縮放框還原、既有警示補位置、獨立泳道及局部亮度均有測試。主方案已核對 [3,662 列與分組增量](benchmarks/v12.md)。這是開發回歸，另列未判讀圖對和人工變換。

- 使用 Codex CLI 0.179.0 與 Claude Code 2.1.353 隔離設定檔，通過安裝前檢查、實際安裝、重裝、從同一目錄 1.1.0 升級，以及兩個快取的樣本與校驗。Claude 的市集和外掛嚴格檢查均通過。CI 對應平台與結論以[實際工作流程](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)為準。
- [合成樣本](samples/flow/)在兩個外掛快取及 uv 離線環境都只標 A/B。C 無警示。主框在複製區，兩側各三個虛線支持框。中英文 HTML 於 390 與 1,240 px 寬度完成本機瀏覽器檢查。檢查圖載入、證據位置及頁寬。[畫面](samples/flow-evidence.png)
- FCS 以自製單資料集檔案測試。可分辨 DATA 相同但通道順序不同、通道相同但數值不同，拒絕截斷檔。另跑 uv 獨立依賴下載及 CLI。未使用病患或實際儀器檔案。無法驗證門控、圖檔對應或樣本身分。
- 跨平台只在 CI 加裝選用 FlowIO，未新增基本依賴。[兩種語言的使用與限制](docs/v12.md) · [數據與重跑指令](benchmarks/v12.md)

## 1.1.0　跨圖幾何補查與安裝升級

2026-12-21。macOS arm64，Python 3.12.8，81 項測試全部通過，含英文 OCR、原警示保留、左右不對稱鏡像的內部驗證、受控泳道與比例尺和共用座標軸反例、範例、預算上限、失敗與排除計數及離線重放。v1.0 小鼠示範結果只有版本和選項欄位更新。公開 CI 以[對應提交](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)為準。

- 兩個全新隔離環境各自從原目錄 1.0.0 升級到 1.1.0。驗證組合為 Codex CLI 0.179.0 與 Claude Code 2.1.353，以及 Codex CLI 0.179.0-alpha.5.1 與 Claude Code 2.1.288。後者直接重裝曾保留舊登記版本。修正後由安裝器對同來源、已啟用且版本不同的 Claude 使用者外掛執行更新，仍須回讀啟用版本。另測試全新安裝、重裝、來源衝突、兩個快取實際執行幾何範例與 PDF、校驗與覆核表。未測付費對話或商店上架。
- [成對評測與分層追加](benchmarks/v11.md)保存主方案、探索功能、對照增量與抽樣限制。另在本機比對研究原型的 3,126 筆未警示紀錄，基本候選與座標相同。回查全部 300 組寬鬆候選，修正鏡像座標後嚴格檢查新增定位為 149 組。兩組合成短圖、實驗專項與小鼠 PDF 用途分開。
- 使用先前保存的[公開論文快照](https://doi.org/10.1371/journal.pbio.3001783)離線重放。13 筆檢索紀錄，10 篇既往全文、9 篇形成實際對照，308 組整圖、287 組傳統局部、301 組紋理、301 組保守幾何補查，另 7 組幾何條件不足。幾何失敗 0、未超限、候選 0。報告標記 limited，未取得全文及拆圖警示仍須檢查。詳細報告通過 546 個封存檔案的校驗。不可推論文章真實性。

## 1.0.0　跨圖紋理、證據校驗與覆核交接

2026-12-21，本機以 Python 3.12.8 完成 70 項測試。以獨立設定驗證 Codex CLI 0.179.0 和 Claude Code 2.1.353 的安裝、重裝與同一路徑 0.5.0 升級。舊報告可匯入，1.0 報告驗證已涵蓋原始檔異動、校驗碼不符、HTML 被改動，以及覆核表欄位變更或重複項。新測試也涵蓋低對比、獨立合成對照、跨圖補查達上限、無有效比較及只拆圖情境。未測試付費對話、主機登入或官方商店上架。

[雙圖驗收](benchmarks/v1.md)列出所有類別。對先前保存的真實文獻快照重放，報告保留未取得候選與部分涵蓋的提醒。OCR 已用固定的英文語言檔測試，掃描小字仍有誤讀。CI 會核對語言檔 SHA-256 後使用它。[升級與資料交接](docs/v1.md)說明現有及新增欄位的限制。

各平台以 [GitHub Actions](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml) 對應提交為準。公開安裝沿用 GitHub，未選定新授權。

## 0.5.0　細查、雙語報告與本機圖庫

2026-12-21，macOS 本機 62 項測試通過，包含以本機 eng.traineddata 處理掃描 PDF。未提供 SCIFIGTRACE_TEST_TESSDATA 的環境略過該項辨識測試，仍測試缺少語言檔時是否明確停止。使用獨立設定分別在 Codex CLI 0.179.0 與 Claude Code 2.1.353 安裝外掛、從安裝目錄執行小鼠範例與圖庫、再檢查重裝。未驗證付費對話。各平台以 [GitHub Actions](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml) 的實際結果為準。

[0.5 細查、獨立資料與失敗案例](benchmarks/v05.md)

## 0.4.1　安裝與雙語文件

2026-12-21，macOS Apple Silicon。以空快取及獨立設定檔測試 Python 3.12.8、uv 0.11.24、Codex CLI 0.179.0 和 Claude Code 2.1.353。驗證以 CLI 註冊外掛、兩個技能檔及安裝內容、文獻引擎 --help、小鼠 PDF 的鏡像配對和 HTML 報告。未發送付費模型請求。判圖演算法沿用 0.4.0。HTML 主要為繁體中文。

| 檢查項目 | 結果 |
|---|---|
| 依賴 | 乾淨的 pip 虛擬環境和 uv 分別產生一致的示範報告。離線空快取且缺少套件時，安裝器會提早停止。 |
| 本機安裝 | 兩個主機各自安裝、同來源重裝、含中文和空格的來源與報告路徑均已測試。不同來源會在註冊前停止。缺少隱藏市集檔、CLI 顯示停用等情境另以模擬指令測試。 |
| 範例 | [中文](samples/README.md)和[英文](samples/README.en.md)都有小鼠參考解答、合成折線圖與膠片接縫指令。 |
| 未涵蓋範圍 | 未驗證 AI 服務登入、自然語言路由、組織管制環境、所有作業系統或套件版本。Claude Code 本機安裝驗證通過。官方目錄另有 LICENSE 缺漏與圖示提醒，本次未提交上架。 |

在安裝 Python 依賴與兩個 CLI 後，執行 `python -B tests/host_smoke.py` 可用暫存設定重跑。各平台狀態見 [GitHub Actions](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)。[離線測試](tests/)另涵蓋 CLI 失敗及 README 本地連結。範例中的匹配點數會因環境變化，驗收只要求預先安排的鏡像配對和可讀報告。

## 0.4.0　多尺度檢查與重跑驗證

[完整測試紀錄](benchmarks/v04.md)包含第一輪未通過的結果、最終 600 張對照、定位核對、運行時間與預設模式的選擇。另見[使用選項](docs/modes.md)和[改善計畫](PLAN.md)。

## 0.3.0　圖內重複與小鼠照片

加入圖內鏡像比對，報告列出對齊方式與框占各圖的面積。詳見[600 張研究圖的評估、分母與重跑方式](benchmarks/README.md)和[小鼠案例](samples/README.md)。2026-12-21 在 macOS 以獨立設定目錄實測 Codex CLI 0.179.0-alpha.5.1 與 Claude Code 2.1.288 安裝，分別用兩者快取內的腳本處理示範 PDF，產生的報告和影像逐檔一致。測試沒有呼叫付費模型。

以下各節保留舊版紀錄，請依標題區分版本與測試範圍。

## 0.2.0　公開文獻流程

2026-12-21。測試環境為 macOS Apple Silicon，Python 3.12 隔離環境只需 NumPy、Pillow、OpenCV 及 PyMuPDF 等運算依賴。確認沒有安裝 lcdda、lcdda_ingest 或 mcp_second_brain。幾何規則保留原授權，解析不連線任何內部資料庫。

### 先前發表文獻的公開檢索

測試目標是 [PLOS Biology 2022](https://doi.org/10.1371/journal.pbio.3001783)。目的是驗證流程，不涉及對作者或機構的指控。

1. 只提供 DOI 時，程式使用末位作者公開 ORCID 與 QUEST Center for Responsible Research 署名推定查詢條件，出版日期取 2017-01-01 至 2022-09-11。查到 4 筆，設限嘗試 1 篇，完成 1 篇比較。此測試沒有涵蓋所有合作者。
2. 另一次指定同一 ORCID、較短詞彙 QUEST Center，時段 2018-01-01 至 2022-09-11。查到並讀取 13 筆，2 筆未列為可取的開放 PDF。11 筆可嘗試，其中 PMC9188010 有多個合格版本，未自動選擇。下載 10 篇。PMC8324210 沒有可配對的圖像或折線，實際比較 9 篇。
3. 納入目標後共讀取 11 篇、161 頁，定位 59 個圖表區。目標 6 個原始影像資源和 1 個合成圖區，對照 44 個影像項目，共比較 308 對，當中可做局部檢查 287 對。本次未出現達門檻的跨篇候選。有 11 項拆圖或圖說提醒，沒有可自動比較的折線。無法從這個結果認定圖片真實或排除其他重用。
4. 只在已取回子集核對作者與單位。兩次檢索的詞彙與起始日期不同，不能把差額精確歸因於某一條件。

### 同一主圖在 PDF 與 PMC 媒體檔的核對

| 案例 | 確認結果 | 說明 |
|---|---|---|
| 開發案例 PMC9518894 | 6/6 | 僅抽取內嵌圖時 5/6。增加混合版面合成圖後找回 Fig. 5。 |
| 另一篇 [PMC8041175](https://doi.org/10.1371/journal.pbio.3001161) | 13/13 | 此文未用於設定演算法或門檻。169 對中有 13 個對應圖號的命中，另有 1 個跨圖號匹配。人工檢視對應框，Fig. 13 與 Fig. 5 命中的是共用標題文字，對實驗影像重用而言是誤報。 |

這是兩篇同刊論文的圖像找回測試。每幅圖對應一個已知圖號，沒有獨立確認造假的正負樣本。結果不能換算為造假偵測的敏感度或特異度。

可依 [PMC 資料說明](https://pmc-oa-opendata.s3.amazonaws.com/README.txt) 取得各自版本的 JSON、PDF 和 media_urls 中的 gNNN.jpg。保留原始檔名後執行 `python3 -B tests/public_pairs.py metadata.json article.pdf images/ new-report`。程式會先核對檔案校驗值，再輸出 validation.json 與逐圖報告。安裝包不含這些資料。

### 工程測試

20 項測試涵蓋原有 11 項及 9 項文獻測試，包括同一作者與單位連結、日期與去重、機構別名、作者推定、本機檔案完整性、錯誤 DOI 與撤稿排除、分頁、未公開稿件資訊不進查詢，以及只做目標對照的離線重跑。兩平台使用相同的比對引擎。使用方式見 README.md。

---

## 0.1.0　試用版紀錄

2026-12-21，在 macOS Apple Silicon 上驗證。範圍限於工程功能與個案檢查，尚未取得帶真值的獨立研究影像庫來估計敏感度、特異度或誤報率。

### 比較 PDF 拆圖

以 [Paper Image Forensics 的 extract_images_from_pdf](https://github.com/LezheGao/paper-image-forensics/blob/main/forensics.py) 為參照，只執行其內嵌圖抽取函式。以 lcdda 當前兩套 Python 環境中內容相同的 geom-9 做幾何比較。兩者的計數單位不同。未測 ELIES 的 YOLO 子圖分割，也沒有比較各產品的整體準確率。

| 輸入 | 內嵌圖抽取 | lcdda 原版幾何規則 | 外掛結果 |
|---|---|---|---|
| 6 頁測試 PDF | 2 個點陣物件 | 4 幅圖、1 張表 | 5 個有圖說的區域、2 張比對影像、3 條可檢查的折線。純文字頁未產生圖表區。 |
| 23 頁 [PLOS Biology 公開論文](https://doi.org/10.1371/journal.pbio.3001783) | 9 個內嵌項目，包含裝飾及重複資源 | 7 個區域。Fig. 3 圖說未配對，Fig. 5 誤抓了圖中的 Fig. 1A。 | 定位 Fig. 1–6 與 Table 1，保留 6 個獨立影像資源。第 6 頁的 Fig. 3 配對到第 7 頁圖說，標記為待核對。第 11 頁的 Fig. 5 改從圖下緣取圖說。同一 PDF 資源的兩次呈現只有一份比對輸入。 |

這篇論文也用於修正規則，屬開發案例。第 6 頁是點陣圖表，無可直接取得的向量折線。案例 PDF 的 SHA-256 為 `296c3393d5805adac89538e5e0763dc3c6c4898960d11ac5dae56d90fa4b1a5b`。安裝包未包含原文或任何實驗室資料。

### 可重跑的功能測試

```sh
python3 -B -m unittest discover -s tests -v
python3 -B tests/fixtures.py synthetic
python3 -B plugins/figure-audit/skills/screen-figures/scripts/audit.py synthetic/fixture.pdf synthetic/within.png synthetic/overlap.png --out example
```

11 項本機測試涵蓋圖表、同圖與跨圖重疊、檔案相同與方向改變、接縫正負例、重複引用與跨頁圖說、掃描、無法開啟的輸入、容量提示與檔名轉義、輸出保護、低紋理圖及 16 位元灰階顯示。範例應列出 6 個待核對項目，當中 3 個是同向或橫軸反向的折線配對。案例特意共用部分資料，請勿將候選數當作錯誤數。

本機測試環境為 Python 3.12.8、NumPy 2.5.1、Pillow 12.3.0、OpenCV 5.0.0、PyMuPDF 1.28.0。另以 uv 隔離環境確認範例可執行。主機測試採獨立設定目錄及 CLI 安裝，驗證快取所含的程式，沒有送出付費模型請求。未驗證 Windows、Linux 或其他客戶端。

## 模組出處

- lcdda 的 `mcp_second_brain/figures.py`，原檔 SHA-256 為 `ceacff87bfdf48e28f6fe780ccbe312cfb35b00fd1c87b4b28184ca7d5072e0c`。只取 330–1114 行幾何與掃描判斷，改用 pymupdf 匯入，無資料庫、下載和雲端辨識程式。
- [ReproImage](https://github.com/pablosancheznunez/reproimage/tree/f493a7ac94869f43bfec220fb1b19abeb93d6491/src/reproimage) 的 Python 核心。外掛重新提供原檔及解碼像素摘要，另對預覽做相似度比較。
- [Audit Science](https://github.com/marcusbuffett/science-audit/blob/6d42d389aeefb50b8745a056ef9b52bcaf88a88b/batch_scanner/detectors/blot_splice_forensics.py) 的 seams 與同版本 highpass，僅使用垂直接縫方法。沒有載入整套稽核平台、資料庫或其他模型。
- 三項 MIT 授權原文保留在 `plugins/figure-audit/skills/screen-figures/scripts/notices/`。執行期依賴另行安裝，散布前應核對 [PyMuPDF 授權](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright) 及其他依賴條款。
