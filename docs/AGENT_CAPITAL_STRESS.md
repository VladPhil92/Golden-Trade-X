# Phase 6B — Capital Stress Testing

Stacked on Phase 6A portfolio admission replay. Offline, optional and
deterministic. The tool integrates the existing isolated quote cost scenarios
with the same operator-defined portfolio limits. It never accesses MT5,
writes SQLite, changes a risk policy, or authorizes trading.

## Five scenarios

- BASE: original replay assumptions.
- MODERATE: existing moderate commission/financing/slippage scenario.
- SEVERE: existing severe commission/financing/slippage scenario.
- SEVERE_EXIT_PENALTY: severe cost results plus an additional 0.5 R loss
  per resolved exit.
- SEVERE_CLUSTER_PENALTY: severe cost results plus an additional 2 R loss
  per resolved exit inside an explicitly declared half-open broker-clock
  interval (maximum seven days).

The last two are separate counterfactual accounting shocks, not changes to
quotes, execution times, SL/TP geometry, or probability estimates. No cost
already included in net R is subtracted again. No missing outcome is
invented. These fixed penalties are experimental assumptions, not estimates
of XM execution or worst possible loss. Cluster bounds must be selected
before examining results for prospective use; the tool cannot attest that.

Every scenario replays admissions independently with the same limits and
event ordering. Realized losses may trigger the simulated circuit breaker,
thereby changing later admissions. Reports disclose shared, base-only,
scenario-only and actually admitted penalized opportunities. Differences
are whole-policy simulation comparisons, not paired trade-return estimates.
Unknown exits retain risk reservations. If any admitted position is censored,
the worst final index across scenarios is not reported. Maximum observed
closed drawdown is a partial metric, not marked-to-market risk. If no scenario
has any resolved admitted position, the status is NO_CLOSED_EXPOSURE and no
worst final index is reported as evidence of resilience.

## Operation

Use the same authentic telemetry, bid/ask tick history, provenance and
policy as Phase 6A, plus a separate stress.json with integer broker-clock
cluster_start and cluster_end inside the replay window. Example for a
synthetic window only: {"cluster_start":1803,"cluster_end":1804}.

    python scripts/agent_capital_stress.py --observations shadow.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits portfolio-limits.json --stress stress.json --output capital-stress.json

The report preserves input and stress hashes, cost policies, all five
portfolio audits and comparison metrics. Output is exclusive. This module
inherits input size and observation-count checks but is not a guarantee of
runtime or native memory usage. No simulation using the operator's candle
journal alone is possible. Tests use synthetic observations and ticks.

No Monte Carlo ruin probability, intratrade drawdown, margin, liquidation,
correlated price shock, actual account return, automatic retraining, or
production promotion is claimed. Next work: aligned multi-asset covariance
diagnostics, synchronized mark-to-market paths and explicit margin model.
