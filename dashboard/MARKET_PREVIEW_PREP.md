# UI-03 — Multi-timeframe market preview

Independent offline preparation under GTX 15.7. The sole active critical-path phase remains 14.1/W02/#302; UI-02 acceptance and dependent phase restrictions are unchanged. PRs #339 and #340 are merged. This package is not a native GUI, live data adapter, prediction engine or new phase.

The market preview uses the existing SEVEN_FRAME_RESEARCH profile and FRAMES registry in scripts/agent_timeframe_registry.py: M1, M5, M15, M30, H1, H4, D1. It does not import acquisition workers or legacy perception. D1 is explicitly an EXPLICIT_BROKER_SESSION boundary, not a fixed UTC 24-hour candle. The registry's duration is nominal only. GOLD and BTCUSD are preview identifiers, not inferred broker symbol mappings.

MarketPreview provides immutable local selection of instrument, timeframe, Spanish/English and built-in evidence state. In empty or invalid evidence all directions are unknown. A clearly labelled synthetic example displays illustrative rising/falling/flat labels, not computed trends or market recommendations. Selecting a different asset clears evidence and resets selection to M15. Each frame reserves fields for price, volatility, source reference and close/receipt timestamps, all null. No aggregate alignment score, trading decision, connection or authority is asserted.

Validation from repository root:

    python -m pytest -q tests/test_dashboard_market_preview.py

94 cases defined: 84 asset/language/evidence/frame combinations, four state/registry/isolation cases, five invalid timeframe cases, one untyped-input case. This is software-only coverage, not a measured market result. Exact-head CI and independent review required. No data ingestion, hardware probe, filesystem writes, network calls, runtime changes, new dependency or training/order permission.

Future integration requires authoritative validated snapshots, exact broker identity, per-frame availability and daily-session provenance, and acceptance of the corresponding roadmap dependencies. Do not use synthetic examples for replay, signals, calibration or evaluation of profitability.
