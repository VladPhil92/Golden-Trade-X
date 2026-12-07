# GTX 11.3 — Historical Data Expansion

Offline coverage catalog and segmented replay candidate export for original
MT5 DEMO tick bundles. Reuses agent_historical_market.audit_bundle and
the strict shadow replay tick parser. No terminal connection or new
acquisition is performed. The original exporter retains its one-hour
and 24-hour defaults. GTX 14.2 D5 adds an explicit schema-2 retrospective
mode with a seven-day lookback, one-hour windows and unchanged local
DEMO permissions. Both schemas are audited; the historical clock remains
an unverified hypothesis. See [broker tick export](AGENT_BROKER_TICKS.md).

## Study plan

Provide a JSON object with schema 1, source (server, symbol,
offset_seconds), terminal_build, start_utc_candidate, end_utc_candidate,
max_gap_ms and bundle_manifest_sha256 (unique exact-byte SHA-256 digests
of all retained tick-manifest.json files). Use actual source metadata
and externally retained digests. Maximum study span 90 days, 96 bundles,
500,000 raw rows and 128 MiB aggregate input. Bounds are experimental,
not throughput measurements. Source/build/offset must match exactly.
No implicit overlap reconciliation or cross-source merging.

Each original bundle is copied privately and audited using the original
raw quote, chunk accounting, clock check, manifest and replay projection
contract. Reject altered files, duplicate retained digests, unexpected
files, mixed source identity or windows outside the study range. A
historically declared offset is not independently authenticated.

## Coverage and exports

Order nonoverlapping requested windows chronologically. Report uncovered
intervals (including leading/trailing gaps), diagnostic-only windows,
and candidate requested-window duration. These durations partition the
study window exactly; candidate duration is NOT observed tick
completeness. The gap threshold applies to start/end and internal tick
gaps. Never join across uncovered windows, diagnostic bundles, excessive
cross-bundle gaps or segment row limits. Preserve original raw server
timestamps, quote prices and projection order; the replay parser
deduplicates identical same-millisecond quotes when counting unique
ticks. No interpolation, fabricated quotes or historical receipt times.

Output contains original expansion-plan.json, numbered segment CSVs
when available, and expansion-manifest.json written last. Each segment
has original bundle digest references and requested window boundaries.
Maximum 250,000 raw rows per segment, 32 MiB per CSV, 64 MiB aggregate
output. Segments are retrospective candidate replay inputs only. Do not
concatenate them to bypass boundaries or generate fictitious observation
CSV, provenance or journal events. Genuine matching shadow observations
and an independently appropriate replay policy/provenance are still
required for economic evaluation. This does not expand the causal
scenario training cohort or demonstrate prospective evidence.

## Usage

    python -m scripts.agent_historical_data_expansion create --plan expansion-plan.json --bundle original-ticks-a --bundle original-ticks-b --destination historical-expansion

Retain the printed manifest SHA-256 separately.

    python -m scripts.agent_historical_data_expansion verify --directory historical-expansion --expected-manifest-sha256 RETAINED-DIGEST

Verification checks published bytes against that retained digest; repeat
create with original inputs in a new directory to reconstruct results.
No existing files overwritten. An incomplete publication is not valid.
No independent source, historical clock, tick completeness, profitability
or execution authorization claims.

    python -m pytest tests/test_agent_historical_data_expansion.py -q

Seven synthetic regression cases cover order independence, disjoint and
diagnostic windows, gap screening, overlap and source binding, row
limits, tampering and exclusive publication. CI required before integration.

Next: GTX 11.4 Computational Performance Benchmarking. Measure actual
runtime and memory for verified research workloads, rather than infer
performance from configured limits or module count.
