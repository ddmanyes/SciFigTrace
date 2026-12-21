"""Test from the public audit command and its saved report."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ENGINE = (
    Path(__file__).resolve().parents[1]
    / "plugins/figure-audit/skills/screen-figures/scripts/audit.py"
)


class Enhanced(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_screen(self, arr, *options, name="out"):
        file = self.root / "photo.png"
        Image.fromarray(arr).save(file)
        out = self.root / name
        p = subprocess.run(
            [sys.executable, "-B", str(ENGINE), *options, str(file), "--out", str(out)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(p.returncode, 0, p.stderr or p.stdout)
        return json.loads((out / "report.json").read_text(encoding="utf-8"))

    def test_small_repeat_in_grain(self):
        a = np.random.default_rng(7429).normal(134, 9, (250, 315)).astype("uint8")
        a[170:198, 201:229] = a[30:58, 50:78]
        self.assertFalse(
            self.run_screen(a, "--mode", "classic", name="prior")["findings"]
        )
        r = self.run_screen(a, "--mode", "enhanced")
        (hit,) = r["findings"]
        self.assertEqual(hit["kind"], "within")
        for box, (x, y) in zip(
            sorted([hit["box_a"], hit["box_b"]]), [(50, 30), (201, 170)]
        ):
            self.assertLess(abs((box[0] + box[2]) / 2 - x - 14), 14)
            self.assertLess(abs((box[1] + box[3]) / 2 - y - 14), 14)

    def test_small_exact_low_contrast_patch(self):
        a = np.random.default_rng(88).integers(90, 92, (210, 240), dtype="uint8")
        a[136:158, 148:170] = a[33:55, 32:54]
        r = self.run_screen(a, "--mode", "enhanced")
        self.assertEqual(len(r["findings"]), 1)
        self.assertEqual(r["findings"][0]["method"], "exact_texture")

    def test_ignore_uniform_or_repeating_grid(self):
        for i, x in enumerate(
            (
                np.full((100, 100), 121, dtype="uint8"),
                np.tile(np.eye(12, dtype="uint8") * 245, (12, 12)),
            )
        ):
            r = self.run_screen(x, "--mode", "enhanced", name=f"grid{i}")
            self.assertFalse(r["findings"])

    def test_optional_model_fails_closed_if_tampered(self):
        bad = self.root / "xfeat_backbone.onnx"
        bad.write_bytes(b"bad model")
        file = self.root / "one.png"
        Image.new("L", (80, 80)).save(file)
        p = subprocess.run(
            [
                sys.executable,
                "-B",
                str(ENGINE),
                str(file),
                "--out",
                str(self.root / "review"),
                "--xfeat-dir",
                str(self.root),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertIn("SHA-256", p.stderr)
        self.assertFalse((self.root / "review").exists())

    def test_strata_count_union_and_keep_boundary_in_next_bin(self):
        from benchmarks.evaluate import area_group

        self.assertEqual(area_group("[1,4];[2,3]", [10, 10]), "lt5")
        self.assertEqual(area_group("[1,4];[5,1]", [10, 10]), "5to20")
        self.assertEqual(area_group("[1,20]", [10, 10]), "ge20")

    def test_mouse_hint_preserves_findings_and_abstains_without_contrast(self):
        file = Path(__file__).resolve().parents[1] / "samples/mice.pdf"
        out = self.root / "example"
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(ENGINE),
                str(file),
                "--mouse",
                "--out",
                str(out),
            ],
            check=True,
            capture_output=True,
        )
        r = json.loads((out / "report.json").read_text(encoding="utf-8"))
        pairs = {(i["a"], i["b"]): i for i in r["findings"]}
        self.assertEqual(pairs["I001", "I002"]["mouse_hint"]["area"], "foreground")
        if ("I001", "I003") in pairs:
            self.assertEqual(pairs["I001", "I003"]["mouse_hint"]["area"], "background")
        blank = self.run_screen(np.full((160, 160), 128, dtype="uint8"), "--mouse")
        self.assertEqual(blank["assets"][0]["mouse_region"], "unknown")

    def test_blot_band_pair_requires_texture_beyond_shape(self):
        y, x = np.mgrid[-10:11, -30:31]
        band = 130 * np.exp(-((x / 16) ** 4) - (y / 4) ** 2)
        rng = np.random.default_rng(690)
        arr = rng.normal(190, 4, (110, 230))
        arr[40:61, 25:86] -= band
        arr[40:61, 133:194] -= band
        g = arr.astype("uint8")
        control = self.run_screen(g, "--blot", name="negative")
        self.assertNotIn("band", [k["kind"] for k in control["findings"]])
        g[40:61, 133:194] = g[40:61, 25:86]
        positive = self.run_screen(g, "--blot")
        (match,) = [f for f in positive["findings"] if f["kind"] == "band"]
        self.assertAlmostEqual(match["correlation"], 1, places=3)
        self.assertNotEqual(match["box_a"], match["box_b"])

    def test_index_reuse_and_corruption_recovery(self):
        cache = self.root / "features"
        data = np.random.default_rng(315).integers(0, 256, (160, 180), dtype="uint8")
        first = self.run_screen(data, "--index-dir", str(cache), name="first")
        self.assertEqual(first["coverage"]["index_hits"], 0)
        again = self.run_screen(data, "--index-dir", str(cache), name="again")
        self.assertEqual(again["coverage"]["index_hits"], 1)
        self.assertEqual(first["findings"], again["findings"])
        changed = self.run_screen(
            255 - data, "--index-dir", str(cache), name="modified"
        )
        self.assertEqual(changed["coverage"]["index_hits"], 0)
        for file in cache.glob("*.features"):
            self.assertNotIn(b"photo.png", file.read_bytes())
            file.write_bytes(b"truncated")
        repaired = self.run_screen(data, "--index-dir", str(cache), name="repaired")
        self.assertEqual(repaired["coverage"]["index_hits"], 0)
        self.assertEqual(repaired["coverage"]["index_rebuilt"], 1)
        self.assertEqual(first["findings"], repaired["findings"])

    def test_rotated_small_repeat_original_coordinates(self):
        a = np.random.default_rng(42).integers(100, 132, (180, 270), dtype="uint8")
        a[118:146, 146:174] = np.rot90(a[31:59, 60:88], 1)
        r = self.run_screen(a, "--mode", "enhanced")
        (hit,) = r["findings"]
        self.assertEqual(hit["kind"], "within")
        self.assertFalse(hit["mirror"])
        x, y, right, bottom = hit["box_a"]
        q = np.array(hit["matrix_preview_a_to_b"]) @ [
            (x + right - 1) / 2,
            (y + bottom - 1) / 2,
            1,
        ]
        u, v, x2, y2 = hit["box_b"]
        np.testing.assert_allclose(q, [(u + x2 - 1) / 2, (v + y2 - 1) / 2], atol=0.01)
        self.assertTrue(
            (60 <= x < 88 and 146 <= u < 174) or (60 <= u < 88 and 146 <= x < 174)
        )

    def test_strict_fpr_gate_and_no_cross_split_leakage(self):
        from benchmarks.compare_runs import check, passes

        self.assertFalse(
            passes({"tp": 124, "positives": 200, "fp": 6, "negatives": 200})
        )
        self.assertTrue(
            passes({"tp": 120, "positives": 200, "fp": 5, "negatives": 200})
        )
        demo = [{"case_id": "10", "sha256": "a", "positive": True, "detected": True}]
        with self.assertRaises(ValueError):
            check(demo, demo, demo)
        with self.assertRaises(ValueError):
            check([], demo, [{**demo[0], "positive": False}])

    def test_all_quarter_turn_and_reflection_coordinates(self):
        sys.path.insert(0, str(ENGINE.parent))
        import patches

        gray = np.arange(7 * 13).reshape(7, 13)
        for code in range(8):
            rotated = patches.orient(gray, code)
            matrix, off = patches.transform(gray.shape, code)
            for y, x in ((0, 0), (4, 11), (6, 12)):
                u, v = matrix @ [x, y] + off
                self.assertEqual(rotated[v, u], gray[y, x])

    def test_rendered_rotation_describes_orientation(self):
        a = np.random.default_rng(42).integers(100, 132, (180, 270), dtype="uint8")
        a[118:146, 146:174] = np.rot90(a[31:59, 60:88], 1)
        self.run_screen(a, "--mode", "enhanced")
        self.assertIn(
            "旋轉", (self.root / "out/index.html").read_text(encoding="utf-8")
        )

    def test_enhanced_opt_in_and_warning(self):
        a = np.random.default_rng(7429).normal(134, 9, (250, 315)).astype("uint8")
        a[170:198, 201:229] = a[30:58, 50:78]
        default = self.run_screen(a, name="classic")
        self.assertEqual(default["settings"]["mode"], "classic")
        r = self.run_screen(a, "--mode", "enhanced")
        self.assertIn(
            "相似圓點", (self.root / "out/index.html").read_text(encoding="utf-8")
        )
        self.assertEqual(r["settings"]["mode"], "enhanced")
        self.assertEqual(len(r["findings"]), 1)
        self.assertIsNone(r["settings"]["xfeat"])
