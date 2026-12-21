"""Contracts for the optional last pass on unresolved image pairs."""

import unittest
from unittest.mock import Mock, patch

import numpy as np

from benchmarks.western_stress import located, synthetic

# isort: split
import cross_review as review
import western_extra


class DeepReview(unittest.TestCase):
    def setUp(self):
        self.c = {}
        self.warn = Mock()
        self.a, self.b, self.d = [
            dict(id=k, gray=np.zeros((30, 100), np.uint8), source=k) for k in "ABD"
        ]
        self.hit = dict(box_a=[21, 2, 38, 16], box_b=[1, 2, 18, 16])
        self.results = []

    def queue(self, mode):
        return review.Queue(mode, self.c, self.warn)

    def test_reverse_restores_affine_and_support_without_changing_input(self):
        # x_A = 2*x_B+6 and y_A = -2*y_B+20
        hit = dict(
            self.hit,
            a="B",
            b="A",
            support=[self.hit],
            matrix_preview_a_to_b=[[2, 0, 6], [0, -2, 20]],
        )
        out = review.original_order(hit)
        self.assertNotIn("a", out)
        self.assertNotIn("b", out)
        self.assertEqual(out["search_order"], "b_to_a")
        for item in (out, *out["support"]):
            self.assertEqual(item["box_a"], self.hit["box_b"])
            self.assertEqual(item["box_b"], self.hit["box_a"])
        np.testing.assert_allclose(
            out["matrix_preview_a_to_b"], [[0.5, 0, -3], [0, -0.5, 10]]
        )
        self.assertEqual(hit["support"][0]["box_a"], [21, 2, 38, 16])
        hit["matrix_preview_a_to_b"] = [[1, 2, 3], [2, 4, 5]]
        with self.assertRaises(ValueError):
            review.original_order(hit)

    def test_prioritize_all_forward_results_and_skip_whole(self):
        q = self.queue("general-deep")
        q.add(self.a, self.b)
        q.add(self.a, self.d)
        q.add(self.b, self.d, whole={"kind": "similar"})
        local = Mock(return_value=dict(self.hit, a="B", b="A"))
        counts = {"B": {}, "D": {}}
        with patch.object(review, "geometry", side_effect=[None, self.hit]):
            q.finish(None, counts, self.results.append, local)
        local.assert_called_once_with(self.b, self.a)
        forward, reverse = self.results
        self.assertNotIn("search_order", forward)
        self.assertEqual((forward["b"], reverse["a"], reverse["b"]), ("D", "A", "B"))
        self.assertEqual(reverse["box_a"], self.hit["box_b"])
        self.assertEqual(counts, {"B": {"review": 1}, "D": {"review": 1}})
        self.assertEqual(self.c["review_hits"], 2)
        self.assertEqual(self.c["review_reverse_pairs"], 1)
        self.assertEqual(self.c["review_reverse_hits"], 1)
        self.assertNotIn("review_lane_pairs", self.c)

    def test_no_deep_checks_in_legacy_modes(self):
        for mode in ("general", "western"):
            q = self.queue(mode)
            q.add(self.a, self.b)
            with (
                patch.object(review, "geometry", return_value=None),
                patch.object(review, "reverse_search") as reverse,
                patch.object(western_extra, "locate") as lane,
            ):
                q.finish(None, {}, self.results.append)
                reverse.assert_not_called()
                lane.assert_not_called()
            self.assertNotIn("review_reverse_pairs", self.c)

    def test_pair_failures_visible_and_budget_shared(self):
        q = self.queue("western-deep")
        for _ in range(129):
            q.add(self.a, self.b)
        self.assertEqual(self.c["review_over_limit"], 1)
        self.assertEqual(len(q.tasks), 128)
        with (
            patch.object(review, "geometry", return_value=None),
            patch.object(review.western, "locate", return_value=None),
            patch.object(
                western_extra,
                "locate",
                side_effect=[ValueError("lane"), (None, True)]
                + [(self.hit, False)] * 126,
            ),
            patch.object(
                review, "reverse_search", side_effect=[ValueError("reverse"), self.hit]
            ),
        ):
            q.finish(None, {}, self.results.append)
        self.assertEqual(len(self.results), 127)
        self.assertEqual(self.c["review_reverse_pairs"], 2)
        self.assertEqual(self.c["review_lane_hits"], 126)
        self.assertEqual(self.c["review_reverse_hits"], 1)
        self.assertEqual(self.c["review_lane_failed"], 1)
        self.assertEqual(self.c["review_reverse_failed"], 1)
        self.assertEqual(self.c["review_lane_rejected"], 1)
        self.assertEqual(self.warn.call_count, 3)

    def test_rulers_excluded_and_components_with_independent_background(self):
        _, a, b, _ = list(synthetic(17))[1]
        self.assertEqual(western_extra.locate(a, b), (None, True))
        _, a, b, truth = list(synthetic(29))[-1]
        hit, rejected = western_extra.locate(a, b)
        self.assertFalse(rejected)
        self.assertTrue(located(hit, truth))
        self.assertEqual(hit["lane_proposal"], "component")
        self.assertEqual(western_extra.locate(a[:12], b), (None, False))

    def test_profile_candidates_deduplicate_and_limit(self):
        boxes = [(1, [i, 2, i + 15, 15]) for i in range(30)]
        with patch.object(western_extra, "profiles", return_value=boxes):
            extra = western_extra.candidates(None, boxes[:1], [], "profile")
        self.assertEqual(extra, boxes[2:22:2])
