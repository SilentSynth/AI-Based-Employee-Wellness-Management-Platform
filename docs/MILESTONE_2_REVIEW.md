# Mentor review evidence (complete after GPU runs)

Status: pending trained models and real benchmark reports.

## Run provenance

Record date, GPU model, runtime, dependency-freeze path, dataset revisions, manifests, split sizes and removed duplicates. Attach both models' `milestone2.json` and training logs.

## Benchmarks

Attach the generated comparison and per-class/confusion reports. Report all 28 GoEmotions classes, validation and held-out test results, SemEval binary mapping and results, and the ISEAR projection. State whether targets were met. Do not replace unmet results with aspirational values.

## Error and bias review

For each model, inspect at least one mixed-emotion error, rare-label error and context/sarcasm error. Record evaluation row/hash, expected labels, predicted scores, likely cause, recovery and limitation. Use public evaluation texts rather than employee reflections. Describe domain and demographic coverage gaps without inferring sensitive traits about users.

## Five-minute feature explanation / ten-minute demo

Show input -> preprocessing -> VADER vs local transformer -> independent confidence scores -> opt-in persistence. Explain label threshold, model choice, inference timing and uncertainty. Demonstrate consent rejection, unavailable-model baseline fallback, retry, save, owner-scoped history and deletion.

## Metrics discussion

Explain why frequent labels can dominate accuracy while rare emotions have weak recall. Use the real per-class confusion matrices and macro vs micro F1. Explain why a high sigmoid score does not establish calibration or clinical validity.
