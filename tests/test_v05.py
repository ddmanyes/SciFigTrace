"""End-to-end checks for SciFigTrace options."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "plugins/figure-audit/skills/screen-figures/scripts/audit.py"


class Review(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rng = np.random.default_rng(115)
        self.photo = self.root / "field.png"

    def scan(self, *args, name="report", status=0):
        out = self.root / name
        run = subprocess.run(
            [sys.executable, "-B", str(ENGINE), *args, "--out", out],
            capture_output=True,
            check=False,
        )
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        return json.loads((out / "report.json").read_text(encoding="utf-8"))

    def test_multiple_distinct_tiny_repeats(self):
        a = self.rng.integers(0, 256, (320, 350), dtype="uint8")
        a[200:215, 240:255] = a[30:45, 25:40]
        a[255:269, 70:84] = a[90:104, 280:294]
        Image.fromarray(a).save(self.photo)
        r = self.scan(self.photo, "--mode", "detailed")
        pairs = set()
        for hit in r["findings"]:
            x, y = hit["box_a"][:2]
            u, v = hit["box_b"][:2]
            pairs.add((abs(u - x), abs(v - y)))
        self.assertEqual(pairs, {(215, 170), (210, 165)})
        self.assertEqual(len(r["findings"]), 2)
        self.assertIn("matching_limit", r["settings"])

    def test_grid_control(self):
        a = np.tile(self.rng.integers(0, 256, (8, 8), dtype="uint8"), (20, 22))
        Image.fromarray(a).save(self.photo)
        r = self.scan(self.photo, "--mode", "detailed")
        self.assertFalse(r["findings"])

    def test_two_blot_pairs(self):
        y, x = np.mgrid[-10:11, -30:31]
        blob = 125 * np.exp(-((x / 16) ** 4) - (y / 4) ** 2)
        a = self.rng.normal(190, 4, (150, 240))
        for top in (26, 85):
            a[top : top + 21, 25:86] -= blob
            a[top : top + 21, 133:194] = a[top : top + 21, 25:86]
        Image.fromarray(a.astype("uint8")).save(self.photo)
        r = self.scan(self.photo, "--blot", "--mode", "detailed")
        bands = [h for h in r["findings"] if h["kind"] == "band"]
        self.assertEqual(len(bands), 2)
        self.assertEqual(
            [b["box_a"][1] // 70 for b in sorted(bands, key=lambda b: b["box_a"][1])],
            [0, 1],
        )

    def test_tiny_rotated_crop(self):
        import cv2 as cv

        img = self.rng.integers(20, 215, (390, 400), dtype="uint8")
        g = cv.GaussianBlur(img, (5, 5), 0.9)
        patch = g[54:106, 60:112]
        g[201:253, 246:298] = cv.warpAffine(
            patch,
            cv.getRotationMatrix2D((26, 26), 18, 0.94),
            (52, 52),
            borderMode=cv.BORDER_REFLECT,
        )
        Image.fromarray(g).save(self.photo)
        r = self.scan(self.photo, "--mode", "detailed")
        self.assertTrue(
            any(
                h["kind"] == "within"
                and min(h["box_a"][0], h["box_b"][0]) < 100
                and max(h["box_a"][0], h["box_b"][0]) > 210
                for h in r["findings"]
            )
        )

    def test_small_moving_subject_on_gradient_arena(self):
        import cv2 as cv

        a = np.tile(np.linspace(158, 218, 420).astype("uint8"), (350, 1))
        body = np.zeros_like(a)
        cv.ellipse(body, (140, 162), (29, 15), 14, 0, 360, 1, -1)
        a[body == 1] = 36
        Image.fromarray(a).save(self.photo)
        r = self.scan(self.photo, "--mouse")
        m = r["assets"][0]
        self.assertNotEqual(m["mouse_region"], "unknown")
        with Image.open(self.root / "report" / m["mouse_region"]) as f:
            found = np.array(f) > 0
        self.assertGreater(
            (found & (body > 0)).sum() / (found | (body > 0)).sum(), 0.85
        )

    def test_scanned_two_panels(self):
        import io

        square = self.rng.integers(0, 255, (200, 200), dtype="uint8")
        page = np.full((300, 550), 255, dtype="uint8")
        page[50:250, 30:230] = square
        page[50:250, 310:510] = square
        buf = io.BytesIO()
        Image.fromarray(page).save(buf, format="PNG")
        path = self.root / "scan.pdf"
        with pymupdf.open() as doc:
            p = doc.new_page(width=550, height=300)
            p.insert_image(p.rect, stream=buf.getvalue())
            doc.save(path)
        r = self.scan(path, "--panels", status=2)
        panels = [a for a in r["assets"] if a.get("layer") == "panel"]
        self.assertEqual(len(panels), 2)
        self.assertAlmostEqual(panels[0]["rect_pt"][0], 30, delta=2)
        self.assertEqual(r["coverage"]["whole_pairs"], 1)
        self.assertTrue(
            any(
                h["kind"] in ("similar", "region", "identical_file", "identical_pixels")
                for h in r["findings"]
            )
        )
        self.assertEqual(set(panels[0]["contains"]), {"I001"})

    def test_missing_language_pack_never_silently_skips(self):
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                ENGINE,
                ROOT / "samples/mice.pdf",
                "--ocr-dir",
                self.root,
                "--out",
                self.root / "missing",
            ],
            check=False,
            capture_output=True,
        )
        self.assertIn(b"eng.traineddata", result.stderr)
        self.assertFalse((self.root / "missing").exists())
