# Architecture and data contracts

```mermaid
flowchart LR
  UI[Next.js / React UI] -->|JWT + request| API[FastAPI]
  CLI[Python library / CLI] --> CORE[Local analysis pipeline]
  API --> CORE
  CORE --> CLEAN[Unicode and text preprocessing]
  CLEAN --> VADER[VADER polarity]
  CLEAN --> EMO[Local multi-label DistilBERT]
  VADER --> SUG[Curated optional suggestions]
  EMO --> SUG
  API -->|Owner-scoped saved data| DB[(PostgreSQL)]
  API --> SEARCH[Search / date / sentiment / emotion filters]
  SEARCH --> DB
  SEARCH --> EXPORT[Private CSV / PDF downloads]
```

```mermaid
sequenceDiagram
  actor User
  participant UI as Browser
  participant API as FastAPI
  participant Model as Local NLP
  participant DB as PostgreSQL
  User->>UI: Enter reflection, choose mode/save
  UI->>API: POST /api/v1/analyze + JWT
  API->>API: Authenticate and validate
  API->>Model: Preprocess, VADER, optional DistilBERT
  Model-->>API: Scores, selected labels, optional suggestions
  alt Save requested and analysis succeeded
    API->>DB: Save journal, emotion result, suggestions, receipt
  end
  API-->>UI: Current result and save state
  User->>UI: Search journal and export
  UI->>API: POST /journal/search or /journal/export + filters
  API->>DB: Owner-scoped query of saved results
  API-->>UI: Paged entries or private PDF/CSV
```

## Data contract boundaries

- `baseline`: VADER `scores` (`pos`, `neu`, `neg`, `compound`) and `polarity`; these are separate from the emotion classifier.
- `transformer`: model/taxonomy, threshold, independent sigmoid `scores`, selected `emotions`, inference metadata. Multiple labels can be selected; scores are uncalibrated and need not add to 100%.
- `recommendations`: curated title/body/reason, emotion tags, stable saved IDs and current feedback when persisted. The catalogue is rule-based; comments do not automatically retrain the model.
- `saved=false`: no journal, recommendation or feedback records are persisted. Mixed-model failure returns an explicit unavailable result or retryable overload; it does not silently become a successful mixed result.
- `analysis_id`: the canonical saved journal ID. Emotion history links by journal ID rather than matching text. Recommendation uniqueness is per user, analysis and catalogue key.
- Every saved-data query uses the authenticated account ID from the database-backed JWT dependency. Admin endpoints return aggregate data, never journal or written feedback text.

The public `MoodMentor` library reuses the same preprocessing, VADER engine, DistilBERT formatter and suggestion catalogue without requiring a database. HTTP authentication, storage and account operations stay in the API layer.
