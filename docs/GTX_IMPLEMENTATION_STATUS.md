# GTX — Estado verificable de implementación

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
