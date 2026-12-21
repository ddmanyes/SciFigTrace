"""Local regression controls for optional review. No downloaded scientific images."""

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

from benchmarks.evaluate import audit
from samples.flow import plots

# isort: split
import cross_review
import fcs_check
import flow_review

try:
    import flowio
except ImportError:
    flowio = None


class Flow(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.flow = Path(__file__).resolve().parents[1] / "samples/flow"

    def screen(self, name, mode="facs", expected=0, paths=None, **kwargs):
        out = self.root / name
        cfg = argparse.Namespace(
            inputs=paths or [self.flow],
            out=out,
            max_assets=20,
            blot=False,
            extract_only=False,
            cross_review=mode,
            **kwargs,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit.run(cfg), expected)
        return json.loads((out / "report.json").read_bytes())

    def test_evidence_and_controls(self):
        doc = self.screen("sample")
        self.assertEqual(doc["settings"]["cross_geometry"], "guarded")
        self.assertEqual(doc["coverage"]["review_hits"], 1)
        self.assertEqual(doc["coverage"]["review_pairs"], 3)
        (hit,) = doc["findings"]
        self.assertEqual(
            (hit["a"], hit["b"], hit["method"]), ("I001", "I002", "flow_windows")
        )
        self.assertGreaterEqual(hit["votes"], 6)
        self.assertTrue(hit["support"])
        for window in [hit, *hit["support"]]:
            for key, x, y in (("box_a", 33, 43), ("box_b", 108, 28)):
                a, b, c, d = window[key]
                self.assertTrue(x <= (a + c) / 2 < x + 40 and y <= (b + d) / 2 < y + 40)
        for file, text in [
            ("index.html", "支持區"),
            ("index.en.html", "Flow cytometry"),
        ]:
            page = (self.root / "sample" / file).read_text(encoding="utf-8")
            self.assertIn(text, page)
            self.assertIn("outline:2px dashed", page)
        self.assertNotIn("review_pairs", self.screen("legacy", None)["coverage"])

    def test_whole_refinement_and_identity(self):
        a, _b, _ = plots()
        # Isolate whole-image precedence from implementation-specific hash scores.
        with patch("match.compare", return_value=None) as compare:
            compare.side_effect = lambda *args: {
                "category": "similar",
                "orientation": "normal",
                "dhash_distance": 3,
                "phash_distance": 4,
            }
            d = self.screen("refine", paths=[self.flow / "A.png", self.flow / "B.png"])
        (h,) = d["findings"]
        self.assertEqual(h["kind"], "similar")
        self.assertEqual(h["local_evidence"]["method"], "flow_windows")
        self.assertEqual(
            (d["coverage"]["review_refined"], d["coverage"]["review_hits"]), (1, 0)
        )
        same = self.root / "same.png"
        Image.fromarray(a).save(same)
        d = self.screen("identity", paths=[self.flow / "A.png", same])
        self.assertIn(d["findings"][0]["kind"], ("identical_file", "identical_pixels"))
        self.assertEqual(d["coverage"]["review_pairs"], 0)

    def test_repeated_labels_and_gate(self):
        a, b, _ = plots()
        a, b = [cv.cvtColor(p, cv.COLOR_RGB2GRAY) for p in (a, b)]
        rng = np.random.default_rng(456)
        for g in (a, b):
            g[:] = 255
            g[tuple(rng.integers(15, 170, (2, 1600)))] = 125
            cv.line(g, (5, 180), (172, 6), 50, 1)
            cv.rectangle(g, (5, 5), (187, 187), 45)
            for y in (45, 120):
                cv.putText(g, "Q2 10.56%", (34, y), cv.FONT_HERSHEY_SIMPLEX, 0.45, 45)
        self.assertIsNone(flow_review.locate(a, b))
        self.assertIsNone(flow_review.locate(np.full_like(a, 255), b))

    def test_explicit_modes_and_budget(self):
        self.assertEqual(cross_review.tier(None, "strict", None), "strict")
        for args in (
            ("facs", "strict", None),
            ("facs", "guarded", "scatter"),
            ("other", None, None),
        ):
            with self.assertRaises(ValueError):
                cross_review.tier(*args)
        with patch.object(cross_review, "DEEP_LIMIT", 1):
            d = self.screen("budget", "facs-deep", expected=2, target_only=True)
        c = d["coverage"]
        self.assertEqual(
            (c["review_pairs"], c["review_over_limit"], c["scope"]), (1, 1, "limited")
        )
        self.assertEqual(c["against"]["D002"]["review"], 1)
        with patch.object(
            flow_review, "locate", side_effect=RuntimeError("failed plot")
        ):
            d = self.screen("bad", expected=2)
        self.assertEqual(d["coverage"]["review_failed"], 3)
        self.assertTrue(d["warnings"])

    def test_scale_maps_boxes_and_clips_to_preview(self):
        random = np.random.default_rng(712)
        a, b = [random.integers(85, 255, (120, 120), dtype=np.uint8) for _ in range(2)]
        b[42:90, 30:78] = cv.resize(
            a[30:70, 30:70], (48, 48), interpolation=cv.INTER_CUBIC
        )
        h = flow_review.locate(a, b, True)
        self.assertIsNotNone(h)
        self.assertEqual(h["scale"], 1.2)
        for key, x, y, width in (("box_a", 30, 30, 40), ("box_b", 30, 42, 48)):
            l, t, u, v = h[key]
            self.assertTrue(
                x <= (l + u) / 2 < x + width and y <= (t + v) / 2 < y + width
            )

    def test_tiny_and_weak(self):
        g = np.full((32, 32), 220, dtype=np.uint8)
        paths = []
        for i in range(2):
            g[i + 3, :] = 22
            path = self.root / f"tiny{i}.png"
            Image.fromarray(g).save(path)
            paths.append(path)
        with (
            patch("match.compare", return_value=None),
            patch("cross_texture.locate", return_value=None),
            patch("cross_geometry.Search.best", return_value=None),
        ):
            d = self.screen("tiny", paths=paths)
        self.assertEqual(d["coverage"]["review_ineligible"], 1)
        self.assertEqual(d["coverage"]["scope"], "limited")

    def test_normalized_field(self):
        rng = np.random.default_rng(230)
        a, b = [rng.integers(60, 220, (150, 150), dtype=np.uint8) for _ in range(2)]
        b[25:105, 40:120] = a[35:115, 35:115] // 2 + 45
        hit = cross_review.specialized({"gray": a}, {"gray": b}, "microscopy")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["focus"], "microscopy")


@unittest.skipIf(flowio is None, "optional flowio dependency")
class Events(unittest.TestCase):
    def test_payload_and_layout_are_distinct(self):
        with tempfile.TemporaryDirectory() as temp:

            def save(name, names, values):
                file = Path(temp) / (name + ".fcs")
                with file.open("wb") as f:
                    flowio.create_fcs(f, values, names, metadata_dict={"src": name})
                return file

            a = save("privatecode", ["private-A", "B"], [1.0, 2.0, 3.0, 4.0])
            b = save("different", ["B", "private-A"], [1.0, 2.0, 3.0, 4.0])
            c = save("last", ["private-A", "B"], [1.0, 2.0, 3.0, 5.0])
            r = fcs_check.compare(a, b, flowio)
            self.assertTrue(r["matching_data_bytes"])
            self.assertFalse(r["matching_storage_and_channel_names"])
            self.assertNotIn("private", json.dumps(r))
            self.assertEqual(r["left"]["events"], 2)
            self.assertFalse(fcs_check.compare(a, c, flowio)["matching_data_bytes"])
            c.write_bytes(c.read_bytes()[:-8])
            with self.assertRaises((ValueError, flowio.exceptions.FCSParsingError)):
                fcs_check.inspect_file(c, flowio)
