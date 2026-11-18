import csv
import json
import tempfile
import unittest
from pathlib import Path
from ml.training_review import export_review, apply_review, parse_labels
from ml.data import write_rows


class ReviewTests(unittest.TestCase):
    def setup_data(self, root):
        root.mkdir()
        for split in ["train","validation","test"]:
            write_rows(root/f"{split}.jsonl", [{"text":f"{split} criticism damn", "labels":["anger"]},
                {"text":f"{split} disgust", "labels":["disgust"]}, {"text":f"{split} worried and sad", "labels":["fear","sadness"]}])
        (root/"manifest.json").write_text(json.dumps({"taxonomy":"workplace6"}))

    def fill(self, path, labels="neutral"):
        with path.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
        for row in rows:row["reviewer_labels"]=labels
        with path.open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=rows[0].keys());writer.writeheader();writer.writerows(rows)

    def test_blind_reviews_and_consensus_leave_holdouts_identical(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);data=folder/"data";review=folder/"review"
            self.setup_data(data);export_review(data,review,1)
            with (review/"reviewer_a.csv").open(encoding="utf-8-sig") as f:
                row=next(csv.DictReader(f));self.assertNotIn("expected",row);self.assertEqual(row["reviewer_labels"],"")
            for name in ["reviewer_a.csv","reviewer_b.csv"]:self.fill(review/name,"sadness|fear")
            before={name:(data/f"{name}.jsonl").read_bytes() for name in ["validation","test"]}
            result=apply_review(data,review,folder/"new","reviewer1","reviewer2")
            self.assertGreater(result["changed_rows"],0)
            for name,value in before.items():self.assertEqual((folder/f"new/{name}.jsonl").read_bytes(),value)
            self.assertTrue(all(change["after"]==["sadness","fear"] for change in result["changes"]))

    def test_unreviewed_and_disagreeing_labels_do_not_trigger_training(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);data=folder/"data";review=folder/"review";self.setup_data(data);export_review(data,review,1)
            with self.assertRaises(ValueError):apply_review(data,review,folder/"new","a","b")
            self.fill(review/"reviewer_a.csv","joy");self.fill(review/"reviewer_b.csv","anger")
            with self.assertRaises(ValueError):apply_review(data,review,folder/"new","a","b")

    def test_changed_source_and_same_reviewer_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);data=folder/"data";review=folder/"review";self.setup_data(data);export_review(data,review,1)
            with self.assertRaises(ValueError):apply_review(data,review,folder/"new","A","a")
            (data/"validation.jsonl").write_text((data/"validation.jsonl").read_text()+"\n")
            with self.assertRaises(ValueError):apply_review(data,review,folder/"new","a","b")

    def test_label_parser_preserves_multilabel_and_uncertainty(self):
        self.assertEqual(parse_labels("Fear|Sadness"),["sadness","fear"])
        self.assertIsNone(parse_labels("unsure"))
        with self.assertRaises(ValueError):parse_labels("stress")
