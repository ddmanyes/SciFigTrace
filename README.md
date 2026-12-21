# SciFigTrace

**繁體中文** · [English](README.en.md)

[![Tests](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml)　**v1.1.0**　·　Codex CLI　·　Claude Code　·　Python 3.11+

**科研圖像查重與跨論文比對**

原名 Figure Audit。沿用 GitHub 網址、技能和 `figure-audit@lab-figure-tools` 外掛識別碼。[升級與覆核](docs/v1.md) · [跨圖驗收](benchmarks/v11.md) · [歷次版本](https://github.com/ddmanyes/figure-audit/releases)

檢查研究論文與原始圖片裡的重複區域，將線索連回頁碼、圖說與對照圖。可以直接在本機跑，也可以安裝為 Codex 或 Claude Code 外掛。**本機引擎無需 lcdda、API 金鑰或私人文獻庫。**

[試跑範例](#試跑範例)　·　[安裝外掛](#從-github-直接安裝)　·　[使用手冊](docs/guide.md)　·　[新版驗收](benchmarks/v11.md)　·　[改善計畫](PLAN.md)　·　[歷次驗證](VALIDATION.md)

![小鼠照片示範。A 與 B 的藍綠框對應同一張照片的鏡像裁切，A 與 C 的橙框只對到背景。](samples/answer.jpg)

上圖取自[小鼠練習](samples/README.md)。A 和 B 是刻意安排的鏡像裁切。A 和 C 也出現警示，但相符處僅是底部碎屑。**請核對框內內容與實驗紀錄。沒有警示仍可能漏掉重複。**

## 1.1 新增跨圖幾何補查

兩張圖若經過非等比例縮放、翻轉或裁切，可先試 `--cross-geometry guarded`。它保留原有警示，先跑同尺度紋理補查，再比對尚未命中的圖對。預設流程不變。兩個外掛與既往文獻重放都可用。

下載專案並安裝 uv 後，在專案根目錄試跑[合成範例](samples/README.md#幾何補查)。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/geometry --cross-geometry guarded --out demo-geometry
```

開啟 `demo-geometry/index.html`。B 使用了 A 的局部區域，經鏡像、縮放和對比調整。C 獨立產生。預期只標出 A 與 B。想減少覆核量可改用 `strict`，要擴大搜尋可用 `explore`。每次請指定新的輸出目錄。

[三種模式與限制](docs/v11.md) · [1.1 驗證結果](benchmarks/v11.md) · [從原目錄升級](docs/v1.md#升級--upgrade) · [覆核表與檔案校驗](docs/v1.md)

## 從 GitHub 直接安裝

先準備 [uv](https://docs.astral.sh/uv/)、Git 及你要用的 [Codex CLI](https://developers.openai.com/codex/cli/) 或 [Claude Code](https://code.claude.com/docs/en/setup)。分析引擎需要 Python 3.11 以上與四個套件，可由 uv 自動準備。CLI 的登入與使用條件由各主機管理。

**Codex** 在終端機執行兩行。

```sh
codex plugin marketplace add https://github.com/ddmanyes/figure-audit.git
codex plugin add figure-audit@lab-figure-tools
```

**Claude Code** 在終端機執行一行。

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/figure-audit.git
```

重新開啟工作階段，試用[範例提示](#範例提示)。[下載小鼠 PDF](https://raw.githubusercontent.com/ddmanyes/figure-audit/main/samples/mice.pdf) 後提供實際路徑。外掛不含練習資料。**每個主機只需選一種安裝來源**。已從 GitHub 安裝者可跳過 `install.py`。若需要安裝前檢查、同時裝兩個主機或已下載 ZIP，可選擇下方[本機安裝](#從-github-直接安裝)。

## 試跑範例

不需安裝外掛或登入 AI 服務。先下載 [ZIP](https://github.com/ddmanyes/figure-audit/archive/refs/heads/main.zip) 並解壓，或使用 Git 取得專案。

```sh
git clone https://github.com/ddmanyes/figure-audit.git
cd figure-audit
```

若使用 ZIP，先進入解壓後含 `install.py` 的 `figure-audit-main` 目錄。所有指令在專案根目錄執行。已安裝 [uv](https://docs.astral.sh/uv/) 時只需一行，首次下載依賴需要網路。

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
| 已知單一圖種 | `--cross-focus blot`、`microscopy` 或 `scatter` | 實驗性選項，須搭配幾何補查，最多再檢查 128 組。膠片可能增加誤報，散點尚未找回額外 EDD 正例。 |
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

在 279 篇 BioFors 論文的 916 組已知重用圖對上，**保守模式多找回 166 組，其中 161 組的兩個框中心都符合標註**。仍有 255 組未警示。這批已用於開發，結果用於回歸核對。

| 同一批圖對 | 1.0 紋理補查 | 1.1 加保守幾何補查 |
|---|---:|---:|
| 標註正例有警示 | 495/916（54.04%） | 661/916（72.16%） |
| 兩側框中心符合標註 | 218/916 | 379/916 |
| 同篇同類未標註配對有警示 | 41/1,830 | 55/1,830 |

未標註配對的警示代表覆核工作量，不能直接估算誤報率。另取 200 篇的人工變換圖對，命中從 32 增至 133，但其中 199 組是膠片。再取 90 篇分層補測，人工變換命中從 35 增至 87，原有配對多出 3 組警示，全是流式圖。流式圖請另核對原始 FCS。[分類結果、限制與重跑步驟](benchmarks/v11.md)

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
