# GTX 10.3 — Historical Training Dataset Engineering

Reproducible, operator-run dataset export for the four scenario outcomes
and separate binary volatility-expansion outcome introduced in 9.5.
This is not the earlier one-candle semantic target dataset, nor an
economic trade-return dataset. No model fitting occurs here.

## Source and chronology

Use a stable SQLite journal copy, exact server/symbol/offset, and explicit
training and evaluation checkpoints. Optionally supply a later monitor
checkpoint. Verify the local journal chain, slice at the last requested
checkpoint and reconstruct each cohort from its own prefix. Reuse the
9.6 scenario cohort (including semantic archive validation, conflicting
closed-bar rejection, causal origin time and nonoverlapping horizons).
Validate the durable session contract where present; do not infer a legacy
schedule. Reject archives with missing source identity.

Each later partition starts at least 24 hours after the preceding
checkpoint time. Checkpoints must be strictly increasing. Compare the
earlier origins and already resolved labels against later reconstructions.
Reject revisions. Unresolved training or reference labels remain null in
their own partitions even if later archives resolve them. Do not move
excluded early origins into later partitions. A cohort's greedy horizon
reservation is maintained regardless of whether an origin resolves.
No overlapping horizons or repeated row identities between partitions.

## Feature and label schema

The initial explicit feature allowlist is momentum direction, timeframe
alignment, normalized historical range width in bps, distance to the
upper boundary in bps and distance from the lower boundary in bps. The
last three are calculated relative to the frozen anchor close. They use
only the 9.5 causal scenario contract and are not fitted transformations.
Origin hash/sequence, times, quality flags and scenario-contract digest
are metadata, NOT model inputs. No target, future witness or outcome
availability fields belong in the feature vector.

Separate feature and label arrays within each partition are joined by
row_id (origin event hash). Labels contain the primary class, independent
binary expansion flag, availability time and later archive/bar hashes.
Unresolved rows have null outcomes and no witnesses. Supervised fitting
must select only resolved rows and the allowlisted feature fields.
No scaling, imputation, encoding fit, feature selection or normalization
across partitions; the next phase will define additional causal features.

Each partition has independent feature, label, cohort and partition
digests. The complete artifact also binds the exact request bytes and
the canonical dataset body. Verify by recomputing from original pinned
evidence and comparing exact exported bytes. This detects changes
relative to the trusted checkout and locally verified journal; it is
not a signature, externally witnessed timestamp or proof of source identity.

## Sample screening

Preserve the experimental 9.6 floors: 200 resolved training origins,
100 resolved evaluation/monitor origins, 30/20 per primary class and
binary outcome, seven-day span per window. Report unresolved counts,
cohort-prefix exclusions and origins before each partition start.
HISTORICAL_SAMPLE_FLOORS_MET means only training and evaluation screens
pass; monitor_floor_met is separate and false when absent. A floor pass
does not prove independence, significance, profitability or official OOS.
A 96-attempt pilot cannot satisfy the training floor.

## Usage

Request JSON has schema 1, source (server, symbol, offset_seconds),
training_checkpoint, evaluation_checkpoint and monitor_checkpoint
(null if not supplied). Each checkpoint is exactly seq and event_hash.
Use actual retained checkpoint values, not placeholders or guessed clocks.

    python -m scripts.agent_historical_training_dataset --db research-copy.sqlite --request dataset-request.json --output historical-dataset.json create

    python -m scripts.agent_historical_training_dataset --db research-copy.sqlite --request dataset-request.json --output historical-dataset.json verify

Create writes a new exclusive JSON file; verify reads it without changing
it. Request <=16 KiB, pinned prefix <=10,000 events, artifact <=32 MiB.
Repeated cohort reconstruction and whole-chain validation are not hard
runtime/memory guarantees. No external dependencies, broker access,
active capture changes, journal writes, live orders or promotion.

    python -m pytest tests/test_agent_historical_training_dataset.py -q

Seven synthetic tests cover unresolved labels, partition isolation,
pinned reproducibility, witnesses, embargo, conflicting bars, invalid
requests and tamper detection. Full CI pending before integration.

Next: 10.4 Advanced Feature Engineering, with causal multi-timeframe
features and explicit missingness rather than fitted transformations
using evaluation data.
