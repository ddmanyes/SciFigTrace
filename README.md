# SciFigTrace

**繁體中文** · [English](README.en.md)

[![Tests](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)　**v1.5.0**　·　Codex CLI　·　Claude Code　·　Python 3.11+

**科研圖像查重與跨論文比對**

GitHub 專案已更名為 [ddmanyes/SciFigTrace](https://github.com/ddmanyes/SciFigTrace)。為相容既有安裝，外掛識別碼仍為 `figure-audit@lab-figure-tools`。[升級與覆核](docs/v1.md) · [跨圖驗收](benchmarks/v15.md) · [歷次版本](https://github.com/ddmanyes/SciFigTrace/releases)

檢查研究論文與原始圖片裡的重複區域，將線索連回頁碼、圖說與對照圖。可以直接在本機跑，也可以安裝為 Codex 或 Claude Code 外掛。**本機引擎無需 lcdda、API 金鑰或私人文獻庫。**

[試跑範例](#試跑範例)　·　[Western blot](#western-blot-查重範例)　·　[安裝外掛](#從-github-直接安裝)　·　[使用手冊](docs/guide.md)　·　[新版驗收](benchmarks/v15.md)　·　[改善計畫](PLAN.md)　·　[歷次驗證](VALIDATION.md)

![小鼠照片示範。A 與 B 的藍綠框對應同一張照片的鏡像裁切，A 與 C 的橙框只對到背景。](samples/answer.jpg)

上圖取自[小鼠練習](samples/README.md)。A 和 B 是刻意安排的鏡像裁切。A 和 C 也出現警示，但相符處僅是底部碎屑。**請核對框內內容與實驗紀錄。沒有警示仍可能漏掉重複。**

## Western blot 查重範例

### 1.5　條帶相似，細紋也相同嗎？

先挑一小批 Western blot 圖。`western-texture` 保留既有警示，對尚未命中的圖，以整排條帶或兩塊分開的區域對齊，再比對避開明顯邊緣的細紋。以下兩個範例的條帶看起來都很像，判讀結果卻不同。

下載 [main ZIP](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip) 並解壓，在專案根目錄用 [uv](https://docs.astral.sh/uv/) 執行。首次使用可能需要下載依賴。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/texture --cross-review western-texture --out demo-texture
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/insufficient --cross-review western-texture --out demo-insufficient
```

- **[共用像素](samples/western-blot/texture/)**　開啟 `demo-texture/index.html`，應只有 A/B 出現 F001 警示。C 為獨立產生的對照。
- **[輪廓相似、細紋獨立](samples/western-blot/insufficient/)**　預期零警示。[C001](samples/blot-insufficient.png) 另列於「細紋證據不足」和 `review_candidates`，不列入 `review.csv` 或警示總數。

![合成條帶在寬高分別縮放後仍有相符的細紋](samples/blot-texture.png)

最後補查最多處理 16 組未命中圖對。顯微與巨觀圖可選 `general-multiscale`，流式圖可選 `facs-multiscale`。密集流式圖一對可能要數分鐘，建議先跑一對。三種模式都要手動啟用。[設定與判讀](docs/v15.md) · [驗收與限制](benchmarks/v15.md)

### 1.4　貼邊泳道與反向搜尋

若膠片裁切很緊，或相鄰泳道看起來連成一片，可選 `--cross-review western-deep`。它會保留先前結果，再找靠近邊界和輪廓重疊的條帶，最後對仍未命中的圖對交換搜尋順序。一般圖片可選 `general-deep`。兩者都要手動啟用，也會增加人工覆核量。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/edge --cross-review western-deep --out demo-edge
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/reverse --cross-review western-deep --out demo-reverse
```

兩組合成範例都應只標出 A/B。打開 `demo-edge/index.html` 可看貼近上緣的條帶。`demo-reverse/index.html` 的 B → A 表示搜尋順序，實線主框與虛線支持框仍按原圖順序顯示。C 是獨立產生的對照。

![兩張膠片上緣的對應條帶](samples/blot-edge.png)

[反向搜尋報告截圖](samples/blot-reverse.png) · [預期位置](samples/README.md#western-blot-查重範例) · [選項與限制](docs/v14.md) · [驗收結果](benchmarks/v14.md)

### 1.3　泳道鏡像與雙區塊縮放

選出要互相比對的 Western blot 膠片，使用 `--cross-review western`。程式保留整圖和一般補查的結果，再找兩處位移一致的紋理。若仍未命中，會分別校正泳道寬、高，比對單一條帶。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/mirrored --cross-review western --out demo-mirrored
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/scaled --cross-review western --out demo-scaled
```

![A 第 2 道與 B 第 5 道經左右翻轉及寬高校正後相符](samples/blot-mirrored.png)

- **單一泳道**　開啟 `demo-mirrored/index.html`。A 第 2 道與 B 第 5 道相符，兩者經過左右翻轉及不同幅度的寬高變化。
- **兩個區塊**　開啟 `demo-scaled/index.html`。A 的兩處紋理在 B 中放大 1.25 倍。實線標出主框，虛線標出支持相同位移的另一處。[查看報告](samples/blot-scaled.png)

各次預期只有 A/B 一組警示，C 是獨立對照。重跑請換新的輸出目錄。混合 PDF 請先核對拆出的子圖。判讀時請比對泳道標示、原始曝光圖及共用對照。要查**同張膠片內**的重複條帶或接縫，請用 [`--blot`](samples/README.md#單圖比對)。

[模式選擇與限制](docs/v13.md) · [輸入圖與預期位置](samples/README.md#western-blot-查重範例) · [驗收結果](benchmarks/v13.md)

## 1.2 流式圖查重

想查兩張流式圖是否共用一小塊散點，先用 `--cross-review facs`。它保留既有警示，在密集點群中尋找位移一致的局部區塊，也能替部分整圖警示補上位置。**實線是主框，虛線是支持同一位移的區塊**。這些框只標示比對線索，請核對文字、門線、共用對照與原始 FCS。

下載專案後，在根目錄用 [uv](https://docs.astral.sh/uv/) 執行。首次下載依賴需要網路。範例為自製合成圖，無需登入 Codex 或 Claude。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
```

![合成流式圖 A 與 B 的實線主框和虛線支持框](samples/flow-evidence.png)

開啟 `demo-flow/index.html`。預期只有 A、B 一組警示。C 有相同的框線與門線，點群獨立產生。實際使用請以選好的流式圖取代 `samples/flow`，並指定新的輸出目錄。混合 PDF 請先核對拆出的子圖，程式不自動判斷圖類。

| 要檢查的影像 | 建議選項 |
|---|---|
| 流式圖，包含密集散點 | `--cross-review facs`，最多補查 128 組 |
| 少量疑似縮放或極小的流式圖區域 | `--cross-review facs-deep`，最多 16 組，較慢且可能增加警示 |
| 一般跨圖小區域 | `--cross-review general`，要求三個分離的內部區塊 |
| 膠片或一般圖片深入複核 | `--cross-review western-deep` 或 `--cross-review general-deep`，最多複核 128 組 |
| 同類圖對最後補查 | `--cross-review western-texture`、`general-multiscale` 或 `facs-multiscale`，最多 16 組未命中配對 |
| Western blot 跨圖比對 | `--cross-review western`，最多複核 128 組 |
| 舊版膠片或顯微圖專項 | `--cross-review blot` 或 `--cross-review microscopy`，含探索性專項 |

以上擇一，均含 1.1 的保守幾何與紋理補查。未指定時沿用原流程。兩個外掛和離線文獻重放均可用。[操作與原始 FCS 比對](docs/v12.md) · [結果與限制](benchmarks/v12.md) · [產生範例](samples/flow.py) · [原有幾何模式](docs/v11.md)

## 從 GitHub 直接安裝

先準備 [uv](https://docs.astral.sh/uv/)、Git 及你要用的 [Codex CLI](https://developers.openai.com/codex/cli/) 或 [Claude Code](https://code.claude.com/docs/en/setup)。分析引擎需要 Python 3.11 以上與四個套件，可由 uv 自動準備。CLI 的登入與使用條件由各主機管理。

**Codex** 在終端機執行兩行。

```sh
codex plugin marketplace add https://github.com/ddmanyes/SciFigTrace.git
codex plugin add figure-audit@lab-figure-tools
```

**Claude Code** 在終端機執行一行。

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/SciFigTrace.git
```

重新開啟工作階段，試用[範例提示](#範例提示)。[下載小鼠 PDF](https://raw.githubusercontent.com/ddmanyes/SciFigTrace/main/samples/mice.pdf) 後提供實際路徑。外掛不含練習資料。**每個主機只需選一種安裝來源**。已從 GitHub 安裝者可跳過 `install.py`。若需要安裝前檢查、同時裝兩個主機或已下載 ZIP，可選擇下方[本機安裝](#從-github-直接安裝)。

## 試跑範例

不需安裝外掛或登入 AI 服務。先下載 [ZIP](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip) 並解壓，或使用 Git 取得專案。

```sh
git clone https://github.com/ddmanyes/SciFigTrace.git
cd SciFigTrace
```

若使用 ZIP，先進入解壓後含 `install.py` 的 `SciFigTrace-main` 目錄。所有指令在專案根目錄執行。已安裝 [uv](https://docs.astral.sh/uv/) 時只需一行，首次下載依賴需要網路。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

也可用 Python 虛擬環境。以下指令適用 macOS 和 Linux。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

Windows PowerShell 若已安裝 Python 3.12，可使用下列指令，無需啟用環境。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

以上方式擇一。這個練習使用細查模式和小鼠前景提示。開啟 `demo/index.html` 或英文版 `demo/index.en.html`，可依類型篩選和放大核對，或讀取 `demo/report.json`。預期會找到 A 與 B，亦可能出現 A 與 C 的背景誤報。重跑請改用新目錄，例如 `--out demo-02`。可先看[原始 PDF](samples/mice.pdf) 和[範例輸出](samples/expected.json)。

## 安裝外掛

此方式以本機資料夾作為市集。請保留整個專案和隱藏的 `.agents`、`.claude-plugin` 目錄。先準備對應 CLI 和上面的環境。安裝前可執行 `python3 install.py both --check`，只裝一邊就把 `both` 改成 `codex` 或 `claude`。檢查不會註冊或安裝外掛，必要時 uv 會下載套件。

以下三行擇一。Windows 使用 `.\.venv\Scripts\python.exe` 取代 `python3`。

```sh
python3 install.py codex
python3 install.py claude
python3 install.py both
```

看到 `Verified / 已安裝並核對` 表示主機回報外掛已啟用且版本符合。重新開啟工作階段。若只安裝在虛擬環境，請從該環境開啟 CLI 或指定虛擬環境的 Python 完整路徑。

### 常見問題

- **找不到 CLI**　先用 `codex --version` 或 `claude --version` 確認指令可用。安裝器需要支援 `plugin marketplace list --json` 和 `plugin list --json` 的版本。驗證版本為 Codex CLI 0.179.0 和 Claude Code 2.1.353。
- **同名市集**　執行 `codex plugin marketplace list` 或 `claude plugin marketplace list`。本機安裝請在原資料夾更新後重跑，安裝器會保留不同來源。Claude Code 若仍顯示舊版，可在確認來源後執行 `claude plugin update figure-audit@lab-figure-tools`。
- **找不到依賴或版本不符**　執行上方試跑，再跑 `--check`。若主機仍未啟用，查看 `codex plugin list --json` 或 `claude plugin list --json`。安裝兩邊時若後者失敗，先前成功的安裝會保留。詳見[手冊與移除方法](docs/guide.md)。
- **找不到範例**　`samples/mice.pdf` 在專案內。若只安裝外掛，請另下載 PDF，將提示中的相對路徑改為實際位置。[更多範例](samples/README.md)包含合成圖表和膠片。

## 範例提示

在專案目錄貼上適合的指令，或提供檔案的完整路徑。

| 任務 | Codex | Claude Code |
|---|---|---|
| Western blot | `$screen-figures 用 --cross-review western 比對 samples/western-blot/mirrored，說明翻轉方向和泳道位置。` | `/figure-audit:screen-figures 用 --cross-review western 比對 samples/western-blot/scaled，說明主框、支持框和對照。` |
| 流式圖 | `$screen-figures 用 --cross-review facs 比對 samples/flow，說明實線、虛線及控制圖。` | `/figure-audit:screen-figures 請檢查 samples/flow 的局部散點重複，列出新增警示與補定位數。` |
| 離線查圖 | `$screen-figures 對 samples/mice.pdf 的小鼠照片做多區域細查，分別解釋 A、B、C 的比對結果。` | `/figure-audit:screen-figures 對 samples/mice.pdf 的小鼠照片做多區域細查，列出重疊位置與可能誤報。` |
| 跨圖縮放或翻轉 | `$screen-figures 用保守幾何補查比對 samples/geometry，列出警示與略過組數。` | `/figure-audit:screen-figures 用 --cross-geometry guarded 檢查 samples/geometry，說明匹配框。` |
| 搜尋既往文章 | `$compare-publications 以 DOI 10.1371/journal.pbio.3001783 查找同作者與機構的既往論文並對圖。` | `/figure-audit:compare-publications 查 DOI 10.1371/journal.pbio.3001783 的既往論文，列出實際比較的篇數。` |

## 檢查選項

| 想要檢查的內容 | 指令選項 | 注意事項 |
|---|---|---|
| 日常初篩 | `--mode classic`（預設） | 保留 0.3 的檢查方式，圖內小區域容易漏判。 |
| 同圖內的微小複製、旋轉或鏡像 | `--mode enhanced` | 增加多尺度區塊及部分原始尺寸檢查，規律圓點或標記可能誤報。 |
| 同一張圖的多個區域 | `--mode detailed` | 每張最多八組圖內線索。加 `--blot` 可另列最多八組條帶。 |
| 兩張圖的同尺度區塊 | `--cross-detail` | 對尚未命中的配對補查平移和水平鏡像，最多 512 組。可搭配既往文獻查詢。 |
| 不同尺度與方向 | `--cross-geometry guarded` | 也可用 `strict` 或 `explore`。幾何補查上限 512 組，另計原本的紋理補查。 |
| Western blot 跨圖查重 | `--cross-review western` | 選取同類膠片，檢查泳道與紋理。[方法與涵蓋範圍](docs/v13.md) |
| 流式圖或一般跨圖 | `--cross-review facs`、`facs-deep`、`general`、`blot` 或 `microscopy` | 包含保守幾何，勿和舊專項併用。[選項與限制](docs/v12.md) |
| 已知單一圖種 | `--cross-focus blot`、`microscopy` 或 `scatter` | 實驗性選項，須搭配幾何補查，最多再檢查 128 組。膠片可能增加誤報，舊 scatter 未增加 EDD 警示，流式圖請先試 `--cross-review facs`。 |
| PDF 子圖 | `--panels` | 在合成點陣圖找留白或分離區塊，保留頁碼和座標。 |
| 掃描文字 | `--ocr-dir DIR --ocr-lang eng` | 使用指定的本機語言檔，數字與符號仍須人工複核。 |
| 淺底單隻深色小鼠 | `--mouse --mouse-dark` | 只適用符合條件的影像，不能辨識個體。 |
| 跨論文歷史圖庫 | `catalog.py` | 可將已完成的報告加入私人 SQLite 圖庫，離線搜尋整圖。 |
| 小鼠照片 | `--mouse` | 提供可查看的前景遮罩，另標記可能只對到背景的警示。 |
| 原始 Western blot | `--blot` | 同張膠片的條帶紋理與垂直接縫分開列出。 |
| 多次論文比對 | `--index-dir private-index` | 在私人目錄重用 SIFT 特徵，仍會重算所有指定配對。 |
| 選配深度特徵 | `--xfeat-dir models/xfeat` | 需另行準備 ONNX Runtime 和固定模型，開發集未見額外定位收益。 |

詳見[各模式用法與範圍](docs/modes.md)。用自然語言要求「增強查重」也可觸發多尺度檢查。

## 讀取範圍與限制

- **本機影像**　支援 PDF、PNG、JPEG、TIFF、BMP、WebP。可找整圖、旋轉、鏡像、局部重疊及同圖複製，另可用 `--blot` 檢查獨立膠片的條帶及垂直接縫。
- **論文圖表**　保留頁面與圖說，檢查部分向量折線。掃描頁可選用本機 OCR，表格與點陣圖數值需人工查核。
- **公開檢索**　只有指定搜尋才會向 [Europe PMC](https://europepmc.org/) 與 [PMC Open Data](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) 查詢。作者與機構可能有同名或別名，索引缺漏和全文授權都會影響涵蓋率。
- **隱私**　本機比對引擎不傳送影像。報告包含原圖與文字，交由 AI 主機讀取的內容受該主機資料政策約束。機敏稿件可直接使用本機 Python 和瀏覽器。
- **判讀**　工具找的是影像關係，不能判定研究造假、是否為同一隻鼠、動物數量或 AI 生成。請索取原檔、拍攝紀錄、樣本對照表及圖說，排除合理的共同對照與放大展示。

## 實測表現

重跑 279 篇、916 組曾用於開發的 BioFors EDD 標註圖對。依已知圖類指定模式，膠片與凝膠用 `western-texture`，顯微及巨觀圖用 `general-multiscale`，流式圖用 `facs-multiscale`。預設模式不變。

| 指標 | 1.4 深入模式 | 1.5 指定模式 |
|---|---:|---:|
| Blot/Gel 有警示 | 406/463（87.69%） | **417/463（90.06%）** |
| Blot/Gel 雙側主框中心符合標註 | 243/463 | 254/463 |
| 全部標註圖對有警示 | 822/916（89.74%） | **840/916（91.70%）** |
| 全部雙側主框中心符合標註 | 553/916 | 570/916 |
| 全部漏檢 | 94 | 76 |
| 全批同篇對照有警示 | 301/4,745 | 322/4,745 |
| 全批跨篇錯配有警示 | 12/3,831 | 12/3,831 |

**原漏檢 57 組 Blot/Gel 中，新增 11 組警示，分布於 8 篇。** 9 組由整排條帶定位，2 組來自分離區塊。11 組雙側主框中心均符合標註，其中 6 組的標註範圍很大。另 5 組細紋不足，仍算在 46 組漏檢內。所有圖類共新增 18 組警示，其中 17 組通過定位檢查。

若改用更嚴格的面積檢查，11 組新增 Blot/Gel 警示中，只有 **3 組**在兩張圖的主框與標註框交並比（IoU）都達到 0.50。圖框適合指出核對位置，完整重複範圍仍需人工確認。

這些是已拆圖的開發資料，混合多種膠片與凝膠。對照尚未逐一裁決，只能估計覆核量。無法單獨推算 Western blot 靈敏度、未知 PDF 準確率或誤報率，警示不能判定造假。[詳細結果與重跑方式](benchmarks/v15.md) · [1.4 驗收](benchmarks/v14.md)

### 先前的流式圖驗收

1.2 流式圖主模式共提示 77/82 組，53/82 組雙側定位符合。流式圖原本漏檢 22 組中有 18 組來自同一篇。另選 `facs-deep` 時，共提示 80/82 組、55/82 組位置符合，原同篇流式對照多 1 組警示。主模式在擴大測試的 5,707 組未標註流式圖中增加 41 組警示。未標註圖對只能估計覆核量。框中心符合也無法說明整個重複範圍。這些數字不能當作研究造假的判定率。[完整測試、來源分組與限制](benchmarks/v12.md) · [1.1 結果](benchmarks/v11.md)

在另 14 篇的人工放大測試中，1.2 倍剛好是搜尋倍率之一。主模式定位 5/14，深入模式定位 12/14。這是追加的機制測試，不能外推到其他縮放倍率。

0.5 的 [400 張配對實測](benchmarks/v05.md)中，細查多找到 8 張正例，誤報仍是同兩張對照。警示總數從 138 增至 240 筆，需更多人工複核。預設仍使用 `classic`。

| 單圖內複製模式 | 正例命中 | 兩框通過定位 | 誤報 | 標註區域小於全圖 5% |
|---|---:|---:|---:|---:|
| enhanced | 136/200 | 131/200 | 2/200 | 60/117 |
| detailed | 144/200 | 139/200 | 2/200 | 67/117 |

另外在 BioFors 54 篇論文的 102 張已標記圖上，細查命中 51 張，46 張通過另一套框中心定位核對。KOMP 保留的 769 張影格中，深色小鼠模式有 700 張的前景 IoU 達 0.5。這是單一環境的分割表現，無法代表造假辨識或動物身分判定。[前版結果](benchmarks/v04.md)。

## 開發與來源

```sh
python -B -m unittest discover -s tests -v
```

離線測試不需下載外部影像集。第三方程式的原始授權見 [notices](plugins/figure-audit/skills/screen-figures/scripts/notices/)，方法出處和依賴說明見[驗證紀錄](VALIDATION.md)。小鼠照片出處與使用說明見[範例頁](samples/README.md)。
