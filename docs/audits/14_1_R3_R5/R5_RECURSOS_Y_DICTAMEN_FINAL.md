# R5 — Recursos por ventana completa y dictamen final de 14.1 (plantilla)

Estado: BORRADOR. Solo se emite tras R2–R4 con autorizaciones. No es aceptación independiente ni G1–G5.

## 0. Precondiciones
1. Por cada sesión: diario del monitor completo (90 muestras), cadena de hashes íntegra y `monitor-trace.json` sellado (requiere el monitor con CEP-04R.6 y una corrida real sin alertas).
2. Límites preregistrados: CPU 85 %, RAM libre 1,5 GiB, disco libre 5 GiB, muestra ≤ 10 s.
3. Pins verificados de ambos planes, perfil, calendario y ZIPs.

## 1. Verificación de recursos por sesión (checklist)
| Punto | Evidencia | Resultado |
|---|---|---|
| Cobertura | Primera/última muestra cubren toda la ventana (plan T − margen hasta parada) | |
| Nº de muestras y hashes | 90 / cadena íntegra / traza sellada | |
| Alertas | 0; muestras `null`: 0 tras reintentos | |
| Máximos/mínimos | CPU máx., RAM libre mín., disco libre mín. | |
| Procesos | Inventario antes/después, hijos/worker salidos | |
Si el criterio pide medición específica del colector, preparar medición separada y revisada (no se improvisa aquí).
Si la traza no se selló: DEFERRED para ese criterio; no se agregan porcentajes para aprobar gates.

## 2. Reproducción independiente en el tiempo
Segunda sesión, otra fecha UTC, copia preservada, herramientas canónicas (ver PLANTILLA_U3_COMANDOS.md en el proyecto y R3). Registrar discrepancias.

## 3. Matriz de criterios (rellenar uno por uno)
| Criterio §2 del protocolo | Prueba | Estado (VERIFIED_SCOPE / DEFERRED / FAILED) | Limitación |
|---|---|---|---|
| R0 preregistro | | | |
| R1 | | | |
| R2 parada visible y fail-closed | | | |
| R3 recuperación (inspección) | | | |
| R4 continuidad | | | |
| R5 recursos | | | |

## 4. Dictamen final (texto base para #302; lo decide y firma Pablo)
> Dictamen 14.1 (modalidad unipersonal). Propietario = operador = revisor; sin independencia humana. SHA de software: <sha>. Fecha UTC: <fecha>.
> Alcance: DEMO solo lectura, BTCUSD, ventanas <...>. Evidencia: <ZIPs y SHA-256>.
> Resultado: **ELEGIR UNO**: SOLO_VERIFIED_SCOPE (todos los criterios técnicos satisfechos en el alcance) / DEFERRED / FAILED.
> Limitaciones: <lista>. No es aceptación independiente, no acredita G1–G5, no autoriza órdenes, entrenamiento ni DEMO transaccional.
> Pasar a 14.2 requiere decisión escrita del propietario en #302 tras SOLO_VERIFIED_SCOPE.
