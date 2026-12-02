# Milestone 3 — Recommendations and API layer

Source: `MoodMentor_Milestone_3_Mentor_Presentation.pptx`, sections labelled 12–14 and 18. This file distinguishes implementation, verification and human pilot evidence. It does not claim that writing code achieves a performance or acceptance target.

## Required outcome

Sign in → analyze an entry → receive optional suggestions → accept/reject → view personal trends. The deck also requests secure REST services, PostgreSQL persistence, a Streamlit prototype, an integration test, a documented error/recovery case and responsible-use safeguards.

| Requirement | Implementation | Evidence/status |
|---|---|---|
| JWT accounts, bcrypt password hashes | Existing auth plus `/auth/token` form endpoint for Swagger authorization | API integration tests |
| `/analyze`, `/recommend`, `/history` | Canonical endpoints; old analysis URLs remain compatible | API integration tests |
| Recommendations from mixed emotion profiles | Versioned curated catalogue, multiple-label coverage and generic uncertain/VADER fallback | Catalogue and workflow tests; content requires mentor review |
| Recommendation cards and accept/reject | Next.js (React) client | Backend tests; browser verification recorded below |
| User accounts and private history | Owner-scoped analysis, recommendation, feedback and analytics queries | Two-account isolation tests |
| PostgreSQL storage | New `recommendations`, `recommendation_feedback`, `processing_receipts` tables | Temporary PostgreSQL verification recorded below |
| Feedback changes and duplicate actions | Current decision plus immutable change events; repeated same decision is a no-op | Idempotency/denominator tests |
| Temporary analysis and deletion | No persistence for previews; journal deletion removes linked recommendations, feedback and notice receipts | Opt-out/deletion tests |
| Consent without checkboxes | Visible notice, explicit action, temporary default; versioned receipt when saved by the new clients | Preserves prior no-checkbox preference; mentor approval of this consent design still required |
| Streamlit prototype requested by deck | Removed on user request, 20 November 2026; Next.js is the sole frontend | Confirm with mentor that Next.js fulfills the prototype requirement; Streamlit-specific deliverable is not included |
| Latency target | Bounded CPU inference batches; real HTTP load tool, warm-up, defined concurrency and error accounting | **Met for current Optimism model at tested warm short-text load: mixed p95 232.89 ms at concurrency 5; see dated measurements below.** |
| Pilot acceptance target | Current-decision analytics and explicit-cohort aggregate export | **Target: ≥75%. Pending a real consenting pilot. No decisions are fabricated.** |
| Non-diagnostic and urgent-content handling | Optional suggestions; narrow wording trigger prioritizes human support; no automatic contact | Safety/model-unavailable tests; not a clinical risk detector |

## Recommendation behavior

The service uses the selected model labels, not emotion keywords, to select curated suggestions. A mixed profile receives coverage for distinct emotions, up to three cards. VADER-only and uncertain results receive general suggestions with a reason that identifies their limited basis. Recommendations are optional and do not promise treatment, recovery or harm reduction.

Safety wording is handled separately from emotion inference. A narrow advisory trigger can show a human-support notice even when the transformer is unavailable. It does not diagnose, determine risk, contact anyone, or replace emergency/human support. Phrases and catalogue text need human review; absence of a trigger does not establish safety.

## Run locally

From the repository root:

```powershell
.\backend\start.ps1
```

The launcher always uses `backend/.venv` and starts from the backend directory. It defaults CPU math libraries to two threads unless explicitly configured otherwise. The API also sets PyTorch CPU threads to two when loading the emotion model (`EMOTION_CPU_THREADS` can override this, 1–32). Existing PostgreSQL must be running. At application startup `create_all` adds the new tables; this change does not alter or drop existing tables. A production release should manage future schema evolution through explicit migrations.

In a second terminal:

```powershell
cd frontend
npm run dev
```

Next.js, built on React, is the sole frontend. It calls the authenticated FastAPI backend; PostgreSQL persistence, model inference, recommendations and feedback remain in the backend. The separate Streamlit prototype and its dependency file were removed on user request on 20 November 2026. No Streamlit process is required to run the application.

