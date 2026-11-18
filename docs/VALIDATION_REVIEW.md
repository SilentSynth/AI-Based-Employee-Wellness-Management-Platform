# Validation error review

Open `notebooks/MoodMentor_Validation_Review.ipynb` or paste its cells into the existing improvement Colab session. Upload the refreshed source bundle. No GPU or retraining is required. Do not reset the runtime if it still holds your only validation predictions.

The default run path matches the user's reported `/content/MoodMentor-Workplace6-Improve-20261105-161013`. The audit requires that run's `reports/balanced-lr2e5/validation/predictions.npz` and matching `data/goemotions/validation.jsonl`. It checks data hashes, text order, cached truth and taxonomy, and rejects test caches. Local old 28-label model files cannot replace the six-label validation cache.

Outputs include an auditable random sample (seed 42) of false positives/negatives, blank human-review columns, per-category validation metrics, and the effect of a candidate Neutral-exclusivity policy on validation metrics. A row may appear under several error categories; this is not new training data. No source data, model weights or production policy is modified. No score is invented. Source fine-grained label evidence can be supplied with the CLI's optional --source-labels argument; otherwise it is explicitly unavailable.

```bash
python -m ml.validation_audit --validation PATH/validation/predictions.npz --data PATH/validation.jsonl --training-data PATH/train.jsonl --output NEW_REVIEW_FOLDER
```

Review Anger false positives and Disgust false negatives first. Read actual validation texts before assigning causes. Do not assume all mistakes reflect label noise, and do not alter the task mapping solely to boost scores. Treat Neutral suppression as an experiment that may reduce accuracy, not an automatic fix. Never move reviewed validation/test examples into training.

A 2–3k training-only pilot can reduce runtime and facilitate independent manual annotation, but less data can worsen rare-label and multi-label coverage. Keep evaluation representative; do not cherry-pick easy rows or prune model errors to meet a target. This review does not establish 82% or 90% performance. The actual Colab validation results still need to be generated and inspected.
