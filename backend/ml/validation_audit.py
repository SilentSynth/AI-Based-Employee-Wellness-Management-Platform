"""CPU-only review of cached validation predictions. Never trains on review examples."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np
from app.nlp.taxonomy import SIX_LABELS, map_labels
from ml.data import read_rows, fingerprint, file_hash
from ml.thresholds import load_cache, fit_from_cache
from ml.metrics import multilabel_metrics


def suppress_neutral(predictions, labels):
    result = np.asarray(predictions, dtype=bool).copy()
    index = labels.index("neutral")
    non_neutral = [i for i, label in enumerate(labels) if label != "neutral"]
    result[:, index] &= ~result[:, non_neutral].any(axis=1)
    return result


def audit(cache_path, data_path, output, sample_size=50, seed=42, source_labels=None, training_data=None):
    cache = load_cache(cache_path, "validation")
    labels = cache["labels"].tolist()
    if cache["metadata"].get("taxonomy") != "workplace6" or labels != SIX_LABELS:
        raise ValueError("Review requires the six-category validation cache")
    if sample_size < 1:
        raise ValueError("sample_size must be positive")
    if file_hash(data_path) != cache["metadata"].get("data_sha256"):
        raise ValueError("Validation text file does not match cached predictions")
    rows = read_rows(data_path, SIX_LABELS)
    if [fingerprint(row["text"]) for row in rows] != cache["text_hashes"].tolist():
        raise ValueError("Validation row order differs from cached predictions")
    truth = np.asarray([[int(label in row["labels"]) for label in labels] for row in rows])
    if not np.array_equal(truth, cache["truth"]):
        raise ValueError("Validation labels differ from the cached truth")
    thresholds = fit_from_cache(cache)
    threshold = thresholds["global"]
    predicted = cache["probabilities"] >= threshold
    neutral_index = labels.index("neutral")
    emotion_indices = [i for i, label in enumerate(labels) if label != "neutral"]
    conflicts = predicted[:, neutral_index] & predicted[:, emotion_indices].any(axis=1)
    truth_conflicts = truth[:, neutral_index].astype(bool) & truth[:, emotion_indices].any(axis=1)
    exclusive = suppress_neutral(predicted, labels)
    # Binary decisions can be scored with a 0.5 cutoff; these are not calibrated probabilities.
    before = multilabel_metrics(truth, predicted.astype(float), labels)
    after = multilabel_metrics(truth, exclusive.astype(float), labels)
    for values in [before, after]:
        values.pop("brier_score", None)
    original = {}
    if source_labels:
        for row in read_rows(source_labels):
            original.setdefault(fingerprint(row["text"]), []).append(row["labels"])
    out = Path(output)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Use a new empty audit output folder; existing review work is preserved")
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    sampled = []
    for label in ["anger", "disgust", "sadness", "fear", "neutral"]:
        index = labels.index(label)
        for kind, mask in [("false_positive", predicted[:, index] & ~truth[:, index].astype(bool)),
                           ("false_negative", ~predicted[:, index] & truth[:, index].astype(bool))]:
            available = np.flatnonzero(mask)
            chosen = sorted(rng.choice(available, size=min(sample_size, len(available)), replace=False).tolist())
            for row_index in chosen:
                source = original.get(fingerprint(rows[row_index]["text"]), [])
                if source:
                    source = [values for values in source if map_labels(values, "workplace6") == rows[row_index]["labels"]]
                    if not source:
                        raise ValueError("Original labels do not map to prepared validation labels")
                sampled.append({"category": label, "error_type": kind, "row": row_index,
                    "text_hash": fingerprint(rows[row_index]["text"]), "text": rows[row_index]["text"],
                    "expected": "|".join(rows[row_index]["labels"]),
                    "predicted": "|".join(label for label, flag in zip(labels, predicted[row_index]) if flag),
                    "original_labels": "|".join(source[0]) if source else "not supplied",
                    "category_score": round(float(cache["probabilities"][row_index,index]), 5),
                    "threshold": threshold, "reviewer_labels": "", "possible_cause": "", "reviewer_notes": ""})
    fields = ["category", "error_type", "row", "text_hash", "text", "expected", "predicted", "original_labels",
              "category_score", "threshold", "reviewer_labels", "possible_cause", "reviewer_notes"]
    with (out / "validation_review.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(sampled)
    mapping_review = {}
    if source_labels:
        for label in ["anger", "disgust", "sadness", "fear"]:
            idx = labels.index(label)
            errors = np.flatnonzero(predicted[:,idx] & ~truth[:,idx].astype(bool))
            counts = {}
            for i in errors:
                for value in (original.get(fingerprint(rows[i]["text"]), [[]])[0]):
                    counts[value] = counts.get(value, 0) + 1
            mapping_review[label] = counts
    training_support = None
    if training_data:
        training = read_rows(training_data, SIX_LABELS)
        heldout_hashes = set(cache["text_hashes"].tolist())
        if any(fingerprint(row["text"]) in heldout_hashes for row in training):
            raise ValueError("Training file overlaps validation review examples")
        training_support = {label: sum(label in row["labels"] for row in training) for label in labels}
    summary = {"split": "validation", "taxonomy": "workplace6", "samples": len(rows),
        "checkpoint_sha256": cache["metadata"].get("checkpoint_sha256"), "data_sha256": file_hash(data_path),
        "global_threshold": threshold, "seed": seed, "review_rows": len(sampled),
        "predicted_neutral_emotion_conflicts": int(conflicts.sum()),
        "annotated_neutral_emotion_conflicts": int(truth_conflicts.sum()),
        "training_support": training_support, "original_labels_in_false_positives": mapping_review,
        "independent_predictions": before, "exclusive_neutral_candidate": after,
        "neutral_policy_macro_f1_change": after["macro_f1"] - before["macro_f1"],
        "policy_status": "Candidate comparison on reused validation data only; no production policy or mapping changed",
        "review_status": "Human labels and causes are blank; no corrections have been invented"}
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with (out / "per_class_validation.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle); writer.writerow(["emotion", "precision", "recall", "f1", "support"])
        for label, values in before["per_class"].items():
            writer.writerow([label, *[values[k] for k in ["precision", "recall", "f1", "support"]]])
    text = f"# Validation review only\n\nSamples: {len(rows)}. Neutral/emotion prediction conflicts: {int(conflicts.sum())}. Annotated conflicts: {int(truth_conflicts.sum())}.\n\n| Policy | Macro F1 | Neutral precision | Neutral recall |\n|---|---:|---:|---:|\n"
    for name, metric in [("Independent baseline", before), ("Suppress Neutral when another emotion is selected (candidate)", after)]:
        neutral = metric["per_class"]["neutral"]
        text += f"| {name} | {metric['macro_f1']:.4f} | {neutral['precision']:.4f} | {neutral['recall']:.4f} |\n"
    text += "\nReview validation_review.csv for Anger false positives and Disgust false negatives first. Causes to consider: broad mapping, missing context, negation, sympathy vs personal emotion, weak training coverage, and annotation ambiguity. Do not assume a cause without reading the text. These validation examples must NOT be moved into training. Obtain independent additional training examples; preserve multi-label cases. Do not edit test examples to boost scores. No mapping changes, automatic relabeling or training are performed by this audit.\n"
    (out / "review.md").write_text(text, encoding="utf-8")
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--validation", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--source-labels")
    p.add_argument("--training-data")
    p.add_argument("--sample-size", type=int, default=50)
    args = p.parse_args()
    result = audit(args.validation, args.data, args.output, args.sample_size,
                   source_labels=args.source_labels, training_data=args.training_data)
    print(json.dumps({key:result[key] for key in ["samples", "review_rows", "predicted_neutral_emotion_conflicts", "neutral_policy_macro_f1_change"]}, indent=2))


if __name__ == "__main__":
    main()
