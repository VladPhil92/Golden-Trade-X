# UI-02 toolkit comparison — preparation for UI-03 (GTX 15.7)

## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Preparación offline; herramientas integradas, medición y aceptación Windows pendientes. No seleccionar toolkit por disponibilidad de código. [Matriz de avance](../../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

Status: executable synthetic benchmark candidates, not measured, not UI-03 integration. Main baseline ea8d3a138e84546bc2326f296728a51d3e57c1cf. At inspection PR #259 had three successful workflows and CI running; its acceptance is independent. No change to those files. UI-02 and UI-01 acceptance, original assets and independent review still gate UI-03. No production framework decision.

## Run on Windows (only when no active capture would be disrupted)

From repository root, with Python 3.12 and Tk available:

    py -3.12 -m dashboard.benchmark.tk_candidate

The Qt candidate requires a separate environment with a pinned and license-reviewed PySide6 version; do not install into GTX production or modify requirements. After the owner approves that isolated dependency and its exact version is recorded:

    <isolated-python.exe> -m dashboard.benchmark.qt_candidate

Each candidate presents the same twelve navigation labels, a 100-row table, and a 1,000-point chart. Refresh starts disabled; the checkbox alternates two deterministic synthetic frames at 1 Hz. The chart displays unitless values. No MT5, journal, account or orders, no external data or network calls. Verify that both show the same 12-character fixture digest. Run one candidate at a time. Stop by closing its window. Qt ListView virtualizes rows; Tk Treeview retains rows. This is an intentional representative implementation difference, not a claim of identical rendering. Navigation changes the title while the same workload remains visible; not a full application shell or twelve integrated pages. The UI uses toolkit default styling for this comparison, not final brand acceptance.

## Measurement (manual, no fabricated measurements)

Use the [UI-02 comparison protocol](../design/README.md) for reference hardware, DPI, five cold starts, 30 navigation transitions, ten-minute idle and refresh windows, and resource targets. Record exact Python and toolkit versions, fixture digest, OS/build, display resolution/DPI, power plan, CPU logical count, RAM, process IDs and measurement method. Use external screen recording/timing for first usable frame and visible title change, and Windows performance tooling for normalized process CPU and private working set; include child processes where applicable. Report measurement resolution and raw samples. Do not compare a callback timestamp with a rendered-frame measurement. Keep idle and refresh measurements distinct. Package size and license review remain separate tasks. Stop if resources threaten any capture. A missing run is NOT_MEASURED, not zero or PASS.

No automatic execution, telemetry or output files. No packaging, Qt installation or broker access. Fixture tests:

    python -m pytest tests/test_dashboard_toolkit_fixture.py -q

Tests exercise fixture only, not native GUI. Actual Windows startup/render/DPI/keyboard/CPU/RAM validation is pending. Do not select the framework or close UI-02 based on fixture tests. After completing the comparative measurements and owner/independent review, decide Tkinter vs Qt and only then integrate UI-03.
