# Known limitations register

| ID | Area | Current limitation | Practical handling |
|---|---|---|---|
| L01 | Emotion quality | Current six-emotion task's descriptive held-out macro F1 is 74.10%; 85% is not achieved | Present the actual task, split and per-class evidence; collect independent annotations before further tuning |
| L02 | Language/context | Sarcasm, annotation ambiguity and subtle mixed emotion remain difficult | Show scores as uncertain model outputs; retain the user's own interpretation |
| L03 | HTTP latency | Earlier five-concurrent mixed-analysis rechecks were 606-679 ms | Do not substitute batch throughput for HTTP p95; remeasure the intended workload before claiming sub-500 ms |
| L04 | Throughput scope | The 500-entry benchmark uses distinct 78-112-character synthetic reflections on one local machine | Rerun the supplied command for longer documents, other hardware or deployment configurations |
| L05 | Historical data | Some older entries lack a linked emotion result or recommendation | State missing saved results explicitly; do not fabricate or silently reanalyse history |
| L06 | PDF input | Scanned/image-only PDFs do not have OCR support | Use text-based PDF or TXT/CSV/XLSX input |
| L07 | PDF output | Embedded general text font may not shape all complex scripts or emoji | Use Unicode CSV for text transfer or add a suitable licensed font/shaping path |
| L08 | Export bounds | Maximum 500 matching entries per PDF/CSV export | Narrow filters; oversized selections return 413 rather than truncating silently |
| L09 | Storage | Live records are database text; no application-level field encryption/anonymization or managed migrations | Configure appropriate access, HTTPS, secrets, retention and database operational controls |
| L10 | Deletion | Account deletion removes live application records; exports/backups are separate copies | Maintain an independent backup/export retention policy |
| L11 | Metrics | Performance/activity are bounded, process-local and reset on restart | Use a shared monitoring system for durable multi-worker operations |
| L12 | Suggestions | Curated rules; stored feedback does not automatically personalize or train | Describe catalogue selection accurately; evaluate changes independently |
| L13 | Handoff scope | Local tests/build/demo are verified; remote CI and hosted deployment are environment-dependent | Run CI after publishing and repeat the deployment smoke checklist |
| L14 | Model dependencies | Mixed mode needs optional ML packages plus the supplied artifact; the wheel alone does not contain weights | Install the ml extra, extract the model archive and configure its absolute path |

No diagnosis, emergency monitoring or automatic human contact is provided. Benchmark and test fixtures are synthetic and must not be presented as real user outcomes.
