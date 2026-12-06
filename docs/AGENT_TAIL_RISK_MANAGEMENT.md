# GTX 13.6 — Tail Risk Management

Offline empirical tail-loss review of the exact reconstructed GTX 13.2
dynamic and equal-weight policies. No allocation modification, real
account loss limits, trade or resource acquisition authority.

## Evidence

Provide original retained matrix and allocation requests, their exact
byte SHA-256 values and original individual verified preservation
bundles. The schema-1 tail request contains exactly schema and
allocation_report_sha256, the retained canonical allocation body
digest. Retain its exact byte digest. Reconstruct 13.1 and 13.2 and
verify the common matrix lineage. Block if allocation comparison is
insufficient. Bind all three input ledgers by digest.

## Tail estimation

Define loss as minus the weighted simple asset price returns; convert
log returns using expm1. Cash earns zero. For each scheduled decision,
reconstruct exactly its seven-day history available by the original
decision cutoff, and reweight every historical row with the original
decision's weights. Construct all forecasts before joining outcomes.
At each confidence level (95%, 99%), require at least ten expected
observations in the empirical upper loss tail and a history span of
three days. Thus at least 200 and 1000 common returns respectively.
The seven-day M15 rolling window cannot support the latter floor,
so 99% rolling estimates remain null rather than extrapolated.

VaR is the nearest-rank quantile of losses. Expected Shortfall is the
average of the worst fractional empirical tail mass: sum the worst
floor(n * alpha) losses, plus the fractional weight of the next
loss, divided by n * alpha. Retain signed losses and estimates; no
clamping of gains. The sample floor is a research design choice,
not a confidence interval, significance test or coverage guarantee.

## Evaluation and simultaneous loss screen

Join only actual matched common returns, check original decision
identity and outcome chronology, and reconcile weighted loss with
the original price-return proxy. Record strict exceedances (loss >
VaR), expected and observed exceedance counts/fractions, mean loss on
exceedance, longest consecutive breach run (gaps reset the run),
unmatched outcomes and unavailable forecasts. Descriptive review
status requires seven days of matched evaluation span and at least
ten expected 95% exceedances for each policy. No formal calibration
claim. Report separate descriptive full evaluation loss tails, which
may support 99% if sufficiently populated; these are NOT forecasts.

Estimate asset-level 95% loss thresholds from the initial training
history only. Count individual and simultaneous strict exceedances
in the disjoint post-embargo evaluation window; retain pairwise joint
counts and fractions. No asymptotic tail dependence inference.

## Usage

    python -m scripts.agent_tail_risk_management --matrix-request multi-asset.json --expected-matrix-request-sha256 RETAINED-MATRIX --allocation-request allocation.json --expected-allocation-request-sha256 RETAINED-ALLOCATION --asset BTCUSD evidence-btc --asset GOLD evidence-gold --request tail.json --expected-request-sha256 RETAINED-TAIL --output tail-research.json

Exclusive JSON outside preserved evidence, max 16 MiB. Inherited
matrix and allocation bounds. No additional dependency. Do not run
expensive reconstruction on an active capture host.

    python -m pytest tests/test_agent_tail_risk_management.py -q

Six synthetic regression cases cover fractional tail mass, sample
floors, breach runs, chronological isolation, joint losses, missing
outcomes, preserved evidence and exclusive output. Full CI required.
No currency conversion, execution costs, financing, mark-to-market
account losses, guaranteed maximum loss, automatic risk limits or
orders. Common-case selection, ties and serial dependence may affect
the diagnostics.

Next: GTX 13.7 — Liquidity Intelligence.
