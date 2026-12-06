# GTX-QRL 8B.5 — Statistical Validation

Recompute 8B.4 from the five original inputs and an explicit JSON plan:
```json
{"schema":1,"split_broker_epoch":1728000,"block_days":1}
```
The example split must be replaced by an M15-aligned epoch inside the
chosen replay policy window. All timestamps retain the declared broker
clock; no historical UTC offset is inferred. Pin the plan independently
before evaluation; a local digest does not prove preregistration.

Discovery and holdout are chronological, with a conservative purge based
on the maximum entry/holding/gap horizon. Partial final holdout blocks
are excluded. No selection, fitting, or claim of a previously untouched
holdout. Recompute from original replay, not an editable results report.

Compare all 15 arm pairs per symbol (max two symbols), on the same
all-arm evaluable opportunities. Score known abstention as zero only
under the 8B.4 contract. Coverage denominators count imported eligible
partition opportunities, not scheduled market slots. Require 20 full
occupied calendar-duration blocks, 100 matched rows and >=80% matched
coverage before computing approximate intervals. Report adjacent block
mean lag-one correlations; constant/missing series are null.

Nonoverlapping block bootstrap: 12,000 seeded resamples, resampling
whole blocks with pairing across arms and weighting by opportunity count.
Bonferroni nominal family alpha .05 across all planned holdout pair/symbol
contrasts, including insufficient segments. Percentile intervals are
approximate, conditional on representative blocks and dependence
assumptions; they do not establish significance, independence, or control
for earlier model/plan searches. Degenerate intervals withheld. No p-values
or automatic winner declaration. Discovery contrasts are descriptive only.

    python -m scripts.agent_statistical_validation --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan plan.json --output statistical-001.json

Exclusive JSON output. Seven synthetic regression cases. Max 60 full
holdout blocks per symbol, no new dependencies. The original replay
work budgets remain in effect and may constrain sample sufficiency;
do not relax evidence floors to force an interval. No connection to MT5,
orders, real P&L, official OOS, or promotion. Depends on PR #146.
