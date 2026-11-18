"""Select a DistilBERT experiment using comparable validation reports only."""
import math


def select_validation_run(candidates):
    if not candidates:
        raise ValueError("No validation candidates")
    fingerprint = None
    names = set()
    for candidate in candidates:
        report = candidate["report"]
        if candidate["name"] in names:
            raise ValueError("Candidate names must be unique")
        names.add(candidate["name"])
        if (report.get("split") != "validation" or report.get("dataset") != "goemotions"
                or report.get("taxonomy") != "workplace6" or report.get("label_count") != 6 or report.get("threshold") != 0.5
                or "distilbert" not in report.get("model", "").lower()):
            raise ValueError("Only six-category DistilBERT validation reports may select a run")
        current = report.get("data_sha256")
        if not current or (fingerprint is not None and fingerprint != current):
            raise ValueError("All candidates must use the identical validation file")
        fingerprint = current
        score = report.get("macro_f1")
        if not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid macro F1")
    # Input order breaks ties; never consult test scores.
    selected = max(candidates, key=lambda candidate: candidate["report"]["macro_f1"])
    return {"name": selected["name"], "validation_macro_f1": selected["report"]["macro_f1"],
            "validation_sha256": fingerprint, "selection_metric": "validation macro F1 at threshold 0.5",
            "deployment_threshold_method": "global_tuned", "test_used_for_selection": False}
