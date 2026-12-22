"""Run standalone ReproImage on the five frozen BioFors suites used for v1.5."""

import argparse
import json
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .texture_pairs import SIZES, suite
from reproimage import __version__
from reproimage.analysis import THRESHOLDS, analyze


def screen(case):
    group, kind, _, left, right, _ = case
    # Preserve the same two files and order used by western_pairs.screen_pair.
    with tempfile.TemporaryDirectory() as directory:
        a = Path(directory) / "a.png"
        b = Path(directory) / "b.png"
        a.write_bytes(left)
        b.write_bytes(right)
        result = analyze([a, b])
    if len(result["images"]) != 2 or len(result["pairs"]) > 1:
        raise ValueError("Unexpected ReproImage output")
    return group, kind, bool(result["pairs"])


def summarize(rows, reference):
    counts = {}
    for group, kind, hit in rows:
        for key in ("all", kind):
            entry = counts.setdefault(group, {}).setdefault(key, Counter())
            entry.update(pairs=1, reproimage=int(hit))
    for group, subsets in counts.items():
        for key, entry in subsets.items():
            expected = reference[group][key]
            if expected["pairs"] != entry["pairs"]:
                raise ValueError(f"Coverage changed for {group}/{key}")
            entry["scifigtrace"] = expected["alerts"]
            if group == "edd":
                entry["located"] = expected["located"]
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    root = Path(__file__).parent / "results/v15"
    rows = []
    reference = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for name, size in SIZES.items():
            results = list(
                pool.map(screen, suite(name, args.folder, args.dev), chunksize=8)
            )
            if len(results) != size:
                raise ValueError(f"Incomplete comparison: {name}")
            rows.extend(results)
            published = json.loads((root / f"{name}.json").read_bytes())
            for group, kinds in published.items():
                for kind, values in kinds.items():
                    if kind == "without_961":
                        continue
                    entry = reference.setdefault(group, {}).setdefault(kind, Counter())
                    entry.update(
                        {
                            k: values[k]
                            for k in ("pairs", "alerts", "located")
                            if k in values
                        }
                    )
    output = {
        "reproimage_version": __version__,
        "thresholds": THRESHOLDS,
        "scifigtrace_reference": "v1.5.0",
        "results": summarize(rows, reference),
    }
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
