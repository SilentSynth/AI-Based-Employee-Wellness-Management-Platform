# MoodMentor API reference

Local base URL: `http://localhost:8000/api/v1`. Interactive contracts: `/docs`; exported contract: `output/milestone4/evidence/openapi.json`.

Authenticated calls use `Authorization: Bearer <access_token>`. Tokens are issued by registration/login and resolved against the current account in the database. Request examples below are schemas, not real credentials.

## Analysis

`POST /analyze`

```json
{"text":"I appreciate our progress but worry about the next step.","mode":"mixed","save":false,"notice_version":"wellness-v1"}
```

Modes: `vader` and `mixed`. A successful response contains `baseline`, optional `transformer`, `recommendations`, `saved` and canonical `analysis_id` when saved. Model scores are independent; selected labels use the saved artifact's threshold. Mixed overload is a retryable 503. A model-unavailable result is explicit and is never stored as successful mixed analysis. Input is bounded to 10,000 characters. `POST /emotions/upload` accepts a multipart file, mode, save and notice version; TXT/CSV/XLSX/PDF documents are bounded to 5 MB and extracted text to the documented analysis limit.

## Filtered journal

`POST /journal/search`

```json
{"search":"deadline","sentiment":"Negative","emotion":"fear","date_from":"2026-11-01","date_to":"2026-11-30","limit":10,"offset":0}
```

All filters are optional. Empty search means all text; null sentiment/emotion/dates omit that filter. Search is literal and case-insensitive; `%` and `_` are not wildcard shortcuts. Dates include the complete chosen UTC days. Start must not exceed end. Limit is 1-100; offset is nonnegative. The owner-scoped response includes `entries`, `total`, `limit`, `offset`, `timezone` and `has_more`. Entries include source metadata, VADER scores and saved selected emotions. Filtering never runs inference or changes stored results.

`GET /history/{analysis_id}` returns original text, source, VADER scores, saved transformer output and linked recommendations/current feedback. Other-owner and unknown IDs return 404. Identical text does not link separate entries.

## Filtered export

`POST /journal/export`

```json
{"format":"pdf","search":"deadline","emotion":null,"sentiment":null,"date_from":null,"date_to":null}
```

Format is `pdf` or `csv`. The same owner-scoped filters apply. All matching entries are exported, independently of pagination, up to 500. More than 500 returns 413 with an instruction to narrow filters. Empty results still produce a valid header-only CSV or a PDF stating that no entries match. Download responses set `Content-Disposition`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

CSV columns are `entry_id`, `created_at`, `text`, `sentiment`, `compound`, `positive`, `neutral`, `negative`, `emotions`, `emotion_scores`, `source_filename` and `suggestions_and_feedback`. Potential spreadsheet formula strings are prefixed with a literal quote. PDF contains readable entry text and saved results/suggestions/feedback with page numbers. The earlier `GET /insights/export` XLSX endpoint remains supported.

## Recommendations and feedback

- `POST /recommend` accepts a saved `analysis_id`, or temporary text/mode for preview.
- `POST /recommendations/{id}/feedback`: `{"decision":"accepted"}`, `rejected` or `pending`; pending clears the current choice.
- `POST /recommendations/{id}/comment`: `{"comment":"A practical suggestion."}`; up to 1,000 characters; empty text clears it. This does not change the accept/reject choice.
- `GET /recommendations/history` returns recent saved cards, with bounded limit/offset.
- `GET /recommendations/analytics` summarizes the authenticated account's current choices, with answered-only acceptance explicitly defined.

## Accounts, privacy and dashboards

- `POST /auth/register`: email, password and one public workplace role (`employee`, `manager`, `hr_officer`).
- `POST /auth/login`: email/password. `/auth/token` additionally supports the OpenAPI OAuth form.
- `GET /auth/me`: current account identity/role.
- `DELETE /auth/me`: `{"password":"current password"}`; removes account-linked live data in one transaction. Wrong password returns 403. Old tokens become invalid because the account no longer exists.
- `DELETE /history`: delete current account's saved reflections and linked results/feedback.
- `GET /analytics/emotion-report`: saved VADER summary/history.
- `GET /analytics/dashboard`: all saved mixed-emotion summary/distribution and 12-week/12-month UTC trends.
- `GET /admin/analytics`: administrator-only platform totals, stored recommendation usage, defined acceptance denominator and bounded process-local performance. No private journal/feedback text is returned.

Typical errors: 401 unauthenticated/invalid token; 403 insufficient role or incorrect deletion password; 404 unknown/other-owner entry; 413 bounded export/upload exceeded; 422 invalid payload; 503 temporary inference overload. The OpenAPI JSON is authoritative for complete field limits and endpoint schemas.
