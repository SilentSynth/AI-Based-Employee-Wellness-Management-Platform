# Selecting an emotion to replace Neutral

## Scope and fixed protocol

The user requested the replacement most likely to raise macro F1. This experiment compares **Love, Optimism, Anticipation, Pessimism, Surprise and Trust** on training/validation data only. It does not rank candidates by test scores. Results are specific to this fixed CPU/DistilBERT experiment, not a universal ranking of emotions.

The five fixed outputs remain Joy, Sadness, Anger, Fear and Disgust. The existing six-label SemEval encoder's five test F1 scores averaged about 74.1%; even a perfect sixth output would only produce about 78.4% macro F1 if those five outputs stayed unchanged. Replacing Neutral alone therefore cannot establish 85% for that checkpoint.

Source: [SemEval-2018 Task 1 English E-c](https://aclanthology.org/S18-1001/), the already-downloaded official archive. This is the original human-annotated E-c source. Its aggregate binary flags do not provide per-example individual-annotator agreement, so no new agreement measurements are invented.

1. Keep the full official text population, apart from normalized duplicate removal with priority test > validation > train. **No candidate-dependent example filtering.**
2. Preserve texts with no selected emotion as valid all-negative targets, including genuine neutral texts and texts expressing only other emotions. Do not relabel them as the chosen emotion or discard them to raise F1.
3. Require at least 100 training positives and 25 validation positives for a replacement to be eligible.
4. Extract frozen DistilBERT classifier-input features. The encoder/pre-classifier come from the preceding validation-selected SemEval transfer candidate. No new encoder training or external model is used.
5. Refit the five fixed output heads using the full training population, with their original heads as controls. Compare logistic C in {0.1, 1}, unweighted and square-root positive weights capped at 4. A change requires validation F1 gain >=0.005. Reject fits that report non-convergence.
6. Fit each eligible replacement using the same head grid and training/validation texts. Threshold grid: 0.1–0.9 at 0.025 intervals. Ties prefer thresholds closest to 0.5.
7. Choose the replacement with the highest validation F1; ties use validation support and then alphabetical name. The five fixed output heads are shared across these comparisons.
8. Freeze the chosen six heads/labels/thresholds before evaluating the test. Fold thresholds into classifier biases and export a normal six-output DistilBERT using scalar threshold 0.5. Validate that export preserves all validation decisions.
9. Evaluate only the selected replacement's six-label model on the full test population. Other candidate test F1 scores are not computed or ranked.

The source SemEval test was inspected in prior project work, and the decision to change the taxonomy follows that development. Consequently this is a **descriptive comparison on a previously inspected test**, not a new blind benchmark. It changes both the label set and the evaluated population compared with the earlier 64.71% projected result; do not present the difference as a controlled improvement on the same task. A new independent evaluation is required for a fresh blind benchmark claim.

## Compatibility

New taxonomies use explicit names such as `semeval6_optimism`; legacy `workplace6` retains Neutral so old checkpoints/history remain readable. Native SemEval labels are not passed through the old GoEmotions grouping map. Empty target lists require explicit opt-in in data loading/training; legacy dataset checks remain strict.

The runtime remains DistilBERT with independent sigmoid outputs. Multiple emotions can be selected. No detected output means **no clear supported emotion**, rather than an automatic Neutral emotion label. VADER's Neutral sentiment output remains a separate concept.

Original tweets, prepared data, feature arrays, fitted model artifacts and prediction reports remain local/ignored under the source's no-redistribution terms.

## Reproduce from backend

```powershell
.\.venv\Scripts\python.exe -u -m ml.select_sixth_emotion `
  --archive data/semeval_ec_source/SemEval2018-Task1-all-data.zip `
  --model artifacts/semeval-ec-six-cpu-20261120/model `
  --output artifacts/semeval-sixth-selection-20261120 --threads 2
```

Feature extraction can resume with matching source/checkpoint/row stamps before a model is frozen. A completed frozen model requires a fresh output folder; the runner refuses to repeat its test automatically.

## Measured choice and integration

**Chosen replacement: Optimism.** This was the highest-scoring eligible replacement on validation, before the chosen new task was evaluated on test.

| Replacement | Training positives | Validation positives | Validation F1 |
|---|---:|---:|---:|
| **Optimism** | 1,984 | 307 | **72.70%** |
| Love | 699 | 132 | 59.78% |
| Surprise | 361 | 35 | 44.44% |
| Anticipation | 978 | 124 | 40.83% |
| Pessimism | 795 | 100 | 39.22% |
| Trust | 357 | 43 | 22.95% |

The common population retained 6,837 training, 886 validation and 3,259 test examples. One duplicate was removed from training; no official test example was removed. The selected six-label test includes 117 examples with no selected emotion, including all 75 genuinely source-neutral examples. They remain all-negative targets.

| Selected six-emotion model | Result |
|---|---:|
| Validation macro F1 | 75.37% |
| Descriptive test macro F1 | **74.10%** |
| Test micro F1 | 74.81% |
| Test weighted F1 | 74.90% |
| 85% macro-F1 target | **Not achieved** |

| Emotion | Test F1 |
|---|---:|
| Joy | 82.37% |
| Sadness | 69.55% |
| Anger | 76.99% |
| Fear | 71.38% |
| Disgust | 73.57% |
| Optimism | 70.74% |

This result must not be described as an unchanged-benchmark increase from 64.71% or 65.9%. Both the label set and evaluation population changed. The 85% target remains unmet.

## Application configuration

The model was verified through the actual `EmotionEngine` with taxonomy `semeval6_optimism` and exactly these six outputs: **Joy, Sadness, Anger, Fear, Disgust, Optimism**. Two illustrative inputs returned Joy + Optimism and Fear + Optimism respectively; these manual checks are not benchmark examples/results.

`backend/.env` now selects `backend/artifacts/semeval-sixth-selection-20261120/model`. Restart the backend to replace its in-memory model. The frontend has a distinct Optimism color, the VADER/emotion disagreement explanation recognizes Optimism, and the recommendation service supplies an optional hope/planning card for it. API tests verify that Optimism labels and recommendation tags persist correctly.

VADER can still report Neutral sentiment. Historical analyses can still contain the older Neutral emotion label and retain their original results. No journal history was deleted or relabelled. The previous model remains at `backend/artifacts/distilbert-workplace6-clause`; select that path in `EMOTION_MODEL_PATH` and restart to roll back.

The new native taxonomies remain separate from legacy `workplace6`. New no-emotion records require explicit opt-in during dataset loading and positive-weight calculation, keeping legacy validation behavior unchanged.

Verification: the 100-test backend suite and frontend production build passed, followed by five focused sixth-emotion/metadata tests after final provenance cleanup. **13 PostgreSQL integration tests passed** in a disposable database. Real authenticated HTTP measurements on the new model used 100 requests per case after five warm-ups, two CPU math threads, the existing FIFO inference batching, and zero request errors:

| Endpoint / mode | p95, concurrency 1 | p95, concurrency 5 |
|---|---:|---:|
| `/analyze`, VADER | 11.33 ms | 48.24 ms |
| `/analyze`, mixed Optimism model | **75.73 ms** | **232.89 ms** |
| `/recommend`, VADER preview | 10.11 ms | 42.63 ms |
| `/history`, 20 synthetic entries | 15.42 ms | 50.78 ms |

All tested cases met p95 <500 ms. These are warm local short-text measurements, not guarantees for cold loading, long documents, different machines or higher load. Raw latency reports are in ignored `backend/reports/milestone3/`; the preceding checkpoint's summary was preserved as `latency-before-optimism-model.json`. Synthetic test feedback is not real pilot evidence.

Local artifacts: `backend/artifacts/semeval-sixth-selection-20261120/` contains `protocol.json`, `validation_selection.json`, `test_metrics.json`, `selected_test_predictions.npz`, the exported `model/`, prepared `data/` and stamped feature caches. The original test report's `deployment_changed: false` describes its measurement stage before the subsequent application-configuration update. Model weights/selected thresholds were not changed after that test evaluation.
