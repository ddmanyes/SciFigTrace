"""End-to-end checks for SciFigTrace options."""

import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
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

    def test_flattened_mouse_pdf_ignores_title_and_footer(self):
        path = self.root / "scanned.pdf"
        with pymupdf.open(ROOT / "samples/mice.pdf") as sample, pymupdf.open() as doc:
            src = sample[0]
            p = doc.new_page(width=src.rect.width, height=src.rect.height)
            p.insert_image(p.rect, stream=src.get_pixmap(dpi=144).tobytes("png"))
            doc.save(path)
        r = self.scan(path, "--panels", status=2)
        rects = [a["rect_pt"] for a in r["pages"][0]["panels"]]
        self.assertEqual(len(rects), 3)
        for box, left in zip(sorted(rects), (32, 316, 600)):
            self.assertAlmostEqual(box[0], left, delta=2)
            self.assertTrue(127 < box[1] < 150 and 332 < box[3] < 351)
        self.assertEqual(r["coverage"]["whole_pairs"], 3)

    def test_offline_catalog_roundtrip_excludes_self(self):
        import sqlite3

        db = self.root / "private.sqlite"
        pdf = ROOT / "samples/mice.pdf"
        src = self.scan(pdf, name="source")
        target = self.root / "second.png"
        with Image.open(self.root / "source" / src["assets"][0]["raw"]) as photo:
            photo.save(target)
        self.scan(target, name="target")

        def command(*args):
            run = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    ENGINE.with_name("catalog.py"),
                    "--db",
                    db,
                    *args,
                ],
                capture_output=True,
                check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)

        command("add", self.root / "source")
        result = command("add", self.root / "source")
        self.assertEqual(result["assets"], 3)
        with closing(sqlite3.connect(db)) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        previous = db.read_bytes()
        same = command("find", self.root / "source", "--out", self.root / "same")
        self.assertEqual(same["pairs"], 0)
        q = command("find", self.root / "target", "--out", self.root / "matches")
        self.assertEqual(q["pairs"], 3)
        data = json.loads(
            (self.root / "matches/catalog.json").read_text(encoding="utf-8")
        )
        self.assertEqual(data["matches"][0]["prior"]["page"], 1)
        self.assertEqual(data["matches"][0]["kind"], "identical_pixels")
        self.assertTrue((self.root / "matches/index.html").is_file())
        self.assertEqual(db.read_bytes(), previous)

    def test_bilingual_offline_report_controls_and_escaping(self):
        photo = self.root / "mouse & 2.pdf"
        photo.write_bytes((ROOT / "samples/mice.pdf").read_bytes())
        self.scan(photo, "--mouse", "--mode", "detailed")
        for name, sibling, marker in [
            ("index.html", "index.en.html", "圖內"),
            ("index.en.html", "index.html", "Mirror"),
        ]:
            text = (self.root / "report" / name).read_text(encoding="utf8")
            for expected in [
                sibling,
                "SciFigTrace",
                "mouse &amp; 2.pdf",
                marker,
                'type="radio"',
                'id="expand"',
            ]:
                self.assertIn(expected, text)
            self.assertIn('class="finding parts"', text)
            self.assertNotIn("<script", text)
            self.assertNotIn("mouse & 2.pdf", text)

    def test_explicit_static_reference_background(self):
        a = self.rng.integers(80, 170, (220, 240), dtype="uint8")
        ref = self.root / "ref.png"
        Image.fromarray(a).save(ref)
        a[110:124, 80:110] = 28
        Image.fromarray(a).save(self.photo)
        r = self.scan(self.photo, "--mouse", "--mouse-background", ref)
        self.assertEqual(len(r["sources"]), 1)
        self.assertEqual(r["assets"][0]["mouse_method"], "reference")
        self.assertEqual(len(r["settings"]["reference_sha256"]), 1)
        with Image.open(self.root / "report" / r["assets"][0]["mouse_region"]) as mask:
            self.assertEqual(mask.getpixel((93, 116)), 255)
            self.assertEqual(mask.getpixel((11, 160)), 0)
        Image.fromarray(a[10:, :]).save(ref)
        r = self.scan(
            self.photo, "--mouse", "--mouse-background", ref, name="bad", status=2
        )
        self.assertEqual(r["assets"][0]["mouse_method"], "abstain")

    def test_dark_arena_subject_rejects_cage_edges(self):
        import cv2 as cv

        a = np.tile(np.linspace(85, 221, 410).astype("uint8"), (370, 1))
        a[141:171] = 253
        a[:, 15:19] = 18
        a[335:361, :] = 38
        body = np.zeros_like(a)
        cv.ellipse(body, (321, 160), (27, 15), 19, 0, 360, 1, -1)
        a[body == 1] = 27
        Image.fromarray(a).save(self.photo)
        r = self.scan(self.photo, "--mouse", "--mouse-dark")
        m = r["assets"][0]
        self.assertEqual(m["mouse_method"], "dark")
        with Image.open(self.root / "report" / m["mouse_region"]) as f:
            found = np.array(f) > 0
        self.assertGreater(
            (found & (body > 0)).sum() / (found | (body > 0)).sum(), 0.88
        )
        a[body == 1] = 160
        Image.fromarray(a).save(self.photo)
        clean = self.scan(self.photo, "--mouse", "--mouse-dark", name="no-subject")
        self.assertEqual(clean["assets"][0]["mouse_method"], "abstain")

    def test_catalog_rejects_changed_evidence(self):
        a = self.rng.integers(0, 255, (110, 100), dtype="uint8")
        Image.fromarray(a).save(self.photo)
        row = self.scan(self.photo)
        (self.root / "report" / row["assets"][0]["raw"]).write_bytes(b"edited")
        run = subprocess.run(
            [
                sys.executable,
                "-B",
                ENGINE.with_name("catalog.py"),
                "--db",
                self.root / "test.sqlite",
                "add",
                self.root / "report",
            ],
            check=False,
            capture_output=True,
        )
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b"asset changed", run.stderr)

    def test_optional_ocr_on_local_scan(self):
        import os

        folder = os.environ.get("SCIFIGTRACE_TEST_TESSDATA")
        if not folder:
            self.skipTest("Optional eng.traineddata not supplied")
        path = self.root / "scan.pdf"
        with pymupdf.open(ROOT / "samples/mice.pdf") as sample, pymupdf.open() as doc:
            src = sample[0]
            p = doc.new_page(width=src.rect.width, height=src.rect.height)
            p.insert_image(p.rect, stream=src.get_pixmap(dpi=180).tobytes("png"))
            doc.save(path)
        r = self.scan(path, "--ocr-dir", folder, "--panels", status=2)
        self.assertEqual(r["coverage"]["ocr_pages"], 1)
        text = (self.root / "report" / r["pages"][0]["ocr_text"]).read_text(
            encoding="utf8"
        )
        self.assertIn("Which panels share", text)
