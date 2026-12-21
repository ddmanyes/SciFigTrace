# SciFigTrace

[繁體中文](README.md) · **English**

[![Tests](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml)　**v1.2.0** · Codex CLI · Claude Code · Python 3.11+

**Scientific image reuse screening within and across papers**

The repository is now [ddmanyes/SciFigTrace](https://github.com/ddmanyes/SciFigTrace). The plugin ID remains `figure-audit@lab-figure-tools` for existing installations. [Upgrade and review guide](docs/v1.md) · [Benchmark results](benchmarks/v12.md) · [Releases](https://github.com/ddmanyes/SciFigTrace/releases)

Screen research figures for repeated regions and trace matches back to PDF pages, captions and side-by-side evidence. The local engine runs without lcdda, API keys or a private literature database. It also works as a plugin for Codex and Claude Code.

[Install](#install-from-github) · [Run the sample](#run-the-sample) · [Western blot](#western-blot-examples) · [Examples](samples/README.en.md) · [Troubleshooting](#troubleshooting) · [Evaluation](#evaluation)

![The blue-green boxes match a mirrored crop. The orange boxes match only bedding.](samples/answer.jpg)

In the [mouse exercise](samples/README.en.md), panel B deliberately reuses part of A. A and C can also trigger a match because their backgrounds look alike. Check the content inside each box and the acquisition records. A clean screen can still miss reuse.

## Flow cytometry review in 1.2

Use `--cross-review facs` to look for shared patches in dense scatter plots. It keeps existing alerts, looks for a consistent shift across separate patches and can add a location to a whole-image alert. **Solid boxes mark the primary match. Dashed boxes show spatial support.** Check shared labels, gates, controls and the original FCS data before interpreting a finding.

Download the project and run this synthetic example from the root with [uv](https://docs.astral.sh/uv/). The first dependency download needs a network connection. No Codex or Claude login is required.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/flow --cross-review facs --out demo-flow
```

![Synthetic plots A and B with primary and supporting windows](samples/flow-evidence.png)

Open `demo-flow/index.en.html`. Expect one A/B alert. C shares the frame and gate but contains independently generated points. Replace `samples/flow` with selected plots and choose a new output folder for each run. For mixed PDFs, select the extracted panels first. The tool does not infer panel type.

| Input | Suggested option |
|---|---|
| Flow plots, including dense clusters | `--cross-review facs`, up to 128 additional pairs |
| A few small or rescaled flow patches | `--cross-review facs-deep`, up to 16 pairs, slower with potential extra alerts |
| General cross-image matches | `--cross-review general`, three independent interior sites |
| A single panel type | `--cross-review blot` or `--cross-review microscopy` adds experimental checks |

Pick one. Each includes the 1.1 guarded geometry and texture passes. Default behavior is unchanged. Both plugins and offline publication replay support review. [Usage and raw FCS check](docs/v12.md) · [Results and limits](benchmarks/v12.md) · [Sample generator](samples/flow.py) · [Earlier geometry options](docs/v11.md)

## Western blot examples

Use the [current main ZIP](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip) for these synthetic images. They were added after the v1.2.0 release. Run from the extracted project root.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/across --cross-review blot --out demo-blot
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/western-blot/within.png --blot --out demo-within
```

![Across images, the report marks lane 2 in A and lane 5 in B](samples/blot-across.en.png)

- **Across images** — Open `demo-blot/index.en.html`. Expect one alert for lane 2 in A and lane 5 in B. C has similar bands with independent texture.
- **Within one image** — Open `demo-within/index.en.html`. Expect a match between lanes 1 and 4. `--blot` also checks vertical seams. [View the result](samples/blot-within.en.png).

The cross-image lane check is experimental. Similar bands and shared controls can trigger alerts. Check the original exposure, lane labels and experimental records before drawing conclusions. [Inputs and expected locations](samples/README.en.md#western-blot-examples) · [Generator](samples/western_blot.py)

## Install from GitHub

Install Git, [uv](https://docs.astral.sh/uv/) and your preferred host, [Codex CLI](https://developers.openai.com/codex/cli/) or [Claude Code](https://code.claude.com/docs/en/setup). The initial run may download Python and four packages. Host sign-in and usage requirements apply separately. Choose **one source per host**. Skip `install.py` if you use the following commands.

**Codex** runs these two terminal commands.

```sh
codex plugin marketplace add https://github.com/ddmanyes/SciFigTrace.git
codex plugin add figure-audit@lab-figure-tools
```

**Claude Code** uses this terminal command.

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/SciFigTrace.git
```

Start a new session. The plugin contains the tools. [Download the sample PDF](https://raw.githubusercontent.com/ddmanyes/SciFigTrace/main/samples/mice.pdf) separately and use its actual path in [your first prompt](#first-prompts).

## Run the sample

You can try the standalone engine without an AI account or plugin. [Download the ZIP](https://github.com/ddmanyes/SciFigTrace/archive/refs/heads/main.zip), extract it and enter `SciFigTrace-main`, or use Git.

```sh
git clone https://github.com/ddmanyes/SciFigTrace.git
cd SciFigTrace
```

Run **one** of these options in the folder containing `install.py`.

**With uv**

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

**macOS or Linux with Python 3.11+**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

**Windows PowerShell with Python 3.12**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/mice.pdf --mouse --mode detailed --out demo
```

Open `demo/index.html` or read `demo/report.json`. Look for a mirrored match between A and B. A and C may produce a background false positive. Use a new output directory, such as `--out demo-02`, for every run. Switch to English with `demo/index.en.html`. Filter matches by type or enlarge the evidence. Captions and original diagnostic messages are preserved. JSON field names are in English. See the [reference JSON](samples/expected.json) and [worked examples for charts and blot seams](samples/README.en.md).

## Install from a local folder

Use this alternative for a ZIP, local checkout or simultaneous installation. Keep the source folder, including hidden `.agents` and `.claude-plugin` directories, in a permanent location. Set up the host CLIs and the Python environment above. On Windows replace `python3` with `.\.venv\Scripts\python.exe`.

Run `python3 install.py both --check` first if desired. Substitute `codex` or `claude` for `both` to check a single host. This verifies the package, starts both analysis programs and checks marketplace sources without registering plugins. If the current Python lacks dependencies, uv may download packages.

Run **one** of the following commands.

```sh
python3 install.py codex
python3 install.py claude
python3 install.py both
```

Look for `Verified` and the expected version. Restart the host. If your packages exist only in a virtual environment, start the host from that environment or give it the full path to that Python executable.

## First prompts

Supply an absolute path when working outside the project folder.

| Task | Codex | Claude Code |
|---|---|---|
| Flow plots | `$screen-figures Run --cross-review facs on samples/flow and explain the solid and dashed boxes.` | `/figure-audit:screen-figures Check samples/flow for repeated point texture. Report new alerts and added locations separately.` |
| Local review | `$screen-figures Run a detailed multi-region review of the mouse photos in samples/mice.pdf. Explain each match in English.` | `/figure-audit:screen-figures Review samples/mice.pdf in detailed mouse mode. Explain likely background matches in English.` |
| Geometry | `$screen-figures Run guarded cross-image geometry on samples/geometry. Report matches and coverage.` | `/figure-audit:screen-figures Check samples/geometry with --cross-geometry guarded and explain the boxes.` |
| Public search | `$compare-publications Find prior papers by the author and institution of DOI 10.1371/journal.pbio.3001783 and compare figures.` | `/figure-audit:compare-publications Compare DOI 10.1371/journal.pbio.3001783 to prior papers. State how many were compared.` |

## Checks and limitations

| Option | Purpose and limits |
|---|---|
| `--mode classic` | Default. Screens whole images, overlap and within-image reuse. Can miss small regions. |
| `--mode enhanced` | Adds multiscale, quarter-turn and mirrored patches within an image. Repeated dots can cause false positives. |
| `--mode detailed` | Up to eight distinct within-image candidates and up to eight band pairs with `--blot`. Additional findings increase manual workload. |
| `--cross-detail` | Check up to 512 otherwise unmatched pairs for partial overlaps at the same scale, including horizontal reflections. Available in literature replay. |
| `--cross-geometry guarded` | Checks up to 512 remaining pairs for rotation, rescaling and reflection after texture screening. Alternatives include `strict` and `explore`. |
| `--cross-review facs`, `facs-deep`, `general`, `blot` or `microscopy` | Includes guarded geometry. Choose one instead of the older focus pass. [Limits](docs/v12.md) |
| `--cross-focus blot`, `microscopy` or `scatter` | Experimental. Requires geometry and a known panel type. Checks up to 128 remaining pairs. Blots can add spurious matches. The legacy scatter pass added no EDD hits. For flow plots start with `--cross-review facs`. |
| `--panels` | Split separated raster panels and keep page coordinates. Check detected boundaries. |
| `--ocr-dir DIR --ocr-lang eng` | Read scanned pages using a local Tesseract language file. Verify numbers manually. |
| `--mouse --mouse-dark` | One dark mouse on lighter bedding. Only tested in a specific arena setting. |
| `catalog.py` | Add reports to a local image catalog and search across papers without network access. |
| `--mouse` | Adds tentative foreground masks. Inspect bedding, equipment and labels. Cannot identify an animal or count subjects. |
| `--blot` | Screens standalone blots for similar bands and vertical seams. Real-world accuracy remains unverified. |
| `--index-dir private-index` | Reuses local SIFT features and still checks all requested pairs. Keep the folder private. |
| `--mode enhanced --xfeat-dir models/xfeat` | Optional local ONNX weights. No added localization benefit in development tests. |

PDF, PNG, JPEG, TIFF, BMP and WebP are supported. Review tables and raster chart values visually. Only some vector traces are compared. Scan OCR requires explicitly supplied local language data. A report with exit code 2 requires a coverage or warning review. Keep reports private because they contain image data and extracted text.

Local screening does not upload images. Explicit online searches use [Europe PMC](https://europepmc.org/) and [PMC Open Data](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/). Name ambiguity, indexing and article permissions limit coverage. Files shared with an AI host are subject to its data policies. Use standalone Python for sensitive material.

## Evaluation

On 916 labeled BioFors EDD pairs from 279 papers, 1.2 preserved every earlier alert. It added **92 alerts among the 255 misses, with 79 correctly located by the two-center check**. It also localized 30 previously unlocalized whole-image alerts. The main comparison used `facs` for known flow plots and `general` elsewhere. These supplied panels were used in development. The comparison excludes retrieval and PDF segmentation.

| Measure | 1.1 guarded | 1.2 main review |
|---|---:|---:|
| Labeled pairs flagged | 661/916 (72.16%) | 753/916 (82.21%) |
| Both primary centers inside annotations | 379/916 | 488/916 |
| Flow plot pairs flagged | 60/82 | 77/82 |
| Flow plot pairs localized | 9/82 | 53/82 |
| Unlabeled same-paper pairs flagged | 55/1,830 | 71/1,830 |
| Mismatched cross-paper rows flagged | 0/916 | 0/916 |

One paper contributed 18 of the original 22 flow misses. In a separate run, `facs-deep` flagged 80/82 and localized 55/82, adding one same-paper flow alert. The main flow mode added 41 alerts on 5,707 additional unlabeled pairs. Those counts measure review workload. Two matching centers cannot establish the full overlap or misconduct. [Full evaluation and limits](benchmarks/v12.md) · [1.1 results](benchmarks/v11.md)

In a separate 14-paper stress test, the 1.2× enlargement matched one of the searched scales. The main flow mode localized 5/14 cases and the deep pass localized 12/14. This post-hoc result may not transfer to other scale factors.

In the 0.5 paired [400-image evaluation](benchmarks/v05.md), detailed screening found eight more positive images. Both modes flagged the same two controls. Detailed screening produced 240 findings versus 138, so `classic` remains the default.

| Within-image mode | Detected | Two boxes passed location check | False positives | Small areas under 5% |
|---|---:|---:|---:|---:|
| Enhanced | 136/200 | 131/200 | 2/200 | 60/117 |
| Detailed | 144/200 | 139/200 | 2/200 | 67/117 |

On 102 positive BioFors panels from 54 papers, detailed mode flagged 51 and localized 46 by a separate box-center test. On 769 reserved KOMP frames, 700 dark-mouse masks reached IoU ≥ 0.5. This measures segmentation in one environment. None of these numbers measure fraud detection, animal identity or overall publication integrity. [Earlier evaluation](benchmarks/v04.md).

## Troubleshooting

- **Missing command**. Check `codex --version` or `claude --version`. The local installer needs `plugin marketplace list --json` and `plugin list --json`. Tested CLI versions are Codex 0.179.0 and Claude Code 2.1.353.
- **Source conflict**. Inspect `codex plugin marketplace list` or `claude plugin marketplace list`. For local installations update the original folder and rerun the installer. It will not replace another source. If Claude Code reports an older version, verify the source before running `claude plugin update figure-audit@lab-figure-tools`.
- **Missing modules or wrong version**. Run the standalone example and retry `--check`. Check `codex plugin list --json` or `claude plugin list --json` for the enabled version. If one host fails during installation, the other may already have been installed.
- **Remove the plugin**. Use `codex plugin remove figure-audit@lab-figure-tools` or `claude plugin uninstall figure-audit@lab-figure-tools`. Remove the marketplace only if you no longer need it.

Run `python -B -m unittest discover -s tests -v` for offline tests. With both CLIs installed, `python -B tests/host_smoke.py` exercises the installer in temporary profiles and runs the sample from both caches. See [CI](https://github.com/ddmanyes/SciFigTrace/actions/workflows/tests.yml), [validation records in Chinese](VALIDATION.md), [third-party notices](plugins/figure-audit/skills/screen-figures/scripts/notices/) and [image credits](samples/README.en.md#image-credits).
