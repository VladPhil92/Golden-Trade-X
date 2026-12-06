# GTX 9.7 — Strategy Selection Engine (historical research)

The first economic bridge between the frozen 9.6 scenario benchmark and
the original QRL shadow strategy replay. This is an operator-run historical
comparison, not a live selector, order adapter or automatic promotion.
Price-path labels alone are never converted into monetary payoffs.

## Exact matching and evidence

Use a stable copy of the verified SQLite research journal and original
MQL5 shadow candidate and bid/ask quote CSVs, fixed replay policy and
provenance manifest. Pin training and strictly later evaluation checkpoints.
Recompute the 9.6 model and its holdout diagnostics from the original
journal, with conflict checks and nonoverlapping scenario horizons.
Do not accept arbitrary model, scenario or replay reports.

Select exactly one server, symbol and normalized UTC offset. The shadow
export must match the server/symbol and declared broker clock identifier,
and the original replay validator verifies the exact CSV/policy hashes.
DEMO and synthetic sources only; no independent authentication or
historical clock attestation. The operator declares the mapping
broker epoch = normalized UTC + offset_seconds.

Match a scenario origin strictly before its next M15 boundary to the
complete four-arm shadow scan at exactly that boundary, not to the
nearest timestamp. Shadow observation and the entire conservative replay
horizon must fit inside the four future M15 bars and the respective
checkpoint cutoff. Reuse original executable-side bid/ask replay including
spread rejection, configured slippage, commission and financing.
All four strategy arms must have resolved trades or valid deliberate
no-signals; missing/censored executions and unresolved scenario labels
exclude the opportunity, not zero returns. Record counts and coverage
against all eligible scenario origins. Abstention is a separate zero-R
research reference. This complete-case comparison may be selection-biased.

## Frozen economic policy

Use the 9.6 training/evaluation floors (200/100 resolved nonoverlapping
origins, 30/20 per primary class and binary expansion outcome, seven-day
span in each sample, 24-hour embargo) on the matched populations too.
Require at least 80% matched coverage in each partition and at least 30
resolved training trades per eligible strategy. These are fixed experimental
design choices, not validated thresholds or a power calculation.

For each eligible strategy and each primary class, estimate training-only
mean net R and mean downside R = mean(max(0,-R)), counting deliberate
no-signals as zero. Freeze the table and its matched-training digest.
For a given causal feature bucket, calculate the historical research utility

    utility(arm) = sum_class p(class | feature) *
                   (mean_net_R(arm,class) - 0.25 * mean_downside_R(arm,class))

using the 9.6 frozen conditional probabilities (unseen bucket: marginal
baseline). This assumes the class-conditional payoff means are transportable
across feature buckets; that assumption is unverified. The volatility tag
is not treated as an extra mutually exclusive class or economic payoff.
The fixed downside penalty is not a risk limit or optimized parameter.

Compare the conditional policy, an otherwise identical marginal-probability
policy, the four fixed strategies and abstention on the same holdout
opportunities. Policy choices depend only on the origin feature and frozen
tables, not the holdout label, shadow direction or realized trade payoff.
Zero-utility abstention wins ties. No strategy is selected for actual use.
The ledger shows hypothetical historical arm choice, shadow direction,
scenario label, frozen score and matched net R. Report mean/sum R and
maximum drawdown of the closed cumulative R path, not mark-to-market,
capital allocation, account leverage/margin, monetary P&L or liquidation
risk. Insufficient samples produce null metrics and no historical choices.

Probability diagnostics remain separate; positive historical differences
do not certify calibration, economic edge, significance, independent
prospective registration or official EA OOS. Synthetic source is explicitly
flagged. The model is reconstructed from an earlier journal prefix, not
independently committed before collecting the economic data.

## Use

Plan JSON: schema 1, source (server, symbol, offset_seconds), clock_id,
training_checkpoint and evaluation_checkpoint (each seq/event_hash).
The clock ID must exactly match the original replay provenance. See the
9.6 and 8B.4 documents for actual input contracts.

    python -m scripts.agent_strategy_selection --db research-copy.sqlite --plan selection-plan.json --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --output selection-report.json

New output only. Inherited replay byte/count/work ceilings, 16 KiB plan,
8 MiB report, 10,000-event pinned prefix. Whole-journal verification and
repeated cohort reconstruction are not hard memory/time guarantees.
No new dependency, broker connection, capture change, journal writes,
live order or promotion authority.

    python -m pytest tests/test_agent_strategy_selection.py -q

Seven synthetic cases cover original replay matching, missing evidence,
frozen utility, abstention, coverage/trade floors, closed R drawdown,
insufficient end-to-end result and clock/provenance rejection.

9.8 Adversarial Intelligence should challenge these frozen historical
policies under stress and distribution shifts, preserving the distinction
between observed shadow replay, synthetic stress and actual execution.
