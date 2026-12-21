import unittest

from benchmarks import corpus


class Corpus(unittest.TestCase):
    def test_balanced_sample_independent_of_input_order(self):
        rows = [
            {"case_id": str(i), "annotation": "authentic" if i % 2 else "[1, 2]"}
            for i in range(100001, 100010)
        ]
        a = corpus.select(rows, 2)
        self.assertEqual(a, corpus.select(rows[::-1], 2))
        self.assertEqual(len(a), 4)
        self.assertEqual(sum(row["annotation"] == "authentic" for row in a), 2)
        with self.assertRaises(ValueError):
            corpus.select(rows, 5)
        with self.assertRaises(ValueError):
            corpus.select(rows + [rows[0]], 2)

    def test_corrupt_or_missing_cache_never_becomes_a_negative(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.manifest.tsv"
            with self.assertRaises(FileNotFoundError):
                corpus.prepare(path.parent)
            path.write_bytes(b"unexpected")
            with self.assertRaises(ValueError):
                corpus.prepare(path.parent)


class Scoring(unittest.TestCase):
    def test_fpr_and_fnr_keep_unmatchable_images_in_denominator(self):
        from benchmarks.evaluate import summarize

        cases = [
            {"positive": True, "detected": True, "eligible": True, "localized": True},
            {
                "positive": True,
                "detected": False,
                "eligible": False,
                "localized": False,
            },
            {"positive": False, "detected": True, "eligible": True, "localized": False},
            {
                "positive": False,
                "detected": False,
                "eligible": False,
                "localized": False,
            },
            {
                "positive": False,
                "detected": False,
                "eligible": True,
                "localized": False,
            },
        ]
        out = summarize(cases)
        self.assertEqual([out[k] for k in ("tp", "fn", "fp", "tn")], [1, 1, 1, 2])
        self.assertAlmostEqual(out["fpr"], 1 / 3)
        self.assertEqual(out["fnr"], 0.5)
        self.assertEqual(out["eligible"], 3)
        self.assertEqual(out["localized"], 1)
        self.assertIsNone(summarize(cases[1:2])["fpr"])
        self.assertIsNone(summarize(cases[1:2])["precision"])

    def test_boxes_must_hit_the_same_instance_in_column_major_original(self):
        from benchmarks.evaluate import overlaps

        # 4 rows, 8 columns. Half-size preview. Top-left and lower-right
        # quadrants of opposite corners are each covered by a 2 x 2 square.
        event = "[1,2,5,2,27,2,31,2]"
        boxes = [[0, 0, 1, 1], [3, 1, 4, 2]]
        self.assertEqual(overlaps(event, [4, 8], [4, 2], boxes), 1)
        self.assertEqual(overlaps("[1,2,5,2];[27,2,31,2]", [4, 8], [4, 2], boxes), 0)
        self.assertEqual(overlaps("[1,2,5,2,27,1]", [4, 8], [4, 2], boxes), 0.25)
        with self.assertRaises(ValueError):
            overlaps("[0,9]", [4, 8], [4, 2], boxes)

    def test_screen_one_file_and_score_tag_against_known_annotation(self):
        import tempfile
        from pathlib import Path

        from fixtures import fixture

        from benchmarks.evaluate import score

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fixture(root)
            item = {"case_id": "demo", "shape": "[350, 430]", "annotation": "[1, 2]"}
            case = score(root / "within.png", item)
            self.assertTrue(case["detected"])
            self.assertFalse(case["localized"])
            self.assertEqual(case["category"], "tp")
            item["annotation"] = "authentic"
            self.assertEqual(score(root / "independent.png", item)["category"], "tn")
            with self.assertRaises(ValueError):
                score(root / "missing.png", item)


class HeldOut(unittest.TestCase):
    def test_disjoint_sampling_is_stratified_and_reproducible(self):
        rows = [
            {"case_id": str(i), "annotation": "authentic" if i % 2 else "[1, 2]"}
            for i in range(100001, 100011)
        ]
        self.assertEqual(
            corpus.select(rows[::-1], 2, offset=3), corpus.select(rows, 5)[6:]
        )
        with self.assertRaises(ValueError):
            corpus.select(rows, 1, offset=-1)
        with self.assertRaises(ValueError):
            corpus.select(rows, 2, offset=4)
