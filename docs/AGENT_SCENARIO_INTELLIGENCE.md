# GTX 9.5 — Scenario Intelligence

This research stage translates the freshly recomputed 9.4 dynamic world
into explicit, falsifiable and unweighted market hypotheses. It uses the
same pinned 9.2 evidence and static 9.3 workflow. It never reads future
outcomes during hypothesis generation.

## Frozen outcome contract

For each symbol require an available contiguous M15 structure (21 bars)
and ten-return momentum. Freeze the latest closed price and the previous
20-bar high/low. Expand the boundaries to include the latest close:
lower = min(prior low, latest close), upper = max(prior high, latest close).
Degenerate or unavailable ranges do not produce scenario contracts.
The horizon begins strictly at the next UTC quarter-hour after the
decision and includes four complete contiguous M15 bars (one hour).
No partial candle is counted. These fixed horizons and boundaries are
research design choices, not optimized or validated trading thresholds.

Four mutually exclusive and exhaustive close-path labels for a complete
future horizon:

- UP_BREAKOUT: final close strictly above upper.
- DOWN_BREAKOUT: final close strictly below lower.
- FAILED_BREAKOUT: final close within inclusive boundaries, with at
  least one future close strictly outside either boundary.
- INSIDE_RANGE: all future closes within inclusive boundaries.

Continuation/reversal describe each directional label relative to the
observed M15 ten-return momentum sign. They are not extra outcome classes.
A separate overlapping VOLATILITY_EXPANSION tag means the future maximum
high minus minimum low is at least the frozen range width. It can coexist
with any primary outcome. These are price-path labels, not orders,
trade fills, targets, stops or economic returns.

Each scenario includes explicit confirmation, invalidation and qualitative
support/contradiction/unknown conditions from momentum, timeframe alignment,
prior breakout, contiguous regime or recent volatility ratio >= 1.5.
These heuristics are transparent but uncalibrated; no weighting, confidence
score, probability distribution, strategy choice or performance inference.
A missing feature is unknown. Missing essential contiguous structure
withholds the contract rather than inventing a range.

## Use

Use a verified journal copy after collection, with Python 3.12 and the
explicit pinned request documented in phase 9.2.

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --request evidence-request.json --scenarios --output scenario-cycle.json

The explicit flag includes the dynamic-world prerequisite. Default and
existing --dynamic-world behavior remain unchanged. Optional cognition
assumptions remain independent and are never treated as scenario forecasts.
The static adapter checks source inventory, metadata planning permissions
and the evidence/state binding. Full cycle includes source fingerprints,
stage hashes and a scenario report digest. Trust the checkout: these are
local consistency checks, not external authentication or prospectively
witnessed commitments.

The pure classify_complete_path helper specifies the outcome partition
for an exact four-bar future path. It validates candle geometry, timestamp
grid, receipt availability and completeness, but does not authenticate
sources or compare later journal archives. It is NOT invoked by the
orchestrator, does not accept a future journal automatically, and cannot
establish economic or source provenance. Phase 9.6 must independently
reconstruct the original scenario and later evidence from verified
checkpoints, reject conflicting outcomes and perform chronological
training/holdout separation and calibration before claiming probabilities.
Missing, conflicting or unobserved outcomes must not be invented.

## Validation

    python -m pytest tests/test_agent_scenario_intelligence.py -q

Eleven synthetic cases test mutually exclusive outcomes and equality at
boundaries, overlapping volatility, missing/future paths, gap suppression,
binding/authority rejection, historical isolation and static workflow
compatibility. No new external dependencies, broker access, journal
mutation, automatic order execution, selection or promotion.
