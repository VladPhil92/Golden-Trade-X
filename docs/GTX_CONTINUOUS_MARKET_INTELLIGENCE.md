# GTX — Continuous Market Intelligence & Learning Contract (proposed)

Owner requirement, 8 December 2026. Baseline [07aa58d](https://github.com/VladPhil92/Golden-Trade-X/commit/07aa58d2b5ff95e5aff2f871f147e196f6984f77). Cross-cutting requirement within the existing [Master Roadmap](GTX_MASTER_ROADMAP.md), not a new phase or authorization. No code, dependencies, schedules, provider subscriptions, active capture, trading permissions or gates changed by this document.

## 1. Baseline and gaps

| Existing component | Reuse | Gap |
|---|---|---|
| [D1 orchestrator](AGENT_CAPTURE_ORCHESTRATOR.md) / [14.1 acquisition runtime](AGENT_ACQUISITION_RUNTIME.md) | operator-run legacy campaigns, exclusive cooperative lock, separate journals, preserved catalog | no unattended service or automatic launch; no migration of active capture |
| [native MTF runtime](AGENT_NATIVE_MTF_RUNTIME.md) | seven-frame closed-bar acquisition, bounded foreground scheduler, checkpoints | continuous supervised lifecycle, isolation and representative MT5 validation |
| [official context](AGENT_OFFICIAL_CONTEXT.md) | one-shot public Fed/BLS RSS, receipt times and raw hashes; causal enrichment | no recurring news ingestion, broader source coverage, full text processing or quantitative impact model |
| [model experiment](AGENT_MODEL_TRAINING_EXPERIMENT.md) and [incremental learning](AGENT_CONTROLLED_INCREMENTAL_LEARNING.md) | frozen windows, sample gates, comparison, controlled updates | scheduling, resource isolation, candidate registry and independent promotion |
| [multiframe contract](GTX_MULTI_TIMEFRAME_CONTRACT.md) | independent horizons, availability and causal alignment | fundamental/news fusion and common economic evaluation |

## 2. Operating modes

- OBSERVE: read-only capture throughout each authorized operating session; continues through abstentions, order rejections and permitted open positions. No trading privileges by virtue of observation. Separate broker data and external publication acquisition from decision processing.
- RESEARCH: operator-approved scheduled acquisition, retrospective historical data export, verification, feature derivation and candidate training. Historical data carries separate provenance and availability; never fabricate prospective observations.
- SHADOW: frozen candidate evaluates technical and fundamental inputs without orders; retain all decisions and abstentions before outcome.
- DEMO / LIVE: only under existing separate permissions and gates; real money interlock unchanged. "Real session" means actual market observations, not approval of live orders.
- PAUSED/PROTECT: stop or degrade affected jobs safely on operator stop, invalid identity, resource limits, stale data, incident or unknown state. Trading cannot be resumed by a scheduler. Operator may separately stop capture.

## 3. Data contracts and sources

MT5: broker-native M1/M5/M15/M30/H1/H4/D1 closed bars, timestamped bid/ask ticks under bounded storage, spread, symbol specification, sessions, market status, and authorized read-only account/order/deal snapshots where available. Preserve account identity and redact personal/account identifiers from exported research; do not collect credentials. Separate ticks, bars, derived features and realized accounting. Do not infer order-book depth or fills unavailable at broker.

Internet: extend the fixed allowlist through reviewed adapters. Candidate official sources: Fed and BLS (existing), BEA, Treasury, ECB, official statistical agencies and permitted economic calendar/news APIs. Validate actual provider endpoints, coverage, time zones, access terms, redistribution rights, quotas and costs before enablement; no unapproved subscription or bypass. Crypto-specific network/market data and regulated exchange announcements only if relevant to instrument and authorized. Distinguish XAU/GOLD and BTCUSD context; broader assets require profiles. No uncontrolled scraping or untrusted links; strict HTTPS, bounded responses, schema validation, rate limits/backoff, cache and circuit breaker. Treat article contents as untrusted data, never instructions; no execution of embedded code or authority changes. No secret in logs.

Canonical raw event: source ID, instrument/currency/region, provider event ID, event_time, first_published_at (unknown if unverified), retrieved_at, available_at, revision/vintage, original digest, license/access classification, freshness, quality and errors. For scheduled releases: prior, consensus (only if licensed and available before release), actual, units and revision; distinguish absent fields from zero. Keep raw bytes subject to license and bounded retention, otherwise authorized metadata/digests. Deduplicate syndicated stories without erasing independent provenance. Append revisions; no overwriting previous vintages. As-of join only data demonstrably available by the decision cutoff; late/corrected articles never alter old decisions.

## 4. News, fundamental and technical processing

- News intelligence: entity/instrument extraction, event taxonomy (rates, CPI, jobs, GDP, geopolitical events, regulatory and crypto events), source reliability, novelty, duplicate clustering, sentiment/direction hypotheses, uncertainty, time horizon and relevance. Record citations/source URL, timestamps, version, confidence and reasons; source disagreement is explicit. Distinguish fact, interpretation and model inference. No invented consensus or causal claim from sentiment.
- Fundamental analysis: interest-rate expectations, real yields, USD, inflation, employment, growth, monetary policy and relevant risk/liquidity indicators for gold; crypto macro/liquidity, regulation, verified market/network indicators for BTCUSD. Map exposure and conflicting hypotheses by asset; estimate impact only from held-out event studies with control for overlapping releases and costs. Fundamentals are not a deterministic trade signal.
- Technical analysis: native closed bars and quote evidence, trend, momentum, volatility, structure, support/resistance, regime, liquidity/spread proxies and cross-timeframe conflicts; reuse existing perception, features and scenario modules. No future bars, look-ahead or synthetic fills.
- Integrated decision: frozen technical-only, fundamental-only and joint candidates plus baseline/abstain; common universe, as-of cutoffs, horizon, risk and cost policy. Compare calibration, net expectancy, drawdown, abstentions, coverage and uncertainty; do not impose arbitrary weights or assume joint beats baseline. Missing/stale/conflicting critical inputs yield explicit degraded/abstain state according to preregistered policy. Independent risk guardian remains authoritative.

## 5. Scheduling and continuous learning

Proposed configurable cadence for controlled pilot, not running jobs:
- MT5 closed bars at native eligible boundaries; tick collection bounded by symbol/session profile; continuous supervision during owner-approved sessions, not guaranteed 24/7 availability. GOLD follows broker sessions; BTCUSD follows verified broker hours.
- Public RSS/news polling initially every 5 minutes while online, subject to provider quota and measured latency; macro release calendar windows may use approved higher frequency. Calendar reconciliation daily; failures surfaced rather than pretending absence of news.
- Data quality and checkpoint review each session, dataset build daily after label maturity, candidate experiment weekly if sample/quality gates pass; drift or major event triggers review, not immediate deployment. Existing thresholds and embargo remain; no retraining on every tick or unresolved label.
- Separate bounded acquisition workers, scheduler, research queue and model training processes; priority capture, then risk/account monitoring, then research. Owner-configurable CPU/RAM/disk/network budgets, deadlines, locks, backpressure, no overlapping jobs, fair resource limits, controlled Windows startup after explicit consent. No background service installed by this change.
- Model lifecycle: snapshot + provenance -> causal dataset -> candidate fit -> frozen independent holdout -> economic/robustness checks -> review -> explicit promotion/rollback. Record version, split, code SHA, feature/source vintage, metrics, artifacts, permissions. Frozen production/shadow champion never replaced automatically. No learning changes trading limits.

## 6. Ordered packages mapped to existing phases

| Package | Owner phase | Acceptance evidence |
|---|---|---|
| CMI-01 continuous acquisition lifecycle | 14.1 / 14.7 | one authorized owner, bounded isolation, session schedule, clocks, gaps, crash recovery; representative Windows/MT5 run; no duplicate collectors |
| CMI-02 external source adapters and scheduler | 14.1 | approved provider registry, original response provenance, timeouts, quota, outage tests, no credentials in artifacts |
| CMI-03 causal market/news/fundamental dataset | 14.2 | as-of/vintage join, dedup, stale/missing/revision handling, temporal leakage regressions |
| CMI-04 news interpretation and fundamental features | 14.2–14.3 | source-cited structured events, verified facts vs inference, adversarial input tests, asset relevance, uncertainty and event-study evaluation |
| CMI-05 technical/fundamental fusion | 14.3 | deterministic frozen comparison of technical, fundamental and joint candidates, costs, baseline, abstention and G2 criteria |
| CMI-06 scheduling and candidate training | 15.3 / 14.7 | preregistered schedule, mature labels, sufficiency, no overlapping capture/training, versioned candidates, independent holdout, no auto-promotion |
| CMI-07 economics, security, performance | 15.2 / 15.4–15.6 | licensed sources, fault injection, resource benchmark, net costs, drift/robustness, same-policy OOS and forward evidence |
| CMI-08 Command Center | 15.7 | show live/stale/offline source status, next approved job, coverage, last training, candidate/champion, decision source links and explicit permission; no UI bypass |

CMI identifiers are auxiliary packages, not GTX phase numbers. Respect current 14.1–14.3 critical path and all Plan Maestro dependencies, gates and GTX 15.10 horizon. Independent offline preparation only where compatible. No acceptance by implementation alone. No automatic operation, financial guarantee, or provider expense.

## 7. Validation scenarios

Market closures and gaps, feed outage/rate limit, duplicated/revised releases, unexpected time zones, no consensus, conflicting articles, malicious article instructions, stale macro features, account switch, MT5 hang, clock regression, power interruption, disk full, concurrent training/collection, insufficient labels, held-out drift and candidate regression. Require exact input/output pins and logs, negative tests, real provider/Windows trials separately approved and independent review. Retain denominators; no missed data silently synthesized. No live capital activation.
