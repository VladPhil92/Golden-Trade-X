# GTX 14.3 — Matched economic replay of integrated hypotheses

Second bounded implementation task. Reuses the exact frozen 14.3 model
and candidate generator; no independent replacement model. The original
single-origin research engine is unchanged in output semantics. Separate
operator-only retrospective evaluator, not a live signal or official OOS.

Request: schema 1, source, training_cutoff_utc, evaluation_start_utc,
evaluation_end_utc, preservation_manifest_sha256, clock_id, replay_sha256
(object with exact observations, ticks, policy, provenance byte digests).
Retain the exact request SHA-256 separately. Training must precede
evaluation by the existing 24-hour embargo. Evaluation is at most 90
days. Reconstruct original 14.2 preservation bundles at the training
and evaluation cutoffs. Fit only training-resolved labels; late
training revisions and conflicts block comparison. Freeze all eligible
origin-only hypotheses before computing economic outcomes. Trailing
origins whose scenario horizons extend beyond the declared evaluation
window are not eligible. No outcome-based choice of candidate.

Use the existing shadow CSV contract and original bid/ask tick replay
with exact source, declared clock, and evaluation-window binding.
Each origin is matched to its next M15 boundary; the shared shadow
snapshot supplies ATR and execution context, not the predictive side.
All arms use the same predeclared replay policy (SL/TP ATR multiples,
holding and entry timeout, gap/spread limits, slippage, commission and
financing). Compare conditional, marginal, momentum, abstention, fixed
LONG/SHORT and the four imported research shadow strategies. These
are not a substitute for the official EA baseline. Duplicate directions
share the same isolated quote replay. No invented fills, returns or
missing data: unknown paths remain null, and metrics use the common
complete opportunities only. Retain the whole eligible ledger and
reasons, including failed matches and rejected alternatives.

Existing holdout sample/class/span/expansion floors, 80% common
coverage and 30 resolved conditional trades are screens, not
significance or economic approval. Descriptive metrics remain labeled
as such even when screens fail. All assumptions remain hypothetical;
no account currency P&L or verified execution. No shadow action other
than NO_TRADE, no authority, strategy promotion or profitability claim.
Use only stable, closed evidence. Do not run a broker or active capture.

    python -m scripts.agent_integrated_economic_replay --bundle preserved-a --request economic-request.json --expected-request-sha256 RETAINED-DIGEST --observations observations.csv --ticks ticks.csv --policy replay-policy.json --provenance provenance.json --output economic-report.json

Exclusive output outside inputs, 16 MiB report, existing replay byte,
row and work bounds, at most 2000 candidate origins. Large datasets
require bounded studies; don't raise ceilings or pool results without
a registered protocol. Five regression tests exercise actual probability
fit/quote replay, cost-sensitive opposite directions, censored and missing
paths, original preservation with insufficient evidence, digest/clock/
window rejection, and work bounds. Synthetic examples do not establish
market performance. Next: sufficient real evidence, precommitted
strategy comparison, independent economic review and shadow parity.


The full-path regression also recreates the 200 resolved training
scenarios in preserved journals, compares the exact frozen model hash
against the single-origin decision API, and verifies that a losing
conditional hypothesis remains a loss rather than being selected away.
One matched evaluation opportunity must remain statistically insufficient.


### Retrospective reference-price integrity

Before computing any returns, reconstruct the retained 14.2 bar snapshot
at the same evaluation cutoff and verify that its campaign inventory and
event/witness counts match the scenario cohort. For each valid shadow
snapshot, match the exact signal candle's UTC start and end and require
its recorded SignalClose to equal the unquarantined preserved M15 close.
Missing or mismatched references retain the opportunity and all directions
but give null returns, including abstention, and explicit rejection codes.
The report retains the reference snapshot hash and per-match witness hash,
event identity, observed archive time and both prices. The existing
64 MiB snapshot budget applies in addition to the other bounds.

No tolerance or rounding is inferred; differing price precision requires
a separately justified contract. This is a retrospective cross-check:
the retained witness may have been archived after the decision or trade.
It does not attest ATR, quote completeness, actual fills or availability
at decision time. The reference is never used to choose the hypothesis.
The full-path test now uses a price-consistent synthetic reference; four
additional parameterized rejection cases cover missing/mismatched bars,
wrong candle end, and source/conflict rejection (two assertions in the
last test).

## Exclusive publication (audit A4 follow-up)

The retrospective replay CLI now uses the same bounded publication primitive
as signed economic replay and the other integrated research commands. It
resolves the parent once, rejects retained inputs and existing destinations,
then publishes complete flushed bytes via an exclusive same-filesystem hard
link. A failure before publication leaves no partial final file and permits
retry; existing artifacts are never deleted or replaced. Unsupported filesystems
fail closed. This does not guarantee crash/power-loss durability or defend
against hostile replacement of the already-resolved directory. No report
schema, digests, candidate rules, economic metrics or authority flags changed.
Six CLI regressions use synthetic stub reports to test publication, not economic
performance. Existing full-evidence replay tests remain unchanged. Windows
filesystem compatibility requires separate validation.


## Optional boundary accounting

The retrospective evaluator accepts `--include-boundary-inventory`.
When frozen training is eligible, this adds a deterministic inventory of
all expected next-M15 boundaries, matched replay groups, missing groups
and unused groups. Group hashes cover every parsed strategy observation;
times are normalized to UTC using the declared offset. Unused groups are
often legitimate nonselected scans, not evidence of fraud or missed trades.
A missing group retains its existing null-return opportunity. The
inventory does not change candidate selection, replay metrics or
acceptance flags. With blocked training it is null, not an empty success.
Default report shape and bytes are unchanged. The optional report remains
subject to the existing output budget; no additional file or broker access.
Three regressions exercise real parsed quote replay, denominator accounting,
offset normalization, duplicate-boundary rejection and original-evidence
blocked training. This helper is available for later signed schedule
integration but does not claim to complete it.
