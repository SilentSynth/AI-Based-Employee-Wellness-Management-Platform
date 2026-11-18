# Mixed emotion analysis with clause evidence

The original six-category DistilBERT sometimes misses one emotion when a sentence combines contrasting feelings. This inference extension checks the full input and its clauses using the same trained model. It adds a non-neutral emotion only if its full-text score is at least 0.20 and a clause score is at least 0.85. Original selected labels and the 0.50 detection threshold are preserved. At most six clauses are inspected; clauses shorter than four words are skipped. `or` is not a split boundary, preserving common negation scope. This does not guarantee correct handling of all negation or context.

## Selection and evaluation

The initial overall-macro-F1 selection gate found no qualifying gain. A separate, explicitly recorded validation objective examined rows containing at least two non-neutral labels, matching the application's multi-emotion requirement. It required a micro-F1 gain of at least 0.005 on that subset, overall macro-F1 loss no greater than 0.001, and per-label F1 loss no greater than 0.005. The nine previously evaluated policies were reused, so this is adaptive development, not independent replication. The resulting policy was frozen before the corresponding test inference. The test was already inspected in earlier project work; results below are descriptive comparisons, not a new blind benchmark.

Validation multi-emotion subset: 185 rows, micro F1 0.6297 → 0.6459.

Test multi-emotion subset: 139 rows, micro F1 0.6017 → 0.6192.

Overall test macro F1: 0.6591 → 0.6587. This does not achieve the 85% target.

## Integration

`backend/.env` selects `backend/artifacts/distilbert-workplace6-clause`. Restart the backend to invalidate its cached model. VADER-only mode is unchanged. The emotion engine and evaluator share the same contextual inference function. Prediction-cache identity includes the clause policy so old full-text caches cannot silently stand in for the new method.

Added labels include `evidence.text`, `evidence.full_text_score` and `evidence.clause_score`. The frontend shows the supporting phrase and makes both scores available in the expanded list. A clause score is an uncalibrated model output for that clause, not a new full-text confidence estimate. No emotion keyword rules, automatic relabeling, changed model weights, or test-dependent policy tuning are used.

The exact user example now returns Sadness 95.5% and Anger 89.8%; Anger's original full-text score was 37.5%. The changed score comes from the separately analyzed clause and is disclosed in the UI. Additional curated regression examples, including negation, are saved in `backend/artifacts/clause-evidence-audit/manual_regression_checks_not_benchmark.json`; these examples are not benchmark evidence.
