# UI-03 — Offline presentation preparation

Owner phase GTX 15.7; preparation only, not application integration or gate acceptance.
Baseline: ea8d3a138e84546bc2326f296728a51d3e57c1cf. PR #259 and #261 were open with four successful workflows each at inspection. Their files are not changed here. UI-02 acceptance, toolkit benchmark on Windows, brand asset review and independent review remain prerequisites for UI-03 integration.

## Purpose
[presentation.py](presentation.py) is a pure framework-neutral view model for the twelve views of the approved planning structure (not an approval of its pending gates). It has local language, theme, selected view and evidence-display states only. It supports Spanish/English, dark/light selections, empty, built-in synthetic and invalid evidence states. It cannot receive a broker snapshot, accept external JSON, contact MT5, operate on a journal or execute orders. It does not claim to implement the full [presentation contract](CONTRACTS.md); source-specific validation and reconciliation remain later gated work.

The synthetic values are unitless; all financial fields and decisions stay unavailable, connection UNKNOWN, all permissions false. A legitimate fixture zero is distinguished from missing values. Switching to empty/error discards the displayed fixture values; no cache, files, persistence, timestamps or account data are fabricated. The twelve views share a static projection; real module views and visual widgets do not exist in this package.

## Reuse
A future Tkinter or QML adapter may map the typed local selections to these pure functions after framework and brand approval. Keep the benchmark candidates separate; no dependency on their unmerged code. Never wire permissions from UI state or infer connectivity from the projection. This module must not be promoted to a production snapshot parser by adding trusted flags; create validated adapters against the authoritative contracts when dependencies permit.

## Validation
Run from repository root:

    python -m pytest tests/test_dashboard_presentation.py -q

27 parameterized cases cover the twelve navigation IDs, six evidence/language combinations, preference changes, zero versus missing, immutable state, stale fixture clearing and invalid input. Tests are software-only; no GUI, benchmark, Windows runtime, broker or trading validation. No new dependencies, changes to capture or active workstation. UI-03 implementation remains blocked until UI-02 is accepted.
