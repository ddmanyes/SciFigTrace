"""The shipped PDF is a real offline input, with three fixed panel relations."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "plugins/figure-audit/skills/screen-figures/scripts/audit.py"


class Demo(unittest.TestCase):
    def test_mouse_pdf_finds_the_reflected_crop(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "review"
            cmd = [
                sys.executable,
                "-B",
                str(ENGINE),
                str(ROOT / "samples/mice.pdf"),
                "--out",
                str(out),
            ]
            run = subprocess.run(cmd, check=False, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr or run.stdout)
            html = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("鏡像對齊", html)
            self.assertIn("框占各圖", html)
            report = json.loads((out / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["coverage"]["whole_pairs"], 3)
            # A/C can match a small background area on some OpenCV builds.
            # The injected reuse is A/B. Do not require a false alarm to pass.
            (hit,) = [
                h for h in report["findings"] if (h["a"], h["b"]) == ("I001", "I002")
            ]
            self.assertEqual((hit["a"], hit["b"]), ("I001", "I002"))
            self.assertEqual(hit["kind"], "region")
            self.assertTrue(hit["mirror"])


class MouseCases(unittest.TestCase):
    def test_controlled_pairs_and_original_controls_are_separate(self):
        from benchmarks.mouse import cases

        with tempfile.TemporaryDirectory() as tmp:
            items = list(cases(Path(tmp)))
            self.assertEqual(len(items), 24)
            self.assertEqual(sum(x["positive"] for x in items), 18)
            self.assertEqual(sum(x["task"] == "within" for x in items), 9)
            self.assertTrue(all(p.is_file() for x in items for p in x["inputs"]))
            self.assertEqual(len({x["id"] for x in items}), 24)

    def test_mirror_boxes_are_in_the_original_frame(self):
        from benchmarks.mouse import cases

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            photo = next(
                x["inputs"][0]
                for x in cases(folder)
                if x["id"] == "photo-1-mirrored-clone"
            )
            out = folder / "test"
            subprocess.run(
                [sys.executable, "-B", str(ENGINE), str(photo), "--out", str(out)],
                check=True,
                capture_output=True,
            )
            report = json.loads((out / "report.json").read_text(encoding="utf-8"))
            (hit,) = report["findings"]
            self.assertTrue(hit["mirror"])
            self.assertEqual(hit["kind"], "within")
            for box, center in [(hit["box_a"], 360), (hit["box_b"], 720)]:
                self.assertLess(box[0], center)
                self.assertGreater(box[2], center)
