"""Run with python3 -B -m unittest discover -s tests -v."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf as fitz
from fixtures import fixture
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/figure-audit/skills/screen-figures/scripts"


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls.store.name)
        cls.inp = cls.tmp / "input 中 文"
        fixture(cls.inp)

    @classmethod
    def tearDownClass(cls):
        cls.store.cleanup()

    def invoke(self, *args, status=0):
        out = self.tmp / self._testMethodName
        cmd = [
            sys.executable,
            "-B",
            str(SCRIPTS / "audit.py"),
            *map(str, args),
            "--out",
            str(out),
        ]
        result = subprocess.run(cmd, text=True, check=False, capture_output=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        h = (out / "index.html").read_text()
        for ref in re.findall('(?:src|href)="([^"]+)"', h):
            if ref.startswith("#"):
                self.assertIn('id="' + ref[1:] + '"', h)
            else:
                self.assertTrue((out / ref).is_file(), ref)
        return json.loads((out / "report.json").read_text()), h

    def test_geometry_and_traces(self):
        p = self.inp / "fixture.pdf"
        old = hashlib.sha256(p.read_bytes()).hexdigest()
        data, html = self.invoke(p)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), old)
        self.assertEqual(
            [len(row["regions"]) for row in data["pages"]], [1, 1, 1, 1, 1, 0]
        )
        self.assertEqual(data["pages"][4]["regions"][0]["kind"], "table")
        self.assertIn("Table 1.", html)
        self.assertEqual(data["coverage"]["assets"], 2)
        links = [r for r in data["findings"] if r["kind"] == "trace"]
        self.assertEqual(
            sorted(x["direction"] for x in links), ["reverse_x", "reverse_x", "same_x"]
        )
        self.assertIn("橫軸反向", html)

    def test_whole_and_negative(self):
        data, _ = self.invoke(
            *(
                self.inp / (name + ".png")
                for name in ("field", "copy", "flip", "rotated", "independent")
            )
        )
        pairs = {(r["a"], r["b"]): r for r in data["findings"]}
        self.assertEqual(pairs["I001", "I002"]["kind"], "identical_file")
        self.assertEqual(pairs["I001", "I003"]["orientation"], "flip")
        self.assertEqual(pairs["I001", "I004"]["orientation"], "rot270")
        self.assertFalse(any("I005" in k for k in pairs))

    def test_overlap(self):
        data, _ = self.invoke(
            *(self.inp / (name + ".png") for name in ("field", "within", "overlap"))
        )
        cases = {f["kind"]: f for f in data["findings"]}
        self.assertEqual(set(cases), {"within", "region"})
        self.assertEqual(cases["within"]["a"], cases["within"]["b"])
        self.assertAlmostEqual(
            cases["region"]["matrix_preview_a_to_b"][0][2], -60, delta=1
        )
        self.assertGreater(cases["region"]["correlation"], 0.98)

    def test_seam_control(self):
        r, _ = self.invoke("--blot", self.inp / "edge.png", self.inp / "grain.png")
        self.assertEqual(
            [(x["a"], x["x"]) for x in r["findings"] if x["kind"] == "seam"],
            [("I002", 160)],
        )

    def test_reuse_next_page(self):
        d = fitz.open()
        p = d.new_page(width=500, height=650)
        x = p.insert_image(
            fitz.Rect(30, 345, 245, 520), filename=str(self.inp / "field.png")
        )
        p.insert_image(fitz.Rect(250, 345, 465, 520), xref=x)
        p = d.new_page(width=500, height=650)
        p.insert_text((25, 88), "Figure 2. Synthetic paired images.")
        path = self.tmp / "repeat.pdf"
        d.save(path)
        d.close()
        r, h = self.invoke(path, status=2)
        self.assertEqual(len(r["assets"]), 1)
        self.assertEqual(r["coverage"]["reused_placements"], 1)
        self.assertEqual(r["pages"][0]["regions"][0]["caption_page"], 2)
        self.assertIn("再次出現", h)
        self.assertEqual(r["findings"], [])

    def test_scan_partial(self):
        d = fitz.open()
        p = d.new_page(width=430, height=350)
        p.insert_image(p.rect, filename=str(self.inp / "field.png"))
        f = self.tmp / "scan.pdf"
        d.save(f)
        d.close()
        r, h = self.invoke("--extract-only", f, status=2)
        self.assertEqual(r["pages"][0]["status"], "scan")
        self.assertIn("未做 OCR", h)
        self.assertEqual(r["findings"], [])

    def test_corrupt_partial(self):
        f = self.tmp / "bad.pdf"
        f.write_bytes(b"invalid")
        r, _ = self.invoke(f, self.inp / "field.png", status=2)
        self.assertEqual(len(r["sources"]), 2)
        self.assertEqual(len(r["assets"]), 1)
        self.assertEqual(r["status"], "review_coverage")

    def test_max_and_escape(self):
        f = self.tmp / "x & y.png"
        f.write_bytes((self.inp / "field.png").read_bytes())
        r, h = self.invoke("--max-assets", "1", f, self.inp / "flip.png", status=2)
        self.assertEqual(len(r["assets"]), 1)
        self.assertIn("x &amp; y", h)
        self.assertEqual(r["coverage"]["whole_pairs"], 0)

    def test_protect_output(self):
        for where in (self.inp, self.inp / "inside"):
            cp = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(SCRIPTS / "audit.py"),
                    str(self.inp),
                    "--out",
                    str(where),
                ],
                check=False,
                capture_output=True,
            )
            self.assertEqual(cp.returncode, 1)
        self.assertFalse((self.inp / "inside").exists())

    def test_grayscale_16bit(self):
        import numpy as np

        f = self.tmp / "depth.tiff"
        Image.fromarray(np.arange(10000, dtype="uint16").reshape(100, 100) + 500).save(
            f
        )
        r, _ = self.invoke(f)
        a = r["assets"][0]
        self.assertEqual(a["preview_minmax"], [500, 10499])
        with Image.open(self.tmp / self._testMethodName / a["preview"]) as img:
            self.assertEqual(img.getextrema()[0], (0, 255))

    def test_low_detail(self):
        f = self.tmp / "flat.png"
        Image.new("L", (150, 150), 128).save(f)
        r, _ = self.invoke(f)
        self.assertEqual(r["coverage"]["within_eligible"], 0)
        self.assertEqual(r["findings"], [])


if __name__ == "__main__":
    unittest.main()
