"""Run once per architecture. Test and ISEAR data are never used for model selection."""
import argparse
import json
import platform
from pathlib import Path
import numpy as np
import torch
import transformers
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments, set_seed
from app.nlp.taxonomy import TAXONOMIES
from app.nlp.preprocessor import preprocessor
from ml.data import read_rows, assert_disjoint, file_hash, fingerprint
from ml.metrics import multilabel_metrics


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--architecture", choices=["bert", "distilbert"], required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--taxonomy", choices=list(TAXONOMIES), default="goemotions28")
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--revision", default="main", help="Pin the base-model commit for repeat runs")
    args = p.parse_args()
    LABELS = TAXONOMIES[args.taxonomy]
    set_seed(args.seed)
    root, out = Path(args.data), Path(args.output)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8")) if (root / "manifest.json").exists() else {}
    if manifest.get("taxonomy", "goemotions28") != args.taxonomy:
        raise ValueError("Prepared data taxonomy differs from --taxonomy")
    if (out / "milestone2.json").exists():
        raise ValueError("Use a new model output folder to preserve existing trained models")
    splits = {name: read_rows(root / f"{name}.jsonl", LABELS) for name in ["train", "validation", "test"]}
    assert_disjoint(splits)
    base = "google-bert/bert-base-uncased" if args.architecture == "bert" else "distilbert/distilbert-base-uncased"
    tokenizer = AutoTokenizer.from_pretrained(base, revision=args.revision)
    def encode(batch):
        encoded = tokenizer([preprocessor.clean_text(text) for text in batch["text"]], truncation=True, padding="max_length", max_length=128)
        encoded["labels"] = [[float(label in values) for label in LABELS] for values in batch["labels"]]
        return encoded
    datasets = {name: Dataset.from_list(rows).map(encode, batched=True, remove_columns=["text"])
                for name, rows in splits.items() if name != "test"}
    model = AutoModelForSequenceClassification.from_pretrained(
        base, revision=args.revision, num_labels=len(LABELS), problem_type="multi_label_classification",
        id2label=dict(enumerate(LABELS)), label2id={label: i for i, label in enumerate(LABELS)})
    def metrics(pred):
        probs = torch.sigmoid(torch.tensor(pred.predictions)).numpy()
        result = multilabel_metrics(pred.label_ids, probs, LABELS)
        return {key: value for key, value in result.items() if key != "per_class"}
    trainer = Trainer(model=model, processing_class=tokenizer,
                      args=TrainingArguments(output_dir=str(out / "checkpoints"), num_train_epochs=args.epochs,
                           per_device_train_batch_size=args.batch_size, per_device_eval_batch_size=args.batch_size,
                           learning_rate=2e-5, weight_decay=0.01, eval_strategy="epoch", save_strategy="epoch",
                           load_best_model_at_end=True, metric_for_best_model="macro_f1", save_total_limit=1,
                           seed=args.seed, data_seed=args.seed, report_to="none"),
                      train_dataset=datasets["train"], eval_dataset=datasets["validation"], compute_metrics=metrics)
    trainer.train()
    trainer.save_model(str(out))
    tokenizer.save_pretrained(out)
    metadata = {"base_model": base, "base_revision": getattr(model.config, "_commit_hash", args.revision),
                "labels": LABELS, "taxonomy": args.taxonomy, "threshold": 0.5, "max_length": 128, "seed": args.seed,
                "epochs": args.epochs, "batch_size": args.batch_size, "learning_rate": 2e-5,
                "preprocessing": "TextPreprocessor.clean_text: NFKC, HTML/control removal, whitespace normalization",
                "data_hashes": {name: file_hash(root / f"{name}.jsonl") for name in splits},
                "training_text_hashes": sorted({fingerprint(r["text"]) for r in splits["train"]}),
                "selection_text_hashes": sorted({fingerprint(r["text"]) for r in splits["validation"]}),
                "python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__,
                "device": str(trainer.args.device), "threshold_protocol": "Fixed 0.5; validation selects epoch; test untouched"}
    (out / "milestone2.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (out / "training_log.json").write_text(json.dumps(trainer.state.log_history, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
