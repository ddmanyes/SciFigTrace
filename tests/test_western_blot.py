"""Exercise both documented Western blot commands on the shipped fixtures."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from samples.western_blot import panels

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "plugins/figure-audit/skills/screen-figures/scripts/audit.py"
SAMPLE = ROOT / "samples/western-blot"


class WesternBlot(unittest.TestCase):
    def run_sample(self, source, *flags):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            cmd = [
                sys.executable,
                "-B",
                str(ENGINE),
                str(SAMPLE / source),
                *flags,
                "--out",
                str(out),
            ]
            result = subprocess.run(cmd, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
            for page in ("index.html", "index.en.html"):
                self.assertIn('id="F001"', (out / page).read_text(encoding="utf-8"))
            return json.loads((out / "report.json").read_bytes())

    def test_generator_reproduces_shipped_pixels(self):
        for name, image in panels().items():
            with Image.open(SAMPLE / (name + ".png")) as stored:
                np.testing.assert_array_equal(np.asarray(stored), image)

    def check_boxes(self, hit, left, right):
        for key, start in (("box_a", left), ("box_b", right)):
            x, y, u, v = hit[key]
            self.assertTrue(start <= (x + u) / 2 < start + 40)
            self.assertTrue(12 <= (y + v) / 2 < 34)

    def test_across_finds_lanes_2_and_5_only(self):
        doc = self.run_sample("across", "--cross-review", "blot")
        self.assertEqual(doc["coverage"]["whole_pairs"], 3)
        self.assertEqual(doc["coverage"]["review_failed"], 0)
        (hit,) = doc["findings"]
        self.assertEqual((hit["a"], hit["b"]), ("I001", "I002"))
        self.assertEqual(hit["kind"], "region")
        self.check_boxes(hit, 58, 202)

    def test_within_finds_lanes_1_and_4(self):
        doc = self.run_sample("within.png", "--blot")
        self.assertEqual(doc["coverage"]["seam_checked"], 1)
        (hit,) = doc["findings"]
        self.assertEqual((hit["a"], hit["b"], hit["kind"]), ("I001", "I001", "band"))
        self.check_boxes(hit, 10, 154)
