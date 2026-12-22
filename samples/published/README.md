# 一篇已撤稿的論文，四組圖怎麼判讀？

[English](README.en.md) · [專案首頁](../../README.md) · [已知轉換練習](../README.md) · [重跑方式](#重跑與核對)

**只用發表時的圖，能找回期刊指出的重複嗎？** 我們從 [Liu 等人（2013）的 PLOS ONE 論文](https://doi.org/10.1371/journal.pone.0055487)挑出四組。先看期刊原圖，再看實際送入工具的 A、B 裁圖，最後對照 [2018 年撤稿公告](https://doi.org/10.1371/journal.pone.0194455)。公告明列圖 5、7A 和 8C 的下列配對。長條圖的判讀由我們另行核對。

**處理方式**　只依面板位置裁切，保留原解析度，未翻轉、調整對比或加入重複內容。這裡的原圖是期刊公開的 PNG，無法還原實驗原檔或製圖歷程。每組用兩張裁圖獨立執行。圖解中的標示是比對完成後加上的。

![上方的 5A 命中，中間 8B 和 8F 只框到縱軸標題，下方 8C 漏檢](../walkthrough/published.png)

## 1　命中，同圖的兩排 Western blot

[Fig. 5](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g005) · [5A · P-JAK1](blot-hit/A.png) · [5A · STAT3](blot-hit/B.png) · `western-texture`

**實測**　F001 為 `similar`。兩張裁圖在整圖比對時就有警示，沒有局部框。不能把這次命中歸功於後續的細紋檢查。

**核對**　公告指出圖 5 的 P-JAK1 與 STAT3 重複。這筆結果找對了圖對，但沒有指出單一條帶。

## 2　誤報，長條圖的縱軸標題

[Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008) · [8B](axis-only/A.png) · [8F](axis-only/B.png) · `general-multiscale`

**實測**　F001 在 A 標出 `[34,181,76,609]`、在 B 標出 `[31,116,74,509]`。兩個框都落在縱軸標題。兩張圖都去掉左側 100 像素後，用相同模式重跑，警示消失。

**核對**　兩個框都沒有長條或誤差線。因此我們把這筆警示判為「資料重用」的誤報。判讀只限框內內容，期刊沒有針對這兩框作裁定。改變裁切範圍也可能影響比對，不能推論兩張圖的所有資料彼此獨立。

## 3　漏檢，另兩排 Western blot

[Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008) · [8C · STAT3](blot-miss/A.png) · [8C · P-STAT3](blot-miss/B.png) · `western-texture`

**實測**　與圖 5 使用相同模式。`whole_pairs=1`、`review_extra_pairs=1`，沒有警告或跳過，`findings` 和 `review_candidates` 都是空的。

**核對**　公告明列圖 8C 的 STAT3 與 P-STAT3 重複。這是完成檢查後仍然漏掉的案例。若對圖說或來源有疑問，仍應調閱完整膠片。

## 4　命中，流式圖上的數字不同

[Fig. 7](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g007) · [7A · CD86](flow-hit/A.png) · [7A · OX62](flow-hit/B.png) · `facs-multiscale`

![圖 7A 實際報告。CD86 與 OX62 的相似區域包含綠色與紫色分布曲線，圖上數字不同](../walkthrough/flow-hit.png)

**實測**　F001 由一般局部對齊找到 320 個支持配對位置。圖上的數字分別為 58.03 與 57.97。放大核對曲線和分布，別只看標示數字。

**核對**　公告列出圖 7A 的 CD86 與 OX62 重複。這是影像層次的比對，無法據此確認 FCS 事件或百分比是否正確。

## 重跑與核對

在含 `requirements.txt` 的專案根目錄執行。首次使用 uv 可能需要下載套件。已有 Python 環境並裝好專案依賴時，可直接從 `python` 開始執行。

```sh
uv run --no-project --with-requirements requirements.txt python samples/published/replay.py demo-published
```

打開 `demo-published/<案例名稱>/index.html`。四個目錄為 `blot-hit`、`axis-only`、`blot-miss`、`flow-hit`。`without-left-100` 是去掉長條圖左側的補充測試。重跑請換用新目錄。

[重跑程式](replay.py)會核對八張裁圖的 RGB 雜湊，逐份驗證報告，寫出 `summary.json`。可將其中的 `cases` 與 [v1.5.0 實測紀錄](reference.json)比對。環境或版本不同時，請檢查實際框線與結果。範例是事後挑選的教學案例，沒有測試整篇 PDF 自動拆圖，也不能用來估算靈敏度或誤報率。

[來源與座標](provenance.json)記錄原始 PNG 的 SHA-256、裁圖像素雜湊及 `[左,上,右,下]`。原點在左上角，從 0 起算，不含右界與下界。若要逐像素核對，下載下列三張期刊 PNG 至 `originals/`，依序命名為 `0055487.g005.png`、`0055487.g007.png`、`0055487.g008.png`。在重跑指令後加 `--originals originals`。程式本身不連網取得論文。

[Fig. 5](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g005) · [Fig. 7](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g007) · [Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008)

## 圖版出處

© 2013 Liu W-h et al. [Novel Mechanism of Inhibition of Dendritic Cells Maturation by Mesenchymal Stem Cells via Interleukin-10 and the JAK1/STAT3 Signaling Pathway](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0055487). PLOS ONE 8(1), e55487. 圖版來自已撤稿的原文，依原文的 Creative Commons Attribution 授權標示。這裡將圖 5、7、8 裁成面板，圖解和報告另加框線、標籤與判讀。
