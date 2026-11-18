"""Download GoEmotions or normalize locally licensed external evaluation data."""
import argparse
import csv
import json
from pathlib import Path
from ml.data import fingerprint, write_rows, assert_disjoint
from app.nlp.taxonomy import TAXONOMIES, SIX_GROUPS, EXCLUDED_LABELS, map_labels
from app.nlp.preprocessor import preprocessor

ISEAR_MAP = {"joy": "joy", "fear": "fear", "anger": "anger", "sadness": "sadness",
             "disgust": "disgust", "shame": "embarrassment", "guilt": "remorse"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", choices=["goemotions", "semeval", "isear"])
    parser.add_argument("--input", help="SemEval V-oc official TSV, or ISEAR CSV with text,emotion columns")
    parser.add_argument("--output", required=True)
    parser.add_argument("--revision", default="main", help="Use a pinned Hugging Face dataset commit for repeat runs")
    parser.add_argument("--taxonomy", choices=list(TAXONOMIES), default="goemotions28")
    args = parser.parse_args()
    out = Path(args.output)
    if args.taxonomy == "workplace6" and out.exists() and any(out.glob("*.json*")):
        raise ValueError("Use a new empty output directory for the six-category experiment")
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"dataset": args.dataset, "source": args.input, "revision": args.revision, "taxonomy": args.taxonomy, "labels": TAXONOMIES[args.taxonomy]}
    if args.dataset == "goemotions":
        from datasets import load_dataset
        from huggingface_hub import HfApi
        revision = HfApi().dataset_info("google-research-datasets/go_emotions", revision=args.revision).sha
        manifest["revision"] = revision
        ds = load_dataset("google-research-datasets/go_emotions", "simplified", revision=revision)
        names = ds["train"].features["labels"].feature.names
        splits, seen, dropped = {}, set(), {}
        excluded, empty, before, per_class = {}, {}, {}, {}
        # Keep test intact first. Remove normalized duplicates from lower-priority splits.
        for name in ["test", "validation", "train"]:
            rows = []
            dropped[name] = 0
            excluded[name], empty[name], before[name] = 0, 0, len(ds[name])
            for r in ds[name]:
                source_labels = [names[i] for i in r["labels"]]
                labels = map_labels(source_labels, args.taxonomy)
                if args.taxonomy == "workplace6" and not preprocessor.clean_text(r["text"]):
                    empty[name] += 1
                    continue
                if not labels:
                    excluded[name] += 1
                    continue
                key = fingerprint(preprocessor.clean_text(r["text"]) if args.taxonomy == "workplace6" else r["text"])
                if key in seen:
                    dropped[name] += 1
                    continue
                seen.add(key)
                rows.append({"text": r["text"], "labels": labels})
            splits[name] = rows
            per_class[name] = {label: sum(label in row["labels"] for row in rows) for label in TAXONOMIES[args.taxonomy]}
            write_rows(out / f"{name}.jsonl", rows)
        assert_disjoint(splits)
        manifest.update(original_counts=before, excluded_no_target_label=excluded, removed_unreadable=empty, per_class_support=per_class, counts={k: len(v) for k, v in splits.items()},
                        dropped_duplicates=dropped,
                        fingerprints={name: ds[name]._fingerprint for name in ds},
                        protocol="Normalized deduplicated splits; report separately from unmodified official benchmark")
    else:
        if not args.input:
            parser.error("--input is required; obtain the dataset under its access terms")
        rows = []
        with open(args.input, encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t" if args.dataset == "semeval" else ",")
            for row in reader:
                if args.dataset == "semeval":
                    # V-oc scale is -3..3. Exclude only neutral (0), retaining all positive/negative intensities.
                    score = int(row["Intensity Class"].split(":")[0])
                    if score not in range(-3, 4):
                        raise ValueError("Expected SemEval V-oc labels -3..3")
                    if score == 0:
                        continue
                    rows.append({"text": row["Tweet"], "polarity": "Positive" if score > 0 else "Negative"})
                else:
                    rows.append({"text": row["text"], "labels": [ISEAR_MAP[row["emotion"].strip().lower()]]})
        if not rows:
            raise ValueError("No evaluation records found")
        if args.dataset == "isear" and args.taxonomy == "workplace6":
            rows = [{**row, "labels": map_labels(row["labels"], args.taxonomy)} for row in rows]
        write_rows(out / "evaluation.jsonl", rows)
        manifest["count"] = len(rows)
        manifest["mapping"] = ISEAR_MAP if args.dataset == "isear" else "V-oc: negative <0, positive >0, neutral excluded"
    if args.taxonomy == "workplace6":
        manifest.update(mapping=SIX_GROUPS, excluded_source_labels=EXCLUDED_LABELS, filtering_rule="Remove unreadable text, normalized duplicates and examples with no retained mapped label. Keep mixed labels and difficult examples. Not the original 28-label benchmark.")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
