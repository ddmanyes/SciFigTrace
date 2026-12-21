# 本機分析選項

[1.0 跨圖與校驗](v1.md) · [0.5 拆圖與圖庫](v05.md)

[首頁](../README.md) · [完整手冊](guide.md) · [驗收紀錄](../benchmarks/v04.md)

以下指令在專案根目錄執行，先安裝 [requirements.txt](../requirements.txt) 的依賴。每次輸出都要用未使用過的新目錄。

## 單圖內複製

```sh
engine=plugins/figure-audit/skills/screen-figures/scripts/audit.py
python3 -B "$engine" samples/mice.pdf --mode enhanced --mouse --out demo-mice
python3 -B "$engine" samples/mice.pdf --mode classic --out demo-classic
```

- `classic` 重現 0.3 的 SIFT 及圖內鏡像查重。`enhanced` 先做相同的檢查。若未命中，再找灰階值完全相同的紋理區塊及多個局部特徵支持的位移。軟體以 12、16、22、32 和 48 像素的方框交叉核對亮度與紋理，也檢查旋轉 90° 倍數與鏡像。純色、過小的區塊與重複圖案可能被略過。
- 最長邊超過 1,200 像素而預覽沒有命中時，部分單張影像會回到解碼尺寸補查。原尺寸補查上限 500 萬像素，排除逐圖調整亮度範圍的高位深影像。報告中的框與轉換矩陣都使用預覽座標。高位深、透明遮罩與多頁檔案請檢查原始資料。
- classic 與 enhanced 一張影像只保留一個圖內候選。先命中的候選可能使其他區域沒有被報告。報告的 `coverage` 分列 SIFT 特徵是否足夠、多尺度搜尋、原始尺寸補查和模型檢查。這些數字有重疊。跨圖配對與文獻搜尋不會使用圖內補查。
- `--mouse` 適合背景與主體明暗分明的照片。以邊緣、中心亮度和連通區估計前景，白色遮罩可在報告中開啟。兩個框的前景占比都低於 12% 時提醒核對背景，都達 50% 時提示主要在前景。其他情況標為混合或無法區分。遮罩可能框到手套、食物或器材。它不刪除警示，也不能辨認個體或確認動物數量。

## Western blot

```sh
python3 -B "$engine" blots/ --blot --out reports/blots
```

只使用獨立的單幀 8-bit 灰階或 RGB 類影像，請將操作範圍限定在膠片。原始尺寸用於既有的垂直接縫檢查。預覽圖用於新增的橫向條帶偵測。程式追蹤亮帶與暗帶，按面積選最多 100 個候選，核對位置、灰階及短距離紋理，預設列最相似的一對，detailed 最多列八對。若上下或左右相距很近、旋轉、曝光差異大、邊界截斷，可能漏掉。條帶與圖內查重可指向同一區域，不可計為獨立事件。此模式與 `--mouse`、`--extract-only` 互斥。

## 重跑文獻與特徵索引

```sh
history=plugins/figure-audit/skills/screen-figures/scripts/history.py
python3 -B "$history" --doi 10.1371/journal.pbio.3001783 --index-dir private-index --out history-run
python3 -B "$history" --replay history-run --index-dir private-index --out replay
```

第一行查詢公開資料，第二行使用已有的完整快照。也能在 `audit.py` 使用 `--index-dir`。預設不保存索引。請指定輸入與報告以外、僅限本人存取的本機目錄。每個研究專案使用獨立的索引。快取內有灰階預覽的特徵座標和描述子，仍應視為敏感資料。只使用自己建立的索引。

索引按解碼後的預覽像素、尺寸、程式版本、特徵提取原始碼與套件版本區分。索引損壞時會重算，回報 `index_rebuilt`。每次仍會拆 PDF、核對原檔並跑指定的所有配對。無法省下下載、頁面解析或所有成對比對時間。刪除個人索引目錄後，下次需重算。

## 選配 XFeat

一般使用無需準備模型。這是實驗性補查，限本機單圖內未命中的案例，使用 CPU。安裝者可以選擇直接從 [Kornia 的固定版本](https://huggingface.co/kornia/xfeat/tree/1296058905af4117b33e252336f4efa6c01b5beb) 取得 ONNX 和對應的資料檔。原方法見 [XFeat](https://github.com/verlab/accelerated_features)。

```sh
python3 -m pip install onnxruntime
mkdir -p models/xfeat
base=https://huggingface.co/kornia/xfeat/resolve/1296058905af4117b33e252336f4efa6c01b5beb
curl -fLsS "$base/xfeat_backbone.onnx" -o models/xfeat/xfeat_backbone.onnx
curl -fLsS "$base/xfeat_backbone.onnx.data" -o models/xfeat/xfeat_backbone.onnx.data
python3 -B "$engine" samples/mice.pdf --mode enhanced --xfeat-dir models/xfeat --out demo-xfeat
```

兩個模型檔首次載入時均按 [deep.py](../plugins/figure-audit/skills/screen-figures/scripts/deep.py) 內固定 SHA-256 核對。缺檔、版本不符或未安裝 ONNX Runtime 會停止。外掛不會自動安裝套件、下載模型或傳送圖片。一般圖內掃描不開此選項即可。
