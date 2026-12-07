# GTX 13.7 — Liquidity Intelligence

Read-only historical quote-quality and cost-proxy review of retained
agent_broker_ticks DEMO exports. Independently usable for one symbol
or up to eight symbols; does not require a scored multi-asset matrix
or claim to evaluate the same execution policy as allocation or sizing.
No new tick collection or broker connection.

## Inputs

Supply a retained schema-1 request with start_utc_candidate and
end_utc_candidate (common half-open window, 60–3600 seconds, duration
divisible by five); assets (one to eight, each source containing
server, symbol, offset_seconds and a retained manifest_sha256);
maximum_quote_age_ms (1–60000), maximum_spread_bps (1–10000),
assumed_slippage_bps_per_side and assumed_commission_bps_roundtrip
(0–1000 each). Require distinct symbols on one server and offset.
Pin the exact request bytes. These are operator-declared assumptions,
not recommended execution thresholds.

Each asset folder must contain the original tick-manifest.json,
raw-quote-projection.csv and ticks.csv if the export produced replay.
Validate exact manifest and raw hashes, declared clock checks,
source/window, raw UTC candidate conversion, chronological row order,
chunk counts and boundaries, duplicate/ambiguous/invalid counts,
gap metrics and issues. For compatible exports reconstruct the exact
replay projection and verify its retained digest and parse contract.
For diagnostic-only exports preserve issues and suppress metrics.
This verifies internal artifact consistency, not historical offset,
receipt time, tick completeness or independent broker authenticity.
Excluded end-boundary rows and chunk receipt timestamps cannot be
independently reconstructed from the retained projection.

## Quote screen

Sample every five seconds from the common window start, excluding end.
At each grid point use only the latest raw quote at or before the
candidate timestamp, if within the declared age limit; no future
quote, interpolation or carry beyond that age. Same timestamp
identical quotes are deduplicated; ambiguous quotes block scoring.
Report missing grid points, fresh quote fraction, fraction of all
grid points with fresh quotes and acceptable spread, and maximum
observed gap including window boundaries. Report mean, nearest-rank
p50/p95/p99 and maximum sampled quoted spread in bps of midpoint,
declared roundtrip cost proxy (spread + twice assumed per-side
slippage + assumed commission) and absolute log-midpoint moves on
adjacent fresh grid points. These are grid-weighted descriptive
diagnostics, not market-order execution or price impact estimates.
Missing grid points break the move sequence. No verified calendars.

The descriptive review requires 100 unique quote timestamps and
95% fresh grid coverage per symbol. Also report the common passing
grid fraction across all symbols; it is not an execution admission
decision. If any export is diagnostic-only the common result is
blocked. Thresholds and floors are experimental.

## Usage

    python -m scripts.agent_liquidity_intelligence --request liquidity.json --expected-request-sha256 RETAINED-REQUEST --asset BTCUSD tick-export-btc --output liquidity-research.json

Additional --asset SYMBOL FOLDER arguments for the same window.
Exclusive JSON outside all quote export folders, max 8 MiB.
Per CSV 64 MiB, aggregate input 128 MiB, inherited 250000 row and
one-hour bounds per asset. No new dependencies. Do not acquire
ticks or run expensive research on an active capture host.

    python -m pytest tests/test_agent_liquidity_intelligence.py -q

Six synthetic regressions using original fake MT5 exports, sparse
and dense samples, diagnostic-only blocking, tampering, assumptions,
source identity and exclusive output. Full CI required.
No order book depth, trade size capacity, actual slippage, fill
probability, financing, FX, economic profitability or order authority.

Next (per the [Master Roadmap](GTX_MASTER_ROADMAP.md)): GTX 13.8 — Liquidity & Execution Optimization, followed by 13.9 — Capital Preservation Engine. This supersedes the earlier prospective phase numbering.
