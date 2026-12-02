# MoodMentor - Milestone 2 documentation

AI-Based Employee Wellness Management Platform

Prepared by: **Hrishikesh D. Nayak** | 30 November 2026

## Introduction and milestone scope

Milestone 2 extends MoodMentor from word-based sentiment to contextual multi-label emotion recognition. A reflection can contain more than one supported emotion, so the classifier must evaluate each label independently rather than force a single winning category.

The deployed architecture is DistilBERT only, following the revised project scope. Its current six labels are Joy, Sadness, Anger, Fear, Disgust and Optimism. Earlier GoEmotions experiments used different label sets, including Neutral. Those results remain historical evidence and are not directly comparable to the current task.

This retrospective report describes the current implementation and preserved experiment notes as of 30 November 2026. It does not claim that an aspirational target was achieved. The present descriptive test macro F1 is 74.10%; the 85% goal remains unmet.

## Objectives, highlights and stack

| Objective | Implementation |
|---|---|
| Multiple emotions per input | Independent sigmoid scores and per-label selection |
| Compact local inference | Local DistilBERT with CPU support |
| Compare with sentiment | Separate VADER output in mixed mode |
| Preserve provenance | Model metadata, source/split hashes, label order and thresholds |
| Inspect errors | Macro/micro/weighted F1 and per-class reports |
| Handle unavailable model | Explicit error state and retry; no fabricated mixed result |
| Support UI integration | Current analysis, ranked scores and emotion mix |

PyTorch and Transformers load trusted local weights and tokenizer files. Scikit-learn is used by offline evaluation/head-fitting tools, not required for the exported classifier's inference path. The API remains FastAPI; the interface remains Next.js/React.

## Dataset preparation and experimental history

Early experiments used GoEmotions and a six-label grouped taxonomy. The preserved balanced run produced approximately 65.91% test macro F1 with a global threshold. Fear and Disgust had fewer positive training examples than Joy, and manual review showed contextual and label-boundary errors. Lowering the number of rows alone would not establish better generalization.

The current artifact instead comes from the project's SemEval-2018 English E-c transfer/selection experiment. It retains a common population of 6,837 training, 886 validation and 3,259 test examples after normalized duplicate removal with test > validation > training priority. One training duplicate was removed; official test rows were retained.

Optimism replaced Neutral through a train/validation comparison of eligible candidate output heads. The final six-label population keeps examples without any selected emotion as valid all-negative targets, including source-neutral texts. It does not remove difficult test examples or relabel them to improve a score.

The source test had been inspected during earlier development. The current test result is therefore a descriptive comparison on a previously inspected test, not a fresh blind benchmark. Dataset, label set and population changed from the earlier GoEmotions result; the difference cannot be attributed to a controlled model-only improvement.

## Model training and output-head selection

**Multi-label formulation.** Original fine-tuning tools use independent binary targets rather than softmax classes. Binary cross-entropy supports co-occurring labels. Validation selects model/threshold choices; a held-out test is not used for repeated tuning.

**Current exported artifact.** The selection procedure reuses the preceding validation-selected DistilBERT encoder and pre-classifier. It compares original or regularized logistic output heads on training/validation data; it does not perform new encoder training in this head-selection stage. The five common emotions are retained, and eligible sixth-label candidates are ranked on validation.

**Threshold export.** Validation-selected thresholds are absorbed into the native classifier biases. Runtime uses the exported six-output DistilBERT with a scalar 0.5 threshold. This is part of the saved artifact's protocol; an old threshold file must not be applied again to the exported scores.

**Provenance.** milestone2.json records taxonomy, label order, source and parent hashes, head selection and inherited training details. The weights SHA-256 is 7af8e4fbb7c0afae6ca1249d0d3acd18c2d18f0e5acc0b93175e7a2955bf3f6f. Keep config, tokenizer, metadata and weights together.

## Code implementation and runtime flow

