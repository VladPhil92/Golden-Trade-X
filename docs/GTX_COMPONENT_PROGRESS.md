# GTX — Matriz de componentes y avance verificable

## Seguimiento posterior al merge #330 — 12 diciembre 2026 (Colombia)

Main [177f06ed](https://github.com/VladPhil92/Golden-Trade-X/commit/177f06ed395a037c45a7b320277a086d842b609c) contiene #330. Los cuatro workflows push del commit integrado finalizaron success: [CI 49048728336](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49048728336), Security 49048728340, MQL5 Windows Verification 49048728287 y Reproducible Validation 49048728332. El log de CI registra 2751 pruebas aprobadas, 6 omitidas, 28 advertencias y 85.96% de cobertura configurada. Los tres archivos añadidos por #330 coinciden por SHA de blob con el candidato bc2c0793. Codex exact-head de #330 sin hallazgos; no hay revisión formal registrada y no se presume aceptación independiente retroactiva. Este seguimiento prevalece sobre los cortes históricos inferiores: #330 está integrado, no pendiente de merge. 14.1 / W02 / #302 sigue DEFERRED; se requiere evidencia empírica original Windows/MT5 DEMO read-only y dictamen independiente. #331 es el PR documental existente; cada nuevo head requiere sus propios checks y revisión. No se cambian criterios, gates, permisos ni horizonte 15.10.


## Corte anterior — 12 de diciembre de 2026

Consulte [estado vigente](GTX_IMPLEMENTATION_STATUS.md) y [Plan Maestro](GTX_MASTER_ROADMAP.md). Main 8ecec098; 14.1 es la única fase activa. La tabla siguiente conserva los denominadores históricos; no es un porcentaje de preparación. Correcciones al corte:

- 14.1 conserva 4/5: #321–329 integrados; #330 en revisión independiente, no aceptación Windows/MT5.
- 14.2 conserva 2/4 como mínimo documentado histórico: #292–293 y #299 integrados, nuevo trabajo dependiente congelado; no se presume cierre de cohorte causal MTF sin auditoría integral.
- 14.3 pasa a 4/5 **hitos sintéticos/documentales de la fila**: economía 100 previamente documentada en #301 y run 48187045464; no acredita main actual, economía real ni G2. Se sustituye la referencia histórica a economía 100 no acreditada exclusivamente para la ejecución sintética retenida.
- Gates: 0/5; UI y otras filas no reevaluadas exhaustivamente; no se aumentan por número de PR.


Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a), 8 diciembre 2026 (Colombia). Complemento de [Plan Maestro](GTX_MASTER_ROADMAP.md) y [CIV](GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md); no renumera, no aprueba fases ni modifica gates.

## Cómo leer las barras

