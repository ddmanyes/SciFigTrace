# SciFigTrace

**繁體中文** · [English](README.en.md)

[![Tests](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)　**v1.5.0**　·　Codex CLI　·　Claude Code　·　Python 3.11+

**投稿前，找出論文中可能重複使用的照片、Western blot 泳道和流式圖。**

SciFigTrace 會比對論文 PDF 和原始圖檔，將相似區域並排標示，讓你回到頁碼、圖說和原檔核對。適合研究團隊在組圖時自查，也適合審稿人整理需要向作者確認的圖對。

[看圖解](#western-blot-查重範例) · [全部範例](samples/README.md) · [快速試跑](#試跑範例) · [安裝外掛](#安裝外掛) · [公開論文案例](#公開論文實測) · [檢測表現](#實測表現)

## 能幫你查什麼？

| 遇到的問題 | SciFigTrace 怎麼幫忙 |
|---|---|
| 同一張照片裁切或翻轉後，出現在不同組別？ | 比對整圖和局部區域。小鼠照片可加看前景遮罩，分辨框到鼠身還是墊料。 |
| 兩排 Western blot 看起來很像？ | 比較單一泳道、成組條帶和背景細紋，把細節不足的候選分開列出。 |
| 流式圖共用座標軸，散點也重複了嗎？ | 比對局部點群，標出哪些區域支持相同的位移，方便逐一放大檢查。 |
| 這張圖在團隊以前的論文出現過嗎？ | 可查本機圖庫，或指定 DOI 搜尋同作者、同機構的公開論文，查看實際比對過的圖版。 |

**可在本機完成。** 安裝依賴後，直接用 Python 就能離線檢查，無需 AI 帳號、API 金鑰或私人文獻庫。Codex 和 Claude Code 外掛使用同一套引擎。

**每筆結果都能回查。** 用中英文 HTML 放大看圖，從 JSON 查看座標和檢查範圍，再用 CSV 記錄覆核意見。若兩張圖共用對照，仍需查閱圖說和實驗紀錄，才能判斷是否合理。

## Western blot 查重範例

**把 A 的第 2 道左右翻轉、縮放、加上雜訊，再放進 B 的第 5 道，還找得到嗎？** 這是刻意製作的合成練習。C 是另外產生的對照圖。

![原圖 A、B、C。橘色虛線是已知的複製範圍，青色實線是 F001 實測位置。兩個框分別落在 A 第 2 道與 B 第 5 道，C 沒有警示。](samples/walkthrough/mirrored.png)

**命中。** 報告中的 F001 判出左右翻轉，兩個框的中心都在已知複製區內。框只圈出吻合的細節，可能小於實際複製範圍。[看未標記原圖](samples/western-blot/mirrored/) · [看報告截圖](samples/blot-mirrored.png)

## 試跑範例

先安裝 [uv](https://docs.astral.sh/uv/)，首次執行可能需要連網下載 Python 與套件。用 Git 取得專案，或[下載含完整範例的 main ZIP](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip)，解壓後進入 `SciFigTrace-main` 並直接執行最後一行。

```sh
git clone https://github.com/ddmanyes/SciFigTrace.git
cd SciFigTrace
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/mirrored --cross-review western --out demo-mirrored
```

開啟 `demo-mirrored/index.html`，找 **F001**，對照上圖第 3 步。重跑請換新的輸出目錄。檢查自己的圖時，把範例路徑換成同類圖檔的資料夾。檢查一般論文 PDF 時，可用下方小鼠範例的指令，換上自己的檔名並移除 `--mouse`。

<details>
<summary>試跑小鼠 PDF、流式圖與另外五組 Western blot</summary>

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mode detailed --mouse --out demo
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/scaled --cross-review western --out demo-scaled
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/edge --cross-review western-deep --out demo-edge
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/reverse --cross-review western-deep --out demo-reverse
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/texture --cross-review western-texture --out demo-texture
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/insufficient --cross-review western-texture --out demo-insufficient
```

[小鼠 PDF](samples/mice.pdf) 的 A 與 B 共用照片，A 與 C 可能只比到墊料。[流式圖圖解](samples/walkthrough/flow.png)會標出移動的點群。最後一組 `insufficient` 應只有待覆核的 **C001**，零筆正式警示。[逐組核對答案](samples/README.md) · [不用 uv 的執行方式](USAGE.md#試跑範例)

</details>

## 公開論文實測

合成練習有製作紀錄，公開論文則要靠已發表的圖版和期刊公告核對。下列三組選自 [Liu 等人的 PLOS ONE 論文](https://doi.org/10.1371/journal.pone.0055487)，以原解析度裁切後各自比對。原文已撤稿，[期刊公告](https://doi.org/10.1371/journal.pone.0194455)列出兩組膠片重複。

| 圖對 | v1.5.0 實測 | 核對結果 |
|---|---|---|
| 5A，P-JAK1 與 STAT3 | 整張裁圖相似，沒有局部框 | **命中**。公告列出這兩排條帶。 |
| 8B 與 8F，長條圖 | 只框到兩張圖的縱軸標題 | **誤報**。框內沒有長條或誤差線。這是本次對資料重用的判讀。 |
| 8C，STAT3 與 P-STAT3 | 已完成比對，沒有警示 | **漏檢**。公告明列這一對。 |

<details>
<summary>展開三組原圖、實測框與核對結果</summary>

![圖 5A 命中，圖 8B 與 8F 只框到縱軸文字，圖 8C 漏檢](samples/walkthrough/published.png)

</details>

[重跑四組案例，含圖 7A 流式圖](samples/published/README.md)

圖版 © 2013 Liu et al.，PLOS ONE 8(1), e55487，CC BY。圖解另加框線與說明。這些是挑選的判讀案例，不能用來估計準確率。

## 安裝外掛

已安裝 Git、uv 和對應 CLI 時，選用下列方式。外掛識別碼為 `figure-audit@lab-figure-tools`。安裝後重開工作階段，將提示中的路徑換成你的檔案位置。

**Codex CLI**

```sh
codex plugin marketplace add https://github.com/ddmanyes/SciFigTrace.git
codex plugin add figure-audit@lab-figure-tools
```

> `$screen-figures 檢查 manuscript.pdf，把重複區域、頁碼與可能只對到背景的結果分開列出。`

**Claude Code**

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/SciFigTrace.git
```

> `/figure-audit:screen-figures 用 --cross-review western 比對 blots 資料夾，標出相似泳道和方向。`

外掛不含練習資料。若使用本機專案安裝，可先執行 `python3 install.py both --check`。每個主機選一種安裝來源即可。[本機安裝與常見問題](USAGE.md#安裝外掛) · [更多提示](USAGE.md#範例提示) · [升級與覆核](docs/v1.md)

## 實測表現

**SciFigTrace v1.5.0 在 916 組已知重複的圖對中找出 840 組，命中率為 91.70%。** 同一批圖對用 [ReproImage 0.1.0](https://github.com/pablosancheznunez/reproimage/tree/f493a7ac94869f43bfec220fb1b19abeb93d6491) 預設整圖比對，命中 264 組（28.82%）。兩者相差 **62.88 個百分點**。

這批圖對取自 BioFors EDD 的 279 篇論文，曾用於開發。SciFigTrace 採用 ReproImage 的整圖比對核心，另做局部檢查。測試時依已知圖種選用專項模式。

命中率以有正式警示的圖對計算。SciFigTrace 的定位符合率另要求兩張圖的主框中心各自落在標註區內。分母都是該列全部圖對。

| 圖種（組數） | 命中率（SciFigTrace 與 ReproImage） | 定位符合率 |
|---|---:|---:|
| 全部圖種 (916) | **91.70%** vs 28.82% | 62.23% |
| 膠片與凝膠 (463) | **90.06%** vs 31.53% | 54.86% |
| 流式圖 (82) | **98.78%** vs 54.88% | 68.29% |
| 顯微圖 (340) | **91.76%** vs 17.65% | 71.76% |
| 巨觀圖 (31) | **96.77%** vs 41.94% | 51.61% |

**更多警示也增加覆核量。** 在 4,745 次同篇對照中，SciFigTrace 提示 322 次，ReproImage 提示 24 次。這些對照尚未逐一裁決，無法據此估計誤報率。

測試使用預先拆好的圖對。結果無法代表整篇新稿件的準確率或單獨的 Western blot 靈敏度。

[整圖比對與覆核量](benchmarks/whole-image.md) · [完整結果與限制](benchmarks/v15.md) · [歷次實測](USAGE.md#實測表現)

## 判讀與隱私

- 支援 PDF、PNG、JPEG、TIFF、BMP、WebP 及部分向量折線。先看報告有沒有略過頁面或配對，表格與圖上的數值仍需人工核對。
- 優先核對框內是實驗內容、共用對照、標籤或背景。沒有警示也可能漏檢。工具無法判定研究造假、動物身分、動物數量或 AI 生成。
- 本機引擎不會上傳圖片。報告含原圖與文字，請妥善保管。指定公開檢索時才會查詢 Europe PMC 與 PMC Open Data。交給 AI 主機的內容受該主機資料政策約束。

[操作與疑難排解](USAGE.md) · [模式選擇](docs/modes.md) · [開發計畫](PLAN.md) · [驗證紀錄](VALIDATION.md) · [第三方聲明](plugins/figure-audit/skills/screen-figures/scripts/notices/) · [版本下載](https://github.com/ddmanyes/SciFigTrace/releases)
