# UI-03 preparation — Offline navigation controller

GTX 15.7. Baseline 64922c1fe98e7008110a1e528e6104a9ab622bcf. Uses the merged #264 presentation model only. PRs #273–275 remain open at inspection; this package does not depend on their unmerged files.

The controller provides typed local view selection, next/previous, home, back/forward and reset. Histories are bounded to 12 entries and retain only view IDs, not prior data or account states. A new navigation branch clears forward history; current language, theme and evidence remain current across back/forward. Reset clears all local state. All broker permissions remain false. No shortcuts, native widgets, data capture, external snapshot parser, account integration or persistence are implemented.

Example:

    from dashboard.navigation import Navigation, Direction, describe
    from dashboard.presentation import View
    state = Navigation().select(View.MARKET).select(View.RISK)
    state = state.move(Direction.BACK)
    print(describe(state)["view"])

Validation:

    python -m pytest tests/test_dashboard_navigation.py tests/test_dashboard_presentation.py -q

The new tests define 22 cases (12 view combinations, history, state transitions, bounds and invalid inputs). CI and native keyboard/DPI testing are separate. UI-02 owner approval, comparative Windows benchmark and independent review remain prerequisites to native UI-03 integration. No roadmap, workflow, engine, permissions, requirements or capture modifications.
