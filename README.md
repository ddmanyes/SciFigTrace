# Figure Audit

[![Tests](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml)　**v0.3.0**　·　Codex CLI　·　Claude Code　·　Python 3.11+

檢查研究論文與原始圖片裡的重複區域，將線索連回頁碼、圖說與對照圖。可以直接在本機跑，也可以安裝為 Codex 或 Claude Code 外掛。**無需 lcdda、API 金鑰或私人文獻庫。**

[試跑範例](#試跑範例)　·　[安裝外掛](#安裝外掛)　·　[使用手冊](docs/guide.md)　·　[基準測試](benchmarks/README.md)　·　[歷次驗證](VALIDATION.md)

![小鼠照片示範。A 與 B 的藍綠框對應同一張照片的鏡像裁切，A 與 C 的橙框只對到背景。](samples/answer.jpg)

上圖取自[小鼠練習](samples/README.md)。A 和 B 是刻意安排的鏡像裁切。A 和 C 也出現警示，但相符處僅是底部碎屑。**請核對框內內容與實驗紀錄。沒有警示仍可能漏掉重複。**

## 試跑範例

先下載 [ZIP](https://github.com/ddmanyes/figure-audit/archive/refs/heads/main.zip) 並解壓，或使用 Git 取得專案。

```sh
git clone https://github.com/ddmanyes/figure-audit.git
cd figure-audit
```

在專案根目錄執行。已安裝 [uv](https://docs.astral.sh/uv/) 時只需一行，首次下載依賴需要網路。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --out demo
```

也可用 Python 虛擬環境。以下指令適用 macOS 和 Linux。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --out demo
```

兩種方式擇一。開啟 `demo/index.html` 查看框選，或讀取 `demo/report.json`。預期會找到 A 與 B，亦可能出現 A 與 C 的背景誤報。重跑請改用新目錄，例如 `--out demo-02`。可先看[原始 PDF](samples/mice.pdf) 和[範例輸出](samples/expected.json)。

## 安裝外掛

先準備好對應 CLI，以及前述 Python 依賴或 uv。請將整個專案保留在固定位置。只需執行下列其中一行。

```sh
python3 install.py codex
python3 install.py claude
python3 install.py both
```

安裝器會註冊本機市集 `lab-figure-tools` 並安裝外掛。重新開啟工作階段後，在專案目錄貼上適合的指令。其他目錄請提供檔案的完整路徑。

| 任務 | Codex | Claude Code |
|---|---|---|
| 離線查圖 | `$screen-figures 檢查 samples/mice.pdf，分別解釋 A、B、C 的比對結果。` | `/figure-audit:screen-figures 檢查 samples/mice.pdf，列出重疊位置與可能誤報。` |
| 搜尋既往文章 | `$compare-publications 以 DOI 10.1371/journal.pbio.3001783 查找同作者與機構的既往論文並對圖。` | `/figure-audit:compare-publications 查 DOI 10.1371/journal.pbio.3001783 的既往論文，列出實際比較的篇數。` |

## 讀取範圍與限制

- **本機影像**　支援 PDF、PNG、JPEG、TIFF、BMP、WebP。可找整圖、旋轉、鏡像、局部重疊及同圖複製，另可用 `--blot` 檢查獨立膠片的垂直接縫。
- **論文圖表**　保留頁面與圖說，檢查部分向量折線。掃描頁沒有 OCR，表格與點陣圖數值需人工查核。
- **公開檢索**　只有指定搜尋才會向 [Europe PMC](https://europepmc.org/) 與 [PMC Open Data](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) 查詢。作者與機構可能有同名或別名，索引缺漏和全文授權都會影響涵蓋率。
- **隱私**　本機比對引擎不傳送影像。報告包含原圖與文字，交由 AI 主機讀取的內容受該主機資料政策約束。機敏稿件可直接使用本機 Python 和瀏覽器。
- **判讀**　工具找的是影像關係，不能判定研究造假、是否為同一隻鼠、動物數量或 AI 生成。請索取原檔、拍攝紀錄、樣本對照表及圖說，排除合理的共同對照與放大展示。

## 實測表現

對[公開研究圖資料](https://huggingface.co/datasets/Emulated-Inc/copymove)的兩組固定抽樣，逐張檢查圖內複製。以下每列的正、負樣本各半。

| 分組 | 找到重複 | 漏判 | 誤報 |
|---|---:|---:|---:|
| 首批 400 張 | 47 / 200 | 153 / 200 | 3 / 200 |
| 留出 200 張 | 30 / 100 | 70 / 100 | 0 / 100 |

**建議把警示用作人工複核的起點。** 留出組仍漏掉七成標註案例。此測試只涵蓋單圖內的複製，無法估計跨論文查重、膠片接縫或動物辨識的效能。完整方法、環境、重跑指令與 24 個小鼠測試見[基準測試](benchmarks/README.md)。

## 開發與來源

```sh
python -B -m unittest discover -s tests -v
```

離線測試不需下載外部影像集。第三方程式的原始授權見 [notices](plugins/figure-audit/skills/screen-figures/scripts/notices/)，方法出處和依賴說明見[驗證紀錄](VALIDATION.md)。小鼠照片出處與使用說明見[範例頁](samples/README.md)。
