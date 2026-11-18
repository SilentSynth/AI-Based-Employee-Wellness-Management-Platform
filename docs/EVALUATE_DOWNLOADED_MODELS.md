# Evaluate the model ZIPs without training again

Use `notebooks/MoodMentor_Evaluate_Trained_Models.ipynb`. This is separate from the original training notebook and does not run `ml.train`.

1. In Colab, upload/open that notebook. A GPU runtime makes inference faster; CPU is also supported.
2. Run the setup cell and upload the **updated** `backend/artifacts/moodmentor-colab-source.zip`. The cell rejects the old bundle if threshold-tuning code is missing.
3. Run the model cell and upload `moodmentor-distilbert-model.zip`. You can upload `moodmentor-bert-model.zip` too for a real comparison of the two models you have already trained.
4. Run dataset preparation. It reconstructs GoEmotions and compares the prepared split hashes against each model's recorded training metadata. Stop on a mismatch; recover the original dataset revision or splits rather than bypassing validation.
5. Run prediction caching. This performs inference on validation/test once per model, without retraining. Default evaluation now includes macro, weighted and micro F1.
6. Run threshold analysis. This searches validation predictions only, then evaluates frozen default/global/per-emotion threshold configurations on test. It writes per-class precision/recall/F1/support, 2×2 confusion matrices, and errors with missed labels/false alarms. Up to 30 public test-text examples per method are included when the exact source test file is provided.
7. Run the final download cell. Keep `moodmentor-evaluation-results.zip` together with your original model ZIPs. Reports are stored temporarily under `/content` until downloaded.

The default deployment method is declared as global threshold tuning before test evaluation. Do not repeatedly inspect test results to select a new threshold or tune parameters. The original validation set selected the training epoch and is reused here for threshold tuning; disclose this limitation. The test set is the final evaluation.

## What the report package contains

- `comparison.md`: actual measured test macro/weighted/micro F1 for each available model and threshold configuration.
- `reports/<architecture>/goemotions-validation` and `goemotions-test`: baseline metrics and cached probabilities. Caches contain text hashes, not the full raw dataset.
- `reports/<architecture>/threshold-analysis/thresholds.json`: validation-tuned settings and checkpoint/data provenance.
- `test_metrics.json`, `per_class_*.csv`, `errors_*.json`: numeric results, per-emotion confusion counts, and error samples.
- `threshold_comparison.png`, `per_emotion_f1.png`, `confusion_*.png`: charts generated from the measured test predictions.
- Environment, hardware and model provenance. A scalar `distilbert-deployment-threshold.json` is supplied for the application's existing scalar-threshold interface. It does not modify your original model ZIP or local application configuration.

SemEval and ISEAR remain separate external evaluations requiring their own datasets. This notebook does not download or substitute those datasets and does not claim their targets are met.

## Software verification

Eight threshold/weighted-metric tests and seven existing evaluation tests passed locally. Plot generation is checked with synthetic arrays; those synthetic charts are not benchmark evidence. Notebook code cells are syntax-checked and contain no fabricated execution results. Actual trained-model inference and the Colab workflow must still run to produce measured results.
