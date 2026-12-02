"""Separate class-balanced experiment. Existing baseline training remains unchanged."""
import argparse
import json
import platform
from pathlib import Path
import numpy as np
import torch
import transformers
from datasets import Dataset
from transformers import AutoTokenizer, AutoModelForSequenceClassification, Trainer, TrainingArguments, set_seed, EarlyStoppingCallback, DataCollatorWithPadding
from app.nlp.taxonomy import TAXONOMIES
from app.nlp.preprocessor import preprocessor
from ml.data import read_rows, assert_disjoint, file_hash, fingerprint
from ml.metrics import multilabel_metrics
from ml.training_weights import training_positive_weights


class BalancedTrainer(Trainer):
    def __init__(self, *args, positive_weights, **kwargs):
        super().__init__(*args, **kwargs)
        self.positive_weights = torch.tensor(positive_weights, dtype=torch.float32)
        self.model_accepts_loss_kwargs = False

    def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
        labels = inputs.pop("labels")
        outputs = model(**inputs)
        logits = outputs.logits.float()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(
            logits, labels.float(), pos_weight=self.positive_weights.to(logits.device))
        return (loss, outputs) if return_outputs else loss


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--architecture", choices=["bert", "distilbert"], required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--taxonomy", choices=list(TAXONOMIES), default="goemotions28")
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--gradient-accumulation", type=int, default=2)
    p.add_argument("--learning-rate", type=float, default=2e-5)
    p.add_argument("--max-length", type=int, default=128)
    p.add_argument("--weight-cap", type=float, default=6.0)
    p.add_argument("--weight-power", type=float, default=0.5)
    p.add_argument("--warmup-ratio", type=float, default=0.1)
    p.add_argument("--patience", type=int, default=2)
    p.add_argument("--mixed-precision", choices=["no", "fp16", "bf16"], default="no")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--revision", default="main", help="Pin the base-model commit for repeat runs")
    p.add_argument("--init-model", help="Continue training an existing local checkpoint with a fresh optimizer")
    p.add_argument('--freeze-lower-layers',type=int,default=0,help='Freeze embeddings and this many lower DistilBERT layers; requires --init-model')
    p.add_argument('--cpu-threads',type=int,default=2)
    p.add_argument('--max-steps',type=int,default=-1,help='Optional bounded training experiment; -1 runs configured epochs')
    args = p.parse_args()
    if min(args.epochs, args.batch_size, args.gradient_accumulation, args.patience) < 1:
        p.error("Epochs, batch size, accumulation and patience must be positive")
    if not 1 <= args.cpu_threads <= 32 or args.max_steps == 0 or args.max_steps < -1:
        p.error('CPU threads must be 1–32; max steps must be positive or -1')
    if args.freeze_lower_layers < 0 or (args.freeze_lower_layers and (not args.init_model or args.architecture!='distilbert')):
        p.error('Partial encoder continuation requires a local DistilBERT --init-model')
    if not torch.cuda.is_available():
        torch.set_num_threads(args.cpu_threads)
    if not 16 <= args.max_length <= 512 or not 0 < args.learning_rate < 1 or not 0 <= args.warmup_ratio < 1:
        p.error("Invalid token limit, learning rate or warmup ratio")
    if args.mixed_precision != "no" and not torch.cuda.is_available():
        p.error("Mixed precision requires a CUDA GPU; use --mixed-precision no on CPU")
    if args.mixed_precision == "bf16" and not torch.cuda.is_bf16_supported():
        p.error("This GPU does not support bfloat16")
    LABELS = TAXONOMIES[args.taxonomy]
    set_seed(args.seed)
    root, out = Path(args.data), Path(args.output)
    if out.exists() and any(out.iterdir()):
        p.error("Output folder is not empty. Choose a new experiment folder to preserve previous results")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8")) if (root / "manifest.json").exists() else {}
    if manifest.get("taxonomy", "goemotions28") != args.taxonomy:
        p.error("Prepared data taxonomy differs from --taxonomy")
    allow_empty=manifest.get('allow_empty_labels',False) is True
    splits = {name: read_rows(root / f"{name}.jsonl", LABELS,allow_empty_labels=allow_empty) for name in ["train", "validation", "test"]}
    assert_disjoint(splits)
    weighting = training_positive_weights(splits["train"], LABELS, args.weight_cap, args.weight_power,allow_empty_labels=allow_empty)
    base = "google-bert/bert-base-uncased" if args.architecture == "bert" else "distilbert/distilbert-base-uncased"
    source, load_options, parent = base, {"revision": args.revision}, None
    if args.init_model:
        from app.nlp.taxonomy import artifact_labels
        parent = json.loads((Path(args.init_model) / 'milestone2.json').read_text(encoding='utf-8'))
        if artifact_labels(parent) != LABELS or args.architecture not in parent['base_model']:
            p.error('Starting checkpoint architecture/taxonomy differs from the experiment')
        if parent.get('residual_head') or parent.get('clause_evidence'):
            p.error('Use the original trained checkpoint without inference extensions for continuation')
        for split in ['validation', 'test']:
            if file_hash(root / f'{split}.jsonl') != parent['data_hashes'][split]:
                p.error('Continuation must preserve the original validation and test files')
        source, load_options = args.init_model, {"local_files_only": True}
        base = parent['base_model']
    tokenizer = AutoTokenizer.from_pretrained(source, **load_options)
    def encode(batch):
        encoded = tokenizer([preprocessor.clean_text(text) for text in batch["text"]], truncation=True, padding=False, max_length=args.max_length)
        encoded["labels"] = [[float(label in values) for label in LABELS] for values in batch["labels"]]
        return encoded
    datasets = {name: Dataset.from_list(rows).map(encode, batched=True, remove_columns=["text"])
                for name, rows in splits.items() if name != "test"}
    if not torch.cuda.is_available():
        from ml.cpu_finetuning import length_ordered_evaluation
        datasets['validation']=length_ordered_evaluation(datasets['validation'])
    model = AutoModelForSequenceClassification.from_pretrained(
        source, **load_options, num_labels=len(LABELS), problem_type="multi_label_classification",
        id2label=dict(enumerate(LABELS)), label2id={label: i for i, label in enumerate(LABELS)})
    from ml.cpu_finetuning import configure_trainable_layers
    trainable = configure_trainable_layers(model,args.freeze_lower_layers)
    def metrics(pred):
        probs = torch.sigmoid(torch.tensor(pred.predictions)).numpy()
        result = multilabel_metrics(pred.label_ids, probs, LABELS)
        return {key: value for key, value in result.items() if key != "per_class"}
    trainer = BalancedTrainer(model=model, processing_class=tokenizer,
                      positive_weights=weighting["weights"],
                      data_collator=DataCollatorWithPadding(tokenizer, pad_to_multiple_of=8 if torch.cuda.is_available() else None),
                      callbacks=[EarlyStoppingCallback(early_stopping_patience=args.patience,
                                                       early_stopping_threshold=0.0005)],
                      args=TrainingArguments(output_dir=str(out / "checkpoints"), num_train_epochs=args.epochs,
                           max_steps=args.max_steps,
                           per_device_train_batch_size=args.batch_size, per_device_eval_batch_size=args.batch_size,
                           learning_rate=args.learning_rate, weight_decay=0.01, warmup_ratio=args.warmup_ratio,
                           gradient_accumulation_steps=args.gradient_accumulation,
                           fp16=args.mixed_precision == "fp16", bf16=args.mixed_precision == "bf16",
                           logging_steps=50, eval_strategy="epoch", save_strategy="epoch",
                           load_best_model_at_end=True, metric_for_best_model="macro_f1", save_total_limit=1,
                           seed=args.seed, data_seed=args.seed, report_to="none"),
                      train_dataset=datasets["train"], eval_dataset=datasets["validation"], compute_metrics=metrics)
    out.mkdir(parents=True, exist_ok=True)
    (out / "experiment.json").write_text(json.dumps({"arguments": vars(args), "weighting": weighting, 'trainable':trainable,
        "selection": "Validation macro F1 at threshold 0.5; test not used for model selection"}, indent=2), encoding="utf-8")
    trainer.train()
    trainer.save_model(str(out))
    tokenizer.save_pretrained(out)
    metadata = {"base_model": base, "base_revision": getattr(model.config, "_commit_hash", args.revision),
                "labels": LABELS, "taxonomy": args.taxonomy, "threshold": 0.5, "max_length": args.max_length, "seed": args.seed,
                "epochs": args.epochs, "batch_size": args.batch_size, "learning_rate": args.learning_rate,
                "experiment": "class-balanced-v1", "positive_weighting": weighting,
                "gradient_accumulation": args.gradient_accumulation,
                "effective_batch_size": args.batch_size * args.gradient_accumulation,
                "warmup_ratio": args.warmup_ratio, "early_stopping_patience": args.patience,
                "completed_epoch": trainer.state.epoch, "best_validation_metric": trainer.state.best_metric,
                "mixed_precision": args.mixed_precision,
                'trainable':trainable, 'max_steps':args.max_steps, 'cpu_threads':args.cpu_threads,
                'validation_order':'token_length' if not torch.cuda.is_available() else 'original',
                "preprocessing": "TextPreprocessor.clean_text: NFKC, HTML/control removal, whitespace normalization",
                "data_hashes": {name: file_hash(root / f"{name}.jsonl") for name in splits},
                "training_text_hashes": sorted({fingerprint(r["text"]) for r in splits["train"]}),
                "selection_text_hashes": sorted({fingerprint(r["text"]) for r in splits["validation"]}),
                "python": platform.python_version(), "torch": torch.__version__, "transformers": transformers.__version__,
                "device": str(trainer.args.device), "threshold_protocol": "Fixed 0.5; validation selects epoch; test untouched"}
    if parent is not None:
        metadata.update(experiment='encoder-continuation-v1',
                        parent_checkpoint_sha256=file_hash(Path(args.init_model) / 'model.safetensors'),
                        base_revision=parent['base_revision'],
                        continuation_protocol=f'{args.freeze_lower_layers} lower layers frozen; fresh optimizer; unchanged validation/test; original inference extensions disabled')
    (out / "milestone2.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (out / "training_log.json").write_text(json.dumps(trainer.state.log_history, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
