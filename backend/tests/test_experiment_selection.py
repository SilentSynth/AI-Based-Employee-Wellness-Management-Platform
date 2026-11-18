import unittest
from ml.select_experiment import select_validation_run


def candidate(name, score, **changes):
    return {"name": name, "report": {"split": "validation", "dataset": "goemotions", "taxonomy": "workplace6",
            "label_count": 6, "threshold": 0.5, "model": "distilbert/distilbert-base-uncased", "data_sha256": "same-split",
            "macro_f1": score, **changes}}


class SelectionTests(unittest.TestCase):
    def test_selects_validation_score_and_keeps_ties_deterministic(self):
        result = select_validation_run([candidate("first", .65), candidate("second", .7), candidate("third", .7)])
        self.assertEqual(result["name"], "second")
        self.assertFalse(result["test_used_for_selection"])

    def test_rejects_test_scores_and_incomparable_data(self):
        for change in [{"threshold": .3}, {"split": "test"}, {"taxonomy": "goemotions28"}, {"label_count": 28}, {"model": "bert-base-uncased"}]:
            with self.assertRaises(ValueError):
                select_validation_run([candidate("bad", .9, **change)])
        with self.assertRaises(ValueError):
            select_validation_run([candidate("a", .5), candidate("b", .9, data_sha256="different-split")])

    def test_rejects_missing_invalid_and_duplicate_candidates(self):
        for items in [[], [candidate("a", float("nan"))], [candidate("a", 1.1)], [candidate("a", .5), candidate("a", .6)]]:
            with self.assertRaises(ValueError):
                select_validation_run(items)
