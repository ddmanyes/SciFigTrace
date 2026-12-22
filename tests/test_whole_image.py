"""Offline checks for the v1.5 whole-image comparison."""

import json
import unittest
from pathlib import Path

from benchmarks import whole_image

ROOT = Path(__file__).resolve().parents[1]


class WholeImageComparison(unittest.TestCase):
    def test_single_pair(self):
        image = (ROOT / "samples/flow/A.png").read_bytes()
        result = whole_image.screen(("edd", "FACS", "test", image, image, None))
        self.assertEqual(result, ("edd", "FACS", True))
        known = {"pairs": 1, "alerts": 1, "located": 0}
        reference = {"edd": {"all": known, "FACS": known}}
        counts = whole_image.summarize([result], reference)
        self.assertEqual(counts["edd"]["all"]["reproimage"], 1)
        self.assertEqual(counts["edd"]["FACS"]["located"], 0)
        with self.assertRaisesRegex(ValueError, "Coverage changed"):
            whole_image.summarize([result, result], reference)

    def test_published_aggregates(self):
        folder = ROOT / "benchmarks/results/v15"
        results = json.loads((folder / "whole-image.json").read_bytes())["results"]
        published = [
            json.loads((folder / f"{suite}.json").read_bytes())
            for suite in whole_image.SIZES
        ]
        for group, subsets in results.items():
            total = subsets["all"]
            for metric in total:
                self.assertEqual(
                    total[metric],
                    sum(
                        values[metric]
                        for name, values in subsets.items()
                        if name != "all"
                    ),
                )
            for name, counts in subsets.items():
                originals = [
                    data[group][name]
                    for data in published
                    if name in data.get(group, {})
                ]
                self.assertEqual(counts["pairs"], sum(x["pairs"] for x in originals))
                self.assertEqual(
                    counts["scifigtrace"], sum(x["alerts"] for x in originals)
                )
                self.assertLessEqual(counts["reproimage"], counts["pairs"])
                if group == "edd":
                    self.assertEqual(
                        counts["located"], sum(x["located"] for x in originals)
                    )

    def test_readme_rates_match_annotated_pairs(self):
        data = ROOT / "benchmarks/results/v15/whole-image.json"
        labeled = json.loads(data.read_bytes())["results"]["edd"]
        for filename, heading in (
            ("README.md", "實測表現"),
            ("README.en.md", "Evaluation"),
        ):
            text = (ROOT / filename).read_text(encoding="utf-8")
            section = text.split("## " + heading + "\n", 1)[1].split("\n## ", 1)[0]
            self.assertIn("](benchmarks/whole-image.md)", section)
            for kind, row in labeled.items():
                with self.subTest(filename=filename, kind=kind):
                    n = row["pairs"]
                    rates = [
                        row[field] / n
                        for field in ("scifigtrace", "reproimage", "located")
                    ]
                    self.assertIn(
                        f"({n}) | **{rates[0]:.2%}** vs {rates[1]:.2%} | {rates[2]:.2%} |",
                        section,
                    )
