# Golden Trade X — Plan Maestro de Desarrollo y Lanzamiento

**Versión del plan:** 1.0 · **Fecha de referencia:** 2026-12-06 (Colombia)  
**Horizonte cerrado:** GTX 15.10 · **Responsable de aprobación:** propietario del proyecto  
**Estado:** investigación experimental; validación financiera y autorización operativa pendientes.

Este documento establece la secuencia única de desarrollo de la primera generación de GTX. Es la fuente de referencia para la planificación futura, no una certificación de rentabilidad, una autorización de ejecución ni una modificación de los controles técnicos vigentes. La numeración GTX identifica fases del roadmap y no versiones del EA.

## 1. Mandato y alcance

El objetivo es consolidar un sistema de investigación, inteligencia financiera y ejecución supervisada para MetaTrader 5, con evidencia reproducible, preservación del capital, control independiente del riesgo y eventual lanzamiento sujeto a aceptación. Se conserva la arquitectura constitucional de [GTX-FIO](AGENT_MASTER_SPECIFICATION.md), las restricciones de [README](../README.md) y los contratos oficiales de validación.

- No se crean ciclos GTX 16 ni nuevos roadmaps paralelos antes de cerrar GTX 15.10.
- El trabajo auxiliar se incorpora como requisito o subtarea de una fase existente. Los trabajos D1–D8 dejan de ser una secuencia autónoma.
- No se añade un módulo cuando una capacidad existente puede integrarse, corregirse o reutilizarse.
- Se privilegia la corrección, integración, eficiencia, trazabilidad y validación sobre el número de módulos.
- No hay objetivo de rentabilidad garantizada ni frecuencia mínima de trading. La abstención y la suspensión son resultados válidos.
- El propietario conserva control de inicio, parada, límites, presupuesto y permisos. No hay escalamiento autónomo de autoridad, adquisición de recursos ni autoaprobación de modelos.
- El interlock de capital real permanece deshabilitado por defecto. Este plan no autoriza modificarlo, enviar órdenes, activar servicios ni cambiar la sesión local de captura.

## 2. Línea base y estado de implementación

