# Phase 5C — Predictive drift diagnostic

This optional offline module measures changes in predictive scores between
a pinned reference holdout and strictly later observations. It reads a
hash-verified journal and reproduces both evaluations using the same frozen
Phase 5A model. It does not write SQLite, connect to a broker, change the
running capture, fit a model, grant permissions or authorize orders.

Reference predictions must reproduce exactly in the later prefix. If any
disappear or change, scoring is rejected and the operator must reconcile the
evidence rather than silently refit. Training evidence is already rechecked
by Phase 5A. Only predictions emitted by the frozen benchmark are compared.
Data rejected upstream remain excluded and rejection counts are disclosed.

## Fixed exploratory policy

For each server, symbol and offset, reference and later monitor windows must
each contain at least 100 resolved nonflat directional observations, at least
20 of each class, and span at least seven days. Monitoring observations begin
at least seven days after the reference checkpoint time. The gap reduces
overlap of the multitimeframe context (32 H4 bars cover 128 hours if contiguous);
it does not prove independence or guarantee no overlap during market gaps.
All target outcomes must be available by the monitor checkpoint.

Heuristic review alerts (not statistical tests):
- Brier score increase of at least 0.05.
- Log loss increase of at least 0.10.
- Conditional Brier score no better than either simple baseline.
- Previously unseen feature fallback rate at least 20%.
- Absolute change in observed upward outcome frequency at least 20 percentage points.

Status REVIEW_REQUIRED means manual inspection, not an order or a command to
retrain. NO_HEURISTIC_ALERT does not imply statistical stability, calibration
or profitability. INSUFFICIENT_WINDOW_EVIDENCE is distinct from either.
Thresholds are fixed design choices for initial diagnostics, not tuned or
validated from market data. These metrics apply only to the selected resolved
nonflat directional hypotheses, not all market states. A change in class rate
may reflect selection effects. No causal claim or statistical significance
is established. The monitor uses the cumulative later prefix with a fixed
lower bound, not a sliding real-time alarm. Future work includes prespecified
rolling windows, block-dependent uncertainty and alert-rate validation.

## Operation

Use the existing Phase 5A frozen model and two separate checkpoint JSON
objects (seq + event_hash), reference and later monitor, externally preserved
before collecting the corresponding new evidence. Run after collection:

    python scripts/agent_predictive_drift.py --db agent-memory.sqlite --model frozen-model.json --reference-checkpoint reference-pin.json --monitor-checkpoint monitor-pin.json --output drift-report.json

Use a new output filename. The program reads the journal in read-only mode.
The report includes all checkpoint identities, frozen model hash, reference
predictions rechecked, counts, fixed policy, scores, deltas and alerts.
The current 24-hour collection cannot meet all minimum time-span conditions.
There is no automatic online learning, promotion, trading or acquisition of
resources. All financial and authorization flags remain false.
