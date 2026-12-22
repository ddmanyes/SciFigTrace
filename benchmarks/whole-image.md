# 整圖比對與局部檢查 / Whole-image and local checks

[中文首頁](../README.md#實測表現) · [English](../README.en.md#evaluation) · [v1.5.0](v15.md) · [JSON](results/v15/whole-image.json) · [重跑程式 / Code](whole_image.py)

## 哪些圖對會觸發警示？

在同一批 BioFors EDD 已標註圖對上，SciFigTrace v1.5.0 提示 840 組，ReproImage 0.1.0 的預設整圖比對提示 264 組。兩者的警示率相差 **62.88 個百分點**。這項比較衡量已知重複圖對有多少會進入覆核清單。它無法用來排名其他工具的整體準確率。

SciFigTrace v1.5.0 flagged 840 annotated BioFors EDD pairs. Standalone ReproImage 0.1.0 flagged 264 of the same pairs with its default whole-image settings. The difference in hit rate was **62.88 percentage points**. This measures which known positives reach the review queue. It cannot rank the overall accuracy of other tools.

| 已標註圖對 / Labeled pairs | SciFigTrace | ReproImage | 相差百分點 / Gap (pp) | SciFigTrace 雙側定位 / Both centers |
|---|---:|---:|---:|---:|
| All | 840/916 (91.70%) | 264/916 (28.82%) | +62.88 | 570/916 (62.23%) |
| Blot/Gel | 417/463 (90.06%) | 146/463 (31.53%) | +58.53 | 254/463 (54.86%) |
| Flow cytometry | 81/82 (98.78%) | 45/82 (54.88%) | +43.90 | 56/82 (68.29%) |
| Microscopy | 312/340 (91.76%) | 60/340 (17.65%) | +74.12 | 244/340 (71.76%) |
| Macroscopy | 30/31 (96.77%) | 13/31 (41.94%) | +54.84 | 16/31 (51.61%) |

**怎麼算**　兩邊都以同一對已拆好的原始 PNG 為輸入。只要對該圖對產生正式警示就算命中，不包含 SciFigTrace 的 C 類候選。定位另計，要求兩張圖的主框中心各自落入任一標註區。整圖警示可能沒有定位框。ReproImage 的整圖結果不提供局部框，故不列定位率。兩項比例都以該列全部已標註圖對為分母。

**Scoring.** Both tools receive the same two extracted PNGs. A hit is any alert for that pair. SciFigTrace candidates marked C are excluded. Localization requires a primary box center inside an annotated region on each side. A whole-image alert may have no boxes. ReproImage does not return local boxes, so no localization rate is assigned to it. Both rates use all labeled pairs in the row.

## 需要覆核多少結果？ / Review workload

| 另測對照 / Control comparisons | SciFigTrace | ReproImage |
|---|---:|---:|
| 同篇 / Same paper | 322/4,745 (6.79%) | 24/4,745 (0.51%) |
| 跨篇錯配 / Mismatched across papers | 12/3,831 (0.31%) | 0/3,831 (0.00%) |

SciFigTrace 在兩批對照分別多提示 298 次與 12 次。對照尚未逐一裁決，次數含重複配對，僅用來衡量覆核量。不能當成誤報率或據此計算精確率。

SciFigTrace produced 298 and 12 more alerts on these controls, respectively. The counts include repeated comparisons. Controls have not been individually adjudicated. They measure review workload and cannot establish false positive rates or precision.

## 比較範圍 / Scope

- [ReproImage 0.1.0](https://github.com/pablosancheznunez/reproimage/tree/f493a7ac94869f43bfec220fb1b19abeb93d6491/src/reproimage) 使用原始 `analyze`，檢查檔案、像素與八種方向的整圖相似性，dHash 和 pHash 的預設距離上限各為 10。SciFigTrace 內含相同版本的整圖核心，另有預覽處理、局部對齊與分圖種檢查。這是整圖基準和完整流程的比較，無法把差距全歸因於某個演算法。
- SciFigTrace 依已知圖種選用 `western-texture`、`facs-multiscale` 或 `general-multiscale`。[279 篇論文的 916 組正例](v15.md)曾用於開發。這項測試不涵蓋整篇 PDF 的拆圖、圖種辨識或未知論文。Blot/Gel 含多種凝膠，不能單獨代表 Western blot。原始 [BioFors 論文](https://openaccess.thecvf.com/content/ICCV2021/papers/Sabir_BioFors_A_Large_Biomedical_Image_Forensics_Dataset_ICCV_2021_paper.pdf)還評估影像與像素層級的 F1，本文命中率與該分數不能直接比較。

Standalone ReproImage uses the upstream `analyze` function, checking files, pixels and eight whole-image orientations with default distance limits of 10 for both dHash and pHash. SciFigTrace includes the same core and has its own preview handling, local alignment and specialized checks. This comparison cannot isolate one algorithm’s contribution.

SciFigTrace used `western-texture`, `facs-multiscale` or `general-multiscale` by known panel type. The 916 positives from 279 papers informed development. These results do not assess extraction from PDFs, panel classification, unseen manuscripts or Western blots alone. They are not directly comparable to image-level or pixel-level F1 in the [BioFors paper](https://openaccess.thecvf.com/content/ICCV2021/papers/Sabir_BioFors_A_Large_Biomedical_Image_Forensics_Dataset_ICCV_2021_paper.pdf).

## 重跑 / Reproduction

依 [v1.5 資料與重跑說明](v15.md#重跑--reproduction)準備資料和套件，從專案根目錄執行。此指令在五批相同配對上執行 ReproImage，核對分母後讀入已發布的 SciFigTrace v1.5.0 統計。如需從頭重跑 SciFigTrace，另執行該頁的五組 `benchmarks.texture_pairs` 指令。

Use the [v1.5 inputs and setup](v15.md#重跑--reproduction). From the repository root run the command below to execute ReproImage on all five suites and combine the counts with stored v1.5.0 aggregates after checking denominators. To rerun SciFigTrace itself, use the five `benchmarks.texture_pairs` commands on that page.

```sh
python -B -m benchmarks.whole_image data/bio data --jobs 5
```
