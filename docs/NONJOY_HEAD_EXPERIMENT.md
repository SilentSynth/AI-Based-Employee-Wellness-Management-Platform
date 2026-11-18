# CPU experiment for the five weaker outputs

This experiment uses the existing trained six-category DistilBERT. It does not download a new model, change the taxonomy, remove difficult examples, generate labels, or move validation/test examples into training.

## Evidence from the local data

| Label | Training positives | Training positives with another label | Baseline validation F1 (approximately) |
|---|---:|---:|---:|
| Joy | 17,220 | — | 0.83 |
| Sadness | 3,250 | 795 | 0.65 |
| Anger | 5,562 | 1,091 | 0.60 |
| Fear | 722 | 150 | 0.67 |
| Disgust | 790 | 275 | 0.52 |
| Neutral | 14,156 | 1,087 | 0.73 |

The actual validation error review found apologies/sympathy marked as Neutral or Joy but predicted as Sadness; criticism/profanity marked as Disgust or Neutral but predicted as Anger; and indirect Disgust missed as Neutral or Joy. These observations suggest problems with contextual distinctions and coverage. They do not prove every disputed annotation is wrong.

Training-only word counts support this interpretation: 573 of 725 examples containing “sorry” include Sadness, whereas the validation errors include routine apologies without that label. Of 240 training examples containing “weird”, 61 include Disgust, 62 Anger, and 67 Neutral. Labels overlap, so those counts are not mutually exclusive. Keyword rules would not resolve these distinctions reliably.

The original `training_log.json` also shows overfitting in later epochs: validation macro F1 was 0.65075, 0.66606, 0.65237 and 0.64316 in epochs 1–4. Validation loss increased from 0.30326 at epoch 2 to 0.37578 at epoch 4 while training loss decreased. Training correctly selected the best checkpoint; adding more epochs alone is not supported by this evidence.

## Experiment

`backend/ml/refit_heads.py` extracts the 768-dimensional input to the existing final classifier. The trained encoder and pre-classifier are frozen; dropout is disabled for extraction. Cached validation features must reproduce the original model probabilities to within 0.0001 before training features are extracted.

For each output except Joy, fit logistic-regression heads using original training labels only: C in {0.01, 0.1, 1}, with either unweighted loss or square-root class weighting capped at 3. Include the original head as a candidate. Validation selects each head and its decision threshold. Changes below 0.005 validation F1 are rejected. Joy's original weight and bias are preserved exactly.

The selected thresholds are folded into the corresponding classifier biases (`bias -= logit(threshold)`). This makes the exported DistilBERT work with the project's existing scalar threshold of 0.5. Scores are uncalibrated decision scores, not calibrated probabilities. Independent sigmoid outputs retain multiple emotions and do not force Neutral exclusivity.

The script exports `validation_comparison.json`, `validation_errors_for_review.csv`, feature caches, and a normal Hugging Face model directory with MoodMentor metadata. Cache stamps bind features to the exact model and rows; incomplete extraction is not treated as complete.

## Run from backend

```powershell
.\.venv\Scripts\python.exe -u -m ml.refit_heads --model ..\MoodMentor-Finalise-20261106-122123\uploaded-model\model --data ..\MoodMentor-Finalise-20261106-122123\data\goemotions --validation-cache ..\MoodMentor-Finalise-20261106-122123\reports\validation\predictions.npz --output artifacts\nonjoy-head-refit --threads 4 --batch-size 64
```

Do not launch a second instance against the same feature cache while one is running. Feature extraction and head fitting can be resumed after an interruption, provided the model, data and output location remain unchanged. An already exported experiment requires a fresh output directory.

A second validation-only experiment can reuse the completed features with `--feature-cache artifacts/nonjoy-head-refit --seed-candidate artifacts/nonjoy-head-refit/model --svm-only --output artifacts/nonjoy-margin-refit`. It includes the first candidate and original heads, then tests linear squared-hinge/margin heads with C in {0.001, 0.01, 0.1} and the same two weighting policies. The learned coefficients are exported into the existing DistilBERT linear output layer; inference does not require an SVM runtime or another encoder. This is a different head-training objective, not a separate deployed model. Choose using validation before test evaluation.

After the candidate is frozen, evaluate it once using `ml.evaluate` on the unchanged test file, at the exported threshold of 0.5. Compare per-label and macro F1 against the original model. Selection gains on validation are not proof of test gains. Because the existing test has been inspected in earlier work, report it as a descriptive comparison rather than a new blind benchmark. No score, completion time, or 85% target is guaranteed.

## Measured outcome

The logistic-head experiment increased validation macro F1 from 0.666024 to 0.671187. Including linear-margin heads increased it to 0.672147. Joy, Anger and Neutral retained their original heads; Sadness and Disgust used logistic heads and Fear used a margin-trained linear head. Neither the fixed-threshold nor validation-threshold-tuned nonlinear residual experiment produced an additional qualifying gain for Anger or Neutral; no residual adapters were selected for deployment.

The frozen candidate's test results were:

| Category | Original F1 | Candidate F1 |
|---|---:|---:|
| Joy | 0.844059 | 0.844059 |
| Sadness | 0.618280 | 0.626016 |
| Anger | 0.585052 | 0.585052 |
| Fear | 0.638095 | 0.642857 |
| Disgust | 0.539130 | 0.517766 |
| Neutral | 0.729846 | 0.729846 |
| **Macro F1** | **0.659077** | **0.657599** |

Exact values and precision/recall are in `backend/artifacts/nonjoy-margin-refit/comparison/paired_test_comparison.json`; use those rather than this rounded table. Validation gains did not generalise to aggregate test macro F1, so the candidate was not promoted. The original model is preserved in `backend/artifacts/distilbert-workplace6-stable`, and `backend/.env` configures that model for the application.

The baseline's training macro F1 was 0.761799; Disgust training F1 was 0.6082. Those are training diagnostics, not benchmark scores. Alongside later-epoch overfitting and ambiguous validation/training examples, this indicates that more head fitting alone is not a demonstrated route to the 85% macro-F1 target. The next substantive intervention needs independently reviewed training labels/coverage or renewed encoder training, followed by independent evaluation. Do not select individual output heads by their test results to construct an apparently better benchmark.
