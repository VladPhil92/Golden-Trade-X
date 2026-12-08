# GTX — Estado verificable de implementación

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
