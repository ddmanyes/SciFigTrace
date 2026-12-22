# Examples and answer key

[繁體中文](README.md) · [Project](../README.en.md) · [Mouse photos](#mouse-photos) · [Flow plots](#flow-cytometry-check) · [Western blots](#western-blot-examples) · [Published figures](published/README.en.md)

**Which edits are known?** For the mouse layout and generated images we have the code that made the copies. For published figures we crop the printed panels and consult the journal notice or inspect the matched regions. The original editing history is unknown.

Start with the unmarked inputs, then examine the edit. Compare the report boxes to the known regions and check for alerts on the control. The table below records v1.5.0 runs. Each run starts numbering alerts at F001. **Panel C is a control image. C001 identifies a candidate with insufficient evidence.**

## Mouse photos

[PDF](mice.pdf) · [Original A](mice/Black_6_mouse_drinking.jpg) · [Original C](mice/Black_6_mouse_eating.jpg) · [Reference JSON](expected.json)

Which panels share part of a photo? Which share only similar background details? These examples were prepared for teaching. They do not document experiments, treatment groups or animal counts.

![The three panels of the sample PDF](preview.jpg)

Run from the repository root. With [uv](https://docs.astral.sh/uv/) the first run may download Python and dependencies. Once installed, the image checks can run offline.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mode detailed --mouse --out demo
```

Open `demo/index.html`. If `demo` exists, choose a fresh folder. In Codex use `$screen-figures` or in Claude Code use `/figure-audit:screen-figures` and supply the PDF path. Ask for a detailed mouse photo review in English. Open `demo/index.en.html` for English.

<details>
<summary><b>Answer key and false positives</b></summary>

![Blue-green boxes show the mirrored crop. Orange boxes mark bedding.](answer.jpg)

**Edit.** Crop A, the drinking photo, to 8–64% of its width and 24–80% of its height. Mirror it horizontally and enlarge the crop for B. C comes from a separate feeding photo.

**Check.** F001 finds the mirrored crop in A/B. F002 matches bedding near the bottom of A/C, a false positive for reuse of the animal image.

- **A and B** share the photo. B is a crop of A flipped left to right and enlarged. In the reference run 169 features aligned. The boxes span 27.7% of A and 85.2% of B. Check the ear, fur and background together.
- **A and C** come from two separate photographs. The reference run matched nine points in the bedding at the bottom, covering less than 1% of each image. Even with a grayscale correlation of 0.973, the match does not establish reuse of the animal image. Different OpenCV builds can omit this borderline match.
- **B and C** yielded no candidate on the reference build. Absence of a match cannot prove independence.

The JSON uses `I001`, `I002` and `I003` for A, B and C. The answer image combines two findings and colors them by interpretation. Box area describes the extent of matching features. Relative paths in the JSON refer to a freshly generated report directory.

</details>

## Synthetic inputs and observed results

| ① Inputs | ② Known edit | ③ Detection | ④ Check |
|---|---|---|---|
| Flow [A](flow/A.png) [B](flow/B.png) [C](flow/C.png) | Shift a cluster and blank about 28% of pixels | [F001 `flow_windows`](flow-evidence.png) | Both centers inside the edit |
| Strips [A](strips/A.png) [B](strips/B.png) [C](strips/C.png) | Mirror and add 8 to intensity | F001 `cross_texture` | Reflected texture found |
| Geometry [A](geometry/A.png) [B](geometry/B.png) [C](geometry/C.png) | Crop, mirror, resize, adjust contrast | F001 `cross_geometry` | A/B overlap found |
| Mirror [A](western-blot/mirrored/A.png) [B](western-blot/mirrored/B.png) [C](western-blot/mirrored/C.png) | Flip and resize lane 2 into lane 5 | [F001 `western_lane`](blot-mirrored.en.png) | Lanes and orientation agree |
| Scale [A](western-blot/scaled/A.png) [B](western-blot/scaled/B.png) [C](western-blot/scaled/C.png) | Enlarge two patches 1.25× | [F001 `western_windows`](blot-scaled.en.png) | Primary and supporting patches |
| Edge [A](western-blot/edge/A.png) [B](western-blot/edge/B.png) [C](western-blot/edge/C.png) | Resize a lane along the upper edge | [F001 `western_lane`](blot-edge.en.png) | Top edge found |
| Reverse [A](western-blot/reverse/A.png) [B](western-blot/reverse/B.png) [C](western-blot/reverse/C.png) | Enlarge two patches from B into A | [F001 `western_windows`](blot-reverse.en.png) | Search order B → A |
| Grain [A](western-blot/texture/A.png) [B](western-blot/texture/B.png) [C](western-blot/texture/C.png) | Stretch and add noise | [F001 `western_strip`](blot-texture.en.png) | Shared grain found |
| Control [A](western-blot/insufficient/A.png) [B](western-blot/insufficient/B.png) [C](western-blot/insufficient/C.png) | Same shape, independent noise, then blur | [`C001`](blot-insufficient.en.png) | Zero alerts, candidate retained |
| Across [A](western-blot/across/A.png) [B](western-blot/across/B.png) [C](western-blot/across/C.png) | Copy lane 2 to lane 5 and add noise | [F001 `cross_focus`](blot-across.en.png) | Copied detail found |
| [Within](western-blot/within.png) | Copy lane 1 to lane 4 | [F001 `band`](blot-within.en.png) | Both lanes agree |

No three-image exercise in this table flagged C. Check the [strip](strips.py) and [geometry](geometry.py) generators for exact coordinates.

## More offline examples

Use an activated Python environment with [requirements.txt](../requirements.txt) installed. Choose a new directory for `synthetic` as the generator writes fixed filenames. These fixtures contain no research data.

```sh
python -B tests/fixtures.py synthetic
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py synthetic/fixture.pdf --out reports/charts
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py synthetic/edge.png synthetic/grain.png --blot --out reports/seams
```

- **PDF and charts**. The six-page PDF has two embedded images and three vector traces. Pages 2 and 3 share the same shape. Page 4 reverses the horizontal direction. Check the table on page 5 manually.
- **Seams**. Only `grain.png` should trigger a vertical seam at x = 160. This checks the software on synthetic data. It cannot validate real blot interpretation.
- **24 mouse cases**. Run `python -B -m benchmarks.mouse --mode detailed --out reports/mice`. Inspect the HTML for each case, for example `reports/mice/photo-1-mirrored-clone/index.html`. The [results](../benchmarks/results/v05/mice.json) come from just three photos, with simulated reuse and controls.

## Image credits

The source pages list these images as public domain. The original files are in [mice/](mice/).

| Image | Photographer | Use |
|---|---|---|
| [Black 6 mouse drinking](https://commons.wikimedia.org/wiki/File:Black_6_mouse_drinking.jpg) | Wualex | A, B and tests |
| [Black 6 mouse eating](https://commons.wikimedia.org/wiki/File:Black_6_mouse_eating.jpg) | Wualex | C and tests |
| [Knockout Mice5006-300](https://commons.wikimedia.org/wiki/File:Knockout_Mice5006-300.jpg) | Maggie Bartlett, NHGRI | Third test photo |

[build.py](build.py) crops x = 8–64% and y = 24–80%, mirrors horizontally and exports the PDF images with a 1,000 px longest side and JPEG quality 91. [answer.py](answer.py) renders the answer using the reference JSON. Both rebuild scripts overwrite demo files. They are unnecessary for normal use.

## Flattened PDF exercise

The original training sheet retains the Figure Audit name to keep its bytes stable. With the Python dependencies installed, run the commands below. Check crops A–C against the page. Exit 2 flags the scan for review. [OCR and catalogs](../docs/v05.md).

```sh
python -B samples/scan.py scanned.pdf
python -B plugins/figure-audit/skills/screen-figures/scripts/audit.py scanned.pdf --panels --out reports/scan
```

## Cross-image check

The [strips folder](strips/) contains three synthetic 32-pixel-high strips. Run from the project root. Expect F001 to show a horizontal reflection between A and B. C is independent. This fixture checks behavior only. See the [answer key and verification steps](../docs/v1.md).

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/strips --cross-detail --out demo-strips
```

## Geometry check

[Three synthetic strips](geometry/) demonstrate a reflected crop with different dimensions and contrast. Run from the project root.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/geometry --cross-geometry guarded --out demo-geometry
```

Check A and B in `index.en.html`. C is independent. Replace the geometry option with `--cross-detail` and use a new output path for the earlier baseline. [Coordinates and interpretation](../docs/v11.md) · [Generator](geometry.py)

## Flow cytometry check

![Inputs, known shift, detected regions and control check](walkthrough/flow.en.png)

[Three synthetic plots](flow/) come from [flow.py](flow.py). A 40 × 40 px patch at (33, 43) in A moves to (108, 28) in B. A fixed RNG sets about 28% of the pixels there to white. C has the same axes and gate with independent points. No patient or experiment data are used.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
```

Open `demo-flow/index.en.html`. Expect a single A/B alert, F001. Solid boxes mark one matching patch and dashed boxes show support for the same shift. C should remain clear. [Screenshot](flow-evidence.png) · [Options and limits](../docs/v12.md)

## Western blot examples

These exercises use [synthetic strips](western-blot/) with lanes counted from the left. Run from the project root and choose new output directories for reruns. To regenerate the images with the project dependencies, run `python samples/western_blot.py my-blots`. [Generator](western_blot.py)

### Does the fine texture match?

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/texture --cross-review western-texture --out demo-texture
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/insufficient --cross-review western-texture --out demo-insufficient
```

- [Shared texture](western-blot/texture/). A crop of A at `[24,0,260,44]` is resized to 176 × 66 and given extra noise. Expect one `western_strip` finding for A/B, with `review_extra_hits=1`. C was generated separately. [F001 screenshot](blot-texture.en.png)
- [Insufficient detail](western-blot/insufficient/). The curves share a shape but their grain was drawn independently before smoothing and resizing. Look for zero findings, one C001 entry in the HTML and one `review_candidates` entry in JSON. The worksheet has only its header. [C001 screenshot](blot-insufficient.en.png)

The scale shown for a strip describes horizontal search in the reported direction. The boxes keep A/B order. See the [interpretation guide](../docs/v15.md).

### Cropped lanes and reverse search

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/edge --cross-review western-deep --out demo-edge
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/reverse --cross-review western-deep --out demo-reverse
```

Expect only `I001 / I002` (A/B) in each report. C has independent texture. With `western` alone both exercises should have no alerts. Coordinates below are zero-based source rectangles with the right and lower bounds excluded. The centers should lie inside the rectangles. The outlines can differ.

- [Edge inputs](western-blot/edge/) · A `[56,0,100,21]` was resampled into B `[190,0,254,16]` with noise. Read `lane_proposal=edge` in `demo-edge/report.json`.

![Shifted border lane](blot-edge.en.png)

- [Reverse inputs](western-blot/reverse/) · Two patches on B at x=60–96 and 108–144, y=12–32 were enlarged 1.25× onto A at x=450–495 and 510–555, y=10–35. The solid and dashed boxes can trade places. `search_order=b_to_a` describes the search. Boxes stay on their original images.

![Reverse search with an independent support box](blot-reverse.en.png)

[How to read the evidence](../docs/v14.md)

### Mirrored lane and scaled patches

![Known edit in orange, report boxes in teal and lane-by-lane check](walkthrough/mirrored.en.png)

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/mirrored --cross-review western --out demo-mirrored
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/scaled --cross-review western --out demo-scaled
```

[Mirrored lane](western-blot/mirrored/) uses lane 2 of A. A 44 × 28 px patch at (56, 8) is flipped horizontally, resized to 54 × 24 px and placed at (195, 10) in B with added noise. Open `demo-mirrored/index.en.html`. Expect one A/B alert with method `western_lane` and orientation `flip_x`.

![Mirrored lane in the bilingual report](blot-mirrored.en.png)

[Scaled patches](western-blot/scaled/) uses two 36 × 20 px patches at (60, 12) and (108, 12) in A. They become 45 × 25 px at (150, 10) and (210, 10) in B with added noise. Open `demo-scaled/index.en.html`. Expect one A/B alert with `western_windows` and one supporting patch. Neither exercise should flag C.

![Scaled patches with solid and dashed evidence boxes](blot-scaled.en.png)

### Earlier cross-image check

This separate exercise uses `blot`. The `western` mode can miss the noisy single patch in this earlier fixture. Use the command below to reproduce the earlier check.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/across --cross-review blot --out demo-blot
```

[A](western-blot/across/A.png) contributes a 40 × 22 px patch at (58, 12) to [B](western-blot/across/B.png) at (202, 12), with added noise. Expect a single F001 match between lanes 2 and 5 in `demo-blot/index.en.html`. [C](western-blot/across/C.png) is an independent control. The boxes mark matching texture and may cover only part of the patch.

![Cross-image report for A and B](blot-across.en.png)

### Within one image

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/within.png --blot --out demo-within
```

In [within.png](western-blot/within.png), the same 40 × 22 px area appears at (10, 12) and (154, 12). Open `demo-within/index.en.html`. F001 shows the same strip twice to compare lanes 1 and 4. The expected finding is a band match. No seam was inserted for this exercise.

![Single-strip report comparing lanes 1 and 4](blot-within.en.png)

Coordinates start at the upper left, with zero-based pixel offsets. These examples check software behavior. They do not measure sensitivity on real blots or establish misconduct.
