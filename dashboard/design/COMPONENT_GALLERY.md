# UI-03 preparation — Offline component gallery

GTX 15.7; baseline 64922c1fe98e7008110a1e528e6104a9ab622bcf. Standalone static gallery using the existing presentation model and provisional UI-02 tokens. Not UI-03 integration, a native executable or a toolkit choice. PRs #273 and #274 remain open at inspection; no dependency on either.

Includes financial cards with unavailable values, navigation labels with a single selected view (not interactive), a seven-timeframe table with no trends asserted, permission notices and a unitless synthetic chart only when explicitly requested. Empty and error states contain no chart series. HTML is generated to stdout, with no scripts, remote assets or trading controls; no logo is substituted. Gold marks selection and a unitless illustration, not positive P&L. No source integration, connection or authorization.

From an isolated checkout, generate a static file (PowerShell; no broker or capture access):

    py -3.12 -m dashboard.design.component_gallery --theme dark --language es --evidence SYNTHETIC | Set-Content -Encoding utf8 gallery.html

Open gallery.html locally. Omit --evidence for the default empty state; use INVALID to inspect error. --view selects the highlighted navigation label only. --theme light and --language en are available. This is not an interactive dashboard. No package installation or runtime modifications.

    python -m pytest tests/test_dashboard_component_gallery.py -q

144 parameterized cases plus two additional tests are defined, not claimed executed. Visual/native accessibility, DPI, performance, original assets, owner approval and independent review remain pending. UI-02 gate still blocks native UI-03 integration. No master roadmap, existing dashboard, capture, workflow, requirements or permission changes.
