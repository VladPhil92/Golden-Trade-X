# GTX 14.3 — Integrated Decision Engine: first bounded research task

Offline integration of GTX 14.2 multi-campaign scenario evidence and the
existing GTX 9.6 frozen probability benchmark. This is a research decision
adapter, not an implementation of the entire 14.3 acceptance contract.

The operator provides the original 11.1 preservation bundles and an
independently retained exact-byte request digest. Reconstruct the training
and decision cohorts separately, using identical retained bundle inventory
and two explicit cutoffs. The training cutoff is at least 24 hours before
the decision. Reuse the existing 200-resolved-origin, per-class, expansion,
and seven-day span screens; fit only labels resolved by the training
cutoff. A conflict or a revision to a resolved training label blocks
candidate generation. Unresolved training labels are never backfilled
from the decision cohort. The exact requested origin must be present in
the 14.2 nonoverlapping cohort and archived at the specified decision
timestamp. No earlier origin is reused. The decision adapter receives
origin features, not current labels or future returns.

Compare the fitted marginal and conditional scenario distributions, a
simple momentum baseline and an abstention baseline. The fixed descriptive
directional hypothesis is LONG or SHORT only if the matching breakout class
is uniquely highest; ties or nondirectional classes give NO_TRADE.
The report retains the policy, source, cutoff, training and decision
cohort hashes, sample screening, frozen fit, origin, alternatives,
conditional bucket support and probability margins. These probabilities
are not calibrated probabilities of trade success.

**Shadow action remains NO_TRADE** regardless of the directional
hypothesis. The cost-adjusted expectancy is explicitly null until the
next bounded task integrates genuine matched execution-cost and economic
evidence for the same policy. No estimated or invented fees, fills,
payoffs, trade signals, orders, capital permission or live access.
No imported reports, retrospective tick references, or outcomes from
after the decision time are accepted as decision inputs. The local
reconstruction is not a prospective commitment or a formal holdout.
GTX 14.3 still requires matched strategy economic comparison, execution
parity, preregistration and real evidence before G2 acceptance.

Request schema 1: source (server, symbol, offset_seconds),
training_cutoff_utc, decision_at_utc, origin_event_sha256, and
preservation_manifest_sha256 (sorted unique list). Use original retained
pins and UTC timestamps, not invented values.

    python -m scripts.agent_integrated_decision_engine --bundle preserved-a --bundle preserved-b --request decision-request.json --expected-request-sha256 RETAINED-DIGEST --output decision-report.json

The output is exclusive, outside original evidence. Both 14.2
reconstructions retain their existing input bounds. The report is bounded
to 2 MiB. Re-run with identical original artifacts and exact request into
a new output path to reproduce. This is not a hard runtime guarantee.

Seven synthetic tests cover actual preserved-bundle reconstruction,
insufficient evidence, exact origin/embargo, late label revision, real
probability fitting, directional ties and exclusive CLI output. Tests
are not proof of real broker performance. CI, independent review and
actual evidence remain required.


### Full-path synthetic integration regression

The sufficient-sample regression builds 200 nonoverlapping resolved
origins from twenty independently preserved synthetic session journals
(80 DOWN_BREAKOUT and 40 of each other class). Original retained inputs
are verified and both temporal cutoffs reconstructed without mocking
the 14.2 cohort, 9.6 sample floors or fit. The separate decision bundle
also contains a post-decision archive, outside the decision cutoff.
The test expects a descriptive SHORT hypothesis with a still-blocked
NO_TRADE shadow action, no cost estimate and no authority. These
deliberately generated prices and class counts validate integration,
not actual predictive skill or market performance.
