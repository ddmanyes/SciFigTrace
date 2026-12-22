"""Replay four published pairs and the axis exclusion check offline."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "plugins/figure-audit/skills/screen-figures/scripts"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_inputs(manifest, originals=None):
    """Validate the eight crops, optionally against the publisher PNG files."""
    figures = {}
    if originals is not None:
        for number, spec in manifest["figures"].items():
            path = originals / f"0055487.g{int(number):03}.png"
            if digest(path.read_bytes()) != spec["sha256"]:
                raise ValueError(f"Source file changed: {path}")
            with Image.open(path) as image:
                if list(image.size) != spec["size"]:
                    raise ValueError(f"Unexpected dimensions: {path}")
                figures[number] = image.convert("RGB")

    for case in manifest["cases"].values():
        for panel in case["inputs"]:
            path = HERE / panel["file"]
            left, top, right, bottom = panel["xyxy"]
            width, height = manifest["figures"][panel["figure"]]["size"]
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                raise ValueError(f"Out of bounds: {path}")
            with Image.open(path) as image:
                pixels = image.convert("RGB").tobytes()
                if (
                    image.size != (right - left, bottom - top)
                    or digest(pixels) != panel["rgb_sha256"]
                ):
                    raise ValueError(f"Crop changed: {path}")
            if (
                figures
                and figures[panel["figure"]].crop(panel["xyxy"]).tobytes() != pixels
            ):
                raise ValueError(f"Source pixels differ: {path}")


def run_pair(inputs, mode, out):
    python = [sys.executable, "-B"]
    subprocess.run(
        [*python, SCRIPTS / "audit.py", *inputs, "--cross-review", mode, "--out", out],
        check=True,
    )
    subprocess.run([*python, SCRIPTS / "review.py", "verify", out], check=True)
    report = json.loads((out / "report.json").read_bytes())
    coverage = report["coverage"]
    if (
        report["status"] != "screened"
        or report["warnings"]
        or coverage["whole_pairs"] != 1
        or coverage["assets"] != 2
    ):
        raise RuntimeError(f"Incomplete pair, inspect {out}")
    result = {
        "mode": mode,
        "whole_pairs": coverage["whole_pairs"],
        "review_extra_pairs": coverage.get("review_extra_pairs", 0),
        "findings": report["findings"],
        "review_candidates": report.get("review_candidates", []),
    }
    return report, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="New output directory")
    parser.add_argument(
        "--originals", type=Path, help="Directory with Figures 5, 7 and 8 from PLOS"
    )
    args = parser.parse_args()
    manifest = json.loads((HERE / "provenance.json").read_bytes())
    check_inputs(manifest, args.originals)
    args.out.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, case in manifest["cases"].items():
        inputs = [HERE / panel["file"] for panel in case["inputs"]]
        report, results[name] = run_pair(inputs, case["mode"], args.out / name)
        if name == "axis-only":
            trimmed = args.out / "trimmed-inputs"
            trimmed.mkdir()
            for path in inputs:
                with Image.open(path) as image:
                    image.crop((100, 0, image.width, image.height)).save(
                        trimmed / path.name
                    )
            key = "without-left-100"
            _, results[key] = run_pair(
                [trimmed / path.name for path in inputs], case["mode"], args.out / key
            )

    summary = {
        "version": report["version"],
        "environment": report["environment"],
        "cases": results,
    }
    path = args.out / "summary.json"
    path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"\n{path}")
    for name, result in results.items():
        print(
            name,
            [item["kind"] for item in result["findings"]],
            "candidates:",
            len(result["review_candidates"]),
        )


if __name__ == "__main__":
    main()
