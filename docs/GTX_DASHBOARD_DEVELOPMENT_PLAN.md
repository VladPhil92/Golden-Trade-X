# GTX Command Center — Plan de desarrollo del dashboard

## Estado de referencia — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Consultar [matriz de componentes y barras](GTX_COMPONENT_PROGRESS.md) y [mapa actualizado](REPOSITORY_MAP.md). #266/#270/#277/#280 integrados en 14.1; #281/#283 abiertos. #273–276/#278 integrados como preparación UI, #282 abierto. Predictivo sintético 100 documentado; economía 100 y G1/G2 no acreditados en esta revisión. Las secciones anteriores/inferiores son históricas cuando indican cortes previos; no se alteran criterios, numeración, dependencias ni permisos. UI-02 sigue pendiente de medición y aprobación; UI-03 solo preparación.

Estado: preparación offline UI-01 y UI-02 integrada mediante #256 y #258; aceptación independiente y benchmarking pendientes. No se declara cerrada 15.7.
Fase propietaria: GTX 15.7; empaquetado GTX 15.8; horizonte fijo GTX 15.10.
Línea base auditada: [fb4eb67](https://github.com/VladPhil92/Golden-Trade-X/commit/fb4eb67ef6a3e2e967cf4627a4348ec0347b8aa6).
Autoridad: propietario del proyecto. Este documento no modifica el [Plan Maestro](GTX_MASTER_ROADMAP.md), sus dependencias ni G1–G5.

## 1. Objetivo y alcance

Un único centro de administración de usuario para Windows, en español e inglés, que muestre datos, decisiones, riesgo, posiciones, resultados y salud con procedencia explícita. Reutilizar los motores existentes; no crear otro motor de trading ni otro journal. Por defecto, observación sin órdenes. La interfaz es cliente de los controles del backend, nunca autoridad de ejecución. Live permanece bloqueado. No modificar capturas activas, EA, presets, dependencias, workflows, permisos o credenciales durante UI-01.

UI-01 es preparación de diseño independiente permitida dentro de 15.7; no acredita implementación ni aceptación de 15.7. UI-02/03 podrán trabajar con fixtures offline solo si la ingeniería principal y sus dependencias lo permiten. Integración de capacidades dependientes únicamente tras sus gates; ninguna actividad auxiliar desplaza un bloqueo crítico de 14.3.

## 2. Auditoría y decisión de reutilización

Inventario leído en el commit indicado. Las interfaces siguen disponibles sin cambios. No se ejecutó GUI, no se midió rendimiento ni se verificó MT5 local.

| Interfaz y fuente | Entrada / alcance | Reutilizar | Brecha y tratamiento |
|---|---|---|---|
| [Performance](../dashboard/index.html) | CSV TradeLogger; histórico offline; Chart.js CDN con SRI | Tablas, presentación y filtros | equityCurve usa capital inicial de referencia por defecto; no es equity de cuenta. Migrar a ledger 14.8; gráficos locales; no copiar métricas sin reconciliar |
| [Research](../dashboard/research.html) | JSON schema_version=1; lectura manual | embudo, rechazos, slippage, MAE/MFE | Contrato distinto del replay 14.3; adaptar por versión, no aceptar JSON arbitrario como P&L |
| [Command Center 7A](AGENT_COMMAND_CENTER.md), [script](../scripts/agent_command_center.py) | Journal verificado; HTML estático, filtros opcionales | dashboard_from_verified_events, tablas y frescura | exportación no es conexión viva; mantener diagnóstico offline, no inferir cuenta |
| [Desktop 8A](AGENT_DESKTOP.md), [script](../scripts/agent_desktop.py) | Snapshot, load_snapshot, ask y export; Tkinter; refresco manual | lógica de presentación y lectura de evidencia, siete vistas | sin servicios, trading ni auto-refresh; aislar adaptadores antes de cambiar toolkit |
| [Institutional 9.12](AGENT_INSTITUTIONAL_COMMAND_CENTER.md), [script](../scripts/agent_institutional_command_center.py) | build y reportes HTML/JSON recomputados, históricos y sintéticos | inventario, escenarios, incertidumbre, revisión de evidencia | fuentes con checkpoints distintos; ejecución sintética, no P&L broker; preservar ámbitos |

Hallazgos: (1) ninguna interfaz existente ofrece un control plane operativo integrado; (2) no existe un contrato único de presentación; (3) el usuario puede confundir retornos hipotéticos con cuenta real si no se preserva el ámbito; (4) el reporte de inventario y la salud local no demuestran conectividad; (5) la distribución requiere benchmarking y auditoría de licencia. No eliminar las interfaces legacy hasta lograr paridad funcional, trazabilidad, pruebas y migración aprobada.

## 3. Arquitectura

Frontend local -> adaptadores de presentación -> IPC local autenticado (futuro) -> servicios existentes. El frontend nunca importa un adaptador de órdenes ni escribe el journal de captura. El backend de decisión no puede incrementar límites ni emitir permisos. Toda acción futura se tramita por un contrato tipado, con autorización del propietario, identidad de cuenta/build/política y estado de riesgo. Separar lectura y acciones; no publicar endpoints de escritura en UI-01. Ver [contrato preliminar](../dashboard/CONTRACTS.md).

Comparar Tkinter (baseline sin nueva dependencia) con PySide6/QML mediante prototipo offline: arranque, memoria, CPU, navegación, accesibilidad, mantenimiento, tamaño de paquete y licencia. No seleccionar ni instalar PySide6 hasta registrar el resultado, revisar licencias y aprobar presupuesto. Comparar PyInstaller/pyside6-deploy e Inno Setup en 15.8, sin modificar requirements en UI-01.

## 4. Mapa de vistas y dependencias

| Vista | Fuente de verdad prevista | Dependencia para integración operativa |
|---|---|---|
| Overview | ledger reconciliado, salud, permisos | 14.7–14.8 |
| Accounts & Broker | identidad, sesión, preflight | 14.5 |
| Market Intelligence | evidencia causal, escenarios | 14.2–14.3 |
| Decision Center | decisión, incertidumbre, rechazo y linaje | 14.3 |
| Trading Operations | tickets, deals, posiciones y reservas | 14.5–14.6 |
| Risk Management | guardián independiente, límites y latches | 14.4 |
| Portfolio Management | exposición y política de cartera | 13, 14.4, 14.8 |
| Financial Performance | ledger, costes y flujos | 14.8, 15.4 |
| Memory & Data | journal, cobertura, calidad, hashes | 14.1–14.2, D8/15.7 |
| Learning & Research | modelos congelados, splits y evaluación | 15.3–15.4 |
| System Health | incidentes, heartbeat, recursos | 14.7, 15.6 |
| Administration | preferencias locales y permisos verificados | 15.2, 15.7 |

## 5. Paquetes de trabajo (identificadores internos, no fases nuevas)

| ID | Entregable | Condición de cierre |
|---|---|---|
| UI-01 | auditoría, plan y contrato preliminar | inventario de cinco interfaces, matriz de fuentes y límites; revisión independiente |
| UI-02 | sistema visual y benchmark toolkit | tokens de identidad aprobados, contraste, teclado y escalado DPI; benchmark con mismo hardware |
| UI-03 | shell de escritorio y navegación | doce vistas navegables offline, estados vacíos/errores/fixture visibles; cero conexión/órdenes |
| UI-04 | cuenta y bróker | vinculación read-only, cambio de cuenta invalida snapshot; 14.5 |
| UI-05 | inteligencia y decisiones | misma evidencia, identidad y motivos; 14.2–14.3 |
| UI-06 | riesgo | estado de guardian, latch persistente y acciones denegadas por defecto; 14.4 |
| UI-07 | operaciones | reconciliación exacta, resultados ambiguos visibles; 14.5–14.6 |
| UI-08 | rendimiento | balance, equity, costes, flujos y P&L reconciliados; 14.8 |
| UI-09 | memoria e investigación | calidad, modelos y evidencia con alcance explícito; 15.3–15.4 |
| UI-10 | salud y administración | reinicio, desconexión, permisos, incidentes; 14.7/15.2/15.6 |
| UI-11 | integración y aceptación | pruebas end-to-end, seguridad, accesibilidad, rendimiento, revisión independiente; 15.7 |
| UI-12 | paquete e instalación | build verificable, instalación limpia, rollback, guía y desinstalación; 15.8 |

UI-01 no cierra ningún gate operativo. No marcar un paquete como MERGED sin integración ni como VERIFIED_SCOPE sin evidencia reproducida. Los PR #253/#254 abiertos en el corte tratan 14.3; sus archivos inspeccionados no coinciden con los de este paquete. Reconsultar antes de integrar.

## 6. Experiencia y aceptación

Primer inicio: idioma, directorio local, modo observación; más adelante detección de MT5 y cuenta autenticada, símbolos compatibles, política autorizada, preflight y explicación de bloqueos. Nunca pedir contraseña en la interfaz sin diseño de seguridad aprobado. Diferenciar observación, investigación, shadow, DEMO autorizada y protección; live bloqueado. Cerrar ventana no equivale a parar el motor; mostrar estado confirmado y distinguir pausa de entradas, parada y gestión de posiciones.

Propuesta de presupuestos a preregistrar y medir (no resultados): RAM reposo <=250 MB, CPU media reposo <=3% con denominador definido, arranque <=5 s, navegación local p95 <=200 ms, ensayo 72 h, cero defectos críticos. Medir en Windows de referencia, separar MT5 y workers, documentar versiones, carga, muestreo y percentiles. Refresco orientativo: cuenta 1–3 s, cotizaciones agrupadas 1 s, salud 5 s, órdenes por eventos. No confundir refresco con ciclo de decisión; no hacer polling de operaciones sin autorización.

Criterios UI-11: cambio de cuenta y reinicio, datos obsoletos, pérdida de red/MT5, eventos duplicados, fuentes discrepantes, caída frontend, rechazo de acción, sin datos, accesibilidad por teclado y alto DPI; toda acción privilegiada falla cerrada y se confirma por backend, no por optimismo visual. Ledger y cuenta deben conciliar; mostrar desconocido en lugar de rellenar datos. Sin auto-promoción ni live. Pruebas Windows reales y revisión independiente obligatorias para 15.7/15.8.

## 7. Siguiente acción

Revisar la aceptación de UI-01 y completar UI-02: [laboratorio y tokens provisionales](../dashboard/design/README.md), aprobación del manual de marca y sus variantes, comparación de toolkit offline, revisión de iconos y activos originales; sin nueva dependencia ni acceso al bróker hasta decisión explícita. UI-03 solo después de aprobar UI-02. Ninguna nueva numeración GTX ni autorización de trading.
