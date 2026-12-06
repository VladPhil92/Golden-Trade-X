# Phase 6C — Correlation Intelligence

Optional offline diagnostic for the existing hash-verified episodic journal.
Reuses the semantic archive reader rather than downloading proxies or
modifying the running capture. Only validated complete M15/H1/H4 symbol
observations enter the diagnostic; this version analyzes M15 closes only.
No broker access, orders, journal writes, model retraining or risk discounts.

## Evidence and fixed windows

Group by broker server, declared offset and instrument. Repeated price candles
are deduplicated on start time. Contradictory OHLC versions quarantine the
entire candle and both adjacent close-to-close returns. No interpolation,
forward fill or bridging market gaps. Tick-volume or receipt-time differences
alone do not constitute a price conflict. Compute log(close_t)-log(close_t-1)
only for adjacent 15-minute candles, then align both return intervals exactly.

Anchor all windows to the last journal event time rounded down to M15.
The recent 32 slots (8 hours), previous disjoint 32 slots and long 96 slots
(24 hours) each require at least 75% common coverage (24 or 72 observations).
These are calendar windows, not the most recent N available observations.
Weekend closure, holidays, data gaps and stale captures can lead to
insufficient coverage; this version deliberately does not infer market
sessions. Zero variance produces no estimate. No single-symbol pair is
invented. Pearson correlation and sample covariance are calculated only on
the same aligned returns. Values are descriptive; pairwise covariances
cannot be treated as a positive-semidefinite portfolio covariance matrix.

Heuristic review flags: absolute recent correlation >= 0.7 or absolute change
against the previous disjoint window >= 0.35. Thresholds are fixed
experimental design choices, not statistically validated alarms.
A missing previous window does not establish stability. The long window
overlaps the short windows. The study is retrospective at the journal pin,
not a reconstruction of what was known at every past decision; later archive
versions may change results. A common declared offset is not independent
historical clock or source authentication. No causal or predictive claim.

## Operation after collection

    python scripts/agent_correlation_intelligence.py --db agent-memory.sqlite --output correlation-report.json

Use a new output path. The report includes checkpoint, source groups, unique
bars, repeated price rows, quarantined identities, window coverage and
descriptive statistics. Current BTCUSD-only collection cannot establish
BTCUSD/GOLD dependence. A future separately planned synchronized multi-asset
capture is necessary, during overlapping trading sessions. Nasdaq, dollar
and interest-rate factors are not automatically added; each needs its own
instrument mapping, units, availability timestamps and verified clock.
Existing macro correlation engine remains unchanged.

No risk discount or hedge effectiveness certification. Gross nominal
portfolio limits remain independent. Future work: complete-case PSD
covariance, dependence-aware uncertainty, synchronized mark-to-market
exposure and stress tests. No production promotion.
