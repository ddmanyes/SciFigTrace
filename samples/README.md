# 範例與答案核對

[English](README.en.md) · [專案首頁](../README.md) · [小鼠照片](#小鼠照片) · [流式圖](#流式圖補查) · [Western blot](#western-blot-查重範例) · [公開論文](published/README.md)

**哪些是已知的轉換？** 小鼠照片和合成圖的製作程式記錄了複製區域，能逐步驗算。公開論文只裁出發表的圖版，另查撤稿公告或核對框內內容，未知原作者的處理過程。

先看未標記原圖，再看製作步驟。把報告的實線框和已知範圍對照，最後檢查有沒有誤標對照圖。下表是 v1.5.0 的實跑結果。每次單獨執行都從 F001 開始編號。**C 圖是輸入對照，C001 是證據不足的候選編號。**

## 小鼠照片

[下載 PDF](mice.pdf) · [原始 A](mice/Black_6_mouse_drinking.jpg) · [原始 C](mice/Black_6_mouse_eating.jpg) · [實測 JSON](expected.json)

試著判斷哪些區域使用同一張照片，哪些只是兩次拍攝時看起來相似的背景。這是教學用排版，沒有實驗分組、處理效果或動物數目的含義。

![三張供查重的小鼠照片](preview.jpg)

在專案根目錄執行，第一次準備 Python 套件時可能需要網路。安裝好依賴後，整個練習可以離線進行。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mode detailed --mouse --out demo
```

也可以在裝好外掛後，將 PDF 交給 `$screen-figures` 或 `/figure-audit:screen-figures`。開啟 `demo/index.html` 查看候選。若目錄已存在，請改用新名稱。

<details>
<summary><b>展開參考答案與誤報原因</b></summary>

![實測的兩組比對框](answer.jpg)

**製作步驟**　從喝水照片 A 取寬度 8–64%、高度 24–80% 的區域，左右翻轉並放大排成 B。C 來自另一張進食照片。

**結果核對**　F001 找到 A/B 的鏡像裁切。F002 框到 A/C 底部的墊料，屬於判斷鼠身重用時的誤報。

- **A 與 B**　B 是 A 的一塊區域，左右翻轉後放大顯示。比對到 169 個特徵點。框占 A 約 27.7%，占 B 約 85.2%。耳朵、毛髮與周圍背景的位置一起吻合。
- **A 與 C**　兩張照片分別取自原作者「喝水」和「進食」的檔案，製作範例時沒有互相貼圖。程式把這組警示標為背景，對應的是底部碎屑，9 個特徵點，框占兩圖各不到 1%。雖然灰階對齊相關係數達 0.973，仍無法由此推斷鼠身影像被重用。
- **B 與 C**　參考環境未出現候選。不同版本 OpenCV 可能改變候選及座標，尤其 A 與 C 剛好達到最低特徵點數。

`I001`、`I002`、`I003` 依序對應 A、B、C。圖上的框來自 [expected.json](expected.json)，框占面積只描述特徵範圍。實際報告按候選逐對展示，這張解答圖將兩組合併，按判讀結果重新配色。JSON 中的相對檔案路徑指向執行後的報告資料夾。

</details>

## 合成圖的製作與實測

| ① 原圖 | ② 已知轉換 | ③ 偵測結果 | ④ 核對 |
|---|---|---|---|
| 流式圖 [A](flow/A.png) [B](flow/B.png) [C](flow/C.png) | 移動點群並將約 28% 像素設白 | [F001 `flow_windows`](flow-evidence.png) | 兩主框在已知區內 |
| 短膠片 [A](strips/A.png) [B](strips/B.png) [C](strips/C.png) | 左右翻轉，亮度加 8 | F001 `cross_texture` | 找到反向紋理 |
| 幾何 [A](geometry/A.png) [B](geometry/B.png) [C](geometry/C.png) | 裁切、翻轉、縮放、改對比 | F001 `cross_geometry` | 找到 A/B 重疊 |
| 鏡像 [A](western-blot/mirrored/A.png) [B](western-blot/mirrored/B.png) [C](western-blot/mirrored/C.png) | 第 2 道翻轉縮放至第 5 道 | [F001 `western_lane`](blot-mirrored.png) | 方向與泳道正確 |
| 雙區塊 [A](western-blot/scaled/A.png) [B](western-blot/scaled/B.png) [C](western-blot/scaled/C.png) | 兩塊各放大 1.25 倍 | [F001 `western_windows`](blot-scaled.png) | 主框與支持框各一 |
| 貼邊 [A](western-blot/edge/A.png) [B](western-blot/edge/B.png) [C](western-blot/edge/C.png) | 縮放靠頂端的泳道 | [F001 `western_lane`](blot-edge.png) | 頂端命中 |
| 反向 [A](western-blot/reverse/A.png) [B](western-blot/reverse/B.png) [C](western-blot/reverse/C.png) | 從 B 放大兩塊到 A | [F001 `western_windows`](blot-reverse.png) | 搜尋順序 B → A |
| 細紋 [A](western-blot/texture/A.png) [B](western-blot/texture/B.png) [C](western-blot/texture/C.png) | 拉伸並加雜訊 | [F001 `western_strip`](blot-texture.png) | 找到共用細紋 |
| 負對照 [A](western-blot/insufficient/A.png) [B](western-blot/insufficient/B.png) [C](western-blot/insufficient/C.png) | 同輪廓、獨立雜訊，再模糊 | [`C001`](blot-insufficient.png) | 零警示，保留候選 |
| 跨圖 [A](western-blot/across/A.png) [B](western-blot/across/B.png) [C](western-blot/across/C.png) | 第 2 道複製至第 5 道，加雜訊 | [F001 `cross_focus`](blot-across.png) | 找到同位置細節 |
| [單圖](western-blot/within.png) | 第 1 道複製至第 4 道 | [F001 `band`](blot-within.png) | 兩道均符合 |

表中每一組 A/B/C 練習都沒有標出 C。可用[短膠片](strips.py)與[幾何範例](geometry.py)的程式核對取樣座標。

## 合成圖表與膠片

在專案根目錄使用已安裝依賴的 Python。請先確認 `synthetic` 是新資料夾，產生器會用固定檔名寫入合成資料。

```sh
python -B tests/fixtures.py synthetic
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py synthetic/fixture.pdf --out reports/charts
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py synthetic/edge.png synthetic/grain.png --blot --out reports/seams
```

- 六頁 PDF 有兩張嵌入圖、三條向量折線。第 2、3 頁的曲線同形，第 4 頁橫軸方向相反。第 5 頁的表格需人工核對。
- 膠片接縫測試只有 `grain.png` 應在 x = 160 出現垂直接縫。合成案例無法評估真實實驗膠片的準確率。

## 進一步測試

在已安裝依賴的環境執行 `python -B -m benchmarks.mouse --mode detailed --out reports/mice`。可在各子目錄打開 `index.html`，例如 `reports/mice/photo-1-mirrored-clone/index.html`。共 24 項，[測試條件與結果](../benchmarks/README.md)分開列出。程式在暫存目錄合成測試案例，三張來源檔案保持不變。

## 照片出處

下列照片在來源頁標為公有領域。檔案依原名保存在 [mice/](mice/)，沒有收錄實驗室或未公開資料。

| 編號 | 照片與出處 | 攝影者 | 用途 |
|---|---|---|---|
| 1 | [Black 6 mouse drinking](https://commons.wikimedia.org/wiki/File:Black_6_mouse_drinking.jpg) | Wualex | PDF 的 A、B 及測試 |
| 2 | [Black 6 mouse eating](https://commons.wikimedia.org/wiki/File:Black_6_mouse_eating.jpg) | Wualex | PDF 的 C 及測試 |
| 3 | [Knockout Mice5006-300](https://commons.wikimedia.org/wiki/File:Knockout_Mice5006-300.jpg) | Maggie Bartlett, NHGRI | 測試用第三張來源 |

[build.py](build.py) 重建示範 PDF，裁切座標為原圖寬度 8% 至 64%、高度 24% 至 80%，再左右翻轉。展示時最長邊 1,000 像素，JPEG 品質 91。[answer.py](answer.py) 依本版 PDF 和參考輸出繪製解答。兩支建置程式會重寫對應示範檔，不需為一般試跑執行。

## 掃描頁練習

原教學 PDF 保留 Figure Audit 字樣以維持檔案一致。在已安裝依賴的環境執行以下指令，對照原頁和三張裁切。回傳 2 提醒核對掃描頁。[OCR 與圖庫](../docs/v05.md)。

```sh
python -B samples/scan.py scanned.pdf
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py scanned.pdf --panels --out reports/scan
```

## 跨圖補查

三張 32 像素高的合成膠片放在 [strips](strips/)。在專案根目錄執行下列指令，預期 F001 找出 A、B 的水平鏡像區塊，C 為獨立對照。實拍膠片有更多干擾，不能用本練習估計準確率。[參考答案及覆核流程](../docs/v1.md)

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/strips --cross-detail --out demo-strips
```

## 幾何補查

[三張合成短圖](geometry/)包含不同大小、亮度及方向的相同區域。在專案根目錄執行。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/geometry --cross-geometry guarded --out demo-geometry
```

以 `index.html` 對照 A 與 B。C 為獨立影像。用 `--cross-detail` 取代幾何選項，另給新輸出目錄即可對照舊流程。[來源範圍與判讀](../docs/v11.md) · [產生程式](geometry.py)

## 流式圖補查

![散點移動前後、已知區域、主框與支持框，最後核對 A/B 和 C](walkthrough/flow.png)

[三張合成圖](flow/)由 [flow.py](flow.py) 產生。A 的 40 × 40 px 區塊從 (33, 43) 移到 B 的 (108, 28)，再以固定隨機種子將其中約 28% 像素設為白色。C 僅共用圖框與門線，點群另行產生，未使用病患或實驗資料。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
```

預期 `demo-flow/index.html` 的 F001 指向 A/B，實線為主框，紫色虛線為支持同一位移的其他位置。C 不應新增候選。[報告截圖](flow-evidence.png) · [參數與限制](../docs/v12.md)

## Western blot 查重範例

這些練習都使用[合成膠片](western-blot/)，泳道由左至右計算。請在專案根目錄執行，重跑時改用新的輸出目錄。安裝專案依賴後可用 `python samples/western_blot.py my-blots` 重建範例。[產生程式](western_blot.py)

### 條帶相似，細紋也相同嗎？

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/texture --cross-review western-texture --out demo-texture
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/insufficient --cross-review western-texture --out demo-insufficient
```

- [共用細紋](western-blot/texture/)　將 A 的 `[24,0,260,44]` 裁切後縮放成 176 × 66 並加上雜訊。應只有 A/B 一筆 `western_strip` 警示，`review_extra_hits=1`，C 獨立產生。[F001 截圖](blot-texture.png)
- [細紋不足](western-blot/insufficient/)　兩張圖輪廓相同，但各自加入不同雜訊後才平滑與縮放。預期零警示，HTML 另有 C001，JSON 的 `review_candidates` 有一筆，覆核表只保留表頭。[C001 截圖](blot-insufficient.png)

整排條帶的搜尋倍率指水平方向，方框保持 A/B 原始順序。[如何判讀](../docs/v15.md)

### 貼邊泳道與反向搜尋

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/edge --cross-review western-deep --out demo-edge
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/reverse --cross-review western-deep --out demo-reverse
```

兩組應各只有 `I001 / I002`（A/B）一筆，C 的紋理獨立產生。改用原本的 `western` 時，兩組應都沒有警示。以下座標從零開始，右界與下界不含在內。驗收時確認框中心落在複製區內，框線大小可有差異。

- [貼邊圖檔](western-blot/edge/)　從 A 的 `[56,0,100,21]` 取樣，縮放並加雜訊後放在 B 的 `[190,0,254,16]`。`demo-edge/report.json` 應有 `lane_proposal=edge`。

![貼邊泳道平移](blot-edge.png)

- [反向圖檔](western-blot/reverse/)　B 的兩塊區域位於 x=60–96、108–144，y=12–32。放大 1.25 倍後放在 A 的 x=450–495、510–555，y=10–35。實線與虛線可互換。`search_order=b_to_a` 只說明交換了搜尋順序，框仍對應原本的 A 和 B。

![反向搜尋的主框和獨立支持框](blot-reverse.png)

[判讀與限制](../docs/v14.md)

### 泳道鏡像與雙區塊縮放

![橘框是製作時的複製區域，實線框來自報告，A 第 2 道對上 B 第 5 道](walkthrough/mirrored.png)

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/mirrored --cross-review western --out demo-mirrored
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/scaled --cross-review western --out demo-scaled
```

[鏡像泳道](western-blot/mirrored/)取 A 第 2 道 (56, 8) 的 44 × 28 px，左右翻轉後縮放到 54 × 24 px，放至 B 的 (195, 10) 並加入雜訊。開啟 `demo-mirrored/index.html`，預期只有 A/B 一組 `western_lane` 警示，方向為 `flip_x`。

![左右翻轉的第 2 道與第 5 道](blot-mirrored.png)

[雙區塊縮放](western-blot/scaled/)取 A 的 (60, 12) 及 (108, 12) 兩個 36 × 20 px 區塊，放大成 45 × 25 px，放至 B 的 (150, 10) 及 (210, 10) 並加入雜訊。開啟 `demo-scaled/index.html`，預期只有 A/B 一組 `western_windows` 警示及一個支持區。兩次都不應標出 C。

![放大 1.25 倍的雙區塊與實線和虛線框](blot-scaled.png)

### 舊版跨圖比對

此獨立練習沿用 `blot`。使用 `western` 可能漏掉這個加入雜訊的單一小區塊，重現舊結果請使用下方指令。

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/across --cross-review blot --out demo-blot
```

[A](western-blot/across/A.png) 的 40 × 22 px 區塊從 (58, 12) 複製至 [B](western-blot/across/B.png) 的 (202, 12)，再加入雜訊。預期 `demo-blot/index.html` 只出現一組 F001，對應 A 第 2 道與 B 第 5 道。[C](western-blot/across/C.png) 為獨立對照。框線只標示吻合的紋理，可能小於複製範圍。

![A 和 B 的跨圖比對結果](blot-across.png)

### 單圖比對

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/within.png --blot --out demo-within
```

[within.png](western-blot/within.png) 在 (10, 12) 和 (154, 12) 有相同的 40 × 22 px 區域。開啟 `demo-within/index.html`，F001 會並排顯示同一張圖，方便核對第 1 道與第 4 道。預期找到條帶重複，本例沒有刻意製造接縫。

![單圖第 1 道與第 4 道的比對結果](blot-within.png)

座標以左上角為原點，從 0 起算。合成範例可確認程式行為，無法估計真實膠片的檢出率，也不能據此認定造假。
