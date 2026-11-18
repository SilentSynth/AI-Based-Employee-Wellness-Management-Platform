import json
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from ml.metrics import multilabel_metrics
from ml.thresholds import fit_thresholds, fit_from_cache, load_cache, validate_pair, main


class ThresholdTests(unittest.TestCase):
    def setUp(self):
        self.truth = np.asarray([[1, 0], [1, 0], [0, 1], [0, 1], [0, 0], [0, 0]])
        self.probabilities = np.asarray([[.3, .1], [.35, .1], [.1, .3], [.1, .35], [.1, .1], [.1, .1]])

    def cache(self, path, split):
        np.savez_compressed(path, truth=self.truth, probabilities=self.probabilities,
                            labels=np.asarray(["joy", "fear"]),
                            text_hashes=np.asarray([f"{split}-{i}" for i in range(len(self.truth))]),
                            metadata=np.asarray(json.dumps({"dataset": "goemotions", "split": split,
                              "model": "unit-test-model", "checkpoint_sha256": "test-weights", "data_sha256": "test-data"})))

    def test_weighted_f1_matches_support_weighted_per_class_f1(self):
        metrics = multilabel_metrics([[1, 0], [1, 0], [0, 1]], [[.9, .1], [.8, .1], [.8, .1]], ["joy", "fear"])
        expected = sum(row["f1"] * row["support"] for row in metrics["per_class"].values()) / 3
        self.assertAlmostEqual(metrics["weighted_f1"], expected)
        self.assertNotEqual(metrics["weighted_f1"], metrics["macro_f1"])

    def test_validation_search_improves_known_underconfident_predictions(self):
        fitted = fit_thresholds(self.truth, self.probabilities, min_support=1)
        result = multilabel_metrics(self.truth, self.probabilities, ["joy", "fear"], fitted["global"])
        self.assertEqual(result["macro_f1"], 1)
        self.assertLess(fitted["global"], .5)
        self.assertTrue(all(t < .5 for t in fitted["per_label"]))

    def test_rare_labels_and_ties_retain_half(self):
        fitted = fit_thresholds(self.truth, self.probabilities)
        self.assertEqual(fitted["per_label"], [.5, .5])
        fitted = fit_thresholds(np.zeros((6, 2)), np.zeros((6, 2)))
        self.assertEqual(fitted["global"], .5)

    def test_invalid_threshold_candidates_are_rejected(self):
        with self.assertRaises(ValueError):
            fit_thresholds(self.truth, self.probabilities, grid=[0, 1])

    def test_test_data_cannot_be_used_to_tune(self):
        with self.assertRaisesRegex(ValueError, "validation"):
            fit_from_cache({"metadata": {"split": "test"}})

    def test_cache_rejects_incorrect_split(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cache.npz"; self.cache(path, "test")
            with self.assertRaisesRegex(ValueError, "validation"):
                load_cache(path, "validation")

    def test_checkpoint_mismatch_and_overlap_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            val_path, test_path = Path(folder) / "val.npz", Path(folder) / "test.npz"
            self.cache(val_path, "validation"); self.cache(test_path, "test")
            val, test = load_cache(val_path, "validation"), load_cache(test_path, "test")
            validate_pair(val, test)
            test["metadata"]["checkpoint_sha256"] = "different"
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                validate_pair(val, test)
            test["metadata"]["checkpoint_sha256"] = "test-weights"
            test["text_hashes"] = val["text_hashes"]
            with self.assertRaisesRegex(ValueError, "Leakage"):
                validate_pair(val, test)

    def test_end_to_end_threshold_reports(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); val, test, output = root / "val.npz", root / "test.npz", root / "reports"
            self.cache(val, "validation"); self.cache(test, "test")
            with patch.object(sys, "argv", ["thresholds", "--validation", str(val), "--test", str(test), "--output", str(output), "--no-plots"]):
                main()
            results = json.loads((output / "test_metrics.json").read_text())["results"]
            self.assertEqual(set(results), {"default_0.5", "global_tuned", "per_emotion_tuned"})
            self.assertEqual(results["global_tuned"]["macro_f1"], 1)
            self.assertTrue((output / "per_class_global_tuned.csv").exists())
            self.assertTrue((output / "errors_default_0.5.json").exists())


if __name__ == "__main__":
    unittest.main()