Cada barra cuenta hitos explícitos de documentación/implementación/evidencia en su fila, no porcentaje de madurez, cobertura, rentabilidad ni preparación operativa. Un hito de diseño cuenta como diseño, nunca como aceptación; los hitos son de tamaños distintos y no se agregan. Presencia de código y PR fusionado no demuestran verificación independiente. La última condición de cada fila sigue abierta. El historial 1–12 y 13.1–13.7 conserva los estados del Plan Maestro; 13.8–13.10 tienen entregables offline integrados (#208–210), no aceptación económica. No se reevalúa exhaustivamente todo ese código.

## Fases propietarias 14–15

| Fase | Componente | Avance de hitos documentales/técnicos | Hitos ordenados (los primeros N están observados) | Evidencia al corte | Siguiente condición |
|---|---|---|---|---|---|
| 14.1 | Adquisición nativa MTF | `████░ 4/5` | Perfil 7 TF; captura; verificador/ledger; runtime/checkpoint; campaña local aceptada | #257, #266, #270, #277, #280; #281/#283 abiertos | Campaña real, exclusión de escritores y recuperación/recursos verificados |
| 14.2 | Datos causales | `██░░ 2/4` | Contrato legacy; requisito MTF; cohorte MTF integrada; aceptación causal real | #213–214; #255 | Unir as-of siete marcos, disponibilidad y etiquetas sin fuga |
| 14.3 | Motor integrado | `███░░ 3/5` | Motor legacy; escala predictiva 100; ensayo económico 4; economía 100 acreditada; G2 prospectivo | #242–254; runs 47987991986 y 47992451899 | Economía 100, política común, evidencia prospectiva, G1/G2 |
| 14.4 | Guardián de riesgo | `█░░░ 1/4` | Diseño; integración independiente; carreras/restart; aceptación | #248 (diseño) | Reserva atómica, caducidad, kill switch; depende de 14.3 |
| 14.5 | Gateway broker | `█░░░ 1/4` | Contrato previsto; adaptador integrado; simulación acreditada; permiso DEMO | Plan Maestro | No órdenes hasta autorización y controles |
| 14.6 | Reconciliación | `█░░░ 1/4` | Contrato previsto; integración; pruebas extremo a extremo; aceptación | Plan Maestro; módulos previos no equivalen a cierre | Tickets/deals/parciales/reservas |
| 14.7 | Resiliencia | `█░░░ 1/4` | Contrato previsto; integración; ensayo sostenido; aceptación | Plan Maestro; módulos previos de resiliencia | Interrupciones, restart, restauración |
| 14.8 | Contabilidad | `█░░░ 1/4` | Contrato previsto; ledger integrado; conciliación broker; aceptación | Plan Maestro | Balance/equity/fees/swap/flujos |
| 14.9 | Forward DEMO | `█░░░ 1/4` | Plan previsto; preflight integral; campaña autorizada; aceptación | Plan Maestro | Gates, evidencia y permiso explícito |
| 14.10 | Auditoría operativa | `█░░░ 1/4` | Criterios definidos; dossier; reproducción; aceptación | Plan Maestro | Depende de 14.1–14.9 |
| 15.1 | Arquitectura | `██░░ 2/4` | Criterios; inventario preparatorio; auditoría integral; aceptación | #279 y esta revisión de árbol | Contratos end-to-end, duplicación y regresión |
| 15.2 | Seguridad | `█░░░ 1/4` | Criterios; auditoría de candidato; remediación; aceptación | Plan Maestro; workflows no sustituyen auditoría | Threat model, secretos, permisos |
| 15.3 | Modelos | `█░░░ 1/4` | Criterios; entrenamiento candidato; holdout independiente; aceptación | Plan Maestro; módulos de investigación previos | Purga/embargo, calibración, baselines |
| 15.4 | Economía neta | `█░░░ 1/4` | Criterios; OOS candidato; forward; aceptación | Plan Maestro | Costes, incertidumbre, drawdown |
| 15.5 | Estrés institucional | `█░░░ 1/4` | Criterios; matriz candidata; prueba; aceptación | Plan Maestro; 13.10 offline | Estrés de capital y liquidez |
| 15.6 | Estabilidad | `█░░░ 1/4` | Criterios; benchmark integrado; ensayo sostenido; aceptación | Plan Maestro; herramientas previas | CPU/RAM/latencia y paridad |
| 15.7 | Command Center | `██░░░ 2/5` | UI-01 diseño; UI-02 herramientas; UI-02 aceptación; UI-03 shell; UI-04–11 integración/aceptación | #256, #258, #261, #268, #271–276, #278; #282 abierto | Benchmark Windows, identidad/licencia y shell; UI-03 preparatorio no cerrado |
| 15.8 | Instalación | `█░░░ 1/4` | Criterios; build; instalación/rollback; aceptación | Plan Maestro | Paquete Windows reproducible |
| 15.9 | Readiness | `█░░░ 1/4` | Criterios; dossier; gates; decisión | Plan Maestro | Ocho requisitos de sección 9 |
| 15.10 | Release Candidate | `█░░░ 1/4` | Criterios; candidato congelado; evidencia; dictamen | Plan Maestro | GO para revisión / NO-GO / DEFERRED; sin live |

## Dashboard: paquetes internos

| Paquete | Entregable | Estado |
|---|---|---|
| UI-01 | Inventario y contrato | integrado #256; revisión pendiente |
| UI-02 | Identidad y benchmark | herramientas integradas #258/#261/#268/#271–273/#278; aceptación pendiente |
| UI-03 | Shell y navegación | preparación #264/#274–276; #282 abierto; shell no aceptado |
| UI-04 | Cuenta y broker | dependencia 14.5 |
| UI-05 | Inteligencia y decisiones | 14.2–14.3 |
| UI-06 | Riesgo | 14.4 |
| UI-07 | Operaciones | 14.5–14.6 |
| UI-08 | Rendimiento | 14.8 |
| UI-09 | Memoria e investigación | 15.3–15.4 |
| UI-10 | Salud y administración | 14.7/15.2/15.6 |
| UI-11 | Integración y aceptación | 15.7 |
| UI-12 | Empaquetado | 15.8 |

## Gates independientes

`░░░░░ 0/5` gates de aceptación acreditados en el material revisado. G1/G2 sin aceptación empírica; G3–G5 no autorizados. No DEMO transaccional ni live. La barra no niega que existan ensayos sintéticos.

## Áreas y evidencias

| Área | Archivos | Fases propietarias / alcance | Próxima comprobación |
|---|---:|---|---|
| .github | 22 | transversal; 15.2/15.6 | checks exactos y revisión de permisos |
| MQL5 | 46 | 1–8, 14.5/14.6, 15.4 | compilación exacta, baseline oficial y paridad |
| config | 42 | 1–13, 14.1–14.9 | coherencia de contratos/políticas congeladas |
| dashboard | 30 | 15.7–15.8 | UI-02 Windows, UI-03 shell |
| data | 24 | 11, 14.1–14.3 | original, pin, procedencia y cobertura real |
| docs | 161 | transversal / 15.1 | actualizar índice y decisiones sin reescribir historial |
| scripts | 191 | 1–15 | integración causal, economía y guardian |
| tests | 181 | transversal | CI exacto, pruebas locales/empíricas aparte |

## Checks y hallazgos

- Main exacto: [Reproducible Validation 48103506677](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48103506677) success; [CI 48103506614](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48103506614), [Security 48103506880](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48103506880), [MQL5 Windows 48103506808](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48103506808) en curso al consultar. No se ejecutaron tests locales en esta auditoría.
- PR abiertos al corte: [#281](https://github.com/VladPhil92/Golden-Trade-X/pull/281) y [#283](https://github.com/VladPhil92/Golden-Trade-X/pull/283) aislamiento de worker/conector MT5: comparar alcance, contratos y regresiones antes de integrar; solapamiento potencial, no defecto probado. [#282](https://github.com/VladPhil92/Golden-Trade-X/pull/282) consolidación offline dashboard; no contar como integrado.
- Mapa anterior tenía 614 archivos/32 directorios y dashboard 2 archivos: ahora 707/34, dashboard 30. Inventario actualizado en [mapa](REPOSITORY_MAP.md) y [componentes](REPOSITORY_COMPONENT_INVENTORY.md).
- [Run predictivo 100](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47987991986) documentado como sintético, 2 tests en 5243.09 s. [Economía 4](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47992451899) documentada, no economía 100; no se verificó una ejecución económica 100 posterior. No inferir rendimiento, suficiencia ni aceptación.
- Los PR #267/#269 fueron cerrados sin merge; el adaptador está integrado por #266, no contabilizar dos veces. Checkpoints #280 no prueban un lock global ni autenticidad de archivo.
- Prioridad: consolidar 14.1 y evidencia local sin tocar captura activa; 14.2 cohorte MTF; 14.3 escala económica/paridad y G1/G2; 14.4 solo cuando las dependencias lo permitan. Preparación UI aislada compatible no sustituye ruta crítica.

## Límites

Auditoría de árbol completo, documentación y metadata GitHub; no revisión línea por línea de todos los archivos, análisis dinámico, reproducción independiente de artefactos, ni acceso al PC. No modificar EA, configuración, datos retenidos, workflows, credenciales, órdenes, permisos o capturas. Barras congeladas al commit indicado; reconsultar antes de actuar.
