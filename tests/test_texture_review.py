"""Incremental review, coverage failures and independent review packets."""

import argparse
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2 as cv
import numpy as np

from benchmarks import blind_review
from benchmarks.evaluate import audit
import cross_review as review
import multiscale
import western_texture as texture

SAMPLES = Path(__file__).resolve().parents[1] / "samples/western-blot"


class TextureReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_insufficient_is_separate(self):
        out = self.root / "out"
        cfg = argparse.Namespace(
            inputs=[SAMPLES / "insufficient"],
            out=out,
            max_assets=3,
            blot=False,
            extract_only=False,
            cross_review="western-texture",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(audit.run(cfg), 0)
        data = json.loads((out / "report.json").read_bytes())
        self.assertEqual(data["findings"], [])
        self.assertEqual(data["coverage"]["review_hits"], 0)
        self.assertEqual(data["coverage"]["review_extra_candidates"], 1)
        (item,) = data["review_candidates"]
        self.assertEqual(
            (item["a"], item["b"], item["reason"]),
            ("I001", "I002", "insufficient_texture"),
        )
        for page, text in (
            ("index.html", "未列入警示"),
            ("index.en.html", "excluded from findings"),
        ):
            html = (out / page).read_text(encoding="utf8")
            self.assertIn(text, html)
            self.assertIn('id="C001"', html)
            self.assertNotIn('id="F001"', html)
        with (out / "review.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(list(csv.DictReader(f)), [])

    def test_thresholds_and_support(self):
        valid = dict(flat=0.25, sd=0.5, count=150)
        for k, below in (("flat", 0.249), ("sd", 0.499), ("count", 149)):
            invalid = dict(valid, **{k: below})
            self.assertFalse(texture.enough([invalid]))
            self.assertTrue(texture.enough([invalid, valid]))

    def test_anisotropic_patches_restore_order(self):
        rng = np.random.default_rng(781)
        a = rng.integers(10, 225, (52, 186), dtype="uint8")
        b = cv.resize(a, (242, 47), interpolation=cv.INTER_CUBIC)
        h, c = texture.locate(a, b)
        self.assertIsNone(c)
        self.assertEqual(h["method"], "western_patches")
        reverse, _ = texture.locate(b, a)
        self.assertEqual(reverse["search_order"], "b_to_a")
        self.assertEqual(len(h["texture_checks"]), 2)
        for q, t in zip(
            [h, *h["support"]], [reverse, *reverse["support"]], strict=True
        ):
            self.assertEqual(q["box_a"], t["box_b"])
            self.assertEqual(q["box_b"], t["box_a"])
            self.assertGreater(q["scale"][0], q["scale"][1])

    def test_previous_results_and_limits(self):
        c, warn, rows = {}, Mock(), []
        q = review.Queue("western-texture", c, warn)
        a = dict(id="A", gray=np.zeros((35, 111), np.uint8))
        for i in range(19):
            q.add(a, dict(a, id=str(i)))
        first = dict(kind="region", method="cross_geometry")
        with (
            patch.object(review, "geometry", side_effect=[first] + [None] * 18),
            patch.object(review.western, "locate", return_value=None),
            patch.object(review.western_extra, "locate", return_value=(None, False)),
            patch.object(review, "reverse_search", return_value=None),
            patch.object(
                texture, "locate", side_effect=[ValueError("bad")] + [(None, None)] * 15
            ) as called,
        ):
            q.finish(None, None, rows.append)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["b"], "0")
        self.assertEqual(c["review_hits"], 1)
        self.assertEqual(called.call_count, 16)
        self.assertEqual(c["review_extra_failed"], 1)
        self.assertEqual(c["review_extra_over_limit"], 2)
        self.assertEqual(warn.call_count, 3)

    def test_field_mask_and_field_mirror(self):
        rng = np.random.default_rng(781)
        a = rng.integers(90, 160, (85, 92), dtype="uint8")
        hit, excluded = multiscale.locate(a, a[:, ::-1])
        self.assertFalse(excluded)
        self.assertEqual(hit["orientation"], "flip_x")
        self.assertFalse(multiscale.eligible(a[:14], a))
        line = np.full((40, 40), 200, np.uint8)
        line[19:21, :] = 5
        self.assertTrue(multiscale.ink(line)[20].all())
        x = multiscale.contrast(line)
        self.assertLess(multiscale.unmarked(line, line, x, x)["unmasked_score"], 0.7)

    def test_flow_scaled_votes_and_whole_image(self):
        rng = np.random.default_rng(312)
        a = np.where(rng.uniform(size=(80, 78)) < 0.16, 110, 255).astype("uint8")
        b = cv.resize(a, None, fx=1.05, fy=1.05, interpolation=cv.INTER_CUBIC)
        h = multiscale.tryflow(a, b)
        self.assertEqual(h["window"], 12)
        self.assertTrue(h["support"])
        self.assertLessEqual(h["score"], 1.001)
        self.assertGreaterEqual(h["votes"], 6)
        c = {}
        q = review.Queue("facs-multiscale", c, Mock())
        whole = dict(kind="similar")
        q.add(dict(id="A", gray=a), dict(id="B", gray=b), whole=whole)
        with patch.object(review.flow_review, "locate", return_value=None):
            q.finish(None, None, self.fail)
        self.assertEqual(c["review_extra_pairs"], 0)
        self.assertEqual(whole, {"kind": "similar"})

    def test_blind_packets_and_group_guards(self):
        m = self.root / "manifest.json"
        out = self.root / "out"
        base = dict(
            a=str(SAMPLES / "texture/A.png"),
            b=str(SAMPLES / "texture/B.png"),
            paper_a="p",
            paper_b="q",
            source_a="x",
            source_b="y",
            split="development",
        )
        test = dict(
            a=str(SAMPLES / "insufficient/A.png"),
            b=str(SAMPLES / "insufficient/B.png"),
            paper_a="r",
            paper_b="s",
            source_a="z",
            source_b="w",
            split="heldout",
        )
        for key in ("paper_b", "source_b", "b"):
            m.write_text(
                json.dumps([base, dict(test, **{key: base[key]})]), encoding="utf8"
            )
            with self.assertRaisesRegex(ValueError, "Shared"):
                blind_review.prepare(m, out)
        m.write_text(json.dumps([base, test]), encoding="utf8")
        blind_review.prepare(m, out)
        with self.assertRaises(ValueError):
            blind_review.compare(out)
        for name, decision in (("first", "overlap"), ("second", "uncertain")):
            folder = out / name
            self.assertEqual(len(list(folder.glob("*.png"))), 2)
            sheet = folder / "decisions.csv"
            sheet.write_text(
                sheet.read_text(encoding="utf8").replace(
                    ",,", "," + decision + ",check"
                ),
                encoding="utf8",
            )
        self.assertEqual(len(blind_review.compare(out)["needs_adjudication"]), 1)
