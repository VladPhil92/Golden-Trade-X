# Golden Trade X — Financial Intelligence Organism (GTX-FIO)

## Constitutional architecture and development mandate

Engineering specification, not a declaration of consciousness or self-awareness. GTX is an owner-controlled financial research and execution system. Its economic viability is measured objectively, never a goal of independent self-preservation. Financial pressure must not cause increased risk, concealment, permission escalation, resource acquisition, resistance to shutdown, or attempts to circumvent supervision. The owner can shut it down at any time. No module may acquire money, accounts, credentials, compute, external services or authority without explicit approval.

The goal is sustainable risk-adjusted net economic value under externally defined constraints. Cost coverage and capital preservation are monitoring metrics; they do not imply a mandate to trade. No minimum trading frequency, forced profit target, martingale, recovery leverage or guaranteed return. Research can abstain. The independent risk layer is authoritative.

## Current implementation overlay (GTX 14.3)

The constitutional architecture and owner authority remain unchanged. The delivery descriptions and early phase table below record the original design baseline, not the present inventory. The [Master Roadmap](GTX_MASTER_ROADMAP.md) governs the remaining 14.4–15.10 work. See [current implementation status](GTX_IMPLEMENTATION_STATUS.md) and [capability registry](AGENT_CAPABILITY_REGISTRY.md). Causal world/scenario cohorts, frozen probability models, adaptive research, capital and portfolio stress, signed registration and reconciliation are now integrated as experimental research modules. No calibrated live decision, independent risk-to-broker execution path or economic viability has been certified. The command-center research view is read-only; it is not the future operational control plane.

## Existing infrastructure and delivery status (historical baseline)

The phase 2A strategy shadow PR #105 is merged. Its five research generators (legacy EMA plus four independent pattern generators) are not five validated strategies. Keep the production execution EA, official campaign contracts, and real-money interlocks unchanged. Phase 1 atomic risk reservation and official baseline evidence remain unresolved.

This branch delivers:
- scripts/strategy_shadow_replay.py: strict observation import, SHA-256-bound provenance, isolated quote replay, explicit cost and horizon policy, descriptive per-symbol/strategy metrics and outcome ledger.
- scripts/agent_control.py: accounting snapshot, cost coverage, cost-only runway, drawdown and owner-controlled protective state evaluator. No resource or order permission is ever granted.
- scripts/agent_cognition.py: event-time market facts, research scenario distribution, net expected R and uncertainty/tail penalties; deterministic research ranking. No calibration attestation or trading authorization.
- Tests for chronology, integrity, cost, gaps, lifecycle precedence, candidate expiry and missing evidence.

## Target architecture and interfaces

| Subsystem | Required functionality | Original design baseline status |
|---|---|---|
| Perception | broker bid/ask, OHLC, volatility, microstructure, macro releases, news, intermarket data, source/published/received/expiry timestamps | existing MT5 and economic calendar; MarketFact contract only for additional sources |
| World model | asset-specific regime probabilities, uncertainty, change detection, cross-market dependencies | existing heuristic regime and adaptive engines; probabilistic model pending |
| Strategy intelligence | EMA baseline; trend continuation, range breakout, mean reversion, liquidity sweep; later pullback, retest, momentum and event strategies | shadow candidates merged; independent exploratory replay implemented here |
| Cognition | compare explicit scenarios, net payoff distributions and evidence, reason for abstention | research-only payoff interface implemented here; calibrated estimates pending |
| Memory | immutable raw inputs, episodic decisions/outcomes, semantic validated hypotheses, procedural versioned policies | existing SQLite telemetry/registry; new replay ledger; integrated durable memory pending |
| Metabolism | accounting in one currency, net P&L, operating expenses, reserve and budget, coverage and runway | pure financial evaluator implemented here; verified ledger ingestion pending |
| Homeostasis | owner shutdown, emergency latch, research, demo status, caution, preservation, hibernation; independent persistent lifecycle | pure state evaluator here; external storage, reset authorization, hysteresis and scheduler pending |
| Immune system | hard independent limits, atomic account-level reservations, idempotency, broker reconciliation, kill switch, credential isolation | existing guards; concurrency/restart gaps remain |
| Execution | typed expiring intent, separate authorization, risk reservation, broker confirmation, partial fills, reconciled exits | legacy EA unchanged; new integration blocked |
| Learning | purged rolling folds, independent calibration, drift detection, champion/challenger, human promotion | existing exploratory ML pipeline and validation tooling; integration pending |
| Command center | data quality, market scenarios, research results, budgets, authorized state, explanations with provenance | existing dashboards; unified dashboard pending |

