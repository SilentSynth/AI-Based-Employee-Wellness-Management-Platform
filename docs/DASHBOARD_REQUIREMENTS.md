# Dashboard requirements

Implemented from the two supplied dashboard screenshots (23 November 2026).

| Requirement | Implementation |
|---|---|
| Emotion summary | Top three most frequently selected emotions, with counts and percentage of saved mixed entries |
| Emotion distribution | Overview emotion donut shows all saved mixed analyses, not only the latest 20; each slice is a percentage of label selections |
| Weekly/monthly trends | Switchable 12-week/12-month emotion counts, emotion filter, legend and exact data table; UTC periods, weeks start Monday, missing periods show zero |
| Journal history | Recent entries with timestamps, word counts and VADER tone; expansion shows full text, source, sentiment breakdown, saved emotions and linked suggestion feedback |
| Recommendation history | Existing saved suggestion cards, current choices and optional private written feedback |
| Feedback summary | Existing accepted/rejected/pending totals, overall donut and recent decision trend |
| Admin registered users | Count of all current registered accounts |
| Admin active users | Unique authenticated accounts observed in the current API process within 24 hours, since startup |
| Admin total recommendations/analyses | Current saved recommendation cards and journal entries, across accounts; mixed storage is not double-counted |
| Recommendation usage | Daily saved cards generated during the latest 30 UTC days, with chart and exact table |
| Admin acceptance rate | Accepted / all generated saved cards × 100, including pending; also shows the answered-only rate separately |
| API performance | Actual request count, mean/p95 server response time, 4xx/5xx error count/rate, 5xx count, and route breakdown |

## Access and setup

Restart the backend and frontend. Personal analytics are on `/dashboard`; admin analytics are on `/admin`. After granting access, the admin link appears in the dashboard sidebar. The backend checks the current database role on every request; modifying local storage or JWT role claims cannot grant access. Public registration cannot request the `admin` role. Manager and HR workplace roles do not automatically grant platform administrator access.

Grant access to an **existing** account from a terminal in the repository's `backend` directory:

```powershell
.\.venv\Scripts\python.exe tools\set_admin.py --email "your-account@example.com"
```

Sign in again to refresh the role display. To revoke:

```powershell
.\.venv\Scripts\python.exe tools\set_admin.py --email "your-account@example.com" --revoke
```

No account was automatically promoted. The local provisioning command requires database access and never creates a public admin-registration endpoint.

### Saved journal analysis details

Expanding an entry fetches `GET /api/v1/history/{analysis_id}` once, with retry on failure. The authenticated owner receives the original text/source, VADER scores, the linked saved transformer result (when present), and saved recommendations including current decisions/comments. Unknown and other users' IDs return 404; unauthenticated requests return 401. Mixed results are linked by journal ID, never by matching text. Opening an entry does not run inference or generate new suggestions. Missing historical emotion results are stated explicitly. The expanded view hides the collapsed text preview to avoid duplication; linked feedback remains editable and synchronizes with the rest of the dashboard.

Top navigation links now change from muted text to the main text colour on hover/focus (darker in light mode, brighter in dark mode), with an underline and visible keyboard focus outline.

### Account deletion

**My profile → Delete account** opens a confirmation form requiring the current password. `DELETE /api/v1/auth/me` accepts `{ "password": "current password" }` and returns 204 on success. It removes the authenticated account, journal entries, emotion analyses, recommendation cards, decisions, comments and processing receipts in one database transaction; failures roll back all changes. Wrong passwords return 403, unauthenticated requests return 401, and no account ID/email can be used to target another account. Deleting the user invalidates existing access tokens through the normal database-backed authentication check. The frontend clears the local session and returns to login after success. Other users' data remains intact. This works for administrator accounts as well as regular accounts.

## Definitions and limits

- Personal emotion analytics use only the authenticated owner's saved mixed-emotion predictions. VADER polarity remains a separate chart. Multi-label entries contribute once to each selected emotion; slice percentages use total selected labels, while summary percentages use total mixed entries. They are counts of predictions, not model confidence or accuracy.
- Temporary analyses are not saved or included in stored usage totals. Deleting saved records reduces totals and updates personal analytics. The recent journal and suggestion histories remain bounded; emotion summary/distribution aggregate every saved mixed entry.
- Admin receives aggregate numbers only: no employee emails, journal text, emotion text, recommendation text or written comments. Personal emotion distributions are not exposed to administrators.
- Active-user and API performance telemetry is process-local, bounded and resets on restart. Performance keeps at most the latest 10,000 completed API requests within 24 hours. Multiple API workers have separate windows; a shared monitoring service is needed for durable fleet-wide metrics. The page displays these limits and recording start time.
- Telemetry stores normalized route templates, status, duration and timestamps, never URL query strings, request bodies, credentials or tokens. Active-account IDs are retained in memory for the activity window. Errors mean HTTP 400–599; 5xx counts are also shown. CORS preflight and non-API health requests are excluded. Server response time excludes client network delay, so it is distinct from the existing end-to-end latency benchmark.
- A rate is shown as “No data yet” when its denominator is zero. Pilot acceptance and emotion macro F1 remain separate measurements; these dashboards do not change model scores or establish pilot results.

## Files

- `backend/app/api/routes_dashboard.py`: personal emotion aggregation and admin aggregate API.
- `backend/app/api/deps.py`: administrator authorization against the database role.
- `backend/app/services/api_metrics.py`: bounded operational telemetry and ASGI middleware.
- `backend/tools/set_admin.py`: local grant/revoke command.
- `frontend/src/components/EmotionAnalytics.jsx`: frequent emotions and weekly/monthly chart controls.
- `frontend/src/components/WellnessCharts.jsx`: all-history emotion distribution.
- `frontend/src/app/admin/page.jsx`: administrator dashboard.
- `backend/tests/test_dashboard.py`: multi-label counts, date boundaries, empty states, ownership, authorization, denominators, request metrics and privacy checks.

Verification uses synthetic fixtures in a disposable PostgreSQL database, never pilot data. Run `python tools/verify_dashboard_local.py` from `backend`; it creates an isolated API on port 8012 and removes its own test database when `reports/dashboard/stop.signal` is written. Generated reports and browser artifacts are ignored by Git.

Verified on 23 November 2026: **111 backend regression tests passed**, **seven dashboard tests passed against PostgreSQL** (including a non-UTC database session), and **17 live-browser checks passed** for personal/admin views, role denial, owner isolation, all-history counts, monthly/weekly controls, filters, usage and acceptance arithmetic, refresh and mobile light/dark layouts. The mobile timeline scrolls inside its own region to keep axis labels readable without page overflow. The frontend production build also passed. Screenshots and raw logs are in ignored `frontend/output/playwright/` and `backend/reports/dashboard/`.
