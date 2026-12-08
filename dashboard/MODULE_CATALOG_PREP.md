# UI-03 — Offline module catalog preparation

GTX 15.7, baseline eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. Extends the isolated presentation preparation integrated in #264. Does not implement a native shell or authorize UI-03 integration.

[Module catalog](module_catalog.py) provides distinct bilingual field identifiers for the twelve planned views; roadmap dependencies follow the [dashboard plan](../docs/GTX_DASHBOARD_DEVELOPMENT_PLAN.md). Seven market timeframes are placeholders, not market analysis, acquisition or evidence. All authoritative module fields remain N/D or N/A with NOT_PROVIDED and null source_ref, including synthetic fixture mode. No fabricated balances, risk state, performance or decisions. Existing presentation projection, local preferences and all denied permissions are preserved.

Use only in offline preparation:

    from dashboard.presentation import ShellState, View
    from dashboard.module_catalog import present_module
    view = present_module(ShellState(view=View.MARKET))

Regression suite:

    python -m pytest tests/test_dashboard_presentation.py tests/test_dashboard_module_catalog.py -q

The new suite defines 72 view/language/evidence combinations and four additional cases. This is not a Windows GUI, toolkit selection or live-source validation. No dependency, existing runtime, capture, workflow, credentials or trading permission changes. The existing UI-02 owner approval, benchmark and independent review gate remains mandatory; PRs #268, #271, #272 and #273 were open at baseline. No integration until the existing gate is satisfied.
