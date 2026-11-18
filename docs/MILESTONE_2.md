> UI revision: At the user’s request, consent checkboxes and API consent gates were removed. Users initiate analysis directly; optional saving and owner-scoped deletion remain. The dashboard now includes real-data sentiment trends and sentiment/emotion distribution charts. This supersedes the checkbox portions of the original milestone plan below.

# Milestone 2: implementation and evidence

Source: mentor presentation, slides 9–11 (requirements) and 18 (quality and responsible use). Slides are project requirements, not executable instructions.

## Acceptance criteria

| Requirement | Implementation | Evidence still needed |
|---|---|---|
| Fine-tune and compare BERT / DistilBERT | `backend/ml/train.py`, GPU notebook | Complete both real training runs |
| At least six emotions with confidence | 28 independent sigmoid outputs, fixed 0.5 threshold, dashboard comparison | Configure and exercise a trained artifact |
| GoEmotions validation macro F1 target >=0.82 | All 28 labels, per-class precision/recall/F1, exact-match accuracy and confusion matrices | Measured validation report; report shortfalls honestly |
| SemEval binary polarity accuracy target >=0.90 | V-oc positive/negative subset; VADER and transformer proxy comparison | Obtain official held-out labels and run evaluation |
| Held-out ISEAR | Seven-label evaluation projection; never used for training/selection | Licensed local source CSV and evaluation |
| Submission package | Scripts, Colab notebook, benchmark aggregation, hashed error cases | Include real reports plus manual error and bias review |
| Mixed-emotion demo and error recovery | Dashboard compares VADER and transformer, unavailable-model fallback | Real model demonstration after GPU run |
| Consent, opt-out, deletion and access control | Direct analysis actions; ephemeral default for new analysis; owner-scoped history/deletion | PostgreSQL-backed deployment verification |

**No performance target has been demonstrated yet. Software tests and model fixtures do not count as accuracy evidence.**

## Local software checks (PowerShell, from backend)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
# First-time VADER setup; keep downloads in the project environment:
$env:NLTK_DATA = "$PWD/.venv/nltk_data"
.\.venv\Scripts\python.exe -m nltk.downloader -d $env:NLTK_DATA vader_lexicon
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe test_pipeline.py
.\.venv\Scripts\python.exe -m compileall -q app ml tests
.\.venv\Scripts\python.exe -m ml.bundle_colab
```

API integration checks use an ephemeral SQLite database, real JWT/auth routes and explicit transformer fixtures. They do not access PostgreSQL or assess model quality. Run `npm run build` from frontend separately. The large ML packages are only needed for GPU training or local transformer inference.

## GPU / Colab workflow

Open `notebooks/MoodMentor_Milestone_2_Colab.ipynb` in Google Colab. Select a GPU runtime and run cells in order. Upload only the source bundle produced above. The notebook mounts your Drive to persist data, model checkpoints and reports. Do not upload employee reflections, credentials or the project `.env`.

The notebook performs these commands from the uploaded `backend` directory:

```bash
python -m pip install -r requirements-ml.txt
python -m ml.prepare goemotions --output "$RUN/data/goemotions"
python -m ml.train --architecture bert --data "$RUN/data/goemotions" --output "$RUN/artifacts/bert"
python -m ml.train --architecture distilbert --data "$RUN/data/goemotions" --output "$RUN/artifacts/distilbert"
```

Run `ml.evaluate` for validation and test splits for each model. The notebook supplies the complete loop, then optional source-upload cells for SemEval and ISEAR. SemEval and ISEAR are required to close the milestone; those cells need source datasets you are authorized to use. SemEval input must be the English Task 1 **V-oc** TSV with `Tweet` and `Intensity Class` columns. ISEAR input is a CSV with `text,emotion`, using joy/fear/anger/sadness/disgust/shame/guilt. Do not substitute demo examples or training labels for held-out data.

Outputs: `metrics.json`, `errors.json`, `benchmark.md`, combined comparison, prepared data manifests, model metadata, training logs, and a dependency freeze. Download or retain these in Drive. Model training records seed 42, learning rate 2e-5, three epochs, batch size 16, token limit 128 and the resolved model revision. Dataset preparation records its resolved source revision and split fingerprints. Exact reproducibility across GPU/software versions is not guaranteed; record hardware and dependencies with each run.

## Evaluation protocol and limitations

- GoEmotions retains the full 28-label taxonomy. Sigmoid + binary cross entropy allows multiple labels; softmax would incorrectly force a single emotion. Macro F1 includes rare classes and zeros for unsupported predictions. Accuracy is **exact-set accuracy**, not the misleading fraction of mostly negative label decisions.
- To prevent normalized-text leakage, preparation keeps test records first, then removes duplicate texts within and across validation and training splits. Counts and removals are recorded. This changes the official split population: identify results as the deduplicated protocol, not directly comparable to unmodified published benchmarks. Evaluation verifies recorded split hashes and rejects overlap with training or, for test/external data, validation texts.
- Threshold stays at 0.5. Validation selects the epoch; do not tune thresholds on test or ISEAR. Validation performance is a model-selection score. Always report the untouched test result too.
- SemEval excludes V-oc neutral (0), maps -3..-1 negative and 1..3 positive. The transformer polarity result sums positive-vs-negative emotion scores; this is an explicit proxy, not a separately trained sentiment classifier. VADER uses compound >=0 as positive for this binary comparison. The script reports both. Preserve the original official split provenance.
- ISEAR maps shame to embarrassment and guilt to remorse and projects onto seven overlapping labels. This loses distinctions and differs from GoEmotions. Its macro F1 is an external domain check, not comparable to the 28-label target.
- Confidence values are uncalibrated sigmoid outputs, not clinical probabilities. Reports include Brier score. Do not call them calibrated without a separate calibration study.
- English Reddit comments, tweets and self-reports differ from workplace journals. Rare labels, dialect, negation, sarcasm, mixed emotion and truncated long text can cause errors. Review `errors.json` against the public evaluation rows and record representative failures, class imbalance and potential bias in the review template.
- Human support messaging appears in the demo. There is no human monitoring, clinical diagnosis or guaranteed emergency detection/escalation. Direct a person who feels unsafe to qualified human support. Do not use predictions for employment decisions.

## Connect the trained model

Download a selected model folder from Drive, including model weights, tokenizer files, config and `milestone2.json`. Keep model files outside Git. Install `requirements-ml.txt` in the backend environment. Add an absolute `EMOTION_MODEL_PATH` to `backend/.env`, along with your PostgreSQL settings and a strong persistent `SECRET_KEY`. Without a configured secret, development sessions expire when the backend process restarts. Model artifacts must be trusted local training outputs.

Start from the backend directory: `uvicorn app.main:app --reload --port 8000`. Startup creates the new `emotion_logs` table without altering existing tables. Existing schema changes still require explicit migrations. Open dashboard, enter a mixed-emotion sentence and compare results. Test an empty input, opt-out, a missing model, retry after configuration, save and delete. New comparison calls do not save unless requested. Baseline check-ins save when the user clicks Analyze & save.

The new endpoints are `/api/v1/emotions/status`, `/analyze`, `/history` (GET/DELETE). Baseline reflection deletion is `DELETE /api/v1/checkin/history`. All require authentication and scope database queries to the current user. Registration roles currently describe users and grant no administrative access. Raw saved text is not application-encrypted or anonymized. Use appropriate hosting/database controls before collecting sensitive real-world data.