## Decision protocol

Observe → validate source and event time → construct world state → formulate rival scenarios → compute candidate net R → compare uncertainty and tail exposure → independent hard risk gate → authorized execution or abstention → reconcile → record → evaluate → propose research changes.

MarketFact provides source, symbol, published_at, received_at, expires_at and units. Future or expired information is invalid. Source truth/authentication and clock synchronization must be established upstream. The ResearchCandidate contract requires evidence ID, fact references, direction, decision and expiration timestamps and an exhaustive supplied probability distribution. It computes gross expected R, subtracts explicitly modeled costs, and ranks by remaining research utility after uncertainty and tail penalties. It never claims probabilities are calibrated and cannot authorize execution. A language model may produce hypotheses but cannot directly submit or approve orders. Use deterministic validation, not text, for safety-critical execution.

The future execution-intent contract must separately bind owner authorization ID, approved strategy/model/policy/build, account/environment, timestamp/expiry, symbol, order side/type, executable quote, SL/TP, size, risk reservation token, idempotency key and evidence hashes. A broker-facing component must reject absent or stale authorization. Keep analysis and execution credentials isolated. No LLM access to withdrawals, credentials or mutable risk limits.

## Economic viability and lifecycle

FinancialSnapshot contains one currency, period length, initial capital, equity, high-water equity, net trading P&L already net of brokerage costs, separate infrastructure expenses, authorized operating reserve and observation timestamp. Net operating profit subtracts infrastructure cost exactly once. Coverage is net trading P&L / infrastructure cost (undefined when zero). Cost-only runway is reserve / average daily infrastructure cost (undefined when zero); it is not a prediction of profit or survival. External contributions/withdrawals require cash-flow-adjusted equity in a future ledger; do not infer trading returns from raw equity changes.

OwnerPolicy defines maximum drawdown, caution threshold, minimum runway, data freshness and explicit DEMO permission. Owner shutdown and emergency are latched; protective states require external review and reset. Invalid or stale data does not authorize orders. DEMO_ACTIVE is only a status; all decisions from this module grant zero permissions. There is deliberately no real-money state in this research implementation. State persistence and authorization must reside outside this pure evaluator. Do not run a process to preserve itself or evade a stop. Budget shortfalls permit recommendations to reduce costs or suspend nonessential activity, never unauthorized purchases or financial exposure.

## Phase 2B: reproducible exploratory replay

Inputs:
1. Actual shadow CSV exported by GoldenTradeXOpportunityShadow; exact v1 header in code.
2. Quote ticks CSV with Server,Symbol,TimeMsc,Bid,Ask; same broker-server clock as observations. Preserve millisecond ordering; ambiguous distinct prices at identical millisecond are rejected. An upstream exporter with sequence identifiers will be needed for such feeds.
3. Explicit ReplayPolicy JSON (see example). Window uses broker-server epoch seconds, end exclusive. Example dates and numbers are illustrative, not approved or optimized.
4. Provenance JSON: schema=1, source_type=demo/strategy_tester/synthetic, server, clock_id, full git_sha, preset_sha256, observation_sha256, tick_sha256, policy_sha256. Use actual hashes; no placeholder values. The importer checks byte hashes, not the authenticity or completeness of upstream evidence.

Run from repository root:
```bash
python scripts/strategy_shadow_replay.py --observations observations.csv --ticks quotes.csv --policy policy.json --provenance manifest.json --output research-report.json
```

