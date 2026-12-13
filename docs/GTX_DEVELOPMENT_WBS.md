# GTX — Desglose unificado del trabajo (WBS) y protocolo de ejecución

## Seguimiento posterior al merge #330 — 12 diciembre 2026 (Colombia)

Main [177f06ed](https://github.com/VladPhil92/Golden-Trade-X/commit/177f06ed395a037c45a7b320277a086d842b609c) contiene #330. Los cuatro workflows push del commit integrado finalizaron success: [CI 49048728336](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49048728336), Security 49048728340, MQL5 Windows Verification 49048728287 y Reproducible Validation 49048728332. El log de CI registra 2751 pruebas aprobadas, 6 omitidas, 28 advertencias y 85.96% de cobertura configurada. Los tres archivos añadidos por #330 coinciden por SHA de blob con el candidato bc2c0793. Codex exact-head de #330 sin hallazgos; no hay revisión formal registrada y no se presume aceptación independiente retroactiva. Este seguimiento prevalece sobre los cortes históricos inferiores: #330 está integrado, no pendiente de merge. 14.1 / W02 / #302 sigue DEFERRED; se requiere evidencia empírica original Windows/MT5 DEMO read-only y dictamen independiente. #331 es el PR documental existente; cada nuevo head requiere sus propios checks y revisión. No se cambian criterios, gates, permisos ni horizonte 15.10.


## Prioridad al corte anterior — 12 de diciembre de 2026

Se sustituye la selección histórica de fase activa de la sección 1 por **14.1 / W02 / #302**, base 8ecec098. No iniciar 14.2-C/E ni nuevos paquetes dependientes. El único PR principal #330 tiene cinco workflows success, cinco escalas success y Codex exact-head sin hallazgos; falta aceptación independiente explícita solicitada. El siguiente trabajo elegible es cierre de revisión, verificación post-merge cuando proceda, documentación de benchmark y handoff de evidencia original bajo #302. No se modifica el esfuerzo estimado sin medición. El ensayo económico sintético 100 ya consta en #301; no repetir por defecto, revisar compatibilidad, retención y aceptación independiente antes de una nueva ejecución. Remitir a [estado vigente](GTX_IMPLEMENTATION_STATUS.md) para el orden y bloqueos. Los criterios, permisos, horizonte y protocolo WBS permanecen intactos.


CIV-C01/C05/C06 · fase propietaria 14.1–14.2 / 15.1 · corte de ingeniería [eed4b13](https://github.com/VladPhil92/Golden-Trade-X/commit/eed4b13d9a511270640839677310cf6ee3b6ef98) · 8 diciembre 2026.

Instrumento de programación propuesto por ingeniería tras la instrucción del propietario de continuar la siguiente fase lógica. No es un roadmap nuevo: [Plan Maestro](GTX_MASTER_ROADMAP.md) prevalece, horizonte 15.10 congelado. [CIV](GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md) conserva sus criterios y su condición de aprobación; [MTF](GTX_MULTI_TIMEFRAME_CONTRACT.md), [CMI](GTX_CONTINUOUS_MARKET_INTELLIGENCE.md) y [UI](GTX_DASHBOARD_DEVELOPMENT_PLAN.md) son especificaciones subordinadas. Este PR no autoriza órdenes, gastos, cambio de captura, entrenamiento/promoción automática ni relajación de gates. La aprobación de esta WBS no equivale a aceptación técnica/financiera.

## 1. Línea base observada y decisión de selección

- #281/#283: aislamiento de adquisición y conector MT5 integrados; falta prueba representativa del operador. #292: normalización causal nativa; #293: memoria limitada entre calendarios, reutilizando ledger. Ambos MERGED, no aceptación 14.2 ni prueba de disponibilidad histórica.
- #286/#287/#289: CMI observación RSS acotada, registro de fuentes y memoria de publicaciones; no servicio continuo acreditado.
- #291: diagnóstico de recursos nativos y contraste QML integrado; no aceptación UI-02.
- En main eed4b13: Reproducible Validation 48186037738, Security 48186037750 y MQL5 Windows 48186037567 success; CI 48186037536 en curso al corte. No había PR abierto al seleccionar. No inferir aceptación por merge.
- [Estado verificable](GTX_IMPLEMENTATION_STATUS.md) y [matriz de progreso](GTX_COMPONENT_PROGRESS.md) conservan cortes históricos; consultar datos actuales de GitHub antes de cada acción. G1/G2 no acreditados; G3–G5 no autorizados. Predictivo 100 sintético documentado, económico 100 no acreditado en material consultado.

**Una sola fase de implementación activa:** preparación offline 14.2, condicionada a revisión exact-head y a 14.1 para aceptación empírica. Esta WBS es tarea auxiliar transversal, no cierre de fase. Siguiente candidato técnico: 14.2-C, proyección de contexto as-of por las siete temporalidades desde originales retenidos y memoria canónica, con cutoff explícito, faltantes/conflictos/obsolescencia, límites y regresiones legacy. Antes de codificar comprobar si ya existe un consumidor equivalente, revisar compatibilidad con #293 y separar proyección de features/labels; prohibido derivar un snapshot pasado de una memoria posterior. No abrir otro PR principal si hay uno equivalente o sin resolver. Si falta evidencia 14.1, solo preparación offline independiente compatible.

## 2. Backlog único por paquetes de entrega

Horas de ingeniería/revisión orientativas, no medición histórica ni calendario garantizado. Son rangos de planificación propuestos (una capacidad agregada de 40 h/semana como escenario de referencia), no presupuesto aprobado. Cada fila contabiliza esfuerzo una vez; los identificadores CIV/CMI/UI son referencias de alcance, no unidades aditivas. Dependencias son mínimas para integración/aceptación; además rigen todas las del Plan Maestro. A = ingeniería asistida; O = operador Windows/MT5; R = revisor independiente; P = propietario. A ejecuta tareas elegibles, O realiza pruebas locales autorizadas, R verifica, P decide permisos.

| ID | Fase propietaria | Trabajo / referencias | Dependencia / estado al corte | Horas | Responsable primario | Resultado de cierre verificable |
|---|---|---|---|---:|---|---|
| W01 | 14.1–15.1 transversal | Inventario, gobernanza, contratos, documentación; CIV-C01–C06 | Preparación; revisión pendiente | 30–50 | A/R | Backlog trazable, no duplicados, revisión de dependencias y SHA; cambios sincronizados |
| W02 | 14.1 / 14.7 | Runtime MTF, continuidad y fuente nativa; CIV-I01–I03, CMI-01, D1/D3 | Código parcial integrado; prueba O pendiente | 30–60 | A/O/R | Plan/calendario/perfil fijados, originales, continuidad, restart, exclusión, recursos, sin huecos inventados |
| W03 | 14.2 | Memoria, as-of, causalidad, cohortes, etiquetas; CIV-I04, D4/D5 | #292/#293 integrados; preparación offline elegible; W02 para aceptación | 20–40 | A/R | Identidad, cutoff, contexto por marco, etiquetas maduras, splits purgados, conflictos y cobertura explícitos |
| W04 | 14.3 | Decisión/replay integrado MTF; CIV-I05–I06 | W03; economía 100 M15 independiente si elegible | 30–50 | A/R | Alternativas/abstención, política congelada, evidencia predictiva/económica, paridad EA y revisión G1/G2 |
| W05 | 14.1–14.3 / 15.3–15.7 | Fuentes externas, noticias, fundamentales, fusión; CMI-02–05, 06–08 en fases dependientes | #286/#287/#289 parciales; W02–W04 según integración | 60–100 | A/R/P | Fuentes autorizadas, procedencia, disponibilidad, eventos verificados, benchmark técnico/fundamental/fusión; programación y UI solo según fases |
| W06 | 14.4–14.6 | Guardián, gateway y reconciliación; CIV-I07–I09 | W04 + G2 y dependencias oficiales | 40–65 | A/R | Reservas, expiry, carreras, idempotencia, parciales, estado desconocido, parada fail-closed; no órdenes sin permiso |
| W07 | 14.7–14.8 | Resiliencia, ledger y contabilidad; CIV-I10–I11, D2 | W02/W06 | 20–35 | A/O/R | Reinicio, restauración y contabilidad reconciliada con costes, flujos y broker |
| W08 | 14.9–14.10 / 15.3–15.5 | Campaña forward, entrenamiento, validación estadística/económica y estrés; D6/D7, CMI-06/07 | W02–W07, G3 y autorización DEMO formal; investigación temprana solo offline | 40–80 | A/O/R/P | Política/candidato congelado, OOS y forward, costes netos, estrés, decisión por gate, sin selección del holdout |
| W09 | 15.7 | Command Center UI-01–11, CIV-I12, D8/CMI-08 | UI-02 parcial; preparación independiente; integración W03–W08/W10 | 50–90 | A/O/R | Doce vistas coherentes, benchmark Windows, accesibilidad, datos ausentes explícitos, sin bypass de permisos |
| W10 | 15.1–15.2 / 15.6 | Auditoría arquitectura/seguridad/estabilidad; CIV-E01–E10, CMI-07 | Auditoría temprana independiente; cierre según dependencias | 30–50 | A/R/O | Threat model, remediación, paridad, límites de recursos, ensayo sostenido y ausencia de críticos |
| W11 | 15.8–15.10 | Instalación, readiness y release; UI-12 | W08–W10 y gates/criterios completos | 20–40 | A/O/R/P | Build firmado/identificado según contrato, rollback, dossier y GO para revisión / NO-GO / DEFERRED |

Total: 370–660 h de ingeniería, sin sumar otra vez CMI/UI/CIV. W08 excluye tiempo pasivo de observación y espera de mercado. El intervalo forward 30–60 días del Plan Maestro es propuesta inicial, prolongable; los horizontes H4/D1 y suficiencia real pueden exigir más. Revisar semanalmente estimaciones restantes, capacidad y ruta crítica; no extrapolar horas desde número de PR.

## 3. Protocolo de ejecución y verificación

1. Consultar main SHA, PR, ramas pertinentes, checks/revisión exact-head, estado del operador y fase activa. No asumir que una automatización anterior terminó o que su PR se fusionó.
2. Priorizar defecto crítico reproducido; luego la tarea elegible más próxima de la ruta crítica. Una fase principal activa, un PR de implementación principal abierto; un correctivo o auxiliar documental acotado no cambia la fase. Si CI de base falla, corregir antes de ampliar el alcance. Si está en curso, no darlo por aprobado.
3. Antes de código: inventario de reutilización, contratos de productor/consumidor, dependencia explícita, presupuesto y casos negativos. No crear un subsistema paralelo si uno canónico puede ampliarse.
4. Implementar y documentar dentro de una rama fijada al SHA observado. Pruebas unitarias, integración, regresión, negativos y seguridad según el alcance. Distinguir pruebas definidas, ejecutadas y aprobadas; conservar run/artefactos/hashes.
5. Reconsultar duplicidad/base antes de publicar; PR único acotado. Si cambió base, revisar compatibilidad; si otro PR equivalente existe, no duplicar. No autoaprobar, no cambiar protecciones o workflows para obtener PASS. Merge solo con revisión independiente, checks exigibles y autorización conforme al Plan Maestro.
6. Tras merge comprobar árbol, SHA y checks post-merge; actualizar [estado](GTX_IMPLEMENTATION_STATUS.md) y [matriz](GTX_COMPONENT_PROGRESS.md) con fecha, fuente y limitaciones. En cada ciclo, si evidencia o permisos faltan, declarar bloqueo y no avanzar fase dependiente. No confundir implementación con despliegue local.
7. Registrar por tarea: WBS, fase, base/head/merge SHA, PR, archivos, dependencia, prueba/run, evidencia original/pin, estado implementación (PENDING/IN_REVIEW/MERGED/BLOCKED), validación según Plan Maestro, revisor, bloqueo, próxima acción y horas restantes. No usar un porcentaje global de preparación. Mantener diseño, implementación, integración y aceptación como dimensiones separadas, con numeradores y denominadores explícitos; no aumentar barras por número de commits.

## 4. Matriz de cierre (referencia, no duplicación de criterios)

| Paquete | CIV-V aplicable como mínimo | Gate / evidencia adicional |
|---|---|---|
| W01 | V01–03, V11 | Inventario/revisión sin certificar módulos |
| W02–W03 | V01–05, V10–11 | G1: evidencia original local y replay causal; siete marcos, sin backdating |
| W04–W05 | V01–08, V11 | G2: decisiones preregistradas, comparación política/costes, rechazo explícito, no órdenes |
| W06–W07 | V01–03, V09–11 | G3: autorización separada y preflight, reconciliación, parada |
| W08 | V04–10 | G4: OOS, forward formal, política congelada, revisión independiente |
| W09 | V01–03, V10–12 | UI-02 aprobado antes de UI-03 integrada; fuente de verdad por vista |
| W10 | V01–03, V09–12 | Seguridad, estabilidad y evidencia del candidato exacto |
| W11 | V10–12 y criterios previos | G5: ocho requisitos de Plan Maestro sección 9, dictamen documentado |

Ninguna fila sustituye requisitos específicos del Plan Maestro ni controles oficiales. No emitir PASS si falta evidencia, no modificar criterios tras evaluar holdout. En 15.10 detener expansión y documentar aceptación, rechazo o aplazamiento.

## 5. Handoffs que requieren al propietario/operador

- **Ahora:** no detener captura activa, no instalar, no arrancar segundo collector, no modificar EA ni AutoTrading. Si hay sesión concluida, preservar originales, manifest/digests y conteos; compartir solo evidencia autorizada sin credenciales ni datos de cuenta sensibles. No borrar locks ni adoptar automáticamente tripletas incompletas.
- **14.1 Windows:** antes de nuevo ensayo nativo, verificar ruta y versión de terminal DEMO, símbolo exacto, calendario/sesiones y offset observados, perfil/plan con pins y directorio dedicado. Reutilizar [interfaz operador](AGENT_NATIVE_MTF_OPERATOR.md) y [contrato campaña](AGENT_NATIVE_MTF_CAMPAIGN.md). Preflight offline primero; solo después de revisión y consentimiento específico ejecutar lectura acotada, con exclusión de otros colectores y trading externo deshabilitado. No inventar plan/calendario o pedir contraseñas.
- **14.3 economía sintética:** si no existe run 100 verificable, revisar [workflow](../.github/workflows/signed-campaign-economic-scale.yml) en main, ejecutar manualmente por Actions con scale=100 solo tras checks de base y autorización de uso de recursos. Retener run/attempt, SHA, XML y perfil; no modificar workflow, límites ni interpretarlo como rentabilidad. Antes de dispatch comprobar si existe otro run equivalente.
- **UI-02:** si el operador aporta resultados originales del benchmark Windows, revisarlos con el [protocolo](../dashboard/benchmark/README.md); no repetir pruebas sin necesidad ni interferir con captura. UI-03 puede prepararse offline, no aceptarse sin evidencia requerida.
- **Más adelante:** permiso separado para G3/forward DEMO, evaluación independiente y decisión del propietario; no dinero real.

No se solicita intervención local para crear esta WBS. Solo el propietario/operador controla Windows/MT5 y sus sesiones; la ingeniería puede avanzar preparación offline en tanto se resuelven estos bloqueos. Esta WBS no altera programación de la automatización existente.
