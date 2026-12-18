# Plan R0 — repetición del ensayo R2 con monitor corregido (viernes 18-dic-2026, ventana B)

Estado: **DEFERRED / BORRADOR**. No es autorización ni preregistro cerrado; lo cierra el propietario al fijar los pins.
Solo DEMO, solo lectura, BTCUSD. Sustituye al borrador de las 15:00:10 UTC (inviable: U3 y U4 siguen pendientes).
Referencia: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302), [CEP-04R.4](../GTX_CEP04R4_CLI_STOPS.md), [CEP-04R.6](../GTX_CEP04R6_CPU_SAMPLE_RETRY.md).

## 1. Identificación

| Campo | Valor propuesto |
|---|---|
| Inicio T | 2026-12-18 16:30:10 UTC (11:30:10 Colombia), Unix `1797611410` (resto 10 mod 60: cumple) |
| Plazo duro | `1797611770` (16:36:10 UTC) |
| Ventana | 6 slots de 60 s |
| Calendario/perfil | Los de anoche cubren hasta 19-dic 22:00 UTC (`coverage_end_utc=1797717600`); se reutilizan solo si el CLI de autoría los valida el día del ensayo. Si no, `prep_calendar_perfil.py`. |
| Alternativa | Si algo se retrasa más allá de T − 80 s: plan nuevo con T + 1 h (17:30:10 UTC, `1797615010`). |

## 2. Cambios frente al ensayo de anoche

1. Monitor con CEP-04R.6 (reintento de CPU): se espera traza sellada de 90 muestras. Una alerta real o un hueco sigue siendo DEFERRED.
2. Transcript de la sesión de PowerShell (`Start-Transcript`) durante todo el lanzamiento.
3. Inventario de procesos (`Get-CimInstance Win32_Process`: PID, PPID, línea de comando) **antes** y **después** de la parada, para confirmar salida del worker/hijo (punto 6 del dictamen).
4. Paradas del CLI idénticas: `--max-observations 2 --stop-deadline-utc 1797611770 --monitor-journal <diario>`.

## 3. Orden (hora Colombia, T = 11:30:10)

| Hora | Paso |
|---|---|
| ahora | U3: reproducir verificación del ZIP de anoche |
| tras U3 | Pablo publica U4 en #302; archivo supervisado del marcador de anoche |
| ≤ 09:30 | Clon limpio a main (c8e62d2 o posterior), 4 workflows OK; autoría del plan y pins |
| ≤ 10:00 | R0 (1.er informe); ≤ 10:30 R0 (2.º) |
| ≤ 11:00 | R1 (4 casos) y revisión CEP-04Q; Pablo firma autorización R2 en #302 |
| 11:28:50 | T − 80 s: monitor |
| 11:30:10 | T |
| T + 6 min | Parada, transcript, procesos después, ZIP |

## 4. Pins (se llenan el día del ensayo)
SHA de main, perfil, calendario, plan, informe R0, contexto R1: _pendientes_.

## 5. Fuera de alcance
Autorización de R2 (la firma Pablo), R3–R5, cambios a EA/presets/runtime, órdenes, entrenamiento, adquisición. Algo Trading apagado.
