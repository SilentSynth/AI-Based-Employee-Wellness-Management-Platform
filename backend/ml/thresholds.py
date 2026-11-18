"""Validation-only threshold search and frozen test evaluation; no retraining."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import f1_score

from ml.data import file_hash, fingerprint, read_rows
from ml.metrics import multilabel_metrics


def load_cache(path, expected_split):
    with np.load(path, allow_pickle=False) as archive:
        result = {key: archive[key].copy() for key in ["probabilities", "truth", "labels", "text_hashes"]}
        result["metadata"] = json.loads(str(archive["metadata"].item()))
    probabilities, truth = result["probabilities"], result["truth"]
    if result["metadata"].get("dataset") != "goemotions" or result["metadata"].get("split") != expected_split:
        raise ValueError(f"Expected a GoEmotions {expected_split} prediction cache")
    if probabilities.ndim != 2 or probabilities.shape != truth.shape or not probabilities.size:
        raise ValueError("Prediction and truth arrays must be nonempty matching matrices")
    if probabilities.shape[1] != len(result["labels"]) or len(truth) != len(result["text_hashes"]):
        raise ValueError("Cache labels/rows do not match prediction arrays")
    if len(set(result["labels"].tolist())) != len(result["labels"]):
        raise ValueError("Duplicate emotion labels")
    if not np.isin(truth, [0, 1]).all() or not np.isfinite(probabilities).all() or (probabilities < 0).any() or (probabilities > 1).any():
        raise ValueError("Expected binary truth and finite probabilities within [0, 1]")
    return result


def fit_thresholds(truth, probabilities, grid=None, min_support=5):
    """Only pass validation arrays here. Unsupported/rare labels keep 0.5."""
    truth, probabilities = np.asarray(truth), np.asarray(probabilities)
    grid = np.unique(np.round(np.append(np.arange(.05, .951, .025) if grid is None else grid, .5), 8))
    if not np.isfinite(grid).all() or (grid <= 0).any() or (grid >= 1).any():
        raise ValueError("Threshold candidates must be finite and between zero and one")
    if min_support < 1:
        raise ValueError("min_support must be at least one")
    # Deterministic ties favor thresholds closest to the untuned 0.5 baseline.
    def choose(scores):
        return float(max(zip(grid, scores), key=lambda pair: (round(float(pair[1]), 12), -round(abs(float(pair[0]) - .5), 12), float(pair[0])))[0])
    global_threshold = choose([f1_score(truth, probabilities >= value, average="macro", zero_division=0) for value in grid])
    per_label = np.full(truth.shape[1], .5)
    support = truth.sum(axis=0)
    for index in range(truth.shape[1]):
        if support[index] >= min_support and support[index] < len(truth):
            per_label[index] = choose([f1_score(truth[:, index], probabilities[:, index] >= value, zero_division=0) for value in grid])
    return {"global": global_threshold, "per_label": per_label.tolist(), "grid": grid.tolist(),
            "min_support": min_support, "validation_support": support.astype(int).tolist()}


def fit_from_cache(cache):
    if cache["metadata"].get("split") != "validation":
        raise ValueError("Thresholds may only be tuned using validation predictions")
    return fit_thresholds(cache["truth"], cache["probabilities"])


def validate_pair(validation, test):
    if validation["metadata"].get("taxonomy", "goemotions28") != test["metadata"].get("taxonomy", "goemotions28"):
        raise ValueError("Validation and test taxonomies differ")
    for key in ["model", "checkpoint_sha256"]:
        if not validation["metadata"].get(key) or validation["metadata"][key] != test["metadata"].get(key):
            raise ValueError("Validation and test caches must use the same trained checkpoint")
    if validation["labels"].tolist() != test["labels"].tolist():
        raise ValueError("Validation and test label orders differ")
    if set(validation["text_hashes"].tolist()) & set(test["text_hashes"].tolist()):
        raise ValueError("Leakage: validation and test contain overlapping texts")


def generate_plots(results, folder):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(results)
    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(names))
    for delta, metric, color in [(-.18, "macro_f1", "#5a7bd8"), (.18, "weighted_f1", "#68b6a3")]:
        bars = ax.bar(x + delta, [results[name][metric] for name in names], .36, label=metric.replace("_", " "), color=color)
        ax.bar_label(bars, fmt="%.3f", padding=3)
    ax.set(xticks=x, xticklabels=names, ylim=(0, 1.08), ylabel="F1", title="Frozen test results: threshold comparison")
    ax.legend(); fig.tight_layout(); fig.savefig(folder / "threshold_comparison.png", dpi=160); plt.close(fig)
    labels = list(results[names[0]]["per_class"])
    fig, ax = plt.subplots(figsize=(15, 7))
    x = np.arange(len(labels))
    for i, name in enumerate(names):
        ax.bar(x + (i - 1) * .25, [results[name]["per_class"][label]["f1"] for label in labels], .25, label=name)
    ax.set(xticks=x, xticklabels=labels, ylim=(0, 1.05), ylabel="F1", title="Per-emotion test F1")
    plt.setp(ax.get_xticklabels(), rotation=65, ha="right"); ax.legend(); fig.tight_layout()
    fig.savefig(folder / "per_emotion_f1.png", dpi=160); plt.close(fig)
    for name, metrics in results.items():
        columns = 4
        fig, axes = plt.subplots(int(np.ceil(len(labels) / columns)), columns,
                                 figsize=(15, 3 * int(np.ceil(len(labels) / columns))), squeeze=False)
        for index, ax in enumerate(axes.flat):
            if index >= len(labels):
                ax.axis("off"); continue
            label = labels[index]
            matrix = np.asarray(metrics["per_class"][label]["confusion_matrix_tn_fp_fn_tp"])
            image = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=max(1, int(matrix.max())))
            for row in range(2):
                for col in range(2):
                    channels = image.cmap(image.norm(matrix[row, col]))[:3]
                    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in channels]
                    luminance = sum(weight * value for weight, value in zip([.2126, .7152, .0722], linear))
                    ax.text(col, row, str(matrix[row, col]), ha="center", va="center",
                            color="black" if luminance > .179 else "white")
            ax.set(title=label, xticks=[0, 1], yticks=[0, 1], xticklabels=["Absent", "Present"],
                   yticklabels=["Absent", "Present"], xlabel="Predicted", ylabel="Actual")
        fig.suptitle(f"Test confusion matrices — {name}", fontsize=16)
        fig.tight_layout(rect=(0, 0, 1, .98)); fig.savefig(folder / f"confusion_{name}.png", dpi=130); plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation", required=True)
    parser.add_argument("--test", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--source-data", help="Optional public test JSONL to include text in a sample of errors")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    validation = load_cache(args.validation, "validation")
    tuned = fit_from_cache(validation)  # Search completes before the test cache is read.
    test = load_cache(args.test, "test")
    validate_pair(validation, test)
    labels = test["labels"].tolist()
    configurations = {"default_0.5": .5, "global_tuned": tuned["global"], "per_emotion_tuned": tuned["per_label"]}
    output = Path(args.output); output.mkdir(parents=True, exist_ok=True)
    tuning_record = {**tuned, "labels": labels, "taxonomy": validation["metadata"].get("taxonomy", "goemotions28"), "model": validation["metadata"]["model"],
                     "checkpoint_sha256": validation["metadata"]["checkpoint_sha256"],
                     "tuning_data_sha256": validation["metadata"]["data_sha256"],
                     "protocol": "Validation-only search maximizing macro F1. Validation previously selected the training epoch; only test scores are final."}
    (output / "thresholds.json").write_text(json.dumps(tuning_record, indent=2), encoding="utf-8")
    texts = None
    if args.source_data:
        if file_hash(args.source_data) != test["metadata"]["data_sha256"]:
            raise ValueError("Error-analysis text source does not match the evaluated test file")
        source = read_rows(args.source_data)
        if [fingerprint(row["text"]) for row in source] != test["text_hashes"].tolist():
            raise ValueError("Error-analysis source row order differs from test predictions")
        texts = [row["text"] for row in source]
    results = {}
    for name, threshold in configurations.items():
        results[name] = multilabel_metrics(test["truth"], test["probabilities"], labels, threshold)
        prediction = test["probabilities"] >= threshold
        error_indices = np.flatnonzero(np.any(prediction != test["truth"], axis=1))
        errors = []
        for row_index in error_indices:
            expected = [label for label, flag in zip(labels, test["truth"][row_index]) if flag]
            actual = [label for label, flag in zip(labels, prediction[row_index]) if flag]
            error = {"row": int(row_index), "text_hash": str(test["text_hashes"][row_index]),
                     "expected": expected, "predicted": actual, "missed": sorted(set(expected) - set(actual)),
                     "false_alarms": sorted(set(actual) - set(expected)),
                     "scores": {label: round(float(value), 5) for label, value in zip(labels, test["probabilities"][row_index])}}
            if texts is not None and len(errors) < 30:
                error["public_text_sample"] = texts[row_index][:1000]
            errors.append(error)
        (output / f"errors_{name}.json").write_text(json.dumps(errors, indent=2), encoding="utf-8")
        with (output / f"per_class_{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle); writer.writerow(["emotion", "precision", "recall", "f1", "support", "TN", "FP", "FN", "TP"])
            for label, metrics in results[name]["per_class"].items():
                matrix = np.asarray(metrics["confusion_matrix_tn_fp_fn_tp"]).ravel().tolist()
                writer.writerow([label, metrics["precision"], metrics["recall"], metrics["f1"], metrics["support"], *matrix])
    (output / "test_metrics.json").write_text(json.dumps({"model": tuning_record["model"],
              "taxonomy": tuning_record["taxonomy"], "test_data_sha256": test["metadata"]["data_sha256"], "results": results}, indent=2), encoding="utf-8")
    text = "# Frozen test results\n\n| Threshold method | Macro F1 | Weighted F1 | Micro F1 | Macro precision | Macro recall |\n|---|---:|---:|---:|---:|---:|\n"
    for name, values in results.items():
        text += f"| {name} | {values['macro_f1']:.4f} | {values['weighted_f1']:.4f} | {values['micro_f1']:.4f} | {values['macro_precision']:.4f} | {values['macro_recall']:.4f} |\n"
    text += "\nThresholds were selected using validation only. Do not choose a new threshold or configuration by repeatedly inspecting these test results. Sigmoid scores remain uncalibrated. Rare emotions with fewer than five validation positives retain 0.5 for per-emotion tuning.\n"
    (output / "comparison.md").write_text(text, encoding="utf-8")
    if not args.no_plots:
        generate_plots(results, output)
    print(text)


if __name__ == "__main__":
    main()
