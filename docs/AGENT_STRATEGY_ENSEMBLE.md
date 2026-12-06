# GTX-QRL 8B.10 — Strategy Ensemble Research

Offline two-rule research comparison on the four archived M15 strategy
directions, using the same bid/ask replay policy and independent nominal
risk limits. Fixed consensus requires at least two supporters and absolute
net vote margin of at least half the total four weights. Opposing votes
subtract; no signal contributes zero votes. Invalid shared data never emits
a direction. Weighted consensus uses the same rule, with nonnegative
weights capped at 1 R per matched opportunity. Each weight is the positive
part of training mean net R per opportunity, only if at least 20 resolved
trades support the arm. Requires two positive weights, 100 matched training
opportunities, 7 days span and 80% imported-opportunity coverage. Otherwise
the weighted arm is unavailable, not a zero-return arm.

Explicit M15 split, conservative training horizon purge, 24-hour embargo,
holdout-end horizon purge. The training engine receives only pre-split
quotes and observations and a truncated policy. Hash the complete canonical training observations, unique pre-cutoff
quotes, training ledger and model; holdout results cannot affect fit. Full original replay checks
provenance but its returns are not used in fitting. The report is a
retrospective freeze, not externally attested prospective registration.

Compare fixed consensus and original arms on a common evaluable population;
if weights are available, separately compare all six arms on their common
population. Disclose both-traded matched subsets, coverage, deliberate
abstentions and unknown execution. Separate per-symbol nominal portfolio
simulations; no cross-symbol allocation. Holdout coverage/span/count review
flags are diagnostics, not significance certification. No selection or
optimization on holdout. No actual account P&L or mark-to-market equity.

Example plan (choose an appropriate split for the actual broker window):
    {"schema":1,"split_broker_epoch":777600}

    python -m scripts.agent_strategy_ensemble --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan ensemble-plan.json --output ensemble-001.json

Inherited input budgets: 32 MiB, 5,000 unique observations, 250,000 unique
ticks and conservative 30 million replay visits. Exclusive JSON output.
Nine synthetic tests include future-return invariance, disabled weights,
partitioning, provenance, missing execution and no exposure. No broker
connection, local journal modification, promotion, orders or real-money
authorization. Subsequent work: independently attested prospective model
freeze, dependence-aware comparison and multi-asset portfolio research.
