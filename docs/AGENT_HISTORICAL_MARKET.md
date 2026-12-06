# GTX-QRL 8B.3 — Historical Market Intelligence

Offline audit of existing agent_broker_ticks.py exports. No new MT5
connection and no access to the active research journal. Keep the running
capture untouched. Once collection is finished, use the existing
read-only broker export within its original one-hour/24-hour restrictions.

Checks raw and projected CSV bytes against SHA-256, raw schema, prices,
raw/candidate clock mapping, half-open requested windows, chunk row counts,
same-ms duplicates and conflicts, gap metrics, and captured clock evidence.
Excluded boundary counts and historical receipt times cannot be independently
reconstructed from the retained projection. Source is not authenticated.
A manifest with a self-consistent rewrite can still pass local checks.

Combines up to 24 non-overlapping bundles, max 500,000 retained rows,
32 MiB per CSV and 64 KiB per manifest. Server, symbol, offset and build
must match. Gaps between requested windows and quote gaps beyond a
configurable review threshold (default 60 seconds) suppress replay output.
This threshold is a conservative diagnostic choice, not an established
broker service standard. No interpolation, calendar inference, clock
certification or silent overlap reconciliation. Spread summaries use
unique observed milliseconds of clean bundles, not time-weighted spread.
Diagnostic-only bundles never produce candidate replay. Export remains
unverified for completeness, actual historical offsets and execution.

    python -m scripts.agent_historical_market --bundle tick-capture-001 --bundle tick-capture-002 --output-dir historical-audit-001

Optional --max-gap-ms is explicit in the report. New directory only;
historical-audit.json is written last, ticks.csv only if no review flags.
A candidate replay CSV still requires authentic strategy decision telemetry,
symbol environment and separate provenance checks. No OOS certification,
training, profit claims, broker actions or execution authority. Thirteen
synthetic cases exercise original exporter, consolidation and tampering.