| Module | Responsibility |
|---|---|
| backend/ml/prepare.py | Historical dataset preparation entry point |
| backend/ml/prepare_semeval_ec.py | SemEval E-c preparation and protocol |
| backend/ml/select_sixth_emotion.py | Validation-based replacement/head selection |
| backend/ml/metrics.py | Multi-label evaluation |
| backend/app/nlp/taxonomy.py | Explicit label sets and artifact compatibility |
| backend/app/nlp/emotion_engine.py | Local model loading and formatted predictions |
| backend/app/nlp/inference_queue.py | Bounded inference batching |
| frontend/src/components/ReflectionAnalyzer.jsx | Mode selection and current results |

1. Validate/extract the reflection and preprocess readable text.
2. Compute VADER sentiment separately.
3. Load the local model and verify declared labels, taxonomy and multi-label configuration.
4. Tokenize within the artifact's length limit and run model inference.
5. Apply independent sigmoid scores and the artifact's selection threshold.
6. Return all selected supported emotions, full scores and metadata; save only when requested.

No selected label means no clear supported emotion. It does not automatically add Neutral. Uncalibrated scores can overlap and need not sum to 100%.

## Measured evaluation and error interpretation

| Metric | Current six-label result |
|---|---|
| Validation macro F1 | 75.37% |
| Descriptive test macro F1 | 74.10% |
| Test micro F1 | 74.81% |
| Test weighted F1 | 74.90% |
| 85% macro-F1 target | Not achieved |

| Emotion | Test F1 |
|---|---|
| Joy | 82.37% |
| Sadness | 69.55% |
| Anger | 76.99% |
| Fear | 71.38% |
| Disgust | 73.57% |
| Optimism | 70.74% |

Macro F1 averages the label F1 scores equally; weighted F1 depends on support, and micro F1 aggregates decisions. None is interchangeable with ordinary accuracy. The per-label values are rounded; calculate the aggregate from the original predictions, not the rounded table.

Known errors include missed secondary emotions, anger/disgust overlap, sympathetic language, missing context, negation and sarcasm. A sentence explicitly mentioning two emotions can still receive only one selected prediction. This is a model error to review, not a reason to invent a second confidence value. Threshold changes need validation and a new frozen evaluation protocol.

Source record: docs/SIXTH_EMOTION_SELECTION.md and the artifact metadata. This report reproduces saved measurements; it does not claim a new training or accuracy run was performed during documentation.

## Integration, setup and demonstration

Install the project's ML dependencies and configure the absolute local model path in backend/.env. Refer to docs/DEPLOYMENT.md for complete API/database/frontend setup.

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -e ".[api,ml,test]"
.\backend\start.ps1
```

Choose Mixed emotions on the reflection form. A useful illustrative input is: "I am pleased with our progress, but worried about the next deadline." Treat the result as an uncertain prediction, not a guaranteed pair of labels. Save, reopen the journal entry and confirm that original scores are retrieved rather than recomputed.

![Current mixed-analysis interface using the local model](../output/milestone4/screenshots/mixed-analysis.png)

The emotion donut displays relative scores among selected labels. It is not a probability distribution over mutually exclusive emotions. The adjacent ranked list provides the actual individual model scores. VADER is labelled separately so contradictory sentiment does not become a misleading overall wellbeing statement.

## Verification, recovery and limitations

The cumulative 124-test backend suite and frontend production build passed in the final local verification. The recorded real browser/API workflow used the trained model with PostgreSQL and verified mixed scoring, persistence and saved retrieval. These software checks are separate from the dataset F1 measurements above.

Model loading rejects inconsistent taxonomy/label metadata. A missing or invalid artifact produces an explicit unavailable state; the user can correct dependencies/path, restart and retry. A VADER result may remain visible while mixed analysis is unavailable, but it is not presented as successful transformer analysis. Queue overload is retryable rather than silently dropping requests.

Current scores are uncalibrated; high confidence does not prove correctness. English social-media training differs from workplace reflections, and long text may be truncated. Validation-based sixth-label selection does not establish an optimal universal emotion taxonomy. An independent, newly annotated evaluation is needed for a fresh blind performance claim.

Milestone 2 provides operational multi-label DistilBERT integration with explicit provenance and honest evaluation. Future improvements should target representative mixed-emotion data and calibration while preserving a frozen evaluation set and reporting all supported labels.
