"""Regression, bounds and controls for opt-in cross-panel review."""

import argparse
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2 as cv
import numpy as np
from PIL import Image

from benchmarks.evaluate import SCRIPTS, audit
from samples.geometry import build

# benchmarks.evaluate places the plugin scripts on sys.path.
# isort: split
import cross_focus
import cross_geometry

ROOT = SCRIPTS.parents[4]


class Geometry(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.sample = self.folder / "panels"
        build(self.sample)
        self.counter = 0

    def check_run(self, paths, mode="guarded", focus=None, rc=0, **kwargs):
        self.counter += 1
        out = self.folder / str(self.counter)
        config = {
            "inputs": paths,
            "max_assets": 80,
            "blot": False,
            "extract_only": False,
            "out": out,
            "cross_detail": True,
            "cross_geometry": mode,
            "cross_focus": focus,
        }
        with contextlib.redirect_stdout(io.StringIO()):
            result = audit.run(argparse.Namespace(**(config | kwargs)))
        self.assertEqual(result, rc)
        self.out = out
        return json.loads((out / "report.json").read_bytes())

    def test_shipped_sample_and_tiers(self):
        for name in "ABC":
            self.assertTrue(
                np.array_equal(
                    np.array(Image.open(self.sample / (name + ".png"))),
                    np.array(Image.open(ROOT / "samples/geometry" / (name + ".png"))),
                )
            )
        original = self.check_run([self.sample], None)
        self.assertEqual(original["findings"], [])
        self.assertNotIn("geometry_pairs", original["coverage"])
        for mode in cross_geometry.MODES:
            with self.subTest(mode=mode):
                data = self.check_run([self.sample], mode, cross_detail=False)
                self.assertTrue(data["settings"]["cross_detail"])
                c = data["coverage"]
                self.assertEqual((c["geometry_pairs"], c["geometry_hits"]), (3, 1))
                (hit,) = data["findings"]
                self.assertEqual(
                    (hit["a"], hit["b"], hit["method"]),
                    ("I001", "I002", "cross_geometry"),
                )
                self.assertTrue(
                    hit["mirror"] and hit["guarded"] and hit["interior"]["passed"]
                )
                l, t, r, b = hit["box_a"]
                self.assertTrue(44 < (l + r) / 2 < 201 and 2 < (t + b) / 2 < 32)
                self.assertIn(
                    "仿射對齊", (self.out / "index.html").read_text(encoding="utf8")
                )
                self.assertIn(
                    "Affine alignment",
                    (self.out / "index.en.html").read_text(encoding="utf8"),
                )

    def test_tier_logic(self):
        for guard, votes, allowed in (
            (False, True, {"explore"}),
            (True, False, {"explore", "guarded"}),
            (True, True, set(cross_geometry.MODES)),
        ):
            row = {"guarded": guard, "interior": {"passed": votes}}
            self.assertEqual(
                {m for m in cross_geometry.MODES if cross_geometry.accepts(row, m)},
                allowed,
            )

    def test_no_legacy_displacement(self):
        image = self.sample / "A.png"
        clone = self.folder / "copy.png"
        clone.write_bytes(image.read_bytes())
        old = self.check_run([self.sample, clone], None)
        upgraded = self.check_run([self.sample, clone])
        self.assertTrue(old["findings"])
        self.assertEqual(old["findings"], upgraded["findings"][: len(old["findings"])])
        self.assertEqual(upgraded["coverage"]["geometry_pairs"], 5)

    def test_limits_failures_and_target_scope(self):
        with patch.object(cross_geometry, "PAIR_LIMIT", 1):
            data = self.check_run([self.sample], rc=2, target_only=True)
            c = data["coverage"]
            self.assertEqual(
                (c["whole_pairs"], c["geometry_pairs"], c["geometry_over_limit"]),
                (2, 1, 1),
            )
            self.assertEqual(c["scope"], "limited")
        with patch.object(
            cross_geometry.Search, "best", side_effect=RuntimeError("geometry error")
        ):
            report = self.check_run([self.sample], rc=2)
            self.assertEqual(report["coverage"]["geometry_failed"], 3)
            self.assertTrue(report["warnings"])

    def test_flat_and_invalid(self):
        blank = self.folder / "flat.png"
        Image.new("L", (120, 100), 128).save(blank)
        data = self.check_run([self.sample / "A.png", blank])
        self.assertEqual(data["coverage"]["geometry_ineligible"], 1)
        self.assertEqual(data["coverage"]["scope"], "limited")
        for args in (
            {"extract_only": True},
            {"mode": None, "focus": "scatter"},
            {"mode": "unknown"},
        ):
            with self.assertRaises(ValueError):
                self.check_run([self.sample], **args)

    def test_blots_have_independently_shifted_bands(self):
        rng = np.random.default_rng(441)
        a = rng.normal(178, 9, (42, 220)).astype("uint8")
        for dx in (35, 100, 165):
            cv.ellipse(a, (dx, 19), (15, 4), 0, 0, 360, 68, -1)
        b = rng.normal(178, 9, a.shape).astype("uint8")
        b[:, 65:120] = a[:, 8:63]
        b[:, 133:188] = a[:, 73:128]
        inputs = []
        for i, z in enumerate((a, b)):
            inputs.append(self.folder / (str(i) + ".png"))
            Image.fromarray(z).save(inputs[-1])
        with (
            patch.object(cross_geometry.Search, "best", return_value=None),
            patch("cross_texture.locate", return_value=None),
        ):
            out = self.check_run(inputs, focus="blot", target_only=True)
        self.assertEqual(out["coverage"]["focus_hits"], 1)
        (hit,) = out["findings"]
        self.assertTrue(hit["additional_regions"])
        self.assertIn(
            "Experimental blot", (self.out / "index.en.html").read_text(encoding="utf8")
        )
        self.assertEqual(list(cross_focus.lanes(a, np.zeros_like(a))), [])
        import cross_review

        self.assertTrue(cross_review.specialized({"gray": a}, {"gray": b}, "blot"))
        self.assertIsNone(
            cross_review.specialized({"gray": a}, {"gray": np.zeros_like(a)}, "blot")
        )

    def test_repeated_axis_is_not_repeated_data(self):
        rng = np.random.default_rng(711)

        def dots():
            z = np.full((180, 180), 255, "uint8")
            z[15:170, 19:21] = 0
            z[140:142, :] = 0
            z[:, 78] = 0
            pts = rng.integers(22, 153, (1100, 2))
            z[tuple(pts.T)] = 0
            return z

        x, y = dots(), dots()
        self.assertTrue(list(cross_focus.windows(x, x.copy(), "scatter")))
        self.assertFalse(list(cross_focus.windows(x, y, "scatter")))

    def test_scale_bar_without_shared_field(self):
        rng = np.random.default_rng(995)
        a, b = rng.normal(135, 18, (2, 160, 175)).astype("uint8")
        for field in (a, b):
            field[140:144, 97:171] = 255
        self.assertFalse(list(cross_focus.windows(a, b, "microscopy")))
        self.assertTrue(list(cross_focus.windows(a, a.copy(), "microscopy")))

    def test_strict_checks_in_mirrored_frame_and_draws_in_original_frame(self):
        rng = np.random.default_rng(206)
        a, b = rng.integers(30, 220, (2, 82, 320), dtype="uint8")
        b[5:75, 205:305] = a[6:76, 14:114][:, ::-1]
        hit = cross_geometry.Search(
            [{"id": "A", "gray": a}, {"id": "B", "gray": b}]
        ).best("A", "B")
        self.assertTrue(hit["mirror"] and cross_geometry.accepts(hit, "strict"))
        self.assertGreater(hit["box_b"][0], 185)
        self.assertLess(hit["box_a"][2], 130)

    def test_paired_measure_does_not_pool_focus_hits(self):
        from benchmarks.geometry import run

        a, b = [(self.sample / (n + ".png")).read_bytes() for n in "AB"]
        for tier in cross_geometry.MODES:
            result = run(
                (
                    "synthetic",
                    "Blot/Gel",
                    "test",
                    a,
                    b,
                    [[[44, 2, 201, 32]], [[0, 0, 210, 34]]],
                ),
                tier,
            )
            self.assertEqual(
                (
                    result["v1"],
                    result[tier],
                    result[tier + "_localized"],
                    result["focus_hits"],
                ),
                (0, 1, 1, 0),
            )
