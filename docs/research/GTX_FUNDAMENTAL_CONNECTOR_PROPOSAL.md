# Fundamental intelligence: gold and Bitcoin — research proposal
Cutoff: 2026-12-13 (Colombia). Scope: 2026-06-13 to 2026-12-13. Owner request; documentary auxiliary work only. No new phase, no network service, no capture modification, no execution authorization. Roadmap 14.1/W02/#302 remains deferred; do not advance dependent development before documented acceptance.

## Retrospective evidence
See [structured research seed](GTX_FUNDAMENTAL_SEED_2026H2.json). It is an intentionally incomplete curated set of ten observations, not an original point-in-time training corpus. All receipt/availability timestamps are null; every record is excluded from causal replay and execution. Prices and reactions vary with venue, session close, and fixing. Never map a BTC spot exchange quote directly to an MT5 CFD or infer consensus from actual figures.

Gold: late-June correction, July stabilization, August rebound with fund and derivatives activity, September reversal under rising yields/USD despite ETF inflows, October rate repricing, November USD/real-yield pressure. Bitcoin: June ETF withdrawals, July recovery, August/September inflows, October loss of momentum, November ETF outflows and leveraged liquidations, December monetary tightening. Separate mechanisms and confounders; not deterministic trading rules.

## Source registry candidates (read-only; public access subject to terms and availability)
| Source | Registry / discovery URL | Use | Proposed interval |
|---|---|---|---|
| Federal Reserve | https://www.federalreserve.gov/feeds/feeds.htm | official statements, speeches | 5 min, scheduled releases |
| BLS | https://www.bls.gov/feed/bls_latest.rss | CPI, employment releases | 5 min around releases |
| SEC | https://www.sec.gov/about/rss-feeds | regulation and public notices | 15 min |
| FRED/ALFRED | https://fred.stlouisfed.org/docs/api/fred/ | vintages, yields, USD, liquidity; free account/key if approved | per release/daily |
| GDELT | https://gdeltproject.org/data.html | broad news discovery, not authoritative; limited DOC history | 15–30 min |
| World Gold Council | https://www.gold.org/goldhub/research/gold-market-commentary | gold flows and research | daily discovery |
| Galaxy | https://am.galaxy.com/insights/research/september-2026-market-commentary | retrospective crypto research; not an automated feed | manual/weekly |
Intervals are design proposals, not measured latency or service guarantees. Validate exact endpoints, terms, rate limits and provenance before enabling. No scraping paywalls or storing copyrighted full text; keep permitted metadata, URLs and own summaries. No external paid provider; local power, disk and bandwidth still have costs.

## Integration plan (not implemented)
Reuse existing perception and MarketFact contract (source, symbol, published_at, received_at, expires_at, units), acquisition runtime 14.1, causal data 14.2 and integrated decision 14.3; no parallel decision engine. 14.1 documentation only until #302 accepted; network activation not authorized. Feed registry with owner-selected fixed HTTPS endpoints, no arbitrary fetch from untrusted news URLs, bounded timeouts/response size, ETag/If-Modified-Since, exponential backoff/jitter, bounded queue, local SQLite/retention, dedup by canonical URL and event cluster. Limit concurrency; no Chrome, GPU or LLM required. Use RSS/Atom parser with DTD/entity disabled; no execution of content. Internet loss means UNKNOWN/stale, never fabricated neutral or backfilled live timestamps. Do not automatically start any service.

Deterministic taxonomy: monetary policy, inflation, labor, USD, real yields, geopolitical risk, ETF flows, central-bank purchases, regulatory changes, exchange security, leverage and funding. Asset relevance and directional hypotheses separate from trust and freshness; conflicts and unknown consensus remain explicit. Source tier official > independent corroboration > discovery-only. Preserve event time, publication time, actual receipt time, expiry, source URL, hash, reference period, units and revision/vintage. A source publication date without receipt time cannot stand in for an observed live fact. No full news text as instruction. No language-model access to orders.

## Acceptance after authorization
- Verify endpoint access and usage conditions; offline fixtures cover RSS/Atom, malformed XML, duplicate items, timestamp ambiguity, redirects, body-size limits and network outages; no secrets in logs.
- Measure RAM/CPU/disk, latency and missed release rates on the operator PC; cap workloads and preserve MT5 capture resources.
- Build first-release vintage dataset with actual known-available times, using retrospective archives separately from prospective captures.
- Compare technical-only vs technical+fundamental vs news-risk-filter variants with identical assets, horizons (M1/M5/M15/M30/H1/H4/D1), costs, causal cutoffs, embargo and walk-forward out-of-sample; preregister horizons 5m/15m/1h/4h/1d subject to data, report coverage, drawdown, abstention, spread and net returns. No invented probabilities or return claims.
- No execution permissions, no gate changes, no autonomous training deployment, no capital risk changes. Existing risk guardian remains independent.
