# GTX 14.3 — Matched economic replay of integrated hypotheses

Second bounded implementation task. Reuses the exact frozen 14.3 model
and candidate generator; no independent replacement model. The original
single-origin research engine is unchanged in output semantics. Separate
operator-only retrospective evaluator, not a live signal or official OOS.

Request: schema 1, source, training_cutoff_utc, evaluation_start_utc,
evaluation_end_utc, preservation_manifest_sha256, clock_id, replay_sha256
(object with exact observations, ticks, policy, provenance byte digests).
Retain the exact request SHA-256 separately. Training must precede
evaluation by the existing 24-hour embargo. Evaluation is at most 90
days. Reconstruct original 14.2 preservation bundles at the training
and evaluation cutoffs. Fit only training-resolved labels; late
training revisions and conflicts block comparison. Freeze all eligible
origin-only hypotheses before computing economic outcomes. Trailing
origins whose scenario horizons extend beyond the declared evaluation
window are not eligible. No outcome-based choice of candidate.

Use the existing shadow CSV contract and original bid/ask tick replay
with exact source, declared clock, and evaluation-window binding.
Each origin is matched to its next M15 boundary; the shared shadow
snapshot supplies ATR and execution context, not the predictive side.
All arms use the same predeclared replay policy (SL/TP ATR multiples,
holding and entry timeout, gap/spread limits, slippage, commission and
financing). Compare conditional, marginal, momentum, abstention, fixed
LONG/SHORT and the four imported research shadow strategies. These
are not a substitute for the official EA baseline. Duplicate directions
share the same isolated quote replay. No invented fills, returns or
missing data: unknown paths remain null, and metrics use the common
complete opportunities only. Retain the whole eligible ledger and
reasons, including failed matches and rejected alternatives.

Existing holdout sample/class/span/expansion floors, 80% common
coverage and 30 resolved conditional trades are screens, not
significance or economic approval. Descriptive metrics remain labeled
as such even when screens fail. All assumptions remain hypothetical;
no account currency P&L or verified execution. No shadow action other
than NO_TRADE, no authority, strategy promotion or profitability claim.
Use only stable, closed evidence. Do not run a broker or active capture.

    python -m scripts.agent_integrated_economic_replay --bundle preserved-a --request economic-request.json --expected-request-sha256 RETAINED-DIGEST --observations observations.csv --ticks ticks.csv --policy replay-policy.json --provenance provenance.json --output economic-report.json

Exclusive output outside inputs, 16 MiB report, existing replay byte,
row and work bounds, at most 2000 candidate origins. Large datasets
require bounded studies; don't raise ceilings or pool results without
a registered protocol. Five regression tests exercise actual probability
fit/quote replay, cost-sensitive opposite directions, censored and missing
paths, original preservation with insufficient evidence, digest/clock/
window rejection, and work bounds. Synthetic examples do not establish
market performance. Next: sufficient real evidence, precommitted
strategy comparison, independent economic review and shadow parity.


The full-path regression also recreates the 200 resolved training
scenarios in preserved journals, compares the exact frozen model hash
against the single-origin decision API, and verifies that a losing
conditional hypothesis remains a loss rather than being selected away.
One matched evaluation opportunity must remain statistically insufficient.
