import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from app.nlp.taxonomy import ORIGINAL_LABELS, SIX_LABELS, SIX_GROUPS, EXCLUDED_LABELS, map_labels, artifact_labels
from ml.data import read_rows
from ml.prepare import main


class TaxonomyTests(unittest.TestCase):
    def test_mapping_covers_each_original_label_once(self):
        sources = [label for group in SIX_GROUPS.values() for label in group] + EXCLUDED_LABELS
        self.assertEqual(len(sources), len(set(sources)))
        self.assertEqual(set(sources), set(ORIGINAL_LABELS))

    def test_mixed_labels_are_retained_and_collapsed(self):
        self.assertEqual(map_labels(["joy", "love", "excitement", "fear", "surprise"], "workplace6"), ["joy", "fear"])
        self.assertEqual(map_labels(["sadness", "remorse"], "workplace6"), ["sadness"])

    def test_excluded_emotions_are_never_changed_to_neutral(self):
        self.assertEqual(map_labels(["surprise", "curiosity"], "workplace6"), [])
        self.assertEqual(map_labels(["neutral"], "workplace6"), ["neutral"])

    def test_original_model_metadata_remains_supported(self):
        self.assertEqual(artifact_labels({"labels": ORIGINAL_LABELS}), ORIGINAL_LABELS)
        self.assertEqual(artifact_labels({"taxonomy": "workplace6", "labels": SIX_LABELS}), SIX_LABELS)
        with self.assertRaises(ValueError):
            artifact_labels({"taxonomy": "workplace6", "labels": ORIGINAL_LABELS})

    def test_preparation_records_exclusions_and_preserves_splits(self):
        class Split(list):
            _fingerprint = "unit-test-only"
            features = {"labels": SimpleNamespace(feature=SimpleNamespace(names=ORIGINAL_LABELS))}
        def record(text, labels):
            return {"text": text, "labels": [ORIGINAL_LABELS.index(label) for label in labels]}
        dataset = {}
        for name in ["train", "validation", "test"]:
            dataset[name] = Split([record(name + " mixed text", ["joy", "fear", "surprise"]),
                                  record(name + " surprise only", ["surprise"]),
                                  record(name + " neutral text", ["neutral"]),
                                  record(" <p> </p> ", ["joy"]),
                                  record("Shared duplicate text", ["sadness"])])
        modules = {"datasets": SimpleNamespace(load_dataset=lambda *a, **k: dataset),
                   "huggingface_hub": SimpleNamespace(HfApi=lambda: SimpleNamespace(dataset_info=lambda *a, **k: SimpleNamespace(sha="test-revision")))}
        with tempfile.TemporaryDirectory() as folder:
            with patch.dict(sys.modules, modules), patch.object(sys, "argv", ["prepare", "goemotions", "--taxonomy", "workplace6", "--output", folder]):
                main()
            manifest = json.loads((Path(folder) / "manifest.json").read_text())
            self.assertEqual(manifest["counts"], {"test": 3, "validation": 2, "train": 2})
            self.assertEqual(manifest["excluded_no_target_label"], {name: 1 for name in dataset})
            self.assertEqual(manifest["removed_unreadable"], {name: 1 for name in dataset})
            self.assertEqual(manifest["dropped_duplicates"], {"test": 0, "validation": 1, "train": 1})
            rows = read_rows(Path(folder) / "train.jsonl", SIX_LABELS)
            self.assertEqual(rows[0]["labels"], ["joy", "fear"])
            with patch.object(sys, "argv", ["prepare", "goemotions", "--taxonomy", "workplace6", "--output", folder]):
                with self.assertRaises(ValueError):
                    main()

    def test_six_category_loader_rejects_unmapped_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.jsonl"
            path.write_text(json.dumps({"text": "Mixed", "labels": ["excitement"]}))
            with self.assertRaises(ValueError):
                read_rows(path, SIX_LABELS)