`backend/.env` must contain a persistent `SECRET_KEY` and the PostgreSQL connection settings. Keep it out of Git. Set `EMOTION_MODEL_PATH` to the local trained model folder for mixed mode. `CORS_ORIGINS` is a comma-separated list, defaulting to the local Next.js origins; explicitly list trusted deployment origins rather than using a wildcard. Do not run the benchmark against someone else's account.

## REST contract

Base URL: `http://127.0.0.1:8000/api/v1`. Every analysis, recommendation, feedback, history and analytics endpoint requires `Authorization: Bearer <JWT>`. Interactive OpenAPI docs are at `/docs`; the Authorize form uses `/api/v1/auth/token`, with the email in the username field. JSON login remains supported.

| Method/path | Request | Response/behavior |
|---|---|---|
| `POST /auth/login` | `{ "email": "...", "password": "..." }` | JWT and public user fields |
| `POST /auth/token` | Form `username=<email>&password=...` | OAuth2 bearer token response for Swagger |
| `POST /analyze` | Text, `mode: vader|mixed`, `save: bool`, optional `notice_version: wellness-v1` | Baseline, transformer if available, recommendations, safety notice, persistence state |
| `POST /emotions/upload` | Multipart file, mode, save, notice_version | Same analysis plus document metadata; bounded supported file extraction |
| `POST /recommend` | Either `{ "analysis_id": "..." }` OR `{ "text": "...", "mode": "vader" }` | Owned saved suggestions, or a temporary preview. Both source fields together are rejected. |
| `POST /recommendations/{id}/feedback` | `{ "decision": "accepted" }`, `rejected` or `pending` | Updated owned card. `pending` clears the selection and decision timestamp. Changing a decision creates an event; repeating it does not. |
| `POST /recommendations/{id}/comment` | `{ "comment": "A useful reminder." }` | Private written feedback, up to 1,000 characters; empty text clears it without changing the decision. |
| `GET /recommendations/history?limit=20&offset=0` | — | Recent owned cards and decisions; limit 1–100 |
| `GET /recommendations/analytics` | — | Own issued/accepted/rejected/pending counts, acceptance rate and daily trend |
| `GET /history?limit=20&offset=0` | — | Private journal entries, sentiment scores and linked suggestions |
| `DELETE /history` | — | Delete all current user's history, mixed logs, recommendations, feedback and notice receipts |

Saved analysis responses include `analysis_id`, a stable journal ID for `/recommend`; `journal_id` remains a compatibility alias. The older `id` may refer to the mixed emotion record, so use `analysis_id` for new integrations. Unsaved responses have `analysis_id: null`, card IDs are null, and `feedback_available` is false. Model-unavailable mixed analysis returns a usable baseline and temporary suggestions without storing a failed inference.

Example:

```json
{
  "text": "I feel worried about tomorrow and frustrated by the delay.",
  "mode": "mixed",
  "save": true,
  "notice_version": "wellness-v1"
}
```

Recommendation fields: `id`, `analysis_id`, `catalog_key`, `catalog_version`, `title`, `body`, `reason`, `emotion_tags`, `decision`, `decision_at`, `created_at`, `feedback_available`. Temporary cards omit persistence timestamps. Decisions are preferences, not evidence that someone followed a suggestion or benefited clinically.

Click a selected feedback option again to clear it. The card returns to awaiting feedback, drops out of the acceptance-rate denominator and decision trend, and remains available for another choice. The change is recorded in the feedback audit. Success and error messages sit outside the card grid so they do not create extra columns.

Saved recommendation cards also provide **Add written feedback**. `POST /recommendations/{id}/comment` accepts `{ "comment": "A useful reminder." }` (up to 1,000 characters); empty/whitespace clears it. Responses/history include `feedback_comment` and `feedback_comment_updated_at`. Users can save, edit or clear a private comment, and current/saved-card displays synchronize updates. Comments do not change the accept/reject choice, count as a decision event or retrain/personalize the model. Clearing removes the current text; no comment revision history is retained.

Comments use a new `recommendation_comments` table (one current comment per saved card, owner-scoped). Startup `create_all` adds this table to existing installations without changing the existing recommendation table. Journal deletion removes linked comments. Temporary analysis retains the save-to-journal hint and does not collect stored feedback. The API enforces authentication, ownership, readable text and length limits.

