# Calendario económico 2026 — pasos del propietario

Estado a 2026-12-16: el calendario aprobado `GTX-ECONOMIC-CALENDAR-2021-2025-V1`
cubre 2021-01-01..2025-12-31. Fuera de ese rango:

- `NEWS_CALENDAR_FAIL_CLOSED` (default del EA y de `config/demo/*`) bloquea todas las entradas.
- `NEWS_CALENDAR_WARN` solo avisa y no aplica ningún filtro de noticias.

## Qué se pudo verificar sin el propietario

- La página de la Reserva Federal (`fomccalendars.htm`) es accesible desde el entorno
  de Claude Code y el parser del repositorio extrae **8 reuniones FOMC de 2026**
  (2026-01-28, 03-18, 04-29, 06-17, 07-29, 09-16, 10-28, 12-09).
- BLS (`www.bls.gov/schedule/2026/`) devuelve **HTTP 403** a clientes automatizados
  desde este entorno, igual que desde los runners de GitHub, como documenta
  `scripts/capture_official_calendar_sources.py`. No se eludió el bloqueo y no se
  inventó ninguna fecha NFP/CPI/PCE de 2026.

Por eso el calendario 2026 **no se generó aquí**. Los snapshots BLS deben capturarse
desde una estación de trabajo con acceso directo.

## Pasos (estación del propietario)

1. Capturar fuentes oficiales 2026 (inmutables, con hash):

   ```powershell
   python scripts/capture_official_calendar_sources.py --start-year 2026 --end-year 2026 --output-dir <dir-nuevo>
   ```

   o, para la ventana completa 2021–2026, `scripts/capture-official-calendar.ps1 -EndYear 2026`.
2. Materializar en modo snapshot verificado (verifica el manifiesto capturado y genera la auditoría que exige el paso 3) con `scripts/materialize_verified_official_calendar.py`
   (`--start-year`, `--end-year`, `--source-dir`, `--output`, `--audit-output`) y revisar la auditoría.
3. Aprobación y congelación: la decide el propietario. Usar el flujo existente
   (`freeze-economic-calendar-approval.yml` / `scripts/freeze_approved_economic_calendar.py`).
4. Criterio de diseño pendiente: el calendario V1 está ligado a la ventana congelada
   de las campañas GTX-WF-V1 `[2021-01-01, 2026-01-01)`. Extender a 2026 debe hacerse
   como una versión nueva (V2) con ID propio, sin mutar V1, y regenerar
   `EconomicCalendarData.mqh` y las pruebas que fijan el rango (`TestNewsFilter.mq5`
   comprueba explícitamente que 2026 está fuera del contrato V1).
5. Hasta entonces, no adjuntar el EA a una cuenta DEMO con política `FAIL_CLOSED` esperando
   operar en 2026: no abrirá posiciones.

## Estado del cableado al EA (cobertura dual)

- `NewsFilter.mqh` carga `EconomicCalendarData.mqh` (V1, 2021–2025, prefijo `GTX_`) y
  `EconomicCalendarData2026.mqh` (candidato 2026, prefijo `GTX2_`), generado desde
  `config/economic_calendar.2026.json` con `--mql5-prefix GTX2`.
- Mientras `GTX2_ECONOMIC_CALENDAR_APPROVED=false`, 2026 sigue fuera de cobertura y se aplica la
  política (`FAIL_CLOSED` bloquea, `WARN` avisa): el comportamiento del EA no cambia.
- Aprobación (decisión del propietario): poner `"approved": true` en `config/economic_calendar.2026.json`,
  regenerar el include (`python scripts/economic_calendar_contract.py --contract config/economic_calendar.2026.json --mql5-prefix GTX2 --generate-mql5 MQL5/Include/GoldenTradeX/EconomicCalendarData2026.mqh`)
  y mergear. Las pruebas de `TestNewsFilter.mq5` para 2026 se activan solas con la aprobación.
- Pendiente: el flujo `freeze-economic-calendar-approval.yml` hoy solo congela V1; el congelado formal del calendario 2026 debe añadirse aparte.
