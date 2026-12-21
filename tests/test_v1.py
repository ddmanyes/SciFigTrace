"""Public CLI contracts and regression cases for 1.x."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "plugins/figure-audit/skills/screen-figures/scripts"


class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a, self.b = self.root / "a.png", self.root / "b.png"
        self.rng = np.random.default_rng(271)

    def cli(self, script, *args, expected=0):
        cmd = [sys.executable, "-B", S / script, *args]
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return result

    def audit(self, *paths, expected=0, name="result"):
        self.out = self.root / name
        self.cli("audit.py", *paths, "--out", self.out, expected=expected)
        return json.loads((self.out / "report.json").read_bytes())

    def test_mirrored_short_panel_with_no_sift_points(self):
        a = self.rng.integers(55, 175, (25, 152), dtype="uint8")
        b = self.rng.integers(55, 175, (31, 138), dtype="uint8")
        b[3:28, 73:126] = a[:, 12:65][:, ::-1] + 9
        Image.fromarray(a).save(self.a)
        Image.fromarray(b).save(self.b)
        base = self.audit(self.a, self.b, name="baseline")
        self.assertFalse(base["findings"])
        r = self.audit(self.a, self.b, "--cross-detail")
        self.assertEqual(r["coverage"]["texture_pairs"], 1)
        (hit,) = r["findings"]
        self.assertEqual(hit["method"], "cross_texture")
        self.assertTrue(hit["mirror"])
        x, y, w, h = hit["box_a"]
        self.assertGreaterEqual(x, 12)
        self.assertLessEqual(w, 65)
        self.assertEqual(hit["box_b"], [138 - w, y + 3, 138 - x, h + 3])
        self.assertGreaterEqual((w - x) * (h - y), 340)

    def test_coverage_for_independent_images_and_low_contrast(self):
        for path in (self.a, self.b):
            Image.fromarray(self.rng.integers(20, 150, (28, 172), dtype="uint8")).save(
                path
            )
        plain = self.root / "thin.png"
        Image.new("L", (18, 140), color=120).save(plain)
        r = self.audit(self.a, self.b, plain, "--cross-detail")
        self.assertFalse(r["findings"])
        self.assertEqual(r["coverage"]["texture_ineligible"], 2)
        self.assertEqual(r["coverage"]["texture_pairs"], 1)
        for file, phrase in [
            ("index.html", "跨圖紋理補查"),
            ("index.en.html", "Cross-image texture"),
        ]:
            self.assertIn(phrase, (self.out / file).read_text(encoding="utf8")[:8000])
