# Six-category GoEmotions experiment

This optional experiment uses Joy, Sadness, Anger, Fear, Disgust and Neutral: **five emotions plus Neutral**, as agreed in the chat. It is a different task from the original 28-label benchmark. Mentor approval is needed if it will replace that benchmark or a requirement for six actual emotions.

## Filtering fixed before training

- Use the existing filtered `google-research-datasets/go_emotions`, `simplified` source and its original split assignments.
- Merge labels with `app/nlp/taxonomy.py`: excitement/love/etc. become Joy; remorse/grief/etc. become Sadness; annoyance/disapproval become Anger; nervousness becomes Fear.
- Surprise, realization, confusion and curiosity have no output in this experiment. Drop examples containing only those labels. For mixed examples, retain all other mapped labels. Never convert an excluded label into Neutral.
- Remove text empty after preprocessing and normalized duplicates. Keep test copies first, then validation, then training. Keep difficult examples, disagreement not excluded by the source protocol, rare labels and multi-label examples.
- Do not downsample easy/hard cases or alter test composition in response to predictions. Do not balance the test set to raise the score.
- `manifest.json` records before/after counts, unreadable/duplicate/out-of-taxonomy exclusions, source revision, mapping and per-category support. Scores must be described as the reduced, filtered taxonomy rather than full GoEmotions scores. Reusing previously inspected official test texts must be disclosed.

## Colab

Open `notebooks/MoodMentor_Workplace6_Colab.ipynb`, choose a GPU runtime and upload the refreshed `backend/artifacts/moodmentor-colab-source.zip`. Run cells in order. The notebook trains DistilBERT only, caches validation/test predictions, and generates validation-selected threshold reports. External datasets are excluded from this active workflow at the user’s request.

Equivalent commands from backend:

```bash
python -m ml.prepare goemotions --taxonomy workplace6 --output data/workplace6
python -m ml.train --architecture distilbert --taxonomy workplace6 --data data/workplace6 --output artifacts/distilbert-workplace6
python -m ml.evaluate --model artifacts/distilbert-workplace6 --dataset goemotions --split validation --data data/workplace6/validation.jsonl --output reports/workplace6/validation --save-predictions
python -m ml.evaluate --model artifacts/distilbert-workplace6 --dataset goemotions --split test --data data/workplace6/test.jsonl --output reports/workplace6/test --save-predictions
python -m ml.thresholds --validation reports/workplace6/validation/predictions.npz --test reports/workplace6/test/predictions.npz --source-data data/workplace6/test.jsonl --output reports/workplace6/thresholds
```

Use new output folders. Do not overwrite old models or data. Existing defaults still support old 28-label artifacts. A six-category trained folder can be connected with `EMOTION_MODEL_PATH`; the application reads its declared label list. It accepts scalar thresholds only; do not put per-emotion vectors in the scalar metadata field. Report macro, micro and weighted F1 separately. No 82% result is promised or manufactured.

Current model scope: DistilBERT only, with independent sigmoid outputs and multi-hot training labels. A sentence may return Sadness and Fear together; prediction is not restricted to a single top label.


## Improve the measured 66.01% macro F1 baseline

Use `notebooks/MoodMentor_Workplace6_Improve_Colab.ipynb` with a fresh source bundle. It compares four DistilBERT candidates (two learning rates and unweighted/mildly weighted loss), warmup, up to six epochs, early stopping and mixed precision. Candidate selection uses validation macro F1 only. The notebook freezes the model choice before test inference. Global validation-tuned thresholding is predeclared for deployment; per-emotion threshold test results are descriptive comparisons. All runs use unchanged six-category data rules. No hard cases are removed and no score is fabricated. Four candidates may take multiple GPU hours. No 90% result is guaranteed.

Models are downloaded immediately after each completed training run. Outputs under /content are temporary: keep the downloads before ending the runtime. The test set has already been inspected in earlier experiments; disclose this limitation. Keep the prior baseline model and reports. SemEval and ISEAR are excluded from the active six-category notebooks. Archived scripts remain available; this narrowed scope differs from the original presentation requirements.
