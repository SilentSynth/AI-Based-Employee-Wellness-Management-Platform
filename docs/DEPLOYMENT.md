# Installation and deployment

All Windows commands below start from the repository root. Python 3.12 and Node.js 24 were used for local verification. PostgreSQL is needed by the API; the local CLI does not need a database.

## Local development

```powershell
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -e ".[api,ml,test]"
.\backend\.venv\Scripts\moodmentor.exe setup
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.local.example frontend/.env.local
.\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Edit `backend/.env`: paste the generated secret into `SECRET_KEY`; set the actual PostgreSQL username, password and database in `DATABASE_URL`; set an absolute `EMOTION_MODEL_PATH` to the trained model directory. Do not commit the edited files. Create the database once using PostgreSQL administration tools (`CREATE DATABASE moodmentor_db;`). The application creates its tables on startup; this is not a replacement for production migration management.

Extract the supplied model archive if needed. The example below assumes it is saved under `output/milestone4`; when using the handoff bundle, substitute the archive's actual location:

```powershell
Expand-Archive output/milestone4/MoodMentor_DistilBERT_Model.zip -DestinationPath backend/artifacts/milestone4-runtime
```

The model path is then the absolute path to `backend/artifacts/milestone4-runtime/model`. Keep `milestone2.json`, tokenizer files, config and weights together. A local VADER-only setup can omit `[ml]` and the model path; mixed analysis will explicitly be unavailable.

Start the API:

```powershell
.\backend\start.ps1
```

In another terminal from the repository root:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:3000`. API reference: `http://localhost:8000/docs`. Development assets are written to `.next-dev`; production builds use `.next` so build checks do not replace a running development server's assets.

## Install the wheel without the repository

Copy the wheel and, for mixed mode, the supplied model archive to the destination computer. Run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install moodmentor-1.0.0-py3-none-any.whl
.\.venv\Scripts\moodmentor.exe setup
.\.venv\Scripts\moodmentor.exe doctor
.\.venv\Scripts\moodmentor.exe analyze --text "I appreciate our progress today." --mode vader
```

For mixed mode install the wheel's `[ml]` extra and extract the model archive. Use an explicit `--model C:/path/to/model` argument. No remote inference or automatic model download occurs. `setup` downloads only the VADER lexicon. For offline machines, provision dependencies and the NLTK data folder beforehand and set `NLTK_DATA` to that folder.

```powershell
.\.venv\Scripts\python.exe -m pip install "moodmentor-1.0.0-py3-none-any.whl[ml]"
.\.venv\Scripts\moodmentor.exe analyze --mode mixed --model C:/path/to/model --text "I feel happy and worried."
```

## Production process layout

1. Install the wheel with `[api,ml]` extras in a dedicated environment; provision PostgreSQL, the model directory, NLTK data and a stable random secret.
2. Configure `CORS_ORIGINS` to the exact frontend HTTPS origin. Configure the frontend's `NEXT_PUBLIC_API_URL` before its production build; it is a public URL, never a password or token.
3. Stop development servers on the production ports. From `backend`, run `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1` without `--reload`. One worker is the measured local configuration; extra workers duplicate model memory and require a new benchmark.
4. From `frontend`, run `npm ci`, `npm run build`, then `npm run start`. Manage both long-running processes using the deployment platform's service manager.
5. Put an HTTPS reverse proxy in front of the services. Preserve `/api/v1/...` when forwarding API requests to port 8000; forward page and `/_next/...` requests to port 3000. Keep database and internal ports private. The proxy configuration and certificates are infrastructure-specific and were not deployed by this handoff.
6. Verify `/health`, registration/login, VADER and mixed analysis, saving, history search, feedback, PDF/CSV export and deletion using a dedicated non-production account before release.

## Administrator access

From the repository root:

```powershell
cd backend
.\.venv\Scripts\python.exe tools/set_admin.py --email "your-existing-account@example.com"
# Revoke, if required:
.\.venv\Scripts\python.exe tools/set_admin.py --email "your-existing-account@example.com" --revoke
```

Sign in again to refresh navigation. Public registration cannot assign administrator access. The backend always checks the current database role.

## Verification and operations

For the complete regression suite, install the training/reporting dependencies as well. From the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-ml.txt matplotlib
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Run the frontend production check in another terminal from the repository root:

```powershell
cd frontend
npm run build
```

The submission contains measured local results, not evidence of deployment to a remote host. Run the CI workflow after publishing the repository to verify the destination runner. Back up PostgreSQL and restore-test it according to the deployment's retention requirements. Account/history deletion removes live application records; any backups and external operational logs need their own retention process. API activity/performance metrics are bounded per process and reset on restart.

`EMOTION_CPU_THREADS=2` is the measured baseline. CLI batch size is independent of the API queue's default batch size. Use the benchmark command in the final guide to measure changes; do not infer HTTP p95 from batch throughput.
