"""Combine actual evaluation reports. Missing runs remain explicitly pending."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    rows = []
    observed = set()
    for path in sorted(Path(args.reports).rglob("metrics.json")):
        report = json.loads(path.read_text(encoding="utf-8"))
        metric = "accuracy" if report["dataset"] == "semeval" else "macro_f1"
        target = .90 if report["dataset"] == "semeval" else .82 if report["dataset"] == "goemotions" else None
        value = report[metric]
        status = ("met" if value >= target else "not met") if target else "external evaluation"
        architecture = "distilbert" if "distilbert" in report["model"].lower() else "bert"
        observed.add((architecture, report["dataset"], report["split"]))
        rows.append(f"| {report['model']} ({report.get('taxonomy', 'goemotions28')}) | {report['dataset']} | {report['split']} | {report['samples']} | {metric} | {value:.4f} | {target or 'N/A'} | {status} |")
    text = "# Measured benchmark comparison\n\n| Model | Dataset | Split | N | Metric | Result | Target | Status |\n|---|---|---|---:|---|---:|---:|---|\n"
    for architecture in ["bert", "distilbert"]:
        for dataset, split in [("goemotions", "validation"), ("goemotions", "test"), ("semeval", "heldout"), ("isear", "heldout")]:
            if (architecture, dataset, split) not in observed:
                rows.append(f"| {architecture} | {dataset} | {split} | — | — | — | — | Pending: not run |")
    text += "\n".join(rows)
    text += "\n\nReport deduplication, label projection and polarity mapping alongside these results. Validation selects the epoch and is not an unbiased final test.\n"
    Path(args.output).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
