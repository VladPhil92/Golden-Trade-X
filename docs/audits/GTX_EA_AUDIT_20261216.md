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

## Riesgos de la primera pasada: estado

| # | Riesgo | Estado |
|---|---|---|
| 1 | Desviación fija de 20 puntos (BTCUSD probablemente rechazado por requote) | **Resuelto en código**: input `InpMaxSlippagePoints` (default 20, sin cambio de comportamiento), registrado en la huella de investigación, `validate_set.py` y los 4 presets. El inicio imprime la desviación en precio y bps. **Pendiente del operador**: calibrar el valor por activo contra `SYMBOL_POINT` del bróker en DEMO. |
| 2 | Política de noticias solo avisa fuera del calendario aprobado | **Parcial**: default del EA = `FAIL_CLOSED`; presets `config/demo/*` con `InpNewsCalendarPolicy=1`. Los presets congelados de investigación no se tocaron. **Corrección (2026-12-16):** el calendario aprobado (`GTX-ECONOMIC-CALENDAR-2021-2025-V1`) cubre solo 2021-01-01..2025-12-31, no 2025–2027 como decía la versión anterior de esta fila. Con `FAIL_CLOSED`, 2026 bloquea todas las entradas; con `WARN`, 2026 queda sin filtro de noticias. Requiere un calendario aprobado que cubra 2026 (ver `docs/audits/CALENDAR_2026_OWNER_STEPS.md`). |
| 3 | `InpMinInitialRR=0` | **Mitigado**: presets `config/demo/*` con piso 1.2 (conservador, no optimizado). Default del EA sin cambio para preservar la línea base. |
| 4 | DD diario/semanal medido contra la equity del primer arranque | **Documentado, sin cambio de código**: reconstruir la base desde el historial altera la semántica de campañas y backtests. Mitigación operativa: iniciar el EA antes de la sesión y no migrar de terminal a mitad de día. Retiros/depósitos intradía pueden provocar bloqueo (dirección segura) o dejar holgura (depósito). |
| 5 | Kill switch sin reinicio | **Resuelto**: `GtxResetKillSwitch()` (confirmación explícita, rechaza con posiciones abiertas) y script `GoldenTradeX_ResetKillSwitch.mq5`. Cubierto por `TestRiskManager`. El script no lo compila el CI (solo `Tests/`); su lógica sí. |
| 6 | `ReconcilePortfolioRisk()` borraba la reserva en vuelo de otra instancia | **Resuelto**: las reservas en vuelo son claves visibles; se cuentan las ajenas y se descarta la propia al reiniciar. También se repone el riesgo de posiciones propias abiertas sin clave. |
| 7 | Presets Shadow sin inputs del EA principal | **Sin cambio**: pertenecen al EA Shadow; no se validan contra el EA principal. |

## Defecto adicional hallado al abordar los riesgos

| ID | Severidad | Defecto | Corrección |
|---|---|---|---|
| N-5 | Alta | `forward_demo_planner.SNAPSHOT_FIELDS` esperaba 64 campos y el EA registra 69 (faltaban `InpSignalClosedBarOnly`, los tres `InpAdaptive*`/`InpUseAdaptiveAnalysisFilter` e `InpMaxSpreadBps`): el hash de configuración esperado nunca coincidía con el de una sesión real. | Lista alineada con el EA (70 con el nuevo input) y test de deriva `tests/test_runtime_snapshot_contract.py` que compara campos, orden y tipos contra el código fuente del EA. |

## Presets `config/demo/`

`GoldenTradeX_GOLD_DEMO.set` (magic 940260) y `GoldenTradeX_BTCUSD_DEMO.set` (magic 940261) derivan de los presets base con noticias `FAIL_CLOSED` y RR mínimo 1.2. **No levantan ninguna compuerta de gobernanza**: DEMO sigue sujeta a OOS, robustez y autorización del propietario; `InpAllowRealTrading` permanece en `false`.

## Siguiente paso recomendado

Ejecutar el workflow `mql5-windows` sobre este cambio (compila y corre los 19 scripts de prueba) antes de cualquier sesión DEMO. Hasta entonces los cambios MQL5 están revisados estáticamente, no compilados.
