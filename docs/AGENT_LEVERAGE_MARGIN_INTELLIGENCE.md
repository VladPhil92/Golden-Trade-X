# GTX 13.4 — Leverage & Margin Intelligence

Offline synthetic collateral stress screening of the exact reconstructed
GTX 13.3 batch. It adds a margin review, not an executable margin model
or authorization to use leverage. The upstream sizing remains long-only
and unlevered at the declared entry equity.

## Inputs

Provide original retained GTX 13.1, 13.2 and 13.3 requests and their
exact byte SHA-256 values, plus the original verified asset bundles.
Reconstruct 13.3 and require its retained canonical report_sha256.
Block if sizing evidence is insufficient. Verify the sizing ledger
digest and reconcile ending notionals with existing notionals plus
the proposed additions. All amounts use the original synthetic currency.

The retained schema-1 margin request contains exactly:

- source_type: SYNTHETIC.
- sizing_report_sha256: canonical retained sizing report digest.
- margin_rates_bps: one positive integer (1–10000) per exact sizing
  symbol, representing an assumed linear initial margin fraction.
- minimum_free_margin_bps: 0–10000, fraction of original equity.
- minimum_margin_level_bps: 10000–1000000; equity divided by used
  margin, expressed in basis points (10000 = 100%).
- maximum_gross_leverage_bps: 1–1000000; gross original entry
  notional divided by stressed equity (10000 = 1x).
- stress_cost_bps: 0–10000, additional notional-based cost charged
  in non-base scenarios only.

Retain the exact margin request byte SHA-256. These are synthetic
assumptions, not recommended risk parameters or broker specifications.

## Fixed scenarios

| Scenario | Adverse mark shock | Margin rate multiplier |
|---|---:|---:|
| BASE | 0% | 1x |
| MODERATE | 5% | 1.5x |
| SEVERE | 15% | 2x |
| EXTREME | 30% | 3x |

For each scenario, calculate per-symbol mark loss and additional
stress cost on original entry notional. Deduct both from original
equity. Calculate margin on unchanged entry notional using the
stressed rate; the multiplier may require collateral above notional.
No netting credit. Round each loss, cost and margin UP to integer
cents. Round the free-margin reserve and effective gross leverage
up, margin level down. Zero margin has null margin level; nonpositive
equity has null leverage and fails. Report negative free margin
without clamping. Do not double-count the upstream stop-loss risk
budget: the collateral stress is a separate mark-loss scenario,
not a stop execution model.

Compare existing and proposed exposures independently under all four
scenarios. Flag nonpositive equity, insufficient free margin, low
margin level and excessive gross leverage. Upstream sizing risk
breaches block; existing margin stress breaches block additions;
zero proposed additions is explicit; otherwise every proposed
scenario must pass to obtain synthetic screen completion. No
automatic resizing, position closing or margin reservation.

## Usage

    python -m scripts.agent_leverage_margin_intelligence --matrix-request multi-asset.json --expected-matrix-request-sha256 RETAINED-MATRIX --allocation-request allocation.json --expected-allocation-request-sha256 RETAINED-ALLOCATION --sizing-request sizing.json --expected-sizing-request-sha256 RETAINED-SIZING --asset BTCUSD evidence-btc --asset GOLD evidence-gold --request margin.json --expected-request-sha256 RETAINED-MARGIN --output margin-research.json

Exclusive output outside preserved bundles, max 2 MiB, inherited
matrix and reconstruction limits. No new dependencies. Do not run
expensive reconstruction on an active capture host.

    python -m pytest tests/test_agent_leverage_margin_intelligence.py -q

Six synthetic cases test exact margin arithmetic, rounding, negative
equity and zero exposure, existing/proposed gates, tampered sizing
ledger, strict inputs, preserved insufficient evidence and exclusive
output. Full CI required.

Fixed shocks are illustrative, not estimated probabilities or
worst-case guarantees. No actual margin, tiered broker schedules,
financing, FX, stop-out execution, liquidation price, leverage
increase, position recommendation or order authorization.

Next: GTX 13.5 Portfolio Correlation Intelligence.
