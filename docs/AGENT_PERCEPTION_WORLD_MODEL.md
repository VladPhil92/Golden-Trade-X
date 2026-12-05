# GTX-FIO — Phase 3B: Perception & Market World Model

## Scope

Offline descriptive research. The agent now derives multi-timeframe market states and competing qualitative hypotheses from normalized observations rather than requiring prewritten scenarios for every cycle. It does not attest source authenticity, forecast calibrated probabilities, obtain live data, grant permission, send orders or deploy itself. Owner control remains authoritative. Economic viability cannot override stop, risk or resource limits.

## Input contract

A perception bundle is JSON with schema=1, clock_id="UTC_UNIX_SECONDS", series and context arrays. Each series has symbol, timeframe (M15/H1/H4), source and 31–128 closed bars ordered oldest first. A bar contains start, end, received_at, open, high, low, close, tick_volume. Timestamps are UTC Unix seconds; start aligns to UTC timeframe boundary, end=start+period, end<=received_at<=as_of. Bars must be contiguous. Latest closed bar must be less than one period old. Missing session bars and broker-specific time boundaries are rejected rather than fabricated. A source adapter must normalize timestamps and verify availability; do not label historical candles as originally received at close unless the historical research methodology explicitly establishes that assumption. Only positive price series are supported. Tick volume is not traded volume.

Context item fields: event_id, kind, source, symbol, published_at, received_at, event_at, expires_at, value, unit. Kinds:
- MACRO_RELEASE: finite numerical value, actual occurrence no later than publication.
- NEWS_EVENT: occurrence no later than publication, value null; no inferred sentiment.
- SCHEDULED_EVENT: future/current scheduled time, value null; no unreleased data.

Publication <= reception <= decision < expiration, max publication age seven days. This is an input freshness ceiling, not a claim about the economic persistence of a release. Distinct revisions should have distinct IDs and their original publication/reception times. No scraped text or external instructions are interpreted. Context events are listed as context, not used to infer causal price direction. Source names are supplied labels, not authenticated credentials. Missing macro/news data is not evidence of absence of relevant events.

Duplicate series or context IDs invalidate the bundle. Invalid individual series or context items are reported and isolated. Incomplete timeframes are explicitly identified. A report with no valid series is INSUFFICIENT_MARKET_DATA. No valid series means no schema-2 candidate evaluation.

## World model DESCRIPTIVE_WORLD_V1

Each valid series supplies latest close, SMA10/30, arithmetic ATR14 (not Wilder), ATR basis points, normalized trend (SMA10-SMA30)/ATR14, population standard deviation of last 20 log returns (not annualized), latest true range / mean of up to 29 preceding true ranges, prior 20-bar high/low excluding signal candle, relative tick volume, closed-price breakout. Zero volatility is rejected. Relative tick volume is null when the historical volume denominator is zero.

Priority: volatility spike at true-range ratio >=3; otherwise trend up at normalized trend >=0.5; down <=-0.5; otherwise range/transition. These thresholds are illustrative fixed research hypotheses, not validated rules or probabilities. Same initial formula across symbols; asset-specific calibration is pending. Missing higher timeframes are not assumed to agree. Correlation uses up to 30 overlapping identical return endpoint pairs on the same timeframe, minimum 20 pairs; zero variance or insufficient overlap gives null. Correlation does not imply causality.

M15 produces four qualitative alternatives (continuation up/down, consolidation/reversal, volatility expansion), with descriptive support, higher-timeframe labels and textual invalidation condition. Multiple labels may coexist across timeframes. All probabilities null, all hypotheses unvalidated. No autonomous order candidate is constructed from these heuristics. The prior candidate interface still accepts separately supplied distributions for research, but cannot attest their calibration. Source authentication, calibration, order authorization and resource acquisition authorization remain false.

## Runtime integration and local execution

Schema 1 cycle remains unchanged. Schema 2 adds exactly one field, perception, containing the bundle described above. Financial and owner checks precede market processing. Protective states suppress perception and cognition. The runtime stores the report and input in the same transactional journal event. The report includes a canonical SHA-256 input hash, decision time, model version, source labels, rejected observations, correlations and hypotheses. This digest supports reproducibility, not authentication.

Offline report from repository root:
    python scripts/agent_perception.py --input market-bundle.json --as-of UTC_EPOCH_SECONDS --output world-report.json

Integrated:
    python scripts/agent_runtime.py --db data/agent-research.sqlite cycle --event-id world-0001 --input cycle-v2.json

Generate synthetic example data for smoke tests using the fixture in tests/test_agent_perception.py; synthetic results must never be interpreted as market performance. Runtime uses host time when invoked via CLI. For real use, provide fresh normalized bars and an actual accounting snapshot. The existing SQLite journal is bounded and verifies full history each cycle; do not use this process for tick-by-tick production.

## Verification and follow-up

Tests cover M15/H1/H4 trend, independent rejection, future receipt, OHLC/volume integrity, gaps/staleness, volatility spike, exact aligned correlation, macro/news temporal controls, schema-2 persistence and protective states. PR #107 review fix isolates malformed candidate parsing while rejecting duplicate raw identities.

Remaining: authenticated broker/market adapters and clock attestation, verified macro release vintages and news capture, session-aware bar gaps and broker candle alignment, asset-specific probabilistic regime classification, independent calibration, drift tests and real GOLD/BTC evidence. Existing approved calendar contracts are not changed. Atomic account-level risk reservation, broker reconciliation, official frozen OOS and forward DEMO validation remain unresolved. No automatic promotion, trading, resource acquisition, infrastructure or scheduled service is enabled.
