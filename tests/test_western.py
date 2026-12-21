"""Regression and coverage tests for the two Western blot matchers."""

import unittest
from unittest.mock import patch

import numpy as np

from benchmarks.western_stress import synthetic
from samples.western_blot import panels

# isort: split
import cross_review
import western


class Western(unittest.TestCase):
    def test_insufficient_size_and_uniform_strips(self):
        for shape in [(17, 130), (30, 31), (18, 32), (24, 160)]:
            blank = np.full(shape, 120, np.uint8)
            self.assertIsNone(western.locate(blank, blank))
        self.assertEqual(
            list(western.ranges(np.array([1, 1, 0, 0, 1]))), [(0, 2), (4, 5)]
        )

    def test_independent_texture_and_repeated_rules(self):
        for name, a, b, truth in synthetic(0):
            if truth is None:
                with self.subTest(name=name):
                    self.assertIsNone(western.locate(a, b))

    def test_vertical_flips_map_to_original_pixels(self):
        imgs = panels()
        a, b = imgs["scaled/A"], imgs["scaled/B"]
        for direction, other in (("flip_y", b[::-1]), ("rotate_180", b[::-1, ::-1])):
            with self.subTest(direction=direction):
                h = western.locate(a, other.copy())
                self.assertEqual(h["method"], "western_windows")
                self.assertEqual(h["orientation"], direction)
                for p in (h, *h["support"]):
                    x, y, u, v = p["box_b"]
                    cx = (x + u) / 2
                    if direction == "rotate_180":
                        cx = b.shape[1] - cx
                    self.assertTrue(150 <= cx < 195 or 210 <= cx < 255)
                    self.assertTrue(10 <= len(b) - (y + v) / 2 < 35)

    def test_support_requires_two_regions_at_one_scale_and_direction(self):
        a = dict(box_a=[0, 0, 26, 14], box_b=[30, 3, 56, 17], scale=1.0, direction=1)
        b = dict(a, box_a=[30, 0, 56, 14], box_b=[0, 3, 26, 17])
        self.assertTrue(western.consistent(a, b))
        self.assertFalse(western.consistent(a, a))
        self.assertFalse(western.consistent(a, dict(b, scale=1.1)))
        self.assertFalse(western.consistent(a, dict(b, direction=0)))
        self.assertFalse(western.consistent(a, dict(b, box_b=[0, 8, 26, 22])))

    def test_general_winner_and_whole_alert_are_preserved(self):
        coverage, records = {}, []
        queue = cross_review.Queue("western", coverage, self.fail)
        a, b = [dict(id=i, gray=np.zeros((30, 70), np.uint8)) for i in "ab"]
        queue.add(a, b, whole={"kind": "similar"})
        queue.add(a, b)
        with (
            patch.object(
                cross_review, "geometry", return_value={"method": "cross_geometry"}
            ),
            patch.object(western, "locate") as locate,
        ):
            queue.finish(None, None, records.append)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["method"], "cross_geometry")
        self.assertEqual(coverage["review_western_pairs"], 0)
        locate.assert_not_called()

    def test_size_budget_and_failure_counters(self):
        coverage, warnings = {}, []
        with patch.object(cross_review, "LIMIT", 2):
            queue = cross_review.Queue(
                "western", coverage, lambda *args: warnings.append(args)
            )
        a, b = [dict(id=i, gray=np.zeros((30, 70), np.uint8)) for i in "ab"]
        queue.add(dict(a, gray=np.zeros((17, 70), np.uint8)), b)
        queue.add(a, b)
        queue.add(a, b)
        with (
            patch.object(cross_review, "geometry", return_value=None),
            patch.object(western, "locate", side_effect=RuntimeError("bad input")),
        ):
            queue.finish(None, None, self.fail)
        self.assertEqual(coverage["review_western_ineligible"], 1)
        self.assertEqual(coverage["review_western_hits"], 0)
        self.assertEqual(coverage["review_over_limit"], 1)
        self.assertEqual(coverage["review_failed"], 1)
        self.assertEqual(len(warnings), 2)
