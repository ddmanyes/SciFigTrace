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
        result = subprocess.run(cmd, capture_output=True, check=False)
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

    def test_explicit_empty_coverage(self):
        Image.new("L", (64, 64), color=127).save(self.a)
        report = self.audit(self.a)
        self.assertEqual(report["coverage"]["scope"], "no_comparisons")
        self.assertEqual(report["coverage"]["unchecked_images"], ["I001"])
        self.assertIn(
            "No eligible comparison",
            (self.out / "index.en.html").read_text(encoding="utf8"),
        )
        self.assertIn(
            "未形成有效比對", (self.out / "index.html").read_text(encoding="utf8")
        )
        extracted = self.audit(self.a, "--extract-only", name="extract")
        self.assertEqual(extracted["coverage"]["scope"], "extraction_only")

    def test_portable_evidence_and_source_verification(self):
        import hashlib

        Image.fromarray(self.rng.integers(0, 256, (112, 112), dtype="uint8")).save(
            self.a
        )
        self.audit(self.a)
        manifest = self.out / "manifest.json"
        self.assertTrue(manifest.exists())
        pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
        cmd = ("review.py", "verify", self.out, "--expect", pin, "--sources", self.a)
        self.cli(*cmd)
        self.cli("review.py", "verify", self.out, "--expect", "0" * 64, expected=1)
        source = self.a.read_bytes()
        self.a.write_bytes(b"changed")
        self.cli(*cmd, expected=1)
        self.a.write_bytes(source)
        (self.out / "index.en.html").write_text("moved")
        self.cli(*cmd, expected=1)
        self.cli(
            "catalog.py", "--db", self.root / "c.sqlite", "add", self.out, expected=1
        )

    def test_review_sheet_records_only_validated_human_decisions(self):
        import csv

        arr = self.rng.integers(0, 200, (92, 100), dtype="uint8")
        weird = self.root / "=sample.png"
        for file in (self.a, self.b, weird):
            Image.fromarray(arr).save(file)
        self.audit(self.a, self.b, weird)
        sheet = self.out / "review.csv"
        self.assertTrue(sheet.exists())
        self.assertNotIn("=sample", sheet.read_text(encoding="utf-8-sig"))
        with sheet.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        copy = self.root / "filled.csv"

        def save():
            with copy.open("w", encoding="utf8", newline="") as f:
                csv.writer(f).writerows(rows)

        rows[1][-2:] = ["explained", "同一對照組，見圖說"]
        save()
        result = self.root / "summary.json"
        cmd = ("review.py", "summarize", self.out, "--sheet", copy, "--out", result)
        self.cli(*cmd)
        data = json.loads(result.read_bytes())
        self.assertEqual(data["counts"]["explained"], 1)
        self.assertEqual(data["counts"]["pending"], 2)
        self.cli(*cmd, expected=1)
        invalid = (*cmd[:-1], self.root / "bad.json")
        rows[1][-2] = "fraud"
        save()
        self.cli(*invalid, expected=1)
        rows[1][-2] = "explained"
        rows.append(rows[1])
        save()
        self.cli(*invalid, expected=1)
        rows.pop()
        rows[1][0] = "stale"
        save()
        self.cli(*invalid, expected=1)
        self.assertFalse(invalid[-1].exists())

    def test_shipped_strips(self):
        r = self.audit(ROOT / "samples" / "strips", "--cross-detail")
        self.assertEqual(r["coverage"]["whole_pairs"], 3)
        self.assertEqual(
            [(x["a"], x["b"], x["method"]) for x in r["findings"]],
            [("I001", "I002", "cross_texture")],
        )
        self.assertTrue(r["findings"][0]["mirror"])

    def test_cross_detail_budget_never_silently_discards_pairs(self):
        group = self.root / "group"
        group.mkdir()
        for n in range(33):
            Image.fromarray(self.rng.integers(0, 255, (20, 20), dtype="uint8")).save(
                group / f"{n}.png"
            )
        r = self.audit(group, "--cross-detail", expected=2)
        c = r["coverage"]
        self.assertEqual(c["scope"], "limited")
        self.assertEqual(c["whole_pairs"], 528)
        self.assertEqual(c["texture_pairs"], 512)
        self.assertGreater(c["texture_over_limit"], 0)
        self.assertTrue(any(w["id"] == "cross-detail" for w in r["warnings"]))

    def test_prior_release_without_manifest_can_still_be_imported(self):
        Image.fromarray(self.rng.integers(0, 255, (100, 100), dtype="uint8")).save(
            self.a
        )
        data = self.audit(self.a)
        data["version"] = "0.5.0"
        legacy = self.root / "old"
        import shutil

        legacy.mkdir()
        for d in ("originals", "preview"):
            shutil.copytree(self.out / d, legacy / d)
        (legacy / "report.json").write_text(json.dumps(data), encoding="utf8")
        self.cli("catalog.py", "--db", self.root / "v1.sqlite", "add", legacy)
        self.cli("review.py", "verify", legacy, expected=1)
