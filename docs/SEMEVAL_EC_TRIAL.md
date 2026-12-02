# SemEval-2018 English E-c: separate six-label CPU trial

## Source and scope

Dataset: **SemEval-2018 Task 1, English E-c (multi-label emotion classification)**.

- Paper: [Mohammad et al. (2018), Affect in Tweets](https://aclanthology.org/S18-1001/).
- [Official archive](https://saifmohammad.com/WebDocs/AIT-2018/AIT2018-DATA/SemEval2018-Task1-all-data.zip).
- Downloaded archive SHA-256: `8979a6ca0bd259ef375a44d812fd434efa799c66bc377e25cda599aa767640eb`.
- Source terms require citation and prohibit redistributing the data. The archive, prepared data, predictions and model artifacts stay in ignored local directories; no original tweet text is included in this document.

This is a new benchmark, not an updated GoEmotions result. It uses a different corpus and direct source emotion labels. The project's earlier SemEval V-oc sentiment evaluation is a different subtask and is not used here.

## Fixed six-label projection

Retain Joy, Sadness, Anger, Fear and Disgust directly. A row is Neutral only when **all eleven original emotion flags are zero**. An example containing only Love, Optimism, Pessimism, Trust, Surprise or Anticipation is outside the projection, rather than Neutral. All combinations of the retained emotions remain multi-label; no argmax or single-emotion conversion is applied.

Official split membership is retained. Normalized duplicates use priority test > validation > train; no text is moved into another split. This is explicitly a deduplicated six-label projection, not the unmodified official 11-emotion benchmark. No examples are dropped because of prediction errors or low model confidence.

| Split | Official rows | Other-emotion-only exclusions | Duplicates removed | Retained | Multi-label |
|---|---:|---:|---:|---:|---:|
| Train | 6,838 | 359 | 1 | 6,478 | 3,273 |
| Validation | 886 | 34 | 0 | 852 | 413 |
| Test | 3,259 | 121 | 0 | 3,138 | 1,457 |

| Label | Training positives | Validation positives | Test positives |
|---|---:|---:|---:|
| Joy | 2,476 | 400 | 1,442 |
| Sadness | 2,008 | 265 | 960 |
| Anger | 2,544 | 315 | 1,101 |
| Fear | 1,242 | 121 | 485 |
| Disgust | 2,602 | 319 | 1,099 |
| Neutral | 204 | 14 | 75 |

Neutral is rare, particularly in validation. Threshold estimates for it are therefore uncertain. Better Disgust coverage does not establish better overall F1, and the 85% target is not guaranteed.

## Predeclared experiment

- Local CPU only, two math threads; seed 42; no model downloads.
- Start from the preserved six-output GoEmotions DistilBERT checkpoint without clause/residual extensions. Verify that none of the new splits overlaps parent training/selection text hashes.
- Evaluate this transferred parent on SemEval validation as the control.
- Train a candidate for **160 optimizer updates**, batch size 16, learning rate 0.00002, square-root positive weighting capped at 4. Freeze embeddings and the first four transformer layers; train the upper two layers and classifier.
- Evaluate all 852 validation examples, ordered by token length to reduce padding. Keep label/row associations and restore original prediction order.
- Fit per-emotion thresholds using validation only, grid 0.05–0.95 at 0.025 intervals; fewer than five validation positives retains 0.5.
- Candidate requires an absolute validation-tuned macro-F1 gain of at least 0.005 over the validation-tuned parent. Otherwise retain the parent control. This gate is independent of the final 85% target.
- Freeze the selected checkpoint and thresholds **before** any model test inference. Fold thresholds into classifier biases so the exported model uses the application's scalar 0.5 threshold; scores remain uncalibrated decision scores.
- Evaluate all 3,138 projected test examples once. Report macro/micro/weighted F1 and all six per-label results, including Neutral. Do not choose another policy based on that test result.
- Keep the deployed application model and `.env` unchanged.

This is a bounded transfer trial, not a completed multi-epoch optimization campaign. A poor result cannot prove that all future SemEval training would fail. A high score is specific to this projected task, not evidence of the same score on GoEmotions or real employee journal entries.

## Reproduce from backend

Obtain the official archive under its access terms; keep it local.

```powershell
.\.venv\Scripts\python.exe -m ml.prepare_semeval_ec `
  --archive data/semeval_ec_source/SemEval2018-Task1-all-data.zip `
  --output data/semeval_ec_workplace6_20261120

.\.venv\Scripts\python.exe -u -m ml.semeval_cpu_trial `
  --model artifacts/distilbert-workplace6-stable `
  --data data/semeval_ec_workplace6_20261120 `
  --output artifacts/semeval-ec-six-cpu-20261120 --steps 160 --threads 2
```

Use fresh output folders for another run. Preparation intentionally rejects existing nonempty output folders. The generic GoEmotions continuation split checks have not been weakened; cross-dataset transfer is isolated in this explicit trial module.

Eight focused tests passed: native multi-label projection, genuine Neutral handling, invalid flags, duplicate split precedence, parent-data isolation, validation-only model selection, threshold folding and distinct source/target provenance. The complete **95-test backend suite passed**. Tiny software-test model scores are not dataset benchmark results.

## Measured result

Completed locally on 20 November 2026. Validation selected the trained candidate:

| Validation-tuned model | Validation macro F1 |
|---|---:|
| Transferred GoEmotions parent control | 57.67% |
| 160-step SemEval candidate | 66.16% |

The selected thresholds, in Joy/Sadness/Anger/Fear/Disgust/Neutral order, were `[0.375, 0.35, 0.425, 0.55, 0.35, 0.5]`. They were folded into the exported classifier before test inference; the exported checkpoint uses scalar threshold 0.5. No test-based threshold or model changes followed.

| Frozen projected test metric | Result |
|---|---:|
| Samples | 3,138 |
| Macro F1 | **64.71%** |
| Micro F1 | 74.52% |
| Weighted F1 | 74.39% |
| Exact label-set match | 48.53% |
| Target >=85% macro F1 | **Not achieved** |

| Label | Test F1 | Test positives |
|---|---:|---:|
| Joy | 82.92% | 1,442 |
| Sadness | 67.85% | 960 |
| Anger | 75.49% | 1,101 |
| Fear | 71.11% | 485 |
| Disgust | 73.11% | 1,099 |
| Neutral | 17.78% | 75 |

Training plus candidate validation/checkpointing took about 333.52 seconds, excluding parent-control validation and final test inference. The candidate trained for approximately 0.395 epochs (160 updates), so this is a bounded trial rather than a fully optimized/converged result. Neutral is the largest measured weakness, consistent with its scarce coverage, but this does not prove coverage is the sole cause.

**Application deployment was not changed.** This different task and corpus cannot be compared directly to the application's approximately 65.9% GoEmotions test macro F1. The trial does not establish that SemEval produces a higher six-label macro F1 or achieves 85%.

Local evidence:

- Prepared manifest: `backend/data/semeval_ec_workplace6_20261120/manifest.json`.
- Frozen protocol and validation choice: `backend/artifacts/semeval-ec-six-cpu-20261120/protocol.json` and `validation_selection.json`.
- Exported model: `backend/artifacts/semeval-ec-six-cpu-20261120/model/`.
- Test metrics and per-class confusion matrices: `backend/artifacts/semeval-ec-six-cpu-20261120/test_metrics.json`.
- Prediction arrays: `backend/artifacts/semeval-ec-six-cpu-20261120/frozen_test_predictions.npz`.
- Console log: `backend/reports/semeval-ec-six-cpu-20261120.log`.

Reports, prepared data and model artifacts remain ignored/local. Any future training should use validation for selection and report subsequent comparisons on this now-inspected test as descriptive; a new independent set is needed for another blind evaluation claim.
