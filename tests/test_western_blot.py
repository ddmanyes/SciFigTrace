"""Exercise the documented Western blot commands on the shipped fixtures."""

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
            doc = json.loads((out / "report.json").read_bytes())
            if any(flag.startswith("western") for flag in flags):
                for page, label in (
                    ("index.html", "共用對照"),
                    ("index.en.html", "shared controls"),
                ):
                    text = (out / page).read_text(encoding="utf-8")
                    self.assertIn("Western blot", text)
                    self.assertIn(label, text)
                    if source == "edge":
                        self.assertIn(
                            "邊界泳道平移"
                            if page == "index.html"
                            else "Shifted border lane",
                            text,
                        )
                    if source == "reverse":
                        self.assertIn("B → A", text)
                    self.assertEqual(
                        text.count("outline:2px dashed"),
                        2 if source in ("scaled", "reverse") else 0,
                    )
            return doc

    def test_shared_texture(self):
        doc = self.run_sample("texture", "--cross-review", "western-texture")
        (hit,) = doc["findings"]
        self.assertEqual(hit["method"], "western_strip")
        self.assertEqual((hit["a"], hit["b"]), ("I001", "I002"))
        self.assertEqual(doc["review_candidates"], [])
        self.assertEqual(doc["coverage"]["review_extra_hits"], 1)
        self.assertGreaterEqual(hit["texture_checks"][0]["flat"], 0.25)

    def test_deep_border_and_reverse(self):
        for source, stage in (("edge", "lane"), ("reverse", "reverse")):
            with self.subTest(source=source):
                doc = self.run_sample(source, "--cross-review", "western-deep")
                counts = doc["coverage"]
                self.assertEqual(counts["review_hits"], 1)
                self.assertEqual(counts["review_western_hits"], 0)
                self.assertEqual(counts["review_" + stage + "_hits"], 1)
                (hit,) = doc["findings"]
                self.assertEqual((hit["a"], hit["b"]), ("I001", "I002"))
                if source == "edge":
                    self.assertEqual(hit["lane_proposal"], "edge")
                    boxes = [((56, 0, 100, 21), (190, 0, 254, 16))]
                else:
                    self.assertEqual(hit["search_order"], "b_to_a")
                    self.assertEqual(hit["scale"], 1.25)
                    boxes = [
                        ((450, 10, 495, 35), (60, 12, 96, 32)),
                        ((510, 10, 555, 35), (108, 12, 144, 32)),
                    ]
                found = sorted([hit, *hit["support"]], key=lambda h: h["box_a"])
                for result, expected in zip(found, boxes, strict=True):
                    for side, (l, t, r, b) in zip("ab", expected, strict=True):
                        x, y, u, v = result["box_" + side]
                        self.assertTrue(l <= (x + u) / 2 < r and t <= (y + v) / 2 < b)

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

    def test_mirrored_lane_has_one_localized_match(self):
        doc = self.run_sample("mirrored", "--cross-review", "western")
        self.assertEqual(doc["coverage"]["review_western_hits"], 1)
        self.assertEqual(doc["coverage"]["review_western_pairs"], 3)
        (h,) = doc["findings"]
        self.assertEqual(
            (h["a"], h["b"], h["method"], h["orientation"]),
            ("I001", "I002", "western_lane", "flip_x"),
        )
        self.assertEqual(h["support"], [])
        for field, left, right in [("box_a", 56, 100), ("box_b", 195, 249)]:
            l, t, r, b = h[field]
            self.assertTrue(left <= (l + r) / 2 < right and 10 <= (t + b) / 2 < 34)

    def test_two_scaled_patches_are_independent(self):
        doc = self.run_sample("scaled", "--cross-review", "western")
        (h,) = doc["findings"]
        self.assertEqual(
            (h["a"], h["b"], h["method"], h["scale"]),
            ("I001", "I002", "western_windows", 1.25),
        )
        (second,) = h["support"]
        for key, base, step, width, y0, y1 in [
            ("box_a", 60, 48, 36, 12, 32),
            ("box_b", 150, 60, 45, 10, 35),
        ]:
            regions = sorted([h[key], second[key]])
            self.assertLessEqual(regions[0][2], regions[1][0])
            for j, (l, t, r, b) in enumerate(regions):
                self.assertTrue(
                    base + j * step <= (l + r) / 2 < base + j * step + width
                )
                self.assertTrue(y0 <= (t + b) / 2 < y1)
