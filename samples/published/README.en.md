# Four pairs from a retracted paper

[繁體中文](README.md) · [Project](../../README.en.md) · [Known edits](../README.en.md) · [Replay](#replay-and-verify)

**Can a review of published images recover the duplicates identified by the journal?** We selected four pairs from [Liu et al. (2013), PLOS ONE](https://doi.org/10.1371/journal.pone.0055487). Compare the full figure, the two crops and the [2018 retraction notice](https://doi.org/10.1371/journal.pone.0194455). The journal lists the pairs below from Figures 5, 7A and 8C. We assessed the bar chart alert separately.

**Preparation.** We cropped the journal PNGs at native resolution without flipping, changing contrast or adding any duplicate content. The underlying experimental files and edit history are unknown. We ran each pair separately and added explanatory overlays after screening.

![Top, 5A hit. Middle, the boxes on 8B and 8F cover only axis titles. Bottom, 8C miss.](../walkthrough/published.en.png)

## 1 · Hit on two Western blot strips

[Fig. 5](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g005) · [5A · P-JAK1](blot-hit/A.png) · [5A · STAT3](blot-hit/B.png) · `western-texture`

**Result.** F001 reports `similar` for the two complete crops, with no local boxes. The whole-image check flagged this pair before the additional texture check.

**Check.** The notice identifies P-JAK1 and STAT3 in Figure 5 as duplicates. The alert identifies the pair without pinpointing individual bands.

## 2 · False positive on bar chart labels

[Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008) · [8B](axis-only/A.png) · [8F](axis-only/B.png) · `general-multiscale`

**Result.** F001 marked `[34,181,76,609]` in A and `[31,116,74,509]` in B. Both boxes fall on the vertical axis title. After excluding the leftmost 100 pixels of each crop, the same mode produced no alert.

**Check.** Neither box contains bars or error bars. We classified the alert as a false positive for data reuse. This is our assessment of the marked regions only. The journal did not adjudicate these boxes. Cropping itself can change detection, so this exercise cannot establish the independence of the underlying data.

## 3 · Miss on another Western blot pair

[Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008) · [8C · STAT3](blot-miss/A.png) · [8C · P-STAT3](blot-miss/B.png) · `western-texture`

**Result.** Using the same mode as Figure 5, the report records `whole_pairs=1` and `review_extra_pairs=1`, with no warnings or skips. Both `findings` and `review_candidates` are empty.

**Check.** The notice identifies STAT3 and P-STAT3 in Figure 8C as duplicates. The completed check missed this pair. Consult full blots when provenance or captions still raise questions.

## 4 · Hit on flow plots with different numbers

[Fig. 7](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g007) · [7A · CD86](flow-hit/A.png) · [7A · OX62](flow-hit/B.png) · `facs-multiscale`

![Report for Figure 7A. Matching regions include green and purple distributions despite different printed numbers.](../walkthrough/flow-hit.en.png)

**Result.** The general alignment step found 320 supporting feature matches for F001. The printed values are 58.03 and 57.97. Zoom in to compare the distributions as well as the labels.

**Check.** The notice lists CD86 and OX62 in Figure 7A as duplicates. Image comparison cannot verify the underlying FCS events or reported percentages.

## Replay and verify

Run from the repository root containing `requirements.txt`. The first uv run may download packages. With the project dependencies installed, the part starting at `python` also works on its own.

```sh
uv run --no-project --with-requirements requirements.txt python samples/published/replay.py demo-published
```

Open `demo-published/<case>/index.en.html` for `blot-hit`, `axis-only`, `blot-miss` and `flow-hit`. The additional `without-left-100` directory contains the label exclusion check. Choose a new output directory for each run.

The [replay script](replay.py) checks RGB hashes for eight crops, verifies each report and writes `summary.json`. Compare `cases` with the [v1.5.0 observations](reference.json). Inspect the boxes if versions or environments differ. These examples were chosen after screening. They do not test automatic extraction from PDFs or estimate sensitivity or false positive rates.

[Source records](provenance.json) include source PNG SHA-256 hashes, crop pixel hashes and `[left,top,right,bottom]` coordinates. The origin is the upper left, counting from zero and excluding the right and bottom boundaries. For pixel verification, save the three PLOS PNGs below in `originals/` as `0055487.g005.png`, `0055487.g007.png` and `0055487.g008.png` respectively. Append `--originals originals` to the command above. The script does not fetch papers.

[Fig. 5](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g005) · [Fig. 7](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g007) · [Fig. 8](https://journals.plos.org/plosone/article/figure/image?size=large&id=10.1371/journal.pone.0055487.g008)

## Image credits

© 2013 Liu W-h et al. [Novel Mechanism of Inhibition of Dendritic Cells Maturation by Mesenchymal Stem Cells via Interleukin-10 and the JAK1/STAT3 Signaling Pathway](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0055487). PLOS ONE 8(1), e55487. The original paper was retracted. It credits the figures under the Creative Commons Attribution license. We cropped panels from Figures 5, 7 and 8 and added labels, boxes and commentary in the guide and reports.
