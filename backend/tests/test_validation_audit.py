import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from ml.validation_audit import audit, suppress_neutral
from ml.data import write_rows, file_hash, fingerprint
from app.nlp.taxonomy import SIX_LABELS


class AuditTests(unittest.TestCase):
    def test_neutral_suppression_preserves_multiple_emotions_and_input(self):
        values = np.asarray([[0,1,0,1,0,1], [0,0,0,0,0,1], [0,0,0,0,0,0]], dtype=bool)
        before = values.copy()
        result = suppress_neutral(values, SIX_LABELS)
        self.assertEqual(result[0].tolist(), [False,True,False,True,False,False])
        self.assertTrue(result[1,-1])
        np.testing.assert_array_equal(values, before)

    def fixture(self, folder, split="validation"):
        rows = [{"text": f"Synthetic validation fixture {i}", "labels": [label]} for i,label in enumerate(SIX_LABELS)]
        data = folder / "validation.jsonl"; write_rows(data, rows)
        truth = np.eye(6, dtype=int)
        probabilities = truth * .8 + .1
        probabilities[5,2] = .9  # Anger false positive alongside Neutral.
        probabilities[4,4] = .1  # Disgust missed positive.
        cache = folder / "predictions.npz"
        np.savez_compressed(cache, probabilities=probabilities, truth=truth, labels=np.asarray(SIX_LABELS),
            text_hashes=np.asarray([fingerprint(row["text"]) for row in rows]),
            metadata=np.asarray(json.dumps({"dataset":"goemotions","split":split,"taxonomy":"workplace6",
                "checkpoint_sha256":"synthetic-checkpoint", "data_sha256":file_hash(data)})))
        return cache,data

    def test_audit_exports_blank_human_review_and_does_not_modify_data(self):
        import csv
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            cache,data = self.fixture(folder)
            original = data.read_bytes()
            result = audit(cache,data,folder / "audit")
            self.assertEqual(result["split"], "validation")
            self.assertEqual(result["predicted_neutral_emotion_conflicts"], 1)
            self.assertEqual(data.read_bytes(), original)
            with (folder / "audit/validation_review.csv").open(encoding="utf-8-sig") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(any(row["category"]=="disgust" and row["error_type"]=="false_negative" for row in rows))
            self.assertTrue(any(row["category"]=="anger" and row["error_type"]=="false_positive" for row in rows))
            self.assertTrue(all(row["reviewer_labels"]=="" for row in rows))
            self.assertIn("# Validation review only\n",(folder / "audit/review.md").read_text())
            with self.assertRaises(ValueError): audit(cache,data,folder / "audit")

    def test_test_cache_and_changed_text_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder)
            cache,data=self.fixture(folder, "test")
            with self.assertRaises(ValueError): audit(cache,data,folder / "bad-test")
            cache,data=self.fixture(folder)
            data.write_text(data.read_text()+"\n")
            with self.assertRaises(ValueError): audit(cache,data,folder / "bad-data")
