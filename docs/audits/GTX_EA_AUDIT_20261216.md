# Auditoría del EA GoldenTradeX — 16 diciembre 2026

Alcance: `MQL5/` (EA y módulos de ejecución/riesgo), pruebas Python y chequeos de CI ejecutables en Linux. Base: `f559c87`.

## Verificación realizada

| Comprobación | Resultado |
|---|---|
| `pytest tests/` (Python 3.12, `PYTHONPATH=scripts:.`) | 3 428 pasan, 6 omitidas, 0 fallan (+8 de `test_ml_pipeline`) |
| `ruff` (reglas críticas del CI), `security_scan`, `workflow_security_policy_check`, `dependency_lock_check`, `mql5_lint`, `validate_set` | Limpios |
| Compilación MetaEditor y pruebas `MQL5/Scripts/Tests` | **No ejecutadas** (requieren Windows/MT5; las cubre el job `mql5-windows`) |

Nota de entorno: con Python 3.13 fallan 23 pruebas porque el registro de capacidades exige 3.12 (`PYTHON_3_12_REQUIRED`). No es un defecto: usar 3.12, como el CI.

## Defectos corregidos

| ID | Severidad | Defecto | Corrección |
|---|---|---|---|
| CEP-01-A | P0 | Lote y RR se calculaban con un SL que `OrderManager` movía después al aplicar `stops_level`; el riesgo real podía duplicar el presupuesto. | `PrepareExecutableStops()` antes de RR/lote; `OpenPosition` rechaza si SL/TP cambian tras dimensionar. |
| CEP-01-B | P0 | Cap de riesgo de cartera con lectura/escritura no atómica entre instancias: admitía más riesgo que el cap y perdía actualizaciones. | Reserva compare-and-set (`GlobalVariableSetOnCondition`) antes del envío; commit/cancelación según el resultado; conserva la reserva si el resultado es incierto. |
| CEP-01-C | P0 | Si `OrderCalcMargin` fallaba o devolvía ≤0/NaN se omitía el guard y se devolvía volumen positivo. | `MarginGuardAllows()`: margen no verificable ⇒ volumen 0. |
| N-1 | Alta | `UpdateWeek` ponía a 0 las pérdidas consecutivas al restaurar la misma semana: reiniciar el EA eludía el límite. | Se conserva el contador; solo se reinicia (y persiste) al cambiar de semana. |
| N-2 | Alta | `ModifyPosition` podía aflojar un SL al empujarlo a `stops_level` (break-even/trailing). | Rechaza cualquier SL más lejano o ausente respecto al vigente. |
| N-3 | Media | Offset servidor-UTC con `TimeCurrent()`: erróneo con el mercado cerrado (afecta ventanas de noticias). | `TimeTradeServer()` con respaldo a `TimeCurrent()`. |
| N-4 | Media | `OnInit` aceptaba DD diario ≤0, `InpMaxPositions` <1, reintentos negativos y períodos <1. | Validación fail-closed. |

Además se registra una advertencia si el riesgo confirmado tras el relleno supera el planificado en más de 10 % (slippage).

## Riesgos abiertos (no corregidos; decisión del propietario)

1. **Desviación fija de 20 puntos** (`trade.SetDeviationInPoints(20)`). En BTCUSD (punto 0,01) equivale a ~0,20 USD: probable rechazo sistemático por requote. Convertirla en input exige actualizar `validate_set.py`, presets, snapshot de investigación y hashes de campaña, por lo que no se hizo sin aprobación.
2. **Calendario de noticias**: política por defecto `NEWS_CALENDAR_WARN`; fuera de 2025–2027 el filtro solo avisa. Para pruebas reales usar `NEWS_CALENDAR_FAIL_CLOSED`.
3. **`InpMinInitialRR=0`** (desactivado) con SL estructural potencialmente lejano y TP fijo de 3 ATR: el RR inicial puede ser <1. Fijar un mínimo antes de DEMO.
4. **DD diario/semanal** se mide contra la equity del primer arranque del periodo, no contra la del cierre previo, y no descuenta depósitos/retiros.
5. **Kill switch persistente** en variable global: no hay comando de reinicio; se limpia manualmente (`GTX_<login>_<magic>_KillSwitch`).
6. `ReconcilePortfolioRisk()` al iniciar una instancia puede borrar una reserva en vuelo de otra instancia (ventana de segundos).
7. Los tres presets de `config/research/*Shadow*.set` omiten inputs del EA principal; son del EA Shadow, pero `validate_set.py` los marcaría si se aplicara al EA principal.

## Siguiente paso recomendado

Ejecutar el workflow `mql5-windows` sobre este cambio (compila y corre los 19 scripts de prueba) antes de cualquier sesión DEMO. Hasta entonces los cambios MQL5 están revisados estáticamente, no compilados.
