# v0.3 影像查重基準測試

[1.3 Western blot](v13.md) · [1.2 流式圖](v12.md) · [1.0 跨圖與文獻重放](v1.md) · [0.5 細查、獨立資料與失敗案例](v05.md)

先前數據另見 [v0.4 配對驗收](v04.md)。本頁保留舊版資料與分組。

[專案首頁](../README.md) · [原始摘要 JSON](results/) · [小鼠照片練習](../samples/README.md) · [先前 PDF 與文獻檢索測試](../VALIDATION.md)

## 研究圖中的圖內複製

2026-12-21 在 macOS Apple Silicon 上以 v0.3.0 執行。目標是檢查一張圖是否含複製後貼到其他位置的區域，每張圖最多發出一次圖內警示。沒有提供作者、檔名標籤或遮罩給比對器。沒有以這批資料訓練模型，也沒有根據結果調整數值門檻。

| 分組 | 標註複製 | 對照 | 可跑區域比對 | 真陽性 | 漏判 | 誤報 | 真陰性 | 找回率 | 漏判率 | 誤報率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [首批](results/dev-new.json) | 200 | 200 | 373 | 47 | 153 | 3 | 197 | 23.5% | 76.5% | 1.5% |
| [留出](results/holdout-new.json) | 100 | 100 | 190 | 30 | 70 | 0 | 100 | 30.0% | 70.0% | 0/100 |

**這版會漏掉許多圖內複製。** 留出組 100 張對照沒有觀察到誤報，實際使用仍可能誤報。兩批刻意讓正、負例平衡，陽性預測值不能外推到真實投稿。此處沒有評估跨篇重用、拼接、修圖、AI 生成或當事人的意圖。

### 資料與分組

- 來源為 Recod.ai/LUC [Scientific Image Forgery Detection](https://www.kaggle.com/competitions/recodai-luc-scientific-image-forgery-detection) 的衍生資料 [Emulated-Inc/copymove](https://huggingface.co/datasets/Emulated-Inc/copymove/tree/8a247675d5b11ac4547971850c65a1632fb134ee)。依[資料卡](https://huggingface.co/datasets/Emulated-Inc/copymove)標示為 CC BY-SA 4.0。Git 儲存庫只收錄程式與摘要。原圖、遮罩及逐張紀錄留在本機。
- 只使用有標註的 train 部分，共 4,174 張。依 `annotation` 是否為 `authentic` 分組，分別按字串 `figure-audit-v1/<case_id>` 的 SHA-256 值遞增排列。各組前 200 張為首批，後續第 201 到 300 張為留出組。確認 600 個 ID 和檔案 SHA-256 均不重複。無法保證文章、作者或底圖來源彼此獨立。沒有使用競賽的隱藏測試標籤。
- 首批完成後，根據小鼠示範的失敗案例，新增一般方向未命中時的鏡像比對。其餘門檻不變。留出組在實作後才評估。關閉此功能的[首批基線](results/dev-orig.json)與[留出基線](results/holdout-orig.json)均在相同環境重跑，600 張的逐張輸出與新版一致。改善限於下方的小鼠控制案例。

### 計分方式

1. 每次只送一張 PNG 至外掛的 `audit.run`。任何 `within` 候選算一次警示。缺檔、校驗失敗、解碼錯誤或不完整報告會停止評估。
2. 特徵不足仍計入完整分母，無警示的正例算漏判，無警示的對照算真陰性。首批 27 張不可比，其中 16 張是正例。留出組 10 張不可比，其中 3 張是正例。
3. 找回率用真陽性除以所有正例。漏判率用漏判除以所有正例。誤報率用誤報除以所有對照。分母為零的指標在 JSON 記為 null。
4. 另外檢查兩個框的位置。把預覽座標映回原圖，解碼每次複製的遮罩。對同一次複製，兩框各至少 50% 的面積落在遮罩內才算通過。首批 47/47 和留出 30/30 個真陽性通過。這是輔助核對，無法證明兩框分別覆蓋來源與貼上位置，也未量測完整分割準確率。

### 重跑

從專案根目錄執行，需要 Python 3.11 以上、[運算依賴](../requirements.txt)和 curl。只有加上 `--download` 才會下載。兩批資料合計約 876 MB，包含索引和標註。檔案缺失可重跑下載指令。發現校驗不符請先檢查本機檔案，程式不會自行覆蓋損壞的快取。

```sh
python -B -m benchmarks.corpus data --per-class 300 --download
python -B -m benchmarks.evaluate data --out results/first
python -B -m benchmarks.evaluate data --offset 200 --per-class 100 --out results/held-out
python -B -m benchmarks.evaluate data --baseline --out results/first-baseline
python -B -m benchmarks.evaluate data --offset 200 --per-class 100 --baseline --out results/held-out-baseline
```

輸出包含 `summary.json` 和 `cases.json`。後者記錄每張圖的校驗值、預測、框座標與輔助位置核對。每次需指定一個新目錄。只想先試四張圖時，在下載和評估兩條指令都加上 `--per-class 2`，省略 `--offset`。參考環境使用 Python 3.12.13、NumPy 2.5.5、OpenCV 5.1.0、Pillow 12.3.0、PyMuPDF 1.28.2。套件和平台差異可能改變特徵點與邊界案例。

## 小鼠照片控制實驗

[照片來源與解答](../samples/README.md) · [新版逐項結果](results/mouse-new.json) · [基線逐項結果](results/mouse-orig.json)

使用三個公開 JPG，先將最長邊縮為 960 像素。每張來源產生六種已知重用，另有三個未植入的原照和三對不同照片作為對照。這 24 項共用三張來源，僅適合作功能測試。每對只計跨圖命中，每張單圖只計圖內命中。表中數字是有警示的例數。

| 條件 | 基線 | v0.3.0 |
|---|---:|---:|
| 兩圖，旋轉 90° | 3/3 | 3/3 |
| 兩圖，裁切後鏡像 | 3/3 | 3/3 |
| 兩圖，中心裁切 80 × 80 px | 2/3 | 2/3 |
| 兩圖，長寬減半再壓縮 | 3/3 | 3/3 |
| 同圖，複製區域 | 3/3 | 3/3 |
| 同圖，複製後左右翻轉 | 0/3 | 3/3 |
| 原照，未植入複製 | 0/3 | 0/3 |
| 不同照片配對 | 1/3 | 1/3 |

兩圖正例的第二張都以 JPEG 品質 75 儲存。同圖正例貼入寬、高各四分之一的矩形。新版仍漏掉 `photo-2-small-crop`，且 `distinct-1-2` 命中背景。不能從這批照片估計不同實驗室的實際辨識率，亦不能由此判定是同一隻或不同隻動物。

```sh
python -B -m benchmarks.mouse --out reports/mice
python -B -m benchmarks.mouse --baseline --out reports/mice-baseline
```

這兩條指令只使用專案內的三張照片。各案例都有 HTML 報告和原始比對檔，可逐一檢查命中部位。
