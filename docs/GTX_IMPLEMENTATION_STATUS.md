# GTX — Estado verificable de implementación

## GTX 14.1 / W02 — 17 de diciembre de 2026

La base anterior `d416a6d97ec7a6c7c5973df4b1d10b71822be55b` incluye #388–#392. Resultados de la base en [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49928002254), [Security](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49928002506), [MQL5](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49928002308) y [validación reproducible](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49928002442), todos satisfactorios.

El [PR #393](https://github.com/VladPhil92/Golden-Trade-X/pull/393) integró CEP-04N. El commit `e4819d81b0f4933224962e1b9cbe73593bcc5fe4` superó [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50056315798), [Security](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50056315794), [MQL5](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50056315810) y [validación reproducible](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50056315763).

La [ficha de preregistro](audits/GTX_R0_PREREGISTRO_FICHA_20261216.md) distingue los antecedentes de U3 y U4 de las comprobaciones actuales del equipo.

El [PR #396](https://github.com/VladPhil92/Golden-Trade-X/pull/396) integró [CEP-04O](GTX_CEP04O_MONITORED_STOP.md) en `0ebdb38bbd0b628fd22d4d011c019912a4040271`. Aprobó [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50085285276), [Security](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50085285051), [MQL5](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50085285222) y [validación reproducible](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50085285210) en ese commit.

[CEP-04P](GTX_CEP04P_LAUNCH_REHEARSAL.md) integrado por [#402](https://github.com/VladPhil92/Golden-Trade-X/pull/402), commit `5e2e87e8ee7f6348af607b0578a0b09c51f8a1a1`. Aprobó [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50089387224), [Security](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50089387315), [MQL5](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50089387327) y [validación reproducible](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50089387194). Los 17 casos nuevos se ejecutaron en Windows también después del merge.

La base `51420c9f8c3d74671e6c4be08be9291d0e76bb5a` incluye #404/#405 de calendario económico 2027 aprobado y cableado para DEMO. Aprobó los cuatro flujos push ([CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50098001989), [Security](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50098001647), [MQL5](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50098001639), [validación reproducible](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/50098001830)). La aprobación no sustituye el calendario del bróker, que debe renovarse.

[CEP-04Q](GTX_CEP04Q_R1_EVIDENCE_REVIEW.md) propone una herramienta de revisión R0/R1. Ejecutadas 73 pruebas locales en Linux con unittest y auxiliares sintéticos aislados; pendientes CI y revisión del candidato. El registro de segunda sesión U3 del 17 de diciembre es un resultado propuesto del mismo propietario y no autoriza un nuevo archivo ni un ensayo. Sigue pendiente la validación operativa de la parada, la salida de procesos y el muestreo de recursos. #302 permanece DEFERRED y 14.2 sigue congelada.

## Seguimiento posterior al merge #330 — 12 diciembre 2026 (Colombia)

Main [177f06ed](https://github.com/VladPhil92/Golden-Trade-X/commit/177f06ed395a037c45a7b320277a086d842b609c) contiene #330. Los cuatro workflows push del commit integrado finalizaron success: [CI 49048728336](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49048728336), Security 49048728340, MQL5 Windows Verification 49048728287 y Reproducible Validation 49048728332. El log de CI registra 2751 pruebas aprobadas, 6 omitidas, 28 advertencias y 85.96% de cobertura configurada. Los tres archivos añadidos por #330 coinciden por SHA de blob con el candidato bc2c0793. Codex exact-head de #330 sin hallazgos; no hay revisión formal registrada y no se presume aceptación independiente retroactiva. Este seguimiento prevalece sobre los cortes históricos inferiores: #330 está integrado, no pendiente de merge. 14.1 / W02 / #302 sigue DEFERRED; se requiere evidencia empírica original Windows/MT5 DEMO read-only y dictamen independiente. #331 es el PR documental existente; cada nuevo head requiere sus propios checks y revisión. No se cambian criterios, gates, permisos ni horizonte 15.10.

### Matriz de cierre W02 / 14.1 — evaluación de ingeniería, no dictamen independiente

| Criterio preexistente del Plan Maestro | Evidencia disponible / alcance | Pendiente para aceptación |
|---|---|---|
| Plan retenido, perfil/calendario y procedencia | Auditor y contratos integrados; informe derivado de recuperación anterior disponible al operador | Originales completos, pin retenido antes de captura, checkout y fuente autenticada; no publicar archivos privados |
| Sesiones consecutivas e independientes, sin solapamiento ni backfill | Pilotos y pantalla estructural previa; no equivalen a una campaña nativa representativa cerrada | Reconciliación de ventanas, huecos, duplicados, disponibilidad y terminalidad a partir de originales |
| Checkpoint, exclusión cooperativa y recuperación fail-closed | Código y regresiones sintéticas; diagnósticos #325 | Ensayo de recuperación, coordinación legacy y exclusión en Windows autorizado, con veredicto independiente |
| Recursos y estabilidad sostenida | #322 verifica trazas retenidas; #329/#330 benchmark sintético de snapshot y foreground | Traza Windows vinculada a campaña, cobertura y revisión de política de recursos; no extrapolar tiempos simulados a MT5 |
| Ensayo DEMO read-only con cierre verificable | Herramienta de auditoría terminal integrada; piloto dual separado #323/#324 | Confirmar collector/worker detenidos, status/audit canónico, originales preservados y revisión independiente |
| Decisión de fase | Implementación avanzada, aceptación no acreditada | DEFERRED hasta satisfacer cada criterio; no abrir 14.2 dependiente ni autorizar órdenes |

Handoff mínimo: reutilizar evidencia existente primero. No reiniciar capturas por defecto ni regenerar pins. Si los originales no están accesibles o el proceso no ha terminado, preservar y declarar NOT_PROVIDED/INSUFFICIENT según corresponda. No introducir nuevos thresholds. El expediente público solo registra estados agregados y referencias autorizadas; los originales quedan bajo control del operador. No se ejecutó el auditor canónico ni nuevas pruebas en esta intervención.


## Corte anterior — 12 de diciembre de 2026 (Colombia)

Base inspeccionada: [8ecec098](https://github.com/VladPhil92/Golden-Trade-X/commit/8ecec0985709c5c83637bc6127e87e0ec922b73d). Las cuatro ejecuciones push de esa base (CI [48872928574](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48872928574), Security 48872927874, Reproducible Validation 48872928081 y MQL5 Windows Verification 48872927766) finalizaron success. Las referencias fechadas anteriores se preservan como historial, no como cola vigente.

**Única fase activa: 14.1 / W02 / [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302).** Implementación avanzada, aceptación operativa diferida. 14.2 y fases dependientes congeladas para nuevo desarrollo dependiente y aceptación. Se conserva el horizonte 15.10, todos los criterios y las autoridades originales.

| Paquete | Estado verificado al corte |
|---|---|
| #321–324 | MERGED: handoff, auditoría de recursos retenidos, piloto dual BTCUSD/GOLD y contraste MTF; no certifican fuente, continuidad o recursos de una campaña representativa |
| #325–326 | MERGED: diagnósticos clasificados sin retry y proyección compacta con validación de originales por paso; 90.900 a 45.450 verificaciones parent modeladas para 300 slots más cierre |
| #327–329 | MERGED: benchmark de snapshot, contexto perfil/calendario por artefacto y evidencia alojada; no caché confiable entre pasos |
| [#330](https://github.com/VladPhil92/Golden-Trade-X/pull/330) | IN_REVIEW, head bc2c0793acae552814a53561609096e88b7c0041; cinco workflows exitosos, cinco jobs de escala success, Codex exact-head sin hallazgos; reviews formales vacías, aceptación independiente explícita solicitada y pendiente. No contar como integrado. |
| 14.2 | #299 MERGED: origen causal congelado; la implementación previa no sustituye aceptación 14.1 ni habilita avance dependiente |
| 14.3 | Ensayos predictivo y económico sintéticos 100 documentados; el económico [#301](https://github.com/VladPhil92/Golden-Trade-X/issues/301) / [run 48187045464](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48187045464) reporta pantalla estructural previa PASS en eed4b13, no aceptación de G1/G2 ni del main actual. |
| G1–G5 | 0/5 acreditados en este corte; G1/G2 pendientes de evidencia real y revisión, G3–G5 no autorizados. |

**Orden vinculante de ejecución conforme a criterios existentes (no nueva fase):**

1. Cerrar revisión independiente de #330 sobre su head exacto, comprobar nuevamente base, checks y compatibilidad antes de integrar; verificar post-merge. Si hay hallazgos, corregir el mismo PR.
2. Registrar evidencia del benchmark de campaña completa y sus límites, sin confundir simulación con desempeño del operador. No introducir un nuevo optimizador sin cuello de botella medido y regresión de integridad.
3. Consolidar y auditar fuera de línea los originales autorizados de campañas terminadas del operador (incluidos pilotos separados BTCUSD/GOLD cuando disponibles), con pin de plan anterior al inicio, perfil, calendario, checkout, status/audit terminal, recursos y logs; no inferir finalización ni recopilar credenciales. Verificar continuidad y huecos, disponibilidad temporal, exclusión/recuperación y recursos Windows según #302; distinguir muestras M1 únicas de slots repetidos y registrar incertidumbre.
4. Dictamen independiente por criterio de 14.1: VERIFIED_SCOPE solo con evidencia suficiente; si falta, DEFERRED y correctivo focalizado o ensayo posterior autorizado. Solo tras aceptación documentada se descongela 14.2; después 14.3, riesgo y demás dependencias según las tablas originales.

No cambiar captura, EA, órdenes, entrenamiento, permisos, límites, workflow, secretos ni automatización. No iniciar nuevos ensayos locales o servicios ni ampliar 15.10. Esta actualización es auxiliar documental y no aprueba ningún gate.

### Evidencia cuantitativa de escala (sintética)

[Run 48873215490](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48873215490) de #330, head bc2c0793: cinco jobs y cinco artefactos vigentes observados por API. Los valores siguientes proceden del [registro de ingeniería anterior](https://github.com/VladPhil92/Golden-Trade-X/pull/330#issuecomment-7636008750), que declara verificación de ZIP, manifiesto SHA256SUMS, pin, cobertura y paridad; en este corte se comprobó metadata de Actions y estado de jobs, no se descargaron/reprodujeron los ZIP ni se ejecutaron nuevas pruebas.

| Slots | Wall s | Verificaciones parent | Artifact ID |
|---:|---:|---:|---:|
| 1 | 0.008594 | 2 | 16567867707 |
| 30 | 0.679993 | 495 | 16568261609 |
| 60 | 1.547185 | 1890 | 16569305839 |
| 150 | 12.129334 | 11475 | 16569030484 |
| 300 | 29.823116 | 45450 | 16568805711 |

Reloj simulado, fake MT5 y 7N lecturas simuladas; tiempos no equivalentes a duración real de captura, RSS o latencia de broker. El crecimiento de verificaciones es cuadrático bajo esa secuencia, no defecto crítico probado. Preservar validación original, inventario, límites, lock y no-retry; cualquier nuevo trabajo de rendimiento requiere perfil representativo, paridad y adversariales.


## Estado de referencia — 9 diciembre 2026 (Colombia)

Corte de main [0c703e29](https://github.com/VladPhil92/Golden-Trade-X/commit/0c703e29d3e2f19111e7c2b4e7e75e3f0d17be59). Los cuatro workflows post-merge (CI, Security, Reproducible Validation, MQL5 Windows Verification) finalizaron success. #319 y #320 fusionados; sin PR abiertos al iniciar este paquete. La única fase activa es **14.1**, issue [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302); el resto de secciones son cortes históricos, no cola vigente.

| Evidencia / entregable | Estado |
|---|---|
| #312–314, auditoría pareada M1, continuidad e inventario | Integración histórica; no autenticación independiente de fuente |
| #315–318, admisión y traza de recursos, exclusión cooperativa y pruebas Windows | Integrados; medición sostenida en PC del operador pendiente |
| [#319](https://github.com/VladPhil92/Golden-Trade-X/pull/319), objetivos explícitos 60/300 | Integrado; cuatro workflows post-merge success |
| [#320](https://github.com/VladPhil92/Golden-Trade-X/pull/320), preparación prospectiva MTF offline | Integrado; cuatro workflows post-merge success |
| Piloto M1 300 y piloto M1 60 | Informes independientes registrados en #302: 300 y 60 observaciones, 64,79% y 100% de continuidad interna reportada; no serie única continua ni aceptación del dataset |
| Campaña nativa MTF, recuperación, recursos y continuidad | Evidencia original y veredicto independiente pendientes |

Próximo paquete: [handoff operativo del operador](AGENT_NATIVE_MTF_OPERATOR.md#141--operational-validation-handoff). Preparar inventario local y preservar evidencia; no iniciar captura nueva hasta revisar perfil/calendario, pins independientes, recurso y autorización específica. No certificar G1–G5 por CI. 14.2–15.10 conservan dependencias y horizonte; no órdenes, entrenamiento, cambios de permisos ni nueva fase.

## Estado de referencia — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Consultar [matriz de componentes y barras](GTX_COMPONENT_PROGRESS.md) y [mapa actualizado](REPOSITORY_MAP.md). #266/#270/#277/#280 integrados en 14.1; #281/#283 abiertos. #273–276/#278 integrados como preparación UI, #282 abierto. Predictivo sintético 100 documentado; economía 100 y G1/G2 no acreditados en esta revisión. Las secciones anteriores/inferiores son históricas cuando indican cortes previos; no se alteran criterios, numeración, dependencias ni permisos. 

**Corte verificable de ingeniería:** [3934219](https://github.com/VladPhil92/Golden-Trade-X/commit/393421950d6e56302c2a15ffaa15c8aec3251b51) (7 de diciembre de 2026, Colombia). EA MQL5 **2.64**; numeración GTX del Plan Maestro independiente. #226 y #228 fusionados. #229 era un correctivo abierto al corte, no integrado. Los estados son históricos y deben consultarse de nuevo antes de ejecutar o fusionar.

- PR #228, head `d69b557c`: [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47964528202) — 1544 pruebas aprobadas, 1 omitida por opt-in, cobertura reportada 85.96% de los módulos configurados; no es cobertura de todo el repositorio.
- [Ensayo separado de cuatro decisiones](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47964528639/job/147134994185): 2 tests aprobados en 198.55 s; 42.86 s primera reconciliación, 42.90 s repetición, 35.15 s con compromiso ausente; fixture 18,887,260 bytes. Resultados sintéticos, no P&L ni benchmark de 100.
- Campaña de 100 decisiones: implementada como prueba opt-in, sin ejecución de 100 verificada al corte. A2/A3 abiertos. A5: cobertura de calendario declarado no equivale a cobertura completa del mercado.
- G1/G2 no aceptados empíricamente; G3–G5 y capital real no autorizados. Paridad económica prospectiva con la misma política, comparación EA oficial, revisión independiente y evidencia original siguen pendientes.


| Fase | Implementación integrada | Estado de aceptación |
|---|---|---|
| 13.8 | [Liquidity & Execution Optimization](AGENT_EXECUTION_OPTIMIZATION.md) · [#208](https://github.com/VladPhil92/Golden-Trade-X/pull/208) | Replay hipotético; ejecución real no verificada |
| 13.9 | [Capital Preservation](AGENT_CAPITAL_PRESERVATION.md) · [#209](https://github.com/VladPhil92/Golden-Trade-X/pull/209) | Reservas y protección offline; no autorización |
| 13.10 | [Portfolio Stress Validation](AGENT_PORTFOLIO_STRESS_VALIDATION.md) · [#210](https://github.com/VladPhil92/Golden-Trade-X/pull/210) | Estrés sintético; evidencia económica pendiente |
| 14.1 | [Acquisition Runtime](AGENT_ACQUISITION_RUNTIME.md) · #211, #216, #221 | Catálogo y diagnósticos read-only; ensayo local sostenido pendiente |
| 14.2 | [Causal Data Intelligence](AGENT_CAUSAL_DATA_INTELLIGENCE.md) · #213–214 | Cohortes causales y procedencia; evidencia real pendiente |
| 14.3 | [Integrated Decision Engine](AGENT_INTEGRATED_DECISION_ENGINE.md) · #215, #217–220, #222, #224–226, #228 | Implementación parcial integrada; aceptación G2 pendiente |
| 14.4–14.10 | Riesgo independiente, gateway, reconciliación, resiliencia, ledger, forward DEMO, aceptación | Pendiente; no iniciar operación por inferencia |
| 15.1–15.10 | Auditoría, validación y candidato de lanzamiento | Pendiente de dependencias y evidencia |


## Separación de evidencias

| Línea | Evidencia requerida | Estado al corte |
|---|---|---|
| Software | Exact-head CI, Security, MQL5 Windows, Reproducible Validation | #225, #226 y #228: cuatro checks exitosos; #228 además ensayo de escala 4 exitoso |
| Runtime local | Sesiones DEMO read-only preservadas, identidad, reloj y continuidad | No verificado en esta revisión |
| Investigación | Cohorte suficiente, firmas, muestra y reproducibilidad | Ensayo sintético de 4; 100 sin verificar |
| Economía | Costes comunes, paridad de política y baseline EA, OOS oficial | Pendiente |
| Gobernanza | Revisión independiente del head exacto, autorización del propietario | No inferir de CI ni de merge |
| Lanzamiento | G1–G5 y RC aceptados | No autorizado |

## Próxima ruta

1. Revisar #229 en su propio PR, sin contar código pendiente como integrado.
2. Ejecutar y conservar resultados reales del ensayo de 100 decisiones; medir capacidad y corregir fallos.
3. Vincular el calendario de captura, la evidencia observada y las decisiones firmadas; contrastar costes y EA oficial con la misma política.
4. Completar criterios 14.3 y avanzar según [Plan Maestro](GTX_MASTER_ROADMAP.md), sin ampliar 15.10.

No modificación del EA, presets, credenciales, capturas, datos preservados ni controles de riesgo. No resultados financieros inventados. Los estados son un corte histórico, no un monitor de GitHub en tiempo real.


## Actualización operativa — 7 de diciembre de 2026, Colombia

Corte de main [dad60a8](https://github.com/VladPhil92/Golden-Trade-X/commit/dad60a814e966ca55358c2130ac3b11909b0f3c3). Las secciones anteriores se conservan como registro histórico, **no como cola vigente**.

| PR | Entregable | Implementación al corte |
|---|---|---|
| [#233](https://github.com/VladPhil92/Golden-Trade-X/pull/233) | Linaje de calendario y decisiones | MERGED |
| [#235](https://github.com/VladPhil92/Golden-Trade-X/pull/235) | Publicación económica atómica | MERGED |
| [#236](https://github.com/VladPhil92/Golden-Trade-X/pull/236) | Normalización de resultados de captura | MERGED |
| [#237](https://github.com/VladPhil92/Golden-Trade-X/pull/237) | Identidad V2 de cuenta y estrategia | MERGED |
| [#238](https://github.com/VladPhil92/Golden-Trade-X/pull/238) | Viabilidad geométrica del calendario | MERGED |
| [#239](https://github.com/VladPhil92/Golden-Trade-X/pull/239) | Reconciliación adversarial de firmas | MERGED |
| [#240](https://github.com/VladPhil92/Golden-Trade-X/pull/240) | Retención de XML y perfil sintético | MERGED |
| [#241](https://github.com/VladPhil92/Golden-Trade-X/pull/241) | Contabilidad de fronteras de replay | MERGED |
| [#242](https://github.com/VladPhil92/Golden-Trade-X/pull/242) | Calendario firmado + replay V2 | IN_REVIEW; head c15c2d4 |
| [#243](https://github.com/VladPhil92/Golden-Trade-X/pull/243) | Verificador offline del ZIP sintético | IN_REVIEW; head 5be3c8e |

MERGED en esta tabla describe exclusivamente el hecho observado de integración Git; la conformidad completa del proceso de revisión no se presume. En main dad60a8: [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47977094742) en curso al consultar; Security, Reproducible Validation y MQL5 Windows exitosos. En #242, tres workflows exitosos y CI en curso; en #243, Security y Reproducible Validation exitosos, CI y MQL5 Windows en curso. Reconsultar los heads y checks exactos antes de cualquier merge.

La descripción de #243 reporta inspección del artefacto 16129897479 de cuatro orígenes y resultado adversarial de cuatro casos en #239; esta revisión documental no descargó ni reprodujo ese artefacto. El ensayo de 100 sigue NOT_PROVIDED en el material consultado. Ninguna observación sintética acredita predicción, P&L, disponibilidad de captura real o autorización.

### Cola de cierre 14.3 (vigente para este corte)

| Orden | Tarea y criterio de aceptación | Estado / dependencia |
|---|---|---|
| 1 | Revisar #242 y #243 individualmente: exact-head CI, revisión independiente, compatibilidad de cambios compartidos en capabilities.json, y regresión sobre main integrado. | IN_REVIEW |
| 2 | Ejecutar manualmente el workflow Signed Campaign Scale Validation en modo 100 sobre main revisado. Retener SHA exacto, run/attempt, XML, perfil, ZIP y digest independiente; revisar fallos y límites sin ampliarlos automáticamente. | NOT_PROVIDED; requiere acción autorizada y revisión |
| 3 | Verificar artefacto con el contrato #243 cuando esté integrado; distinguir identidad y contenido del ZIP de autenticidad independiente de CI. Registrar repetición, denominador, casos negativos, RSS y disco muestreado, no extrapolar desde modo 4. | Pendiente de 1–2 |
| 4 | Reconciliar calendario firmado, slots observados, huecos, decisiones y fronteras económicas; conservar observaciones ausentes/censuradas y no inferir cobertura de mercado. | Parcialmente implementado; #242 pendiente |
| 5 | Ensayar integración económica V2 de 100 orígenes con la misma política y costes, sin modificar holdout; verificar baseline EA oficial por separado y paridad. | NOT_PROVIDED; no confundir con ensayo predictivo 100 |
| 6 | Revisar evidencia original local y prospectiva, suficiencia y preregistro; registrar veredicto por requisito G1/G2. | NOT_PROVIDED en esta revisión |
| 7 | Evaluar elegibilidad de 14.4 según dependencias del Plan Maestro; diseño offline preparatorio permitido sin atribuir aprobación G2 ni cambiar permisos. | Condicionado |

G1/G2 no acreditados empíricamente; G3–G5 no aprobados. No se alteran capturas, EA, presets, límites, credenciales, workflows, ni órdenes. Horizonte fijo 15.10.


## Actualización verificable — 8 de diciembre de 2026, Colombia

Corte de main [fb4eb67](https://github.com/VladPhil92/Golden-Trade-X/commit/fb4eb67ef6a3e2e967cf4627a4348ec0347b8aa6). #242–252 fusionados; #248 es únicamente diseño preparatorio de 14.4. La corrección de #247 consolidó la API canónica de #246 y dejó una regresión adicional, sin duplicar código productivo. #252 superó CI, Security, MQL5 Windows, Reproducible Validation y ensayo económico 4 en su head exacto `8b4031f`. Los checks del nuevo main deben consultarse por separado.

**Capacidad predictiva sintética, 100 orígenes (A2/A3):** [run 47987991986, intento 1](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47987991986), checkout `b79b4b98415f4934d94126a14ddc43093e913e03`. Finalizó con dos pruebas aprobadas en 5243.09 s, cuatro casos adversariales, 200 orígenes de entrenamiento y 100 observados/firmados/resueltos según las aserciones del test ejecutado. Repetición exacta y omisión de un compromiso verificadas por ese test. Digest del informe en log: `966382d356495c7fe6abf60440219ff78a029d75ff3d107c5f3e9628d0c6038c`. Perfil: 5243.933 s, RSS máximo del hijo 126632 KiB, pico muestreado lógico 89842061 bytes y asignado 92774400 bytes, 5192 muestras, cero errores de muestreo. Fixture final 76204936 bytes. No extrapolar a mercado real.

Se descargó el ZIP original [16140526634](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47987991986/artifacts/16140526634), 1082 bytes. SHA-256 calculado localmente y coincidente con metadata de GitHub: `847500403e78d3350ed9236b84a799a15a1479b61be16ec86847cf3a7734f7b7`. XML SHA-256 `a403df1508ee05efc628151458a057475f591a14aca9bebde563b4c75bea5a48`, 521 bytes. Comprobaciones estructurales independientes locales: inventario exacto de dos archivos, digest/longitud XML, checkout/run/intento/escala, dos casos directos correctos sin omisiones/fallos, salida y errores de muestreo cero. Artefacto anterior a #245: carece de propiedad de reconciliación, por lo que el digest de informe sigue ligado al log, no al XML. No se ejecutó el CLI del verificador ni se reconstruyó la campaña localmente. Retención hasta 7 de enero de 2027 UTC según metadata. Estado: evidencia de ejecución predictiva 100 disponible, revisión de aceptación separada pendiente.

**Economía V2 sintética:** [run 47992451899](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47992451899) del head #252: dos pruebas aprobadas en 238.85 s, cuatro orígenes, estado esperado ECONOMIC_CAMPAIGN_REVIEW_REQUIRED, un grupo faltante en caso negativo. Digest informe `133ac149d6a7ba0f89490575b3c68ef871591f66428ffa40e618da110653443a`; digest caso faltante `8f24936b7578c27e1ec8eab1cd530ddb84c6e6f815856f28c862c2ddcb31cda0`. No es un ensayo económico 100.

Cola vigente: (1) retener/verificar evidencia económica y ejecutar modo 100 sobre revisión integrada; (2) verificar economía V2 a escala con calendario durable firmado y baseline EA oficial por separado; (3) revisar evidencia original prospectiva y G1/G2; (4) evaluar elegibilidad para integrar 14.4. No modificar criterios ni permisos. G3–G5 y capital real no autorizados.


## Conciliación de Issues #227, #301 y #302 — 8 de diciembre de 2026 (Colombia)

Corte de main [178da12](https://github.com/VladPhil92/Golden-Trade-X/commit/178da121e81128c5ad499203ca1a6710b22a5104). Esta sección actualiza el estado de la evidencia y de los pendientes, no sustituye el Plan Maestro, no activa 14.2/14.3 ni acepta G1/G2. #303 integrado; post-merge Reproducible Validation, Security y MQL5 Windows superados, CI todavía en curso al corte. #304 CMI-02 permanece separado.

### #301 — Economía sintética 100: ejecución y pantalla estructural completadas

- [Run 48187045464, intento 1](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48187045464), checkout `eed4b13d9a511270640839677310cf6ee3b6ef98`, éxito; 2 pruebas aprobadas, 0 errores/fallos/omisiones, 4999.454 s de pytest. Aserciones: 100 orígenes elegibles sintéticos, 100 compromisos firmados, 100 grupos de cotizaciones conciliados bajo la misma política. Caso adversarial: 99 grupos conciliados, agregado suprimido, ECONOMIC_CAMPAIGN_REVIEW_REQUIRED.
- [ZIP original 16236440195](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48187045464/artifacts/16236440195), 1568 bytes, SHA-256 `debf6ef4ffb3c1d6d4516a114f737ffe1f1a3cafdb9e1e9b9792155533f33157`; JUnit XML 1758 bytes, SHA-256 `02a7c804938c23d515bae3efa506fbd9cb0d4a86bc0b0540a8196e623c1cf566`. Retención hasta 2027-01-08 00:52:34 UTC. Copia local y resultado JSON reidentificados por sus hashes durante esta revisión; preservar fuera de la retención de Actions.
- Verificador canónico ejecutado previamente con código blob `6f6864e81d64f4337d12ad48f2ba4957d8ec706a` en checkout 227ed61; modo económico 100 y reconciliación requerida, salida 0, RETAINED_ECONOMIC_100_MODE_SCREEN_PASS. SHA-256 de JSON `b2523f0c705ee7c171f9cafd77f095f71e746af113aea5c1c313031ee5dde008`. Registro: [#301](https://github.com/VladPhil92/Golden-Trade-X/issues/301#issuecomment-7536549738).
- Perfil: 4999.952 s, RSS máximo del hijo 157688 KiB (no árbol agregado), scratch lógico 90284428 bytes / asignado 93184000 bytes (picos muestreados), 4926 muestras, cero errores de muestreo. No es una medición de hardware local ni prueba de rentabilidad.
- Comparación GitHub desde el checkout económico hasta 178da12: 29 commits, 14 rutas modificadas (documentación y módulos/pruebas de memoria MTF, operador MTF y escenarios). No aparecen cambios directos a la prueba económica o su workflow en ese diff. La evolución de escenarios y memoria requiere revisión de compatibilidad; no trasladar automáticamente el PASS a main ni a un candidato futuro. No se repite la campaña ni se reconstruyen los informes económicos a partir de originales en este corte.

Sustituye exclusivamente el pendiente histórico de ejecutar/verificar el ensayo económico sintético de 100 en las colas anteriores. Pendientes: preservación durable bajo control del propietario, revisión independiente, economía prospectiva, baseline EA oficial, OOS y gates G1/G2 con datos reales. Sin autoridad operativa.

### #227 — Conciliación histórica de correcciones

#224, #225 y #226 fusionados en main (e4e52e8, 46179c2 y 6f34e7b). #224 y #226 tienen cuatro workflows exitosos en sus heads finales. #226 tiene cuatro workflows post-merge exitosos; #225 tiene una serie de cuatro exitosos y ejecuciones duplicadas canceladas; CI post-merge #224 cancelado. Los resúmenes Codex disponibles para #224 y #226 corresponden a heads anteriores, por lo que no se certifica su aprobación exacta retrospectiva. #225 tiene revisión del head exacto. Se mantiene abierto ese control de gobernanza. Los dos startup_failure históricos (47899897136 y 47899902835) siguen con cero jobs; causa no establecida. No convertir cancelaciones/fallos de arranque en éxitos. El endpoint de protección devuelve 403, rama main protected=false y listado de rulesets vacío; configuración administrativa diferida por el propietario, sin cambios. Los correctivos de publicación/aislamiento y reutilización de registro se conservan; no inferir mejoras de velocidad ni aprobación retrospectiva de reviews.

### #302 — Cierre de adquisición 14.1

#303 integrado como 178da12: en su PR exacto, cuatro workflows superados, 2496 pruebas aprobadas, 2 omitidas, cobertura 85.96%, ocho regresiones del auditor aprobadas, resumen Codex del head exacto sin hallazgos. El auditor offline de campaña terminal está disponible; no certifica captura local, recursos, procedencia, recuperación, exclusión entre colectores ni aceptación independiente. #299 y #300 ya se fusionaron; la existencia de código 14.2 no descongela la fase. Mantener 14.1 activa y solicitar al operador originales preservados, pin retenido antes de iniciar y confirmación de salida. No iniciar nueva adquisición, entrenamiento ni órdenes por inferencia.

Todos los estados históricos se preservan. Este corte es documentación de evidencia y no otra fase de implementación. No cambia código, criterios, workflows, políticas, secretos o permisos.
