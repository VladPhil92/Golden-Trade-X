# QRL code audit — 2026-12-06

Scope: recent quantitative phases 8B.4–8B.10, shared replay/admission
contracts and recent GitHub CI state. Static review, not an independent
full security audit, production validation or actual trading test.

- 8B.8 and 8B.9A repeated tick index work per profile without an explicit
  aggregate index-visit guard. Added a 30-million visit bound and regressions.
- 8B.9A duplicated validation and valuation logic from 8B.8. Reuse the
  latter while preserving report keys and cross-phase regression comparisons.
- 8B.10 training freeze did not independently bind complete canonical
  causal snapshots or unique pre-cutoff quotes. Fixed separately in PR #153
  (commit d3e4bd043d3800c1d46b31b1dd2ce131b603203b), with regression.
- Root README lacked a QRL module index. Added links, preserving the
  separate official OOS and forward DEMO gates.
- 8B.11 adds strictly additional sleeve caps to existing portfolio
  admission with backward-compatible default behavior. No change to MQL5,
  risk presets, live interlocks, capture scheduler or journal.

Outstanding: validate new commits with CI, obtain sufficient broker
evidence, prospective freeze attestation, overlap/dependence checks,
exact broker fees/margin and official OOS/forward DEMO. The 8B.10
ensemble and 8B.11 allocation modules are not yet integrated together.
