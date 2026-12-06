# GTX 9.4 — Dynamic World Model

Extends the existing perception engine through an optional, static research
stage in the 9.3 orchestrator. It reads the original closed-bar bundle from
the same pinned journal verification as the 9.2 report, checks its canonical
digest and reproduces the baseline world model before computing features.
The existing report-only gateway API and default orchestrator stages are
preserved. No original archive or market capture code changes.

## Feature contract

For each pinned symbol and M15/H1/H4 series, calculate the contiguous tail
of verified closed bars. A gap means an observed timestamp discontinuity,
not a verified market closure. Never interpolate missing candles.

- Log momentum: sum of the last 5, 10 or 20 adjacent close-to-close log
  returns, multiplied by 10,000. These are bar-count horizons, not equal
  elapsed times across timeframes.
- Acceleration: difference between the means of the latest five and
  preceding five returns, in log basis points per bar.
- Directional efficiency: absolute net log return divided by cumulative
  absolute log returns over 20 adjacent returns; null for a zero path.
- Signed close streak: count of consecutive nonzero same-sign adjacent
  close changes within the contiguous tail, not a probability.
- Volatility: population standard deviations of disjoint latest and
  preceding ten-return windows in log basis points, and their ratio when
  the denominator is positive. Not annualized or a forecast.
- Structure: preceding 20 closed bars' high and low, excluding the latest
  close, relative distances in basis points, and strict close breakout.
- Regime transition: reuse existing descriptive classification on the
  current and immediately preceding 31-bar windows when contiguous and
  valid. Report the legacy gap-aware classification separately.
- Multi-timeframe alignment: signs of 10-return momentum. Missing horizon
  means INCOMPLETE; opposite signs mean DIVERGENT; all positive or negative
  means aligned. No threshold tuning, weighting or directional signal.
- Cross-symbol correlations: last at most 30 exact matching adjacent return
  endpoints, same timeframe, minimum 20 pairs and nonzero variance. Gaps
  between pairs are possible; no causal interpretation or significance.

A 5-return window needs six contiguous bars, a 20-return window needs 21,
and a regime transition needs 32. Unavailable features remain null, with
quality flags for insufficient history, observed gaps or degenerate inputs.
Report bar count, contiguous tail, latest close and receipt age and number
of context records. No macro sentiment, bid/ask, order-book depth, liquidity
or executable costs inferred from candle or tick-volume data.

## Operator usage

Use a stable verified journal copy, the explicit request from phase 9.2,
and Python 3.12. Existing capture and MQL5 behavior remain unchanged.

    python -m scripts.agent_intelligence_orchestrator --db research-copy.sqlite --request evidence-request.json --dynamic-world --output dynamic-cycle.json

Optional explicit cognition assumptions can be combined with this flag;
the fixed order is perception, cognition, dynamic_world. Without assumptions
the stages are perception then dynamic_world. The descriptive stage does not
supply learned probabilities to cognition. The registry checks planning
permissions and source inventory before the gateway is invoked. Only the
reviewed static call is supported, with evidence, source and stage hashes in
the full report. The internal adapter accepts only the original bundle and
report obtained by the orchestrator from the gateway; it is not a public
authentication boundary or sandbox for arbitrary Python callers.

The original evidence is verified once from the journal, later valid events
are excluded, and the legacy whole-journal verification remains a resource
limitation. All reports are historical, descriptive and non-authorizing.
No new external dependencies, network, broker access, execution, automatic
selection, learning, P&L or calibrated probability claims.

## Tests and next phase

    python -m pytest tests/test_agent_dynamic_world.py -q

Ten synthetic cases cover numerical features, exact temporal pairing,
recent/older gaps, divergence, binding tamper rejection, single history read,
optional workflow, historical isolation, gateway compatibility and regime
transition. Software tests do not prove predictive performance.

Phase 9.5 Scenario Intelligence should construct mutually explicit,
falsifiable research hypotheses from this verified descriptive state, with
unknown probabilities until 9.6 obtains appropriate chronological evidence.
