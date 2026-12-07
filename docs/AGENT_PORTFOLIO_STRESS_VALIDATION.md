# GTX 13.10 — Portfolio Stress Validation

The [Master Roadmap](GTX_MASTER_ROADMAP.md) closes cycle 13 with a joint
synthetic stress review and explicitly separate empirical gates. Reuse
the 13.9 semantic journal replay and fixed policy, 13.4 margin screen
and conservative rounding, and 13.8 hypothetical cost convention.
Do not duplicate replay engines or assert a unified actual portfolio.

Input: a stable, dedicated synthetic 13.9 journal copy and a schema-1
request with source_type SYNTHETIC, exact checkpoint (seq, event_hash),
and quote_assumptions keyed by every configured symbol. Each symbol
has integer spread_bps, assumed_slippage_bps_per_side and
assumed_commission_bps_roundtrip. Pin the exact request bytes. Recompute
the whole journal, require its last event to match the retained
checkpoint, and require the final event itself to have evaluated a
fresh (at event time) financial snapshot. A stop, missing input or
uncertain transition is not silently valued at an earlier balance.

Keep the same initial capital, peak, current equity, held/uncertain
reservations, risk limits and notionals across every case. Four
simultaneous shocks (0%, 5%, 15%, 30%) with margin multipliers
1, 1.5, 2, 3 and 13.8 base/moderate/severe cost assumptions; one isolated
30% shock per active symbol; one joint unavailable-quote case. The
last is explicitly blocked, not valued. The isolated case retains
severe cost/margin conditions on all assets. All choices are frozen
hypothetical assumptions, not probability estimates. Gross linear
long exposures, no netting or FX. Cost proxy is charged once to gross
notional; 13.4 standalone diagnostics are separate, not added again.
No actual trade or funding lifecycle. Compare stressed equity, margin,
gross leverage, drawdown and current-equity risk limits; preserve
uncertain exposure. Missing quotes cannot imply release or liquidation.
Report criteria individually; no readiness score or automatic policy
changes. A protective state or breach is explicit; no exposure is not
a successful stress validation.

Historical 13.5 correlation and 13.6 tail estimates require separately
preserved common-case observations. Those estimates and 13.8 quote
admission do not yet identify the same executable strategy, and the
13.9 synthetic inventory is not broker reconciled. These empirical
criteria remain NOT_PROVIDED. No statistical or financial acceptance
of GTX 13 is implied. Existing joint replay (8B.9 and 10.8) remains
the research route for economic returns from genuine shadow telemetry.

    python -m scripts.agent_portfolio_stress_validation --db FROZEN-SYNTHETIC.sqlite --request stress.json --expected-request-sha256 RETAINED-DIGEST --output stress-review.json

New JSON only; no writes to journal, no new packages or broker calls.
Do not use an active capture journal or run expensive research during
capture. Six regression tests cover joint arithmetic, missing quotes,
absent evidence and no exposure, exact pins, protective state, inventory
and exclusive output. Full CI and same-policy empirical evidence
remain required. Next main phase: GTX 14.1, once dependencies are reviewed.
