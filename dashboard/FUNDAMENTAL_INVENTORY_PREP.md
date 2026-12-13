# UI-03 — Fundamental Intelligence Center preparation

Independent offline research presentation associated with GTX 15.7. The critical path remains 14.1/W02/#302, with UI-02 and original dependent gates unchanged. PR #337 is merged; this package does not depend on PR #341.

The new dashboard/fundamental_inventory.py function accepts caller-supplied seed bytes or None, reusing scripts.audit_fundamental_research_seed.audit_seed. It displays count, digest, categories, overlapping asset mentions, quarantine count, and missing publication dates. No facts, headlines, external links, prices, hypotheses, market decisions or event timestamps are interpreted. The separate manual source review overlay is explicitly not loaded. The existing seed is unchanged; a declared date is not a verified receipt time. None means unavailable, not zero. Invalid bytes are rejected; no cached success is returned.

Three existing official RSS source IDs are presented with NOT_CHECKED availability and null publication/receipt times. The labels are display metadata, not a new fetch allowlist. Actual source availability, historical coverage, market impact, current news counts, surprise and operational authority remain unknown or false as appropriate. There are no filesystem reads in the presentation function, provider calls, active capture changes, new dependencies or external services.

Run from repository root:

    python -m pytest -q tests/test_dashboard_fundamental_inventory.py tests/test_audit_fundamental_research_seed.py

Twenty new regression cases are defined: four language/data combinations, one localization check, four quarantine mutation cases, four invalid seeds, four invalid input types, one invalid language, one isolation case and one zero-versus-missing case. Registry parity is checked against the existing official connector; the test never fetches a feed. CI and independent review of the exact head remain required.

Future source-specific report integration must validate original bytes and causal availability against trusted checkpoints; it must not promote the retrospective dataset by changing flags or infer current news from its counts. No actual source review or numerical release parsing is added by this package. No change to 14.1 acceptance, training, broker, risk, orders, workflow or horizon 15.10.