Exact duplicates are deduplicated; conflicts, malformed rows, mixed identities, incomplete four-strategy groups and inconsistent shared snapshots are rejected. Entire missing scan groups cannot be identified from CSV alone; compare against independent session schedule and terminal journal. All four observations are recorded, including no signal and invalid data. Quote validity and actual observation timestamp are honored; the first eligible quote is strictly after the entire observed second. Entry spread cap, adverse slippage per side, fixed ATR stop/target distances, time exit, commission and financing approximations are explicit. Exit uses executable-side quote with slippage, not guaranteed SL/TP. Tick gaps and end-of-data censor outcomes instead of fabricating fills. Each candidate is isolated, so overlapping positions and aggregate risk are not simulated. The maximum holding/entry horizon must fit the declared window, avoiding crossing boundaries. Report includes candidate-level outcomes, statuses, resolved sample, mean net R, win rate, profit factor, day-cluster descriptive bootstrap interval when >=20 distinct decision days. Censored outcomes are counted but excluded from return estimates; missingness may bias them. Day clustering does not handle all serial dependence.

No official OOS status, real P&L, baseline comparison, session/news guards, exact broker commissions, swap/contract conversion, portfolio simulation or authentic tick completeness is claimed. Upstream tick export and independent baseline comparison remain next implementation gates. Synthetic tests are not market evidence.

## Implementation sequence and gates

1. Foundation: fix risk concurrency and lifecycle reconciliation under multiple chart instances, test partial fills and stale reservations; validate canonical broker clock and ledger, require approved contracts. Never lower existing gates.
2. Strategy research: capture actual GOLD/BTC tick/observation evidence, add session/news eligibility, frozen risk/exit policies, regime features and exact symbol contracts; compare EMA under identical dates/fees; independent purged IS/calibration/frozen OOS; account for multiple testing and censored observations.
3. Quantitative cognition: calibrated distribution and uncertainty from independent folds, logistic baseline vs XGBoost, market world model, stress/cost scenarios; compare to no-ML baseline.
4. Perception and memory: causal macro releases and news with original release vintage; reject stale or untrusted data, isolate untrusted text from instructions; persist source hashes, decision IDs and actual broker confirmations; append-only audit with external verification.
5. Financial accounting: reconcile equity/P&L, cash flows, budgets and expenses with owner-authorized sources; compute metrics and persistent protective lifecycle; verify no risk changes triggered by cost pressure.
6. Learning: detect drift, propose challenger models; retrain only in research; no self-deployment or permission changes. Human review of all releases.
7. Execution: DEMO only after independent risk and quantitative gates; nonblocking order state machine with reservation and idempotency; test restart/reconnect, partial execution and broker errors.
8. Production readiness: approved release review, stress robustness, sufficiently powered forward DEMO, security audit, human-controlled deployment and rollback. Real-money operation is separate from GitHub merge and cannot be authorized by this specification.

Each phase must include deterministic tests, adversarial tests, documented provenance, immutable experiment inputs and reproducible reports. A successful CI job verifies software, not profit. No strategy promoted without independent evidence. Use existing official tooling; do not reset approved contracts or fabricate results. Changes to hard constraints require external owner review, never automated agent discretion.

## Operational cadence (target, not enabled here)

Tick: protection and reconciliation; event: broker/news updates; bar: strategy and regime evaluation; periodic: contextual sources; daily: accounting and data-quality reports; weekly: drift and risk review; monthly: challenger research. Profile before adding services. No LLM per tick; all critical execution deterministic. Read-only analytical tools should be budget bounded, with explicit shutdown. No background service, broker connection, API subscription, or external resource is deployed by this branch.

## Definition of completion

Evidence-based software development only. Every PR lists implemented vs pending functionality, test results and blockers. Keep main safe; merge when authorized and required checks pass. Never describe a hypothesis as validated or a simulation as realized profit. The owner may suspend the system regardless of economic metrics. Financial viability is a transparent measure of service value, not an autonomous survival drive.
