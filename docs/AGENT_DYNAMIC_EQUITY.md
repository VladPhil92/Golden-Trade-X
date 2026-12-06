# Phase 6D — Dynamic Equity Risk (sampled diagnostic)

Optional offline valuation of positions admitted by Phase 6A. Reuses the
validated isolated bid/ask replay and the same operator-defined nominal
risk reserves. No changes to its admissions or closed-drawdown circuit
breaker. The new threshold is a retrospective review threshold, not an
execution gate. No MT5 connection or journal write.

The reference index starts at 100. For each admitted open position use
the latest quote at or before the sampled timestamp (bid for a long,
ask for a short), the same assumed exit slippage and round-trip costs
as the isolated replay, divided by initial stop-distance risk. Multiply
net R by the fixed nominal initial-capital risk in index units. Add to
the realized closed index. Simultaneous exits aggregate first; the
sample records the post-event portfolio. Closing results reconcile with
Phase 6A. No double counting of hypothetical and realized costs.

The timeline contains a five-second grid from first entry, all admitted
entry and exit timestamps, and the final sample. If unresolved positions
remain, sample to the end of the declared window. If the most recent
quote exceeds the independent mark-age limit or any post-entry quote
gap exceeds the replay gap tolerance, the whole portfolio mark is unknown; no future quote,
interpolation or stale valuation is used beyond the mark-age limit.
Every admitted entry and resolved exit price is also reconciled with its
exact quote and each resolved net R with the same cost formula. Censored
positions remain reserved. Recovered quotes do not erase a post-entry
gap. Unknown marks do not update the observed peak. Observed drawdown is
only a lower-bound diagnostic of the sampled model path, not verified
intraday extrema or an upper bound on loss. Even complete sampled paths
may miss between-sample shocks or source outages.

Inputs: same five files as Phase 6A plus equity.json containing an explicit
integer review_drawdown_bps from 1 to 10000. Example for research only:
{"review_drawdown_bps":100,"max_mark_age_seconds":5}. The optional mark-age
limit defaults to the smaller of five seconds and replay gap tolerance;
it must be a positive integer no larger than that tolerance. Existing
one-field configurations remain accepted. This is a design input, not a
risk recommendation. A complete closed result can coexist with unknown
intermediate valuations. Version V2 records the effective mark-age limit.

    python scripts/agent_dynamic_equity.py --observations shadow.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits portfolio-limits.json --equity equity.json --output equity-report.json

Use an exclusive output file. Window <=7 days, maximum 250000 sampled
timestamps, 2 million parsed ticks, 20000 observations, 128 MiB per file
and estimated 1 million tick visits per isolated replay. These checks do
not guarantee native memory use or wall-clock duration. No exposure
produces no drawdown evidence. Unknown valuation or unresolved admitted
positions produce an incomplete path; final realized index is null when
positions remain open. A completed realized index does not certify an
otherwise incomplete path.

This diagnostic is not actual account equity, currency conversion, lot
sizing, margin, liquidation, liquidity or live atomic risk reservation.
No automatic promotion or orders. The current BTCUSD candle journal
does not provide the required shadow observation and tick CSVs. Synthetic
tests establish software behavior only. Future work: event-driven
valuation, causally enforced equity risk gate, account-specific contracts
and independent DEMO reconciliation under separate authorization.
