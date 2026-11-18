"""Write real benchmark, per-class confusion, calibration and error artifacts."""
import argparse
import json
import platform
from pathlib import Path
from time import perf_counter
import numpy as np
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from app.nlp.taxonomy import artifact_labels
from app.nlp.residual_head import attach_residual_head, checkpoint_hash
from app.nlp.preprocessor import preprocessor
from ml.data import read_rows, file_hash, fingerprint
from ml.metrics import multilabel_metrics

POSITIVE = {"admiration", "amusement", "approval", "caring", "desire", "excitement", "gratitude", "joy", "love", "optimism", "pride", "relief"}
NEGATIVE = {"anger", "annoyance", "disappointment", "disapproval", "disgust", "embarrassment", "fear", "grief", "nervousness", "remorse", "sadness"}
ISEAR = ["joy", "fear", "anger", "sadness", "disgust", "embarrassment", "remorse"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--dataset", choices=["goemotions", "semeval", "isear"], required=True)
    p.add_argument("--split", choices=["validation", "test", "heldout"], required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--save-predictions", action="store_true", help="Cache GoEmotions probabilities for validation-only threshold tuning")
    p.add_argument("--device", choices=["auto", "cpu", "cuda"], default="auto")
    p.add_argument("--threads", type=int, default=4, help="CPU inference thread count")
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--target", type=float, help="Explicit benchmark target; does not affect evaluation")
    args = p.parse_args()
    if args.threads < 1 or args.batch_size < 1:
        p.error("Threads and batch size must be positive")
    if args.target is not None and not 0 < args.target <= 1:
        p.error("Target must be within (0, 1]")
    if args.dataset != "goemotions" and args.split != "heldout":
        p.error("External datasets require --split heldout")
    if args.save_predictions and args.dataset != "goemotions":
        p.error("Prediction caches are supported for GoEmotions only")
    if args.dataset == "goemotions" and args.split not in ["validation", "test"]:
        p.error("GoEmotions requires --split validation or test")
    root, out = Path(args.model), Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    metadata = json.loads((root / "milestone2.json").read_text(encoding="utf-8"))
    LABELS = artifact_labels(metadata)
    taxonomy = metadata.get("taxonomy", "goemotions28")
    rows = [json.loads(line) for line in Path(args.data).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("Empty evaluation set")
    blocked = set(metadata["training_text_hashes"])
    if args.split != "validation":
        blocked.update(metadata["selection_text_hashes"])
    if any(fingerprint(r["text"]) in blocked for r in rows):
        raise ValueError("Evaluation overlaps training/model-selection texts")
    if args.dataset == "goemotions":
        read_rows(args.data, LABELS)
        if file_hash(args.data) != metadata["data_hashes"][args.split]:
            raise ValueError("GoEmotions evaluation file differs from the recorded split")
    tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(root, local_files_only=True).eval()
    model = attach_residual_head(model, metadata, root).eval()
    device = "cuda" if args.device == "auto" and torch.cuda.is_available() else "cpu" if args.device == "auto" else args.device
    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA is unavailable. Select a GPU runtime or use --device cpu")
    if device == "cpu":
        torch.set_num_threads(args.threads)
    model.to(device)
    if [model.config.id2label[i] for i in range(model.config.num_labels)] != LABELS:
        raise ValueError("Model label order does not match GoEmotions")
    start, probs = perf_counter(), []
    for i in range(0, len(rows), args.batch_size):
        texts = [preprocessor.clean_text(r["text"]) for r in rows[i:i + args.batch_size]]
        if metadata.get('clause_evidence'):
            from app.nlp.clause_evidence import contextual_probabilities
            values, _ = contextual_probabilities(model, tokenizer, texts, metadata)
            probs.extend(values.tolist())
        else:
            tokens = tokenizer(texts, padding=True, truncation=True,
                               max_length=metadata["max_length"], return_tensors="pt")
            tokens = {key: value.to(device) for key, value in tokens.items()}
            with torch.inference_mode():
                probs.extend(torch.sigmoid(model(**tokens).logits).cpu().tolist())
        if (i // args.batch_size) % 10 == 0 or i + args.batch_size >= len(rows):
            elapsed = perf_counter() - start
            done = min(i + args.batch_size, len(rows))
            print(f"{args.split}: {done}/{len(rows)} rows; elapsed {elapsed/60:.1f}m; "
                  f"estimated remaining {elapsed/done*(len(rows)-done)/60:.1f}m", flush=True)
    probabilities = np.asarray(probs)
    inference_seconds = perf_counter() - start
    threshold = metadata["threshold"]
    if args.save_predictions:
        weights = root / "model.safetensors"
        if not weights.is_file():
            raise ValueError("Expected model.safetensors to identify the trained checkpoint")
        cache_metadata = {"dataset": "goemotions", "split": args.split, "model": metadata["base_model"],
                          "taxonomy": taxonomy, "checkpoint_sha256": checkpoint_hash(root, metadata), "data_sha256": file_hash(args.data)}
        np.savez_compressed(out / "predictions.npz", probabilities=probabilities,
                            truth=np.asarray([[int(label in row["labels"]) for label in LABELS] for row in rows]),
                            labels=np.asarray(LABELS), text_hashes=np.asarray([fingerprint(row["text"]) for row in rows]),
                            metadata=np.asarray(json.dumps(cache_metadata)))
    if args.dataset == "semeval":
        from app.nlp.vader_engine import vader_engine
        truth = [r["polarity"] for r in rows]
        if not set(truth) <= {"Positive", "Negative"} or len(set(truth)) != 2:
            raise ValueError("Binary subset must contain both polarity classes")
        # Explicit proxy, not a separately trained sentiment head. No neutral class in binary subset.
        positive = probabilities[:, [LABELS.index(x) for x in POSITIVE if x in LABELS]].sum(axis=1)
        negative = probabilities[:, [LABELS.index(x) for x in NEGATIVE if x in LABELS]].sum(axis=1)
        predicted = np.where(positive >= negative, "Positive", "Negative").tolist()
        baseline = ["Positive" if vader_engine.analyze(preprocessor.clean_text(r["text"]))[0]["compound"] >= 0 else "Negative" for r in rows]
        result = {"accuracy": accuracy_score(truth, predicted),
                  "classification_report": classification_report(truth, predicted, output_dict=True, zero_division=0),
                  "confusion_matrix": confusion_matrix(truth, predicted, labels=["Negative", "Positive"]).tolist(),
                  "confusion_labels": ["Negative", "Positive"], "vader_binary_accuracy": accuracy_score(truth, baseline),
                  "protocol": "V-oc neutral excluded; sum of positive vs negative emotion probabilities; ties positive. VADER compound >=0 positive."}
        expected = [[label] for label in truth]
        actual = [[label] for label in predicted]
    else:
        labels = LABELS if args.dataset == "goemotions" else ([label for label in LABELS if label != "neutral"] if taxonomy == "workplace6" else ISEAR)
        if any(not r.get("labels") or not set(r["labels"]) <= set(labels) for r in rows):
            raise ValueError("Evaluation contains missing or unsupported labels")
        indices = [LABELS.index(label) for label in labels]
        truth = [[int(label in r["labels"]) for label in labels] for r in rows]
        result = multilabel_metrics(truth, probabilities[:, indices], labels, threshold)
        expected = [r["labels"] for r in rows]
        actual = [[label for label, value in zip(labels, values) if value >= threshold] for values in probabilities[:, indices]]
        result["protocol"] = f"{len(LABELS)}-label multi-label; taxonomy={taxonomy}" if args.dataset == "goemotions" else f"External ISEAR projection; taxonomy={taxonomy}; not directly comparable to GoEmotions"
    errors = [{"row": i, "text_hash": fingerprint(rows[i]["text"]), "expected": e, "predicted": a}
              for i, (e, a) in enumerate(zip(expected, actual)) if set(e) != set(a)]
    result.update(taxonomy=taxonomy, label_count=len(LABELS), dataset=args.dataset, split=args.split, samples=len(rows), model=metadata["base_model"],
                  data_sha256=file_hash(args.data), threshold=threshold, python=platform.python_version(), device=device,
                  inference_strategy="full_text_with_clause_evidence" if metadata.get('clause_evidence') else "full_text",
                  total_seconds=round(perf_counter() - start, 3),
                  inference_seconds=round(inference_seconds, 3),
                  inference_rows_per_second=round(len(rows) / max(inference_seconds, 1e-9), 3),
                  calibration_notice="Sigmoid scores are uncalibrated; Brier score does not establish clinical validity.")
    (out / "metrics.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (out / "errors.json").write_text(json.dumps(errors, indent=2), encoding="utf-8")
    score = result.get("macro_f1", result.get("accuracy"))
    target = args.target if args.target is not None else (0.82 if args.dataset == "goemotions" else 0.90 if args.dataset == "semeval" else None)
    (out / "benchmark.md").write_text(
        "| Model | Dataset | Split | Samples | Score | Target | Status |\n|---|---|---|---:|---:|---:|---|\n"
        f"| {result['model']} | {args.dataset} ({taxonomy}) | {args.split} | {len(rows)} | {score:.4f} | {target or 'N/A'} | "
        f"{'met' if target and score >= target else 'not met' if target else 'external evaluation'} |\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ["per_class", "classification_report"]}, indent=2))


if __name__ == "__main__":
    main()
