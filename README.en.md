# SciFigTrace

[繁體中文](README.md) · **English**

[![Tests](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)　**v1.5.0** · Codex CLI · Claude Code · Python 3.11+

**Check a manuscript for repeated photos, blot lanes and scatter patterns before submission.**

SciFigTrace compares figures in PDFs and image files. It puts matching regions side by side so you can trace them back to a page, caption or source file. Authors can catch a misplaced panel during figure assembly. Reviewers can identify specific pairs to ask about.

[Walkthrough](#western-blot-examples) · [All examples](samples/README.en.md) · [Quick start](#run-the-sample) · [Install a plugin](#install-from-github) · [Published cases](#a-published-paper) · [Evaluation](#evaluation)

## What can I check?

| Question | How SciFigTrace helps |
|---|---|
| Did two groups use different crops of the same photo? | Compare whole images and local regions, including reflected crops. For mouse photos, a foreground mask helps distinguish the animal from the bedding. |
| Do similar Western blots share more than a band pattern? | Compare lanes, groups of bands and fine texture. Candidates with too little texture for an alert appear separately. |
| Do flow plots share points or just the axes? | Inspect local clusters and see which patches support the same displacement. |
| Did this figure appear in an earlier paper? | Search a local catalog or provide a DOI to find public papers by author and affiliation. Check which figures were actually compared. |

**Run locally.** Once the dependencies are installed, the Python engine works offline without an AI account, API key or private paper collection. The Codex and Claude Code plugins use the same engine.

**Review the evidence.** Zoom in using the bilingual HTML report, inspect coordinates and coverage in JSON, and record decisions in CSV. A shared control may be legitimate. Check the caption and experimental records before interpreting a match.

## Western blot examples

**We flipped lane 2 of A horizontally, resized it, added noise and placed it in lane 5 of B. Can SciFigTrace find the copy?** We built this exercise using synthetic strips. C is an independently generated control.

![Inputs A, B and C. Orange dashed boxes mark the known edit. Solid teal boxes show finding F001 in lane 2 of A and lane 5 of B. C has no alert.](samples/walkthrough/mirrored.en.png)

**Yes.** F001 reports a horizontal reflection. Both box centers fall inside the known copied regions. The boxes mark matching detail and may cover only part of a copy. [Unmarked inputs](samples/western-blot/mirrored/) · [Report screenshot](samples/blot-mirrored.en.png)

## Run the sample

Install [uv](https://docs.astral.sh/uv/). The first run may download Python and packages. Clone the repository or [download the main ZIP with all examples](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip), extract it, enter `SciFigTrace-main` and run just the last line.

```sh
git clone https://github.com/ddmanyes/SciFigTrace.git
cd SciFigTrace
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/mirrored --cross-review western --out demo-mirrored
```

Open `demo-mirrored/index.en.html` and compare **F001** with step 3 above. Use a fresh output directory on each run. To check your own blots, replace the sample path with a folder of strips. For a manuscript, use the PDF command below with your filename and omit `--mouse` unless you are checking mouse photos.

<details>
<summary>Run the mouse PDF, flow plots and five more Western blot examples</summary>

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mode detailed --mouse --out demo
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/scaled --cross-review western --out demo-scaled
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/edge --cross-review western-deep --out demo-edge
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/reverse --cross-review western-deep --out demo-reverse
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/texture --cross-review western-texture --out demo-texture
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/insufficient --cross-review western-texture --out demo-insufficient
```

In the [mouse PDF](samples/mice.pdf), A and B share a photo. A and C can match on bedding alone. The [flow example](samples/walkthrough/flow.en.png) shows which points moved. The last blot pair, `insufficient`, should produce a **C001** candidate and zero alerts. [Check each answer](samples/README.en.md) · [Run without uv](USAGE.en.md#run-the-sample)

</details>

## A published paper

In teaching examples we know how each copy was made. For a published paper we can check the public figures and the journal record. We cropped three pairs at native resolution from [Liu et al., PLOS ONE](https://doi.org/10.1371/journal.pone.0055487) and ran them separately. The [retraction notice](https://doi.org/10.1371/journal.pone.0194455) identifies both blot pairs as duplicates.

| Panels | Observed in v1.5.0 | Check |
|---|---|---|
| 5A, P-JAK1 and STAT3 | Whole-crop similarity, no local boxes | **Hit.** The notice lists this pair. |
| 8B and 8F, bar charts | Both boxes cover only the vertical axis title | **False positive for data reuse.** We found no bars or error bars in the boxes. This is our assessment. |
| 8C, STAT3 and P-STAT3 | Comparison completed without an alert | **Miss.** The notice lists this pair. |

<details>
<summary>Compare the original crops, detection boxes and answers</summary>

![Hit in Figure 5A, a title-only match in Figures 8B and 8F, and a miss in Figure 8C](samples/walkthrough/published.en.png)

</details>

[Replay four pairs including flow plots from Fig. 7A](samples/published/README.en.md)

Figures © 2013 Liu et al., PLOS ONE 8(1), e55487, CC BY. We added boxes and labels to the illustrated guide. These handpicked cases illustrate interpretation and cannot estimate accuracy.

## Install from GitHub

Install Git, uv and the host CLI of your choice. The plugin ID is `figure-audit@lab-figure-tools`. Restart the session after installation and substitute your own file paths in the prompts.

**Codex CLI**

```sh
codex plugin marketplace add https://github.com/ddmanyes/SciFigTrace.git
codex plugin add figure-audit@lab-figure-tools
```

> `$screen-figures Check manuscript.pdf for repeated regions. Include page numbers and separate likely background matches.`

**Claude Code**

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/SciFigTrace.git
```

> `/figure-audit:screen-figures Run --cross-review western on my blots folder. Show the matching lanes and orientation.`

Download examples separately from the plugin. For a local checkout, run `python3 install.py both --check` to check prerequisites. Choose one installation source per host. [Local installation](USAGE.en.md#install-from-a-local-folder) · [More prompts](USAGE.en.md#first-prompts) · [Troubleshooting](USAGE.en.md#troubleshooting) · [Upgrades and review](docs/v1.md)

## Evaluation

**SciFigTrace v1.5.0 flagged 840 of 916 annotated duplicate pairs (91.70%).** On the same pairs, [ReproImage 0.1.0](https://github.com/pablosancheznunez/reproimage/tree/f493a7ac94869f43bfec220fb1b19abeb93d6491) flagged 264 (28.82%) using its default whole-image checks. The difference was **62.88 percentage points**.

The panels came from 279 BioFors EDD papers and were used in development. SciFigTrace uses ReproImage’s whole-image core and adds local checks. We selected specialized modes by known panel type.

A hit is an alert for the pair. SciFigTrace localization also requires both primary box centers to fall inside the annotated regions. Each rate uses all labeled pairs in that row.

| Type (pairs) | Hit rate (SciFigTrace vs ReproImage) | Localized |
|---|---:|---:|
| All types (916) | **91.70%** vs 28.82% | 62.23% |
| Blot/Gel (463) | **90.06%** vs 31.53% | 54.86% |
| Flow cytometry (82) | **98.78%** vs 54.88% | 68.29% |
| Microscopy (340) | **91.76%** vs 17.65% | 71.76% |
| Macroscopy (31) | **96.77%** vs 41.94% | 51.61% |

**Higher coverage also means more alerts to review.** On 4,745 same-paper control comparisons, SciFigTrace flagged 322 and ReproImage flagged 24. These controls have not been adjudicated individually, so the counts cannot establish false positive rates.

The hit rates cannot establish accuracy on unseen PDFs or sensitivity for Western blots alone.

[Whole-image comparison and workload](benchmarks/whole-image.md) · [Results and limitations](benchmarks/v15.md) · [Earlier results](USAGE.en.md#evaluation)

## Interpretation and privacy

- Supports PDF, PNG, JPEG, TIFF, BMP, WebP and some vector traces. Check for skipped pages or pairs. Verify tables and chart values manually.
- Inspect whether boxes contain experimental content, controls, labels or background. A clean report can miss duplicates. The tool cannot establish misconduct, animal identity, animal counts or AI generation.
- Local screening does not upload images. Keep reports private because they include images and text. Explicit publication searches query Europe PMC and PMC Open Data. Content given to an AI host is subject to that host's data policies.

[Usage and troubleshooting](USAGE.en.md) · [Modes](docs/modes.md) · [Plan](PLAN.md) · [Validation](VALIDATION.md) · [Third-party notices](plugins/figure-audit/skills/screen-figures/scripts/notices/) · [Releases](https://github.com/ddmanyes/SciFigTrace/releases)
