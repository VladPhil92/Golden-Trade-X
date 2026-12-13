# UI-03 — First launch preparation

Offline UX work within GTX 15.7; not a new roadmap phase or native shell integration. PR #338 operator guidance is merged. 14.1/W02/#302 remains the active critical-path phase; UI-02 acceptance and all original dependencies remain binding.

The immutable FirstLaunch model presents six screens: welcome, language/theme preferences, operating modes, unchecked requirements, preference review, and orientation complete. Only the offline preview is available. Acknowledgement of limitations is required before review; navigating back clears acknowledgement. Completion returns a fresh existing Navigation object with chosen language and theme and empty evidence. The state is an in-memory UI convenience, not a security boundary or an authorization token.

Windows compatibility, resources, MT5 installation, broker identity and operational acceptance are NOT_CHECKED in every screen. Account is null, connection UNKNOWN, operational_ready false and all permissions false. No actual checks, credential entry, persistence, network requests, processes or account actions. No changes to existing module contracts or production runtime.

Run from repository root:
```text
python -m pytest -q tests/test_dashboard_first_launch.py tests/test_dashboard_consolidated_contract.py tests/test_dashboard_operator_guidance.py
```

40 new parameterized cases are defined: four full flows, 24 screen/language/theme combinations, two invalid terminal constructions, five premature preview checks and five other regression cases. CI and review of the exact head required. No GUI, Windows acceptance or actual user testing claimed.

Next eligible auxiliary work: offline error and diagnostic copy with explicit unknown/invalid states; no actual device probes or runtime integrations until corresponding gates permit them.
