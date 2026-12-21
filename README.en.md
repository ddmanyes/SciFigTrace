# SciFigTrace

[繁體中文](README.md) · **English**

[![Tests](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml/badge.svg)](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml)　**v1.1.0** · Codex CLI · Claude Code · Python 3.11+

**Scientific image reuse screening within and across papers**

Previously Figure Audit. The GitHub repository, marketplace and plugin ID `figure-audit@lab-figure-tools` remain unchanged. [Upgrade and review guide](docs/v1.md) · [Benchmark results](benchmarks/v11.md) · [Releases](https://github.com/ddmanyes/figure-audit/releases)

Screen research figures for repeated regions and trace matches back to PDF pages, captions and side-by-side evidence. The local engine runs without lcdda, API keys or a private literature database. It also works as a plugin for Codex and Claude Code.

[Install](#install-from-github) · [Run the sample](#run-the-sample) · [Examples](samples/README.en.md) · [Troubleshooting](#troubleshooting) · [Evaluation](#evaluation)

![The blue-green boxes match a mirrored crop. The orange boxes match only bedding.](samples/answer.jpg)

In the [mouse exercise](samples/README.en.md), panel B deliberately reuses part of A. A and C can also trigger a match because their backgrounds look alike. Check the content inside each box and the acquisition records. A clean screen can still miss reuse.

## New in 1.1

Try `--cross-geometry guarded` when images may have been cropped, reflected or resized unevenly. It preserves earlier alerts, runs the same-scale texture pass, then checks unresolved pairs. The default stays unchanged. Both plugins and offline publication replay support this option.

After downloading the project and installing uv, run this [synthetic example](samples/README.en.md#geometry-check) from the project root.

```sh
uv run --no-project --script plugins/figure-audit/skills/screen-figures/scripts/audit.py samples/geometry --cross-geometry guarded --out demo-geometry
```

Open `demo-geometry/index.en.html`. B reuses a reflected crop of A with new dimensions and contrast. C is independent. Expect one A/B match. Choose `strict` to reduce review volume or `explore` for a broader search. Give each run a fresh output directory.

[Modes and limits](docs/v11.md) · [1.1 results](benchmarks/v11.md) · [Upgrade](docs/v1.md#升級--upgrade) · [Review sheets and verification](docs/v1.md)

## Install from GitHub

Install Git, [uv](https://docs.astral.sh/uv/) and your preferred host, [Codex CLI](https://developers.openai.com/codex/cli/) or [Claude Code](https://code.claude.com/docs/en/setup). The initial run may download Python and four packages. Host sign-in and usage requirements apply separately. Choose **one source per host**. Skip `install.py` if you use the following commands.

**Codex** runs these two terminal commands.

```sh
codex plugin marketplace add https://github.com/ddmanyes/figure-audit.git
codex plugin add figure-audit@lab-figure-tools
```

**Claude Code** uses this terminal command.

```sh
claude plugin install figure-audit --marketplace https://github.com/ddmanyes/figure-audit.git
```

Start a new session. The plugin contains the tools. [Download the sample PDF](https://raw.githubusercontent.com/ddmanyes/figure-audit/main/samples/mice.pdf) separately and use its actual path in [your first prompt](#first-prompts).

## Run the sample

You can try the standalone engine without an AI account or plugin. [Download the ZIP](https://github.com/ddmanyes/figure-audit/archive/refs/heads/main.zip), extract it and enter `figure-audit-main`, or use Git.

```sh
git clone https://github.com/ddmanyes/figure-audit.git
cd figure-audit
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
| `--cross-focus blot`, `microscopy` or `scatter` | Experimental. Requires geometry and a known panel type. Checks up to 128 remaining pairs. Blots can add spurious matches. Scatter added no labeled EDD hits. |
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

On 916 known positive BioFors pairs from 279 papers, **guarded mode added 166 alerts, including 161 matches with both box centers inside annotated regions**. It missed 255 pairs. These data were used for development.

| Same inputs | 1.0 with texture | 1.1 with guarded geometry |
|---|---:|---:|
| Labeled pairs flagged | 495/916 (54.04%) | 661/916 (72.16%) |
| Both box centers localized | 218/916 | 379/916 |
| Same-paper unlabeled pairs flagged | 41/1,830 | 55/1,830 |

Unlabeled alerts measure review workload and cannot establish a false-positive rate. Detection on artificial transformations from 200 other papers rose from 32 to 133. That sample included 199 blots. A separate 90-paper supplement rose from 35 to 87 transformed matches, with three extra alerts on unlabeled pairs, all FACS. Check original FCS files. [Results by type, limitations and reproduction](benchmarks/v11.md)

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

Run `python -B -m unittest discover -s tests -v` for offline tests. With both CLIs installed, `python -B tests/host_smoke.py` exercises the installer in temporary profiles and runs the sample from both caches. See [CI](https://github.com/ddmanyes/figure-audit/actions/workflows/tests.yml), [validation records in Chinese](VALIDATION.md), [third-party notices](plugins/figure-audit/skills/screen-figures/scripts/notices/) and [image credits](samples/README.en.md#image-credits).