Errors: `401` missing/expired/bad credentials; `404` missing or another user's resource; `422` invalid payload/decision/notice version; `400` unreadable/unsupported document; `413` oversized document; `409` retryable concurrent recommendation generation. Unexpected errors use a generic message; private journal content and tokens should not be logged.

## Processing notice and privacy

New clients default to temporary analysis. They show a plain-language notice before Analyze; choosing Save changes the action to Analyze & save. Successful saved requests carrying `wellness-v1` record an `analyze_and_save` receipt tied to user and analysis. No consent checkbox is introduced. Legacy API clients without a notice version remain compatible; this is not a legal-compliance certification or proof that a notice was read. Obtain mentor approval for the consent format.

Feedback and recommendation records are private to the account. Deleting a mixed analysis also deletes its linked journal, cards, feedback and notice receipt. Deleting all journal history clears all those records for that account. Temporary previews do not create receipts or pilot data.

## Integration verification

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest tests.test_milestone3 tests.test_milestone2 -v
```

Default integration tests use temporary SQLite with explicit model fixtures. They verify software contracts, not model quality or PostgreSQL latency. PostgreSQL verification uses `M3_TEST_DATABASE_URL` and refuses a database name outside `moodmentor_m3_test_*`. Tests reset their dedicated database; never point them at real account data.

For a complete isolated local check:

```powershell
.\.venv\Scripts\python.exe -u tools/verify_milestone3_local.py
```

This creates a unique temporary PostgreSQL database, runs the service tests, starts an isolated API on port 8011, measures latency, then keeps it alive for browser checks. Results go to ignored `backend/reports/milestone3`. Write `stop.signal` in that directory to finish; the harness stops its API and removes only its generated test database. Existing production rows are never used as test fixtures. The disposable browser account is test-only and must not be included in pilot results.

## Measure latency honestly

Sign in to a designated test account, then set `MOODMENTOR_BENCH_TOKEN` in the terminal. Do not save the JWT in a report or Git. Example command, from `backend`:

```powershell
.\.venv\Scripts\python.exe tools/benchmark_milestone3.py --endpoint /analyze --mode mixed --requests 100 --warmup 5 --concurrency 1 --server-hardware "Describe the actual CPU/GPU, RAM and model here" --output reports/milestone3/mixed-c1.json
```

Repeat at concurrency 5 and for `/recommend`, `/history`, and VADER-only analysis. The report includes endpoint, mode, input lengths, sample count, warm-up, p50/p95/p99, throughput, errors, client platform and supplied server hardware. The target is **strictly below** 500 ms with zero errors. A 200 response with a missing mixed model counts as a failure, not a fast successful prediction. The tool requests temporary analysis and does not create pilot feedback.

Publish the tested load and endpoint beside each number. Warm and cold starts are different scenarios. A fast VADER/recommendation endpoint does not establish the mixed-model latency target. If an endpoint misses the target, report it and identify the next performance intervention; do not relabel an average as p95.

## Real pilot and acceptance report

1. Agree the cohort and minimum number of decisions with the mentor before collecting results.
2. Obtain participation consent and record an evidence reference. Analysis-processing consent alone does not establish consent to participate in a pilot.
3. Use real participant accounts and saved analyses. Participants accept/reject genuinely useful/relevant suggestions; they can change their choice.
4. Record non-responses. Never include automated, demo or integration-test feedback in the pilot.
5. Copy `backend/tools/pilot_cohort.example.json` into ignored `backend/data/`, fill the real cohort IDs, consent reference and agreed minimum decisions, then run:

```powershell
.\.venv\Scripts\python.exe tools/export_pilot_report.py --cohort data/pilot-cohort.json --output reports/milestone3/pilot.json
```

Acceptance = accepted / (accepted + rejected), based on one current decision per recommendation. Pending is excluded from the denominator and explicitly reported. The report includes enrolled/responding participant counts, issued/pending cards, sample sufficiency, target and limitations. It exports no participant IDs, journal text or tokens. Cohort consent and representativeness are operator-reviewed, not verified by the script. A ≥75% personal rate or tiny sample must not be presented as a representative successful pilot.

**Pilot status: not run. The ≥75% requirement remains unverified.**

## Mentor demo checklist

- [ ] Sign in using a real demo account; explain processing and storage choices.
- [ ] Analyze a mixed-emotion entry; explain input → preprocessing → model → suggestions.
- [ ] Save one entry, accept one suggestion, reject another, change a decision, and show updated personal analytics.
- [ ] Refresh/sign in again and show private history persistence.
- [ ] Demonstrate another account cannot access the entry or its feedback.
- [ ] Show temporary analysis creates no history or feedback.
- [ ] Demonstrate a missing-model or invalid-input case and recovery.
- [ ] Demonstrate the human-support advisory without describing it as a clinical detector.
- [ ] Show Next.js trends and feedback using the same APIs; confirm the mentor accepts Next.js in place of the deck's Streamlit prototype.
- [ ] Present API payloads, integration results, actual latency measurements and the real pilot result (or explicitly pending status).
- [ ] Explain remaining emotion-model accuracy, privacy and calibration limitations.

## Verification record

Verified locally on 18 November 2026:

- Complete backend suite: **76 tests passed** (`python -m unittest discover -s tests -q`). Its tiny model-training fixtures are software checks, not benchmark accuracy results.
- Dedicated PostgreSQL integration run: **10 tests passed** on a disposable database, including owner isolation, temporary processing, linked deletion, feedback changes, duplicate actions, uploads and unavailable-model recovery.
- Frontend production build passed.
- Real Next.js browser workflow passed against PostgreSQL: temporary and saved mixed analysis, multiple suggestions, accept/reject and changed decisions, immediate analytics, persisted feedback, invalid-document recovery and human-support advisory. Both light and dark mobile layouts passed the horizontal-overflow check.
- Historical note: the separate Streamlit client passed browser checks on 18 November, then was removed on user request on 20 November. It is no longer a delivered interface.
- Test accounts, history and feedback were synthetic. They provide no evidence for the pilot acceptance target. The isolated database is removed after verification.

### Original HTTP latency (18 November 2026)

Each case used 100 measured requests after five warm-up requests, authenticated HTTP, local PostgreSQL and zero request errors. Windows 11, Python 3.12.5, Intel CPU with 12 logical processors; model inference used four CPU threads. Analysis inputs were 46–62 characters. History cases contained 20 saved synthetic entries and their suggestion cards. These are warm local measurements, not internet, cold-start or long-document guarantees.

| Endpoint / mode | p95, concurrency 1 | p95, concurrency 5 | Target <500 ms |
|---|---:|---:|---|
| `/analyze`, VADER | 9.63 ms | 34.58 ms | Met at both tested loads |
| `/analyze`, mixed DistilBERT | 124.81 ms | 929.30 ms | Met at 1; **missed at 5** |
| `/recommend`, VADER preview | 20.04 ms | 95.49 ms | Met at both tested loads |
| `/history`, 20 entries | 27.38 ms | 123.27 ms | Met at both tested loads |

Raw reports and the isolated-server log are in ignored `backend/reports/milestone3/`. Reproduce with `backend/tools/verify_milestone3_local.py`; it creates and removes its own explicitly named PostgreSQL database. Stop its browser-verification window with `backend/reports/milestone3/stop.signal`. Never use synthetic feedback in the pilot exporter.

### CPU inference scheduling update (20 November 2026)

Concurrent mixed requests now enter a bounded FIFO queue with a single inference worker. The worker collects a batch for up to 4 ms, with at most eight reflections per batch and 32 queued reflections. It executes the same full-text and clause-evidence model policy in batches, then returns each reflection's own scores and evidence to its caller. It does not cache repeated inputs, disable clause analysis, reduce maximum text length or change weights/thresholds. Batch input references are cleared after completion, so an idle worker does not keep the last users' text.

This avoids simultaneous OpenMP teams competing for CPU resources. Both queued time and batch collection are included in `inference_ms`; the HTTP benchmark also includes authentication, network and response handling. A full queue produces **503 with `Retry-After: 1`**, with no saved partial result. Rejected requests count as benchmark failures, never as fast successful analyses. The current defaults are for one local API process; multiple workers each allocate a separate model and queue and require their own load test.

Real-artifact regression check: `python tools/verify_inference_batching.py` compares individual predictions with five concurrent requests across ten synthetic cases, including mixed emotions, negation, long text and multiple clauses. Selected labels and evidence owners matched; the largest score difference was 0.000001 (tolerance 0.00001). This is a software equivalence check, not a new model-accuracy claim.

The PostgreSQL-backed HTTP benchmark was rerun with 100 measured requests, five warm-ups, the same three short inputs and no result caching. The configured six-label DistilBERT model, full-text/clause policy and thresholds were unchanged. Two CPU threads and the queue above were used. All endpoints returned 200 for all measured requests:

| Endpoint / mode | p95, concurrency 1 | p95, concurrency 5 | Target <500 ms |
|---|---:|---:|---|
| `/analyze`, VADER | 21.20 ms | 102.89 ms | Met at both tested loads |
| `/analyze`, mixed DistilBERT | **157.66 ms** | **337.24 ms** | **Met at both tested loads** |
| `/recommend`, VADER preview | 10.82 ms | 57.66 ms | Met at both tested loads |
| `/history`, 20 entries | 18.66 ms | 61.26 ms | Met at both tested loads |

Five-request mixed p95 fell from 929.30 ms to 337.24 ms (about 64%). The earlier sequential result was faster, but both sequential runs are below 500 ms; batching primarily improves concurrent throughput. These measurements establish the target for the stated warm, short-text, five-request local workload. Cold model loading, long documents, larger concurrency and different hardware need separate measurements. A real saved mixed analysis also returned 200 with three suggestions and was read back through private history.

Final verification on 20 November: **83 backend tests passed**, including batch ordering, bounded overload, recovery after a failed batch, JSON serialization, release of completed input references and retryable 503 without partial persistence. **11 PostgreSQL integration tests passed** in the disposable database. Raw before/after latency reports and the real-artifact equivalence report remain in ignored `backend/reports/milestone3/`.

**Remaining acceptance work:** run the real consenting pilot and review recommendation content/consent wording with the mentor. Emotion-model accuracy is unchanged by this milestone; recommendation acceptance is a different metric.

### Subsequent Optimism model configuration

On 20 November the emotion task was separately changed to Joy, Sadness, Anger, Fear, Disgust and Optimism; see `SIXTH_EMOTION_SELECTION.md` for the new task's descriptive macro F1 and validation-based choice. Neutral remains a valid VADER sentiment and a historical emotion label. The application now selects the new full-text DistilBERT checkpoint, without the earlier clause extension.

The new checkpoint was remeasured against an isolated authenticated PostgreSQL-backed API: mixed `/analyze` p95 **75.73 ms at concurrency 1** and **232.89 ms at concurrency 5**, each with 100 requests, five warm-ups and zero errors. The warm short-text 500 ms target remains met. Thirteen PostgreSQL integration tests passed. These results supersede the previous checkpoint's latency for the currently configured model; they do not change the real-pilot requirement.

### Written recommendation feedback verification

Optional private comments were added to saved recommendation cards, alongside the existing accept/reject controls. Verification passed: **104 backend tests**, **16 PostgreSQL integration tests**, the frontend production build and 16 live-browser checks covering save/edit/clear, persistence after reload, current/history synchronization, failed-save retry, stable card widths and mobile light/dark layouts. Authentication, ownership, length validation, deletion and preservation of the decision/acceptance denominator are covered by API tests. Restart the backend to create the new comments table.

The latest performance run did **not** reproduce the earlier mixed-analysis latency target: five-concurrent-request p95 was **606.12 ms**, and a separate recheck after stopping the preview, browser and regression suite measured **679.06 ms** (100 requests, five warm-ups, zero errors each). The latter report is `backend/reports/milestone3/mixed-comments-idle-c5.json`. The earlier 232.89 ms measurement is historical, not a current performance guarantee. The inference model and queue were unchanged by written feedback; the cause of this slower run has not been established. The 500 ms concurrent target needs further investigation before claiming current compliance.
