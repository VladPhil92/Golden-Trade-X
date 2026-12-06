# GTX 9.6 — Probabilistic Intelligence

Operator-run, offline benchmark for the four 9.5 closed-price-path outcomes
and the separate binary volatility-expansion tag. This is deliberately a
transparent statistical reference rather than a complex ML model.

## Reconstructing evidence

Select exactly one archived broker server, symbol and UTC offset. Verify
the local journal chain against a separately retained checkpoint and slice
the prefix explicitly. Reuse the semantic archive checks (including source
labels, clock checks and exact original world-model reproduction). For the
selected source and symbol, compare repeated closed OHLC/tick-volume values
across all timeframes; a disagreement rejects the cohort, rather than
silently replacing historical values. A malformed archive claiming the same
server is rejected. Other servers and valid different offsets are isolated.

Reconstruct each origin at its local archive time, not its earlier nominal
observation time. Exclude captures older than the gateway's 120-second ceiling,
stale series/context and missing contiguous scenario features. Use the
same dynamic feature and scenario functions as 9.4/9.5. Greedily reserve
nonoverlapping future horizons by chronological origin order, even if the
outcome remains unresolved. Do not select origins using future labels.
Reconstruct each of the four exact subsequent M15 bars using a later valid
same-source archive that contains it; use earliest eligible archive per
bar, with receipt time no later than its capture time. The label only becomes
available after all four bars are archived. Record the event hashes and bar
hashes. Missing paths remain unresolved. Labeling is retrospective and
not independent proof of the historical clock or broker authenticity.

## Frozen probability model

For each of four exclusive primary classes, use a Laplace-smoothed marginal
frequency as baseline: (class count + 1) / (n + 4). Separately estimate the
binary volatility expansion probability with (count + 1) / (n + 2).
The conditional model shrinks counts in the fixed M15 momentum direction
and multi-timeframe alignment bucket toward the baseline, with a fixed
20-observation prior weight. Unseen buckets use the frozen baseline.
Primary probabilities sum to one; expansion is not a fifth class.

Training requires at least 200 resolved nonoverlapping observations,
30 examples per primary class and per binary expansion outcome, and at
least seven days between first and last origin. Holdout requires 100
resolved observations, 20 per primary class and binary outcome, seven days
of span, and an embargo of 24 hours after the training checkpoint time.
These are conservative experimental design floors, not a power analysis or
proof of statistical independence. A 24-hour capture is insufficient.

The freeze artifact binds the source, training checkpoint, cohort digest,
policy and fitted model. Evaluation reconstructs the training artifact
from its original prefix and rejects any difference; also checks resolved
training rows against the later prefix. The frozen model is never fitted
or recalibrated on holdout. Score the same eligible observations against
both the marginal baseline and conditional model: multiclass Brier
(sum of squared errors over all four classes), multiclass log loss,
binary expansion Brier/log loss, five-bin top-label reliability and ECE.
These are descriptive calibration diagnostics, not calibration certification.
Report unresolved post-embargo cases and exclusions, not invented outcomes.
When either sample floor fails, no performance metrics are emitted.

## Usage

Use a verified stable journal copy after collection, never the active
capture database. The freeze request JSON has exactly these fields:

    {"source":{"server":"EXACT-SERVER","symbol":"BTCUSD","offset_seconds":7200},
     "training_checkpoint":{"seq":123,"event_hash":"<actual 64 lowercase hex digest>"}}

The values above are illustrative, not a verified source or checkpoint.

    python -m scripts.agent_probabilistic_intelligence --db research-copy.sqlite --request train-request.json --output frozen-model.json freeze

Retain the frozen artifact separately. An evaluation request has exactly
one field, evaluation_checkpoint (seq and event_hash). It must refer to a
strictly later prefix of the same verified journal.

    python -m scripts.agent_probabilistic_intelligence --db research-copy.sqlite --request test-request.json --frozen frozen-model.json --output evaluation.json evaluate

New JSON output paths required. No overwrite. Artifacts <=128 KiB; pinned
prefix <=10,000 events; the inherited whole-chain verification still has
no hard memory/time bound. The stage is operator-only, not invoked by the
9.3 live or historical scenario workflow. No external dependencies, broker,
network, order, journal mutation, model promotion or automatic decisions.

## Boundaries and next phase

Local hashes are not independent timestamp attestations. Reconstructed
historical holdout is not official EA OOS or prospective forecast evidence;
no economic payoffs, executable costs or trade P&L are inferred. A later
research release should prospectively register the policy and collect a
separate forward sample. No calibrated live forecast is produced here.

    python -m pytest tests/test_agent_probabilistic_intelligence.py -q

Nine synthetic cases test later evidence, nonoverlap, conflict rejection,
frozen reproducibility, checkpoint/model tampering, class floors, proper
scoring, unseen buckets and exclusive output. Synthetic data are not evidence
of economic viability.

9.7 Strategy Selection Engine must combine independently validated scenario
probabilities with matched cost-aware strategy replays. It must not turn
price-path labels into assumed trade profits or permit automatic selection
on insufficient evidence.
