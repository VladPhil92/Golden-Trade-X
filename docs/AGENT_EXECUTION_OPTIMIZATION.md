# GTX 13.8 — Liquidity & Execution Optimization

Scope: historical, read-only quote admission comparisons. Per the
[Master Roadmap](GTX_MASTER_ROADMAP.md), reuse 13.7 original artifact
reconstruction and the 5D/E fixed cost stress convention. No new
capture, strategy fitting, broker access, risk changes or orders.

Supply original 13.7 liquidity request bytes/digest, original tick
export folders, and a separate retained schema-1 request containing
exactly schema and liquidity_report_sha256 (canonical body digest
printed by 13.7). Reconstruct 13.7; reject mismatched pins and
suppress comparisons unless all assets pass its original coverage
screen. This does not certify historical clock or receipt times.

Every sixth point of the original five-second grid is a scheduled
hypothetical opportunity (30 seconds apart), only when the complete
15-second evaluation horizon lies inside the window. Opportunities
are identical across three fixed alternatives:
- IMMEDIATE_FRESH: accept any fresh quote at the decision.
- IMMEDIATE_SPREAD_SCREEN: accept at decision only if spread passes.
- BOUNDED_WAIT_SCREEN: use the first passing quote at decision or
  within 15 seconds. No choosing the lowest future spread.

No quote means abstention. Report all selection/abstention counts,
delay distributions and cost proxies conditional on selection, plus
common-three and pairwise matched comparisons. The stress convention
uses spread + 2*(declared slippage per side * multiplier + extra) +
declared roundtrip commission * multiplier. BASE=(1,0),
MODERATE=(1.5,1), SEVERE=(2,2), in bps. This is not a second
application of costs to replay net R. Financing is not modeled
because this is not a trade lifecycle. Fewer than ten opportunities
per asset suppresses scoring. All thresholds are research design
choices; no statistical significance, policy ranking or promotion.

These are scheduled quote screens, not genuine shadow strategy
signals or an economic execution replay. Delay price movement,
depth, capacity, actual latency, fills, financing and actual slippage
are not measured. Lower selected cost does not establish superior
execution or profitability. True strategy-conditioned evaluation
requires separately retained shadow candidates, matched quotes and
replay provenance per 5D–5F. Keep that empirical gate unresolved.

    python -m scripts.agent_execution_optimization --request execution.json --expected-request-sha256 RETAINED-EXECUTION --liquidity-request liquidity.json --expected-liquidity-request-sha256 RETAINED-LIQUIDITY --asset BTCUSD tick-export-btc --output execution-research.json

Use additional --asset SYMBOL FOLDER pairs for original 13.7 assets.
Exclusive new JSON outside quote artifacts; inherited 128 MiB aggregate
inputs, 8 MiB output, no new dependencies. Do not run expensive research
or new tick exports on an active capture host.

    python -m pytest tests/test_agent_execution_optimization.py -q

Six synthetic regression cases: causal first-eligible selection and
stress arithmetic, gaps and horizons, sparse/diagnostic blocking,
dense original export reconstruction, tampering and exclusive output.
Full CI and genuine retained data required for validation.

Next: GTX 13.9 — Capital Preservation Engine.
