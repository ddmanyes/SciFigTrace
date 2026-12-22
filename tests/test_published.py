"""Keep the public examples auditable without fetching a paper."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from samples.published import replay


class PublishedExamples(unittest.TestCase):
    def test_source_pixels_and_invalid_crop(self):
        source = json.loads((replay.HERE / "provenance.json").read_bytes())
        replay.check_inputs(source)
        panel = source["cases"]["blot-hit"]["inputs"][0]
        panel["xyxy"][0] += 1
        with self.assertRaisesRegex(ValueError, "Crop changed"):
            replay.check_inputs(source)

    def test_documentation_links(self):
        root = replay.HERE.parents[1]
        for suffix in (".md", ".en.md"):
            for path in (root / ("USAGE" + suffix), replay.HERE / ("README" + suffix)):
                text = path.read_text(encoding="utf-8")
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    local = link.split("#", 1)[0]
                    if local and "://" not in local:
                        self.assertTrue((path.parent / local).exists(), (path, link))
            guide = (replay.HERE / ("README" + suffix)).read_text(encoding="utf-8")
            source = json.loads((replay.HERE / "provenance.json").read_bytes())
            for case in source["cases"].values():
                self.assertIn(case["mode"], guide)
                for panel in case["inputs"]:
                    self.assertIn("](" + panel["file"] + ")", guide)

    def test_offline_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            subprocess.run(
                [sys.executable, "-B", replay.__file__, out],
                check=True,
                cwd=tmp,
                stdout=subprocess.DEVNULL,
            )
            results = json.loads((out / "summary.json").read_bytes())["cases"]
            self.assertEqual(
                set(results),
                {"blot-hit", "axis-only", "without-left-100", "flow-hit", "blot-miss"},
            )
            for name, result in results.items():
                self.assertEqual(result["whole_pairs"], 1, name)
                for language in ("index.html", "index.en.html"):
                    self.assertTrue((out / name / language).is_file())
            # Keep the positive controls. Improvements may resolve the miss or suppress the axis alert.
            for name in ("blot-hit", "flow-hit"):
                self.assertTrue(results[name]["findings"], name)
