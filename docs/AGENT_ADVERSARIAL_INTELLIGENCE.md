# GTX 9.8 — Adversarial Intelligence

Operator-only historical research over the exact 9.7 selection inputs.
Recompute the original selection report and keep its historical choices
fixed. Never fit, reselect or optimize on the holdout. Insufficient 9.7
evidence yields null diagnostics, not synthetic results substituted for
missing observations.

## Three independent challenges

1. Probability ambiguity: for each frozen historical choice, minimize
   its frozen training utility over distributions within total variation
   radii 0.05, 0.15 and 0.30. Transfer probability mass from the highest
   to the lowest utility classes until the budget is exhausted or no
   further reduction is possible. Report the adversarial distribution
   and actual radius used. Abstention stays at zero. These are fixed
   sensitivity radii, not statistical confidence bounds.
2. Retrospective class shift: reweight observed holdout class frequencies
   using the same ambiguity algorithm and fixed choices' mean net R per
   class. This is a descriptive composition sensitivity, not a forecast,
   path simulation, or independently sampled stress event.
3. Execution stress: reuse original bid/ask tick replay with moderate
   and severe cost policies from 8B.6 cost resilience (slippage multiplied
   by 1.5 plus 1 bps, or 2 plus 2 bps; commission and financing multiplied
   by 1.5 or 2). A third stress triples the bid/ask spread about its
   original midpoint and applies severe costs. Preserve timestamps,
   directions, and the frozen conditional/marginal arm choices. A missing
   or censored stressed path is not zero; report coverage, statuses and
   paired baseline versus stressed results on the same surviving subset.
   Stop/target geometry can change with entry slippage, so outcomes need
   not be monotonic. No measured cost or stress probability is inferred.

Review flags: nonpositive worst utility for a non-abstaining choice,
incomplete stress path, negative stressed mean, negative class-shift mean.
These are review signals, not proof of robustness when absent. Paired
closed cumulative R drawdown is not actual account equity or margin risk.

## Usage

    python -m scripts.agent_adversarial_intelligence --db research-copy.sqlite --plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output adversarial-report.json

Original inputs and contract are defined in phase 9.7. Use only a verified
stable copy after collection. No new dependencies or automatic invocation.
Conservative aggregate replay scan budget 60 million, inherited 9.7
budgets, 8 MiB output; not hard runtime/memory limits. Exclusive output.
Report includes exact input hashes and the recomputed selection report hash.
No broker access, actual account P&L, certification, promotion or orders.

    python -m pytest tests/test_agent_adversarial_intelligence.py -q

Eight synthetic tests cover exact ambiguity, monotonicity, frozen choice,
stress replay, missing paths, class shift, insufficient evidence and work
limits. Next: 9.9 decision intelligence, an explainable review gate that
recomputes upstream evidence and makes unresolved restrictions explicit.
