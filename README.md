# MoodMentor

AI-Based Employee Wellness Management Platform: private reflection, VADER sentiment, local multi-label DistilBERT emotions, optional curated suggestions, saved trends and searchable journal history.

## Final documentation

- [Milestone 1 foundation report](docs/MILESTONE_1_DOCUMENTATION.md), [Milestone 2 model report](docs/MILESTONE_2_DOCUMENTATION.md) and [Milestone 3 recommendations/API report](docs/MILESTONE_3_DOCUMENTATION.md)
- [Milestone 4 implementation and usage guide](docs/MILESTONE_4.md)
- [Installation and deployment](docs/DEPLOYMENT.md)
- [API reference](docs/API_REFERENCE.md) and [architecture/data contracts](docs/ARCHITECTURE.md)
- [Known limitations](docs/LIMITATIONS.md) and [review/demo notes](docs/MILESTONE_4_REVIEW.md)
- PDF, recording, packages, export samples and measured evidence: `output/milestone4/`

## Install the Python library / CLI

From the repository root on Windows:

```powershell
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install .
.\backend\.venv\Scripts\moodmentor.exe setup
.\backend\.venv\Scripts\moodmentor.exe doctor
.\backend\.venv\Scripts\moodmentor.exe analyze --text "I appreciate our progress today."
```

The wheel can be installed independently of the repository. The CLI does not require PostgreSQL. Setup explicitly downloads the VADER lexicon once. Analysis is local; no remote inference is used.

```python
from moodmentor import MoodMentor
with MoodMentor(mode="vader") as mentor:
    result = mentor.analyze("I appreciate our progress today.")
```

Mixed mode requires the `[ml]` extra and the separately supplied model archive. Pass `--mode mixed --model C:/path/to/model`. The current labels are Joy, Sadness, Anger, Fear, Disgust and Optimism. Missing models produce an explicit error; there is no silent mixed-to-VADER fallback.

## Batch processing and exports

With the environment activated, or using the full executable path above:

```powershell
moodmentor batch --input examples/demo_entries.csv --output results.json
moodmentor batch --input examples/demo_entries.csv --format csv --output results.csv
moodmentor batch --input examples/demo_entries.csv --format pdf --output results.pdf
moodmentor benchmark --input examples/benchmark_500.jsonl --mode mixed --model C:/path/to/model --batch-size 32 --output benchmark.json
```

CSV/JSONL inputs use one `text` value per row; `--column` selects another field. Entries must be readable and at most 10,000 characters. Examples are synthetic demonstration/throughput inputs, not model-accuracy data.

## Run the web application

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -e ".[api,ml,test]"
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.local.example frontend/.env.local
```

Edit the backend environment with a stable random secret, actual PostgreSQL connection and absolute model path. Create the database once. Then, from the root:

```powershell
.\backend\start.ps1
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`; API docs are at `http://localhost:8000/docs`. Development uses `.next-dev`; production builds use `.next`. Layout runs independently; account data and analysis require the API. The UI includes light/dark themes, VADER/mixed current results, trends, searchable/filterable paged history, PDF/CSV downloads, editable suggestion feedback and password-confirmed account deletion.

## Testing and measured results

Run `python -m unittest discover -s tests -v` from `backend` after installing the test/training dependencies. Run `npm run build` from `frontend`. `tools/run_m4_checks.py` captures both checks; `backend/tools/verify_milestone4_local.py` verifies PostgreSQL in its own disposable database and provides an isolated demo API. The CI workflow includes package/API contracts and frontend building.

Read the actual test counts and timings in `output/milestone4/evidence/`. The successful local 500-entry mixed CLI benchmark used batch 32; the initial batch-8 miss is retained. Batch throughput is not HTTP p95. Current emotion macro F1 is a previously measured descriptive 74.10% on the separately defined six-emotion task, not 85%. Details and scope are in the final guide.

## Privacy and limitations

Analysis is user-initiated; temporary results are not stored. Saved records are owner-scoped database text, not application-level encrypted/anonymized fields. Admin views are aggregate only. Private filtered exports include saved feedback and should be managed as account data. Deletion removes live records; backups and previously downloaded files need separate retention. Outputs are uncertain language estimates, not diagnosis or emergency monitoring. Suggestions are curated; stored feedback does not automatically train or personalize the model. See the limitation register before deployment.
