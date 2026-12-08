# UI-02 — Visual system preparation (GTX 15.7)

## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Preparación offline; herramientas integradas, medición y aceptación Windows pendientes. No seleccionar toolkit por disponibilidad de código. [Matriz de avance](../../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

Status: provisional offline preparation. UI-01 #256 and UI-02 #258 are merged; the original implementation baseline was fb4eb67ef6a3e2e967cf4627a4348ec0347b8aa6. At corrective inspection 447d0d2, all four workflows on each PR head succeeded; this is not independent acceptance of either package or a Windows GUI benchmark. No change to existing dashboards, engine, requirements, workflows, capture or permissions.

## Identity
Reference: Golden_Trade_X_Manual_Identidad_Visual.pdf, v01, December 2026, pp. 3–7 (owner's library). The source itself calls its rules proposed; owner approval required. Dark palette, families, spacing, icon grid and chart grammar follow that manual. Light semantic colors and focus/border variants are new UI proposals, not brand-approved values. Gold denotes selection/identity, never positive P&L; positive/negative/warning require text or signs. Preserve the exact original logos; no master image was found in audited repository, so no asset is substituted or redrawn. Six sample vector signs in the preview are new sketches for review, not exported master icons. Optical review at 16/20/24/32 px and accessible labels required.

- [Token source](tokens.json): toolkit-neutral data, no runtime imports.
- [Visual lab](preview.html): open locally in a browser; both themes, representative cards, an illustrative chart and six icon sketches, no JS/network/order controls.
- Fonts use locally installed families or system fallbacks; no fonts distributed. Licensing and packaging review required.

## Static contrast check
WCAG relative luminance formula applied to text, muted, accent, positive, negative, warning, info and focus against background and panel of both themes. 32 pairs checked with exact RGB; all >=4.5:1, lowest 6.03:1. This is a calculation, not a full WCAG or GUI audit. Borders used for decorative separation in dark mode; interactive focus uses the contrast-checked focus token. No claim of render, keyboard, scaling or Windows test completion. The static regression suite checks the token/CSS correspondence, contrast and absence of active/network surfaces; run `python -m pytest tests/test_dashboard_design.py -q`. It does not replace browser/Windows accessibility tests.

## Toolkit comparison protocol (not executed)
Candidate A: current Tkinter/ttk Python 3.12. Candidate B: isolated PySide6/Qt Quick/QML prototype with pinned version, not installed into production. Same fixture, same 12-view navigation skeleton, 100-row table, 1000-point chart, no broker, no external services. Use Windows target machine, same resolution, 100/125/150/200% DPI, same power plan and Python version. Record CPU, RAM, storage, versions and hashes, cold start and warm navigation; no test while capture is active if it could disrupt resources.

For each candidate: five cold starts (process launch to first usable frame); 30 navigation transitions (p95); 10 minutes idle CPU normalized by logical processors and peak/median private working set; 10 minutes fixture refresh at 1 Hz and inspect UI responsiveness; record package size and startup dependencies. Keep raw timings, process scope and failures. Target proposal: <=5s cold-start median, <=200ms navigation p95, <=250MB idle working set, <=3% idle mean normalized CPU. These are proposed targets, not measured results. Check keyboard, screen reader labels, 200% DPI, chart rendering, Spanish/English and contrast. Review third-party font and Qt module licenses and distribution obligations before adoption. Choose toolkit only after results and owner review. No GUI or resource benchmark was executed in this PR.

## Gate
Do not close UI-02 until UI-01 is accepted, original brand assets and token variants reviewed, toolkit comparative test completed on Windows, icon optical/accessibility review completed and exact-head CI/review passed. No UI-03 integration until then. No changes to the master horizon or authorization.
