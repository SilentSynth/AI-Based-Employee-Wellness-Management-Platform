# MoodMentor - Milestone 1 documentation

AI-Based Employee Wellness Management Platform

Prepared by: **Hrishikesh D. Nayak** | 30 November 2026

## Introduction and problem statement

MoodMentor is an AI-Based Employee Wellness Management Platform. Free-form reflections are difficult to summarize consistently, and a simple positive or negative label cannot describe every feeling. The project begins with a usable, private journal and a reproducible sentiment baseline before adding contextual emotion modelling.

Milestone 1 covers the foundation: project structure, input handling, text preprocessing, VADER sentiment, accounts, saved journal entries and basic visual analysis. This report describes those foundation modules as they exist in the current repository on 30 November 2026. It does not claim that every current screen or later feature existed at the original milestone date.

The application describes language patterns. It does not diagnose health conditions, monitor emergencies or assess employee suitability. Journal content is private to the signed-in account; workplace roles do not make personal reflections visible to managers.

## Objectives and key highlights

| Objective | Foundation implementation |
|---|---|
| Accept reflections | Text input and supported document extraction |
| Normalize text | Unicode normalization, HTML/control-character removal and whitespace cleanup |
| Establish a baseline | VADER positive, neutral, negative and compound scores |
| Provide usable accounts | Registration, login, password hashing and JWT authentication |
| Retain chosen reflections | PostgreSQL journal records scoped to the account |
| Present trends | Journal counts, sentiment summaries and history |
| Handle failures | Validation messages, explicit extraction errors and retry paths |

Punctuation and capitalization remain available to VADER. A document is extracted into readable text; a successful upload does not establish that every original layout element has been preserved.

## Technology stack and project structure

| Layer | Technology / location |
|---|---|
| Interface | Next.js / React, frontend/src |
| HTTP services | FastAPI / Uvicorn, backend/app/api |
| Data access | Async SQLAlchemy and PostgreSQL |
| Baseline analysis | NLTK VADER, backend/app/nlp/vader_engine.py |
| Text processing | backend/app/nlp/preprocessor.py |
| Document extraction | backend/app/nlp/document_reader.py |
| Accounts and journal | backend/app/models and authenticated API dependencies |
| Verification | backend/tests; frontend production build |

```text
backend/app/main.py             Application and route registration
backend/app/api/routes_auth.py  Registration, login and account actions
backend/app/api/routes_checkin.py  Baseline reflection workflow
backend/app/nlp/                Extraction, preprocessing and VADER
backend/app/models/             Persisted account and journal records
frontend/src/app/               Landing, authentication and dashboard
frontend/src/components/        Reflection input, charts and journal UI
```

## Input preparation and sentiment implementation

**Text preparation.** clean_text applies NFKC Unicode normalization, removes HTML tags and non-printable controls, normalizes horizontal whitespace and removes empty lines. It preserves normal punctuation and case rather than applying stop-word removal or stemming that could damage sentiment cues.

**Document input.** The current reader supports TXT, CSV, XLSX and text-based PDF with route-enforced validation and size limits. PDF extraction uses pypdf; scanned pages need OCR outside the current implementation. CSV cells and spreadsheet values are converted into text for analysis rather than treated as labelled training data.

**VADER baseline.** The engine uses an English sentiment lexicon with lexical/context rules. It returns pos, neu and neg proportions and a compound score in the range -1 to +1. Compound >=0.05 is Positive, <=-0.05 is Negative, and the interval between is Neutral. These outputs describe sentiment scoring, not calibrated emotion probabilities.

**Interpretation.** A high neutral proportion can coexist with a positive or negative compound score. Neutral word share does not mean that a person has no emotion. Negation, contrast, sarcasm and context can produce errors. Later mixed analysis presents the transformer result separately rather than overwriting VADER.

## System flow and account-scoped storage

1. The user signs in and writes a reflection or uploads a supported document.
2. The API authenticates the request, validates input and extracts readable text.
3. Preprocessing standardizes the text; VADER produces sentiment scores.
4. The current result appears immediately so analysis is visible without relying on updated aggregate totals.
5. When saving is requested, the account's journal receives the entry and scores. Temporary analysis is not added to history.
6. Dashboard summaries read the signed-in user's stored entries; deletion removes the corresponding live records.

![Current application architecture; optional transformer and suggestion modules are later extensions](../output/milestone4/diagrams/architecture.png)

Requests derive the owner from the authenticated account. A client-supplied resource ID does not grant access to another person's journal. Passwords are hashed and tokens are validated; real secrets and database files are excluded from the handoff source archive.

## Installation and baseline demonstration

From the repository root, create the environment and install API dependencies:

```powershell
py -3.12 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -e ".[api,test]"
.\backend\.venv\Scripts\moodmentor.exe setup
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.local.example frontend/.env.local
```

Configure PostgreSQL DATABASE_URL and a persistent random SECRET_KEY in backend/.env. Use docs/DEPLOYMENT.md for complete database and frontend setup. VADER-only use does not require model weights or a GPU. The CLI shown here is a later packaging convenience for reproducing the baseline.

```powershell
.\backend\start.ps1
```

In another terminal, run npm ci and npm run dev from frontend. Open localhost:3000, create a demonstration account and choose VADER analysis. Save one reflection, inspect the visible scores, refresh history, and delete the demonstration record. Use synthetic text rather than employee records for a presentation.

## Interface and visual analysis

The current overview displays saved journal counts, average sentiment and tone distribution alongside charts. Journal entries provide timestamps and saved details. Light and dark themes are available. These screenshots were captured from the final integrated application; they illustrate foundation features rather than documenting an unrecorded historical UI.

![Current overview header and navigation into reflection and journal features](../output/milestone4/screenshots/overview.png)

Charts summarize stored predictions. An average sentiment score is not a wellbeing score, and a count of negative entries is not evidence of a medical condition. Mixed-emotion charts and recommendation feedback are later milestones and are documented separately.

## Testing, errors and evidence

The final verification record contains 124 passing backend regression tests and a successful frontend production build. This is a current cumulative suite, not a newly reconstructed count of tests run at Milestone 1. The isolated browser workflow also verified saved entries, persistence and account deletion against the actual API and PostgreSQL.

| Case | Expected behaviour |
|---|---|
| Empty or unreadable input | Validation or extraction error; no fabricated analysis |
| Unsupported / oversized file | Explicit rejection; user can submit supported text |
| Missing VADER data | Run the explicit setup command and retry |
| Unauthenticated history request | Authentication required |
| Another account's saved resource | Owner checks prevent disclosure |
| Temporary analysis | Current result without new stored journal data |

Evidence: output/milestone4/evidence/verification-summary.json, backend-regression.log and ui-workflow.json. Software tests establish behaviour under tested conditions; they do not establish sentiment accuracy or clinical validity.

## Limitations, future scope and conclusion

The English lexicon baseline can miss subtle emotion, sarcasm, dialect and sentence meaning. Text-based PDF extraction is not OCR. Sensitive saved text is database content; application-level field encryption and managed production migrations are not implemented. HTTPS, database access controls and retention practices are deployment responsibilities.

Milestone 1 provides the input-to-sentiment and private-journal foundation. Milestone 2 adds multi-label DistilBERT, Milestone 3 adds contextual suggestions and feedback, and Milestone 4 supplies packaging, expanded search/exports and final evidence. These extensions build on the baseline without turning sentiment into a diagnosis.
