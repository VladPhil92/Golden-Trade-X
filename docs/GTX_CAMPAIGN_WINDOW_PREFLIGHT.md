# GTX 14.3 — campaign window preflight (audit A1)

Corrective maintenance for the seven-day-window contradiction identified in
docs/audits/GTX_14_3_INTEGRATION_STABILITY_20261207.md. No new roadmap phase.

Before creating a new registration, retain the proposed request and its SHA-256.
Run:

    python -m scripts.agent_integrated_campaign_registration check-window --campaign proposal.json --expected-campaign-sha256 <retained-sha256> --output preflight.json

This reads no market bundles and writes a separate exclusive report. Exit 0
means the time geometry is feasible; exit 2 with a report means insufficient
geometry. Other validation errors also exit 2, without a report. A feasible
screen does NOT establish sample sufficiency, market coverage, independent
witnesses, profitability, or any authority.

The latest allowable decision is the last second strictly before the final
possible M15 horizon start. The earliest feasible window end is the next
strict M15 boundary after window_start + MIN_SPAN, plus the four-bar horizon.
For a start on an M15 boundary, the minimum is seven days plus 75 minutes.
This is a necessary theoretical bound only. Actual observed decisions and
labels may require a materially longer window.

New CLI register rejects mathematically impossible proposals before rebuilding
training. No dates are rewritten. The V1 parser and registration reconstruction
function intentionally retain the original 7–90 day contract for historical
byte-for-byte verification and legacy analysis. The offline reconstruction API
is not an authorization or a guarded new-registration CLI; callers should
explicitly run preflight_window before creating new proposals. Reconciliation
uses the shared unchanged geometry and keeps its previous report fields and
digest semantics. Legacy seven-day artifacts remain verifiable and insufficient,
not silently upgraded or deleted. No sample thresholds or embargo changed.

Acceptance: boundary tests at three M15 offsets, digest validation, real CLI
preflight without bundles, blocked new registration, existing reconstruction
and publication regression suites, exact-head CI and independent review.
No local capture, broker, permission or administrative changes.
