# Plan R0 — ensayo R2 nuevo (borrador para firma, viernes 18-dic-2026)

Estado: **DEFERRED / BORRADOR**. No es autorización, ni script de lanzamiento, ni preregistro cerrado.
Lo cierra el propietario cuando fija los pins (ver "Pins pendientes"). Solo DEMO, solo lectura, BTCUSD.
Complementa la [ficha R0](GTX_R0_PREREGISTRO_FICHA_20261216.md), el
[traspaso CEP-03](../GTX_CEP03_R0_HANDOFF.md) y la [revisión CEP-04Q](../GTX_CEP04Q_R1_EVIDENCE_REVIEW.md).
Referencia: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302). La autorización de R2 **no** está
en este documento: la firma el propietario en #302 después de R0 y R1.

## 1. Identificación del plan

| Campo | Valor propuesto |
|---|---|
| ID del plan | `R2-BTCUSD-20261218-A` (propuesto; el SHA-256 real lo fija el CLI de autoría) |
| Instrumento / servidor | BTCUSD, XM DEMO (terminal dedicado), siete temporalidades |
| Inicio T (primera posición) | 2026-12-18 15:00:10 UTC (10:00:10 Colombia), Unix `1797606010` (resto 10 mod 60: cumple) |
| Ventana | 6 slots de 60 s: 15:00:10 → 15:06:10 UTC (Unix `1797606370`) |
| Presupuesto | Máximo 6 minutos de ventana, 2 observaciones completas que bastan para el objetivo |
| Offset de servidor | +7200 s (a reconfirmar el día del ensayo; no inferir de la zona de Windows) |
| Alternativa | Lunes 21-dic-2026 15:00:10 UTC (Unix `1797865210`); mismo plan, otro ID |

El ensayo se mueve de fecha solo antes de fijar los pins; después de fijarlos, un cambio de ventana exige plan nuevo.

## 2. Punto de intervención (preregistrado)

Actualizado tras el ensayo fallido del 17-dic (causa: el CLI no tenía parada automática; ver
[CEP-04R.4](../GTX_CEP04R4_CLI_STOPS.md)). El CLI oficial se lanza **con las tres paradas juntas**:

`--max-observations 2 --stop-deadline-utc 1797606370 --monitor-journal <ruta del diario del monitor>`

- Se detiene solo tras dos observaciones completas (15:00:10 y 15:01:10) o antes por plazo (15:06:10) o por alerta de recursos.
- Salida 3 = parada controlada; 130 = interrupción manual; 2 = rechazo. Ninguna autoriza reintento ni liberar el marcador.
- Las paradas actúan entre slots; una captura dura cerca de 1 s. Ctrl+C manual queda solo como respaldo.
- Si a T+120 s el proceso no terminó, se conserva todo y se declara DEFERRED, sin reintento. No cortar internet, no matar MT5 ni Windows.

## 3. Política de recursos (la ya registrada en #302)

CPU hasta 85 %, RAM disponible al menos 1,5 GiB, disco disponible al menos 5 GiB, muestras cada 5 s, monitor solicitado a
T − 80 s. Un fallo de política o un hueco de muestreo = DEFERRED. El 16-dic se agotaron seis posiciones y faltó el informe
consolidado: esta vez el monitor debe cerrar su informe antes de revisar nada.

## 4. Línea de tiempo del viernes (UTC; Colombia = UTC − 5)

| Hora UTC | Colombia | Paso |
|---|---|---|
| ≤ 12:00 | ≤ 07:00 | Clon limpio al SHA exacto de main + 4 workflows exitosos; calendario de sesiones y perfil nuevos; pins |
| ≤ 13:00 | ≤ 08:00 | Autoría del plan, preflight, pin del plan; R0 (1.º informe) |
| ≤ 13:30 | ≤ 08:30 | R0 (2.º informe, hora posterior); baseline CPU/RAM/disco; inventario de procesos; terminal DEMO dedicado |
| ≤ 14:15 | ≤ 09:15 | R1 (4 casos), contexto JSON, revisión offline CEP-04Q |
| ≤ 14:30 | ≤ 09:30 | Pablo firma la autorización R2 en #302 (solo si R0 y R1 quedaron bien) |
| 14:58:50 | 09:58:50 | T − 80 s: se solicita el monitor |
| 15:00:10 | 10:00:10 | T: primera observación |

Si cualquier paso se retrasa más allá de T − 80 s, el plan expira: no se reutiliza, se redacta otro con ventana nueva.

## 5. Declaración de independencia limitada

Propietario = operador = revisor (SOLO_OPERATOR). No se atribuye independencia humana. Los informes R0 reproducen
estructura, no acreditan reloj externo, origen de los datos, exclusividad ni custodia.

## 6. Pins pendientes (se llenan el viernes, no hoy)

| Elemento | Valor | UTC |
|---|---|---|
| SHA exacto de main | _pendiente_ | |
| Perfil de siete frames (SHA-256) | _pendiente_ (el pin de 15-dic `416d9b3b…` está atado al calendario vencido) | |
| Calendario de sesiones BTCUSD (SHA-256) | _pendiente_ (el de 15-dic `8c5fa394…` venció 16-dic 22:00 UTC) | |
| Plan (SHA-256) | _pendiente_ | |
| Informe R0 original (SHA-256) | _pendiente_ | |
| Contexto R1 (SHA-256) | _pendiente_ | |

## 7. Fuera de alcance

Autorización de R2, ejecución de R2–R5, cambios en EA/presets/runtime/workflows, liberación o archivo de marcadores,
adquisición, entrenamiento, órdenes, cierre de #302. Algo Trading permanece apagado.