Corte de referencia: commit [6de45f9](https://github.com/VladPhil92/Golden-Trade-X/commit/6de45f9f6e7cca63345de3714d24474da69b731f), con GTX 13.7 integrado. Los nombres resumidos de los primeros ciclos describen su alcance; no implican que cada obligación histórica esté resuelta.

| Ciclo | Alcance | Estado de implementación al corte |
|---|---|---|
| GTX 1–2 | Integridad cuantitativa, estrategias shadow y replay | Base implementada; conservar brechas de riesgo y campaña oficial |
| GTX 3–4 | Memoria, runtime, percepción MT5 y contexto | Base implementada; evidencia y entorno por verificar |
| GTX 5–6 | Aprendizaje, costes, riesgo y ejecución simulada | Base implementada; no certificación operativa |
| GTX 7–8 | Interfaces, resiliencia y laboratorio cuantitativo | Base implementada; integración y pruebas reales pendientes |
| GTX 9.1–9.12 | Inteligencia financiera integrada | Cierre de implementación [#168](https://github.com/VladPhil92/Golden-Trade-X/pull/168) |
| GTX 10.1–10.10 | Validación empírica e institucional | Cierre de implementación [#178](https://github.com/VladPhil92/Golden-Trade-X/pull/178); gates pendientes |
| GTX 11.1–11.10 | Preservación, pipeline, experimentos y auditoría | Cierre de implementación [#188](https://github.com/VladPhil92/Golden-Trade-X/pull/188) |
| GTX 12.1–12.10 | Inteligencia adaptativa | Cierre de implementación [#198](https://github.com/VladPhil92/Golden-Trade-X/pull/198); adaptación no autorizada |
| GTX 13.1–13.7 | Cartera, capital, sizing, margen, dependencia, colas, liquidez | Integrados [#199](https://github.com/VladPhil92/Golden-Trade-X/pull/199)–[#205](https://github.com/VladPhil92/Golden-Trade-X/pull/205) |
| GTX 13.8–15.10 | Consolidación restante | 23 subfases principales pendientes al corte |

GTX D1 ([#206](https://github.com/VladPhil92/Golden-Trade-X/pull/206)) es un aporte auxiliar abierto, no una fase principal nueva. Las cuatro verificaciones del PR consultadas al corte reportan éxito; ello no acredita operación en Windows/MT5. Su incorporación requiere revisión de cambios, compatibilidad con main y evidencia del proceso de integración. No se presenta como fusionado.

**Siguiente fase principal: GTX 13.8.** La secuencia acordada sitúa Liquidity & Execution Optimization en 13.8 y Capital Preservation Engine en 13.9. Esto sustituye explícitamente la referencia anticipada a Capital Preservation como 13.8 en la documentación de liquidez. No altera el contenido de las fases ya integradas.

## 3. Estados y definición de terminado

Cada fase mantiene dos dimensiones independientes: implementación y validación. No se deduce una de la otra.

| Estado de implementación | Significado |
|---|---|
| PENDING | Alcance aprobado; no se ha integrado código o evidencia documental suficiente |
| IN_REVIEW | PR abierto, alcance y controles identificados |
| MERGED | PR integrado; verificaciones exigidas para el commit documentadas |
| BLOCKED | Dependencia, conflicto o defecto impide continuar de forma segura |

| Estado de validación | Significado |
|---|---|
| NOT_PROVIDED | No hay evidencia original requerida |
| INSUFFICIENT | Evidencia disponible no supera los filtros preregistrados |
| REVIEW_REQUIRED | Conflictos, incertidumbre o deficiencias requieren revisión |
| FAILED | No se supera un criterio de aceptación |
| VERIFIED_SCOPE | Evidencia reproducida y criterio satisfecho para un alcance y versión concretos |
| NOT_APPLICABLE | Justificación explícita; nunca se utiliza para omitir un gate obligatorio |

Para cerrar la implementación de una fase: (1) necesidad y alcance claros, (2) auditoría de redundancia, (3) interfaces y dependencias compatibles, (4) pruebas positivas, negativas y de regresión pertinentes, (5) documentación operativa, limitaciones y evidencia trazable, (6) revisión y CI exigible en el commit exacto. Para cerrar su validación se requiere además el criterio específico de las tablas siguientes y evidencia suficiente. Una fase puede estar MERGED e INSUFFICIENT; la implementación posterior no convierte la validación anterior en aprobada.

Registrar por fase PR/commit, archivos y contratos afectados, dependencias, verificaciones, evidencia y hashes, resultado de aceptación, brechas y decisión del revisor. Nunca afirmar resultados de pruebas no ejecutadas.

## 4. GTX 13 — Autonomous Portfolio & Capital Management

Cierre del ciclo: una política de cartera investigable y reproducible, con costes, liquidez y límites de preservación explícitos. Los proxies de retorno no son P&L de cuenta.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 13.8 Liquidity & Execution Optimization | Evaluación de alternativas de ejecución hipotética sobre evidencia retenida; reutilizar 13.7, replay y costes | 13.7, 5D–5F | Mismo conjunto causal de oportunidades; comparar coste, cobertura, abstención y sensibilidad en escenarios congelados; separar spread de slippage/fills no observados; rechazar datos incompletos sin inventar precios. |
| 13.9 Capital Preservation Engine | Integrar controles independientes de capital, exposición, margen, drawdown y estados protectores; reutilizar 6, 13.2–13.6 | 13.8, 13.2–13.6 | Límites explícitos y conservadores, reservas pendientes no liberadas sin evidencia, latches y recuperación bajo control del propietario; pruebas de concurrencia, pérdidas, reinicio y evidencia faltante; sin aumento automático de riesgo. |
| 13.10 Portfolio Stress Validation | Matriz integrada de estrés y reconciliación de políticas, sin duplicar simuladores existentes | 13.8–13.9 | Misma política congelada, estrés conjunto de correlación, colas, costes, liquidez y margen; reconciliar exposiciones, incertidumbre y violaciones; producir veredicto por criterio y no una puntuación agregada. |

## 5. GTX 14 — Supervised Operational Deployment

Cierre del ciclo: integración operativa reproducible, inicialmente offline/sombra y, únicamente cuando proceda, DEMO supervisada. No se habilita dinero real.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 14.1 Production Runtime & Continuous Data Acquisition | Integrar runtime, R1, D1 y catálogo D3; coordinar sesiones y preservar evidencia sin migrar la captura activa | 13.10, R1, 11.1, PR #206 revisado | Plan retenido, sesiones consecutivas e independientes, checkpoints, no solapamientos ni backfill; bloqueo ante fallo, reinicio reproducible, exclusión de escritores cooperantes; ensayo Windows/MT5 DEMO con cierre y auditoría verificables. |
| 14.2 Real-Time & Historical Data Intelligence | Integrar D4/D5, gateway, contexto, histórico y contratos temporales | 14.1, 9.2, 11.2–11.3 | Dataset causal con origen y reloj explícitos, deduplicación, cuarentena de conflictos, cortes reproducibles; histórico retrospectivo separado de observaciones prospectivas; sin etiquetas o tiempos de recepción inventados. |
| 14.3 Integrated Decision Engine | Unificar percepción, modelos, candidatos, estrategia y explicabilidad | 14.2, 9.3–9.10, 12, 13 | Decisión determinista reproducible sobre entradas congeladas; traza de evidencia, alternativas, incertidumbre, coste y abstención; no emitir autorización ni órdenes. |
| 14.4 Independent Risk Guardian | Vincular intención expirable con límites duros y reserva atómica independiente | 14.3, 13.9, 6E | Pruebas de carreras, duplicados, restart, exposición agregada, identidad y caducidad; kill switch y bloqueo fail-closed; el decisor no cambia permisos ni límites. |
| 14.5 Broker Execution Gateway | Contrato tipado y adaptador de ejecución; primero replay/sintético; DEMO solo bajo autorización separada | 14.4, 6E, preflight, controles oficiales | Intención ligada a cuenta, build, política, evidencia y reserva; rechazo de señales caducadas; confirmación server-side y no reintentar resultados ambiguos; credenciales aisladas; sin live. |
| 14.6 Position & Order Reconciliation | Conciliar tickets, deals, posiciones, parciales y reservas persistentes | 14.5, 6E.3–6E.4 | Reconciliación exacta por identidad y volumen; tratar parciales, duplicados, resultados desconocidos, operaciones ajenas y reinicio; no liberar reservas ni inferir fills sin confirmación. |
| 14.7 Operational Resilience & Data Continuity | Integrar D2 y los módulos R1–R5: incidentes, salud, backups y supervisión | 14.1, 14.6 | Ensayos de interrupción, IPC, desconexión, reloj y restauración segura; continuidad y gaps explícitos, copias verificadas, parada del operador respetada; sin bypass ni recuperación automática no autorizada. |
| 14.8 Real-Time Financial Accounting | Integrar ledger, resultados, costes y exposición reconciliados | 14.6–14.7, 7C | Conciliar balance, equity, flujos, comisiones, swap, fees, FX si aplica e Initial R; distinguir estimación de resultado broker-side; unknown si faltan datos; no doble contabilización. |
| 14.9 Supervised Forward DEMO | Campaña prospectiva preregistrada de la misma política congelada | 14.3–14.8; validación predictiva/económica preliminar, gate oficial aplicable y permiso DEMO explícito | Plan fechado, duración/muestras/límites predefinidos, decisiones y resultados retenidos; revisión de incidentes y costes; evaluar ventanas completas sin seleccionar a posteriori. Si faltan prerrequisitos, solo sombra/sintético y validación bloqueada. |
| 14.10 Operational Acceptance Audit | Integrar veredicto técnico-operativo y brechas | 14.1–14.9 | Reproducir artefactos, controles y resultados; identificar fallos críticos, estado DEMO y obligaciones pendientes; no aprobar operación por la mera presencia de módulos. |

14.9 puede implementarse antes de que exista evidencia suficiente para completar su campaña. Las validaciones independientes de GTX 15 revisan el resultado; no sustituyen los filtros previos a una ejecución DEMO. Si estos filtros no están satisfechos, la campaña permanece bloqueada.

## 6. GTX 15 — Institutional Production Release

Cierre del ciclo: candidato institucional y decisión explícita de aceptación, rechazo o aplazamiento. No se garantiza que exista una política rentable ni se habilita automáticamente un lanzamiento.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 15.1 Integral Architecture Audit | Inventario de interfaces, dependencias y duplicaciones; reutilizar 9.1, 11.10, 12.10 | 14.10 | Contratos de extremo a extremo, trazabilidad, análisis de redundancias, eliminación solo con migración y pruebas; brechas críticas identificadas y resueltas antes del release. |
| 15.2 Security & Permissions Audit | Revisar superficie, supply chain, secretos, permisos, interlocks y segregación | 15.1, 14.4–14.7 | Threat model y pruebas de rechazo; dependencias verificadas, secretos no expuestos, permisos mínimos, controles de capital real intactos; ningún hallazgo crítico abierto para aceptación. |
| 15.3 Model Training & Independent Validation | Integrar D6/D7, datasets, features, ML, walk-forward, drift y champion/challenger | 14.2–14.3, 10, 11, 12, 15.1–15.2 | Preregistrar splits y mínimos; purga/embargo, holdout independiente, comparación contra baselines, incertidumbre/calibración y reproducibilidad en la misma política candidata; sin promoción automática. |
| 15.4 Net Profitability Validation | Validación económica independiente de política idéntica a la candidata | 15.3, 13.10, 14.8–14.9 | Resultados netos después de spread, slippage, comisiones, financiación, FX y costes operativos aplicables; OOS y forward bajo criterios congelados, sensibilidad y drawdown; expectativa neta positiva respaldada por evidencia suficiente o rechazo. |
| 15.5 Institutional Capital Stress Testing | Estrés integral de capital, liquidez y continuidad económica | 15.4, 13.10, 14.4 | Escenarios y límites predefinidos, reservas, pérdidas extremas y exposición correlacionada; reproducir resultados y respetar tolerancias; ninguna promesa de pérdida máxima. |
| 15.6 Operational Stability & Performance Optimization | Ensayos de carga, latencia, recursos, recuperación y estabilidad | 14.7, 15.1–15.5 | Presupuestos y umbrales preregistrados, pruebas prolongadas y de fallo en entorno representativo, métricas de CPU/RAM/disco/latencia; paridad de resultados antes/después de optimizar. |
| 15.7 Production Command Center | Unificar interfaces y monitor D8; reutilizar 7–9 | 14.8–14.10, 15.3–15.6 | Estados de datos, modelo, riesgo, permisos, incidentes, P&L y evidencia coherentes; controles y explicaciones verificables; mostrar ausencia de datos y permisos denegados. |
| 15.8 Software Packaging & Installation | Paquete reproducible y guía de instalación/actualización/desinstalación | 15.1–15.7 | Build identificado, hashes, dependencias, instalación limpia y rollback probado en plataforma objetivo; configuración segura por defecto; no desplegar sobre captura activa. |
| 15.9 Controlled Production Readiness | Dossier de gates, reconciliación y revisión de autorización | 15.1–15.8, 14.9–14.10 | Ocho requisitos independientes de la sección 9 satisfechos para el mismo candidato; sin fallos críticos; decisión documentada del propietario; ningún permiso implícito. |
| 15.10 Institutional Release Candidate | Congelar candidato, evidencia, versión, limitaciones y decisión final | 15.9 | Release reproducible con aprobación o veredicto NO-GO/DEFERRED; no etiquetar como listo si algún gate falta; no activar live; cerrar el ciclo de desarrollo y conservar backlog y obligaciones pendientes. |

## 7. Absorción de GTX D en el roadmap principal

D1–D8 son identificadores históricos de requisitos auxiliares, no nuevos hitos.

| Requisito | Fase propietaria | Estado inicial y actuación |
|---|---|---|
| D1 Coordinación continua | 14.1 | PR #206 abierto; revisar e integrar como dependencia auxiliar, no como siguiente ciclo |
| D2 Supervisión de continuidad | 14.7 | Reutilizar R1–R5 y resolver brechas verificadas |
| D3 Catálogo multi-campaña | 14.1 | Inventario y preservación por sesión; no fusionar cadenas originales |
| D4 Dataset multi-campaña | 14.2 | Derivación causal con lineage y conflictos explícitos |
| D5 Datos históricos | 14.2 | Reutilizar exportador y 11.3; límites de origen y cobertura |
| D6 Suficiencia estadística | 15.3 | Reutilizar auditoría 10.1 y filtros; evaluar clases, horizontes y ventanas |
| D7 Pipeline de entrenamiento | 15.3 | Reutilizar 11.2, 11.5, 12; experimentos reproducibles y revisión humana |
| D8 Monitor de calidad | 15.7 | Integrar controles en interfaz existente, no un dashboard duplicado |

Los requisitos imprescindibles pueden atenderse como PR auxiliares vinculados a su fase propietaria mientras progresa la línea principal, con justificación y sin alterar capturas activas. D2 no se despliega como fase independiente. Se conserva el código D1 y se documenta su estado sin renumerar PRs ni reescribir historia Git.

## 8. Tres líneas de ejecución, un único roadmap

| Línea | Actuación | Restricción |
|---|---|---|
| Ingeniería | GTX 13.8 → 13.9 → 13.10 → 14.1–14.10 → 15.1–15.10 | No saltar dependencias; implementación no equivale a aceptación |
| Evidencia | Captura prospectiva, preservación, expansión retrospectiva y catálogo | No alterar base activa; no rellenar intervalos perdidos; no confundir retrospectiva con prospectiva |
| Validación | Auditoría, experimentos, pruebas DEMO y revisión económica | No aprobar con evidencia insuficiente; política/build/versiones congelados |

Contexto operativo reportado por el propietario al corte (no artefactos del repositorio ni atestación independiente): piloto legacy de 96 intervalos programados, 77 eventos de journal, 76 observaciones únicas y 20 escenarios resueltos no solapados, frente a un filtro preliminar de 200. El pipeline 11.2 produjo auditoría research-only con dataset/features/benchmark NOT_PROVIDED. Segunda campaña R1 independiente en curso según el último reporte local. Estos números deben verificarse contra los paquetes originales retenidos; no se declaran 96 observaciones válidas.

Objetivo inicial de adquisición: hasta 30 días de sesiones de 96 intervalos (2.880 slots teóricos), no una garantía de cobertura ni suficiencia. El filtro de 200 escenarios es solo un mínimo preliminar; también cuentan duración, clases, expansión, independencia y holdout. Mantener los datos y logs localmente o en almacenamiento autorizado; no incluir credenciales, datos de cuenta o bases privadas en GitHub. D1 no adopta la sesión existente. No instalar ni lanzar D1 hasta finalizar y preservar la campaña R1, revisar el PR y validar el entorno.

## 9. Gates de aceptación final

Se conservan los ocho requisitos independientes de [GTX 10.10](AGENT_INSTITUTIONAL_READINESS.md). Todos son obligatorios cuando se pretende aprobar un candidato para una revisión operativa:

1. Atestación independiente del release y del runtime exactos.
2. Atestación del origen, reloj e integridad/completitud de la evidencia pertinente.
3. Evidencia predictiva prospectiva preregistrada.
4. Validación estadística independiente.
5. Validación económica independiente de la misma política de despliegue.
6. Campaña oficial EA OOS, robustez y forward DEMO, con revisión [RC1](RC1_RELEASE_REVIEW.md).
7. Reconciliación actual de cuenta, margen, riesgo y broker.
8. Autorización operativa explícita y separada del propietario, con alcance y límites.

Para considerar un release aprobado, además: arquitectura integrada, ausencia de defectos críticos, adquisición persistente comprobada, explicabilidad, ejecución DEMO supervisada, reconciliación, recuperación, seguridad, instalación reproducible y documentación completa. Umbrales financieros, estadísticos y operativos específicos se preregistran antes de evaluar el holdout; no se ajustan para obtener un PASS. No se asigna porcentaje global de preparación ni se sustituyen requisitos con un CI verde.

Un PASS de revisión RC1 habilita exclusivamente revisión manual según su contrato, no live trading. Incluso al cerrar GTX 15.10, cualquier uso de capital real exigiría una autorización separada y los controles técnicos y operativos correspondientes. El presente roadmap nunca concede esa autoridad.

## 10. Control de cambios y cierre

Antes de abrir un PR de desarrollo, indicar fase propietaria, objetivo verificable, dependencias, reutilización prevista, impacto y criterios de aceptación. Mantener PRs acotados; no apilar sobre ramas sin revisar salvo dependencia explícita, y no fusionar sin checks exigibles, revisión y verificación del head exacto. Registrar cambios de fase y actualizar estado con enlaces y evidencia; no confundir código publicado con despliegue en el computador.

Los defectos bloqueantes pueden corregirse dentro de la fase afectada. Las mejoras no indispensables se registran en backlog, sin ampliar la numeración. Cambios de alcance o de criterio requieren justificación, impacto y aprobación expresa del propietario mediante PR documental; nunca pueden relajar controles ni alterar resultados retrospectivamente. No se abre GTX 16 automáticamente.

La siguiente acción de ingeniería, tras incorporar este documento, es revisar la integración de D1 como requisito 14.1 y continuar GTX 13.8. La adquisición local continúa sin modificaciones. En GTX 15.10 se documenta la decisión final, incluso si es NO-GO o DEFERRED. Si la evidencia impide completar un gate, se conserva el estado y el trabajo correctivo necesario bajo la fase correspondiente, sin simular aprobación ni iniciar otro roadmap.

## Referencias normativas y técnicas

- [Especificación constitucional GTX-FIO](AGENT_MASTER_SPECIFICATION.md)
- [Institutional Readiness Assessment](AGENT_INSTITUTIONAL_READINESS.md)
- [Preservación de evidencia](AGENT_CAPTURE_EVIDENCE_PRESERVATION.md)
- [Pipeline empírico unificado](AGENT_UNIFIED_EMPIRICAL_PIPELINE.md)
- [Captura persistente R1](AGENT_CAPTURE_SESSION.md)
- [Expansión histórica](AGENT_HISTORICAL_DATA_EXPANSION.md)
- [Inteligencia de liquidez 13.7](AGENT_LIQUIDITY_INTELLIGENCE.md)
- [Auditoría institucional 11.10](AGENT_INSTITUTIONAL_RELEASE_AUDIT.md)
- [Revisión RC1](RC1_RELEASE_REVIEW.md)
