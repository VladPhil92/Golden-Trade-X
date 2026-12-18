# R4 — Propuesta de rediseño o reconciliación con la parada tras 2 observaciones (BORRADOR)

Estado: **PROPUESTA / SOLO DOCUMENTO**. No cambia código, protocolo vigente, plantillas, presets ni runtime.
14.1 sigue DEFERRED. No autoriza ningún ensayo, adquisición, archivo de marcador ni orden. Nada aquí se ha ejecutado contra un expediente real.

## 1. Qué pasó (hechos verificados en el repo, main 33be82b)

R4 quedó DEFERRED el 18-dic con las ventanas B y C por tres motivos independientes:

| # | Motivo | Dónde nace |
|---|---|---|
| 1 | Hueco de 23 040 s (384 slots) entre B y C: no adyacentes | `compare_plan_windows` informa `planned_windows_adjacent=false` |
| 2 | El plan de C se declaró después del inicio de B | `both_declared_before_first_start=false` |
| 3 | `compare_campaign_evidence` rechazó los cortes: `terminal campaign cutoffs required in order` | `scripts/agent_native_mtf_campaign.py:366-370` exige `corte1 >= fin_ventana1`, `corte2 >= fin_ventana2` y `corte2 >= corte1` |

Los motivos 1 y 2 son de planificación (se arreglan declarando el par antes). El motivo 3 es el conflicto de diseño:

- R2 corre con `--max-observations 2` (el valor se fija en exactamente 2, `agent_native_mtf_runtime.py:_observation_limit`) y para tras retener la 2.ª observación (`ObservationLimitReached`, salida 3).
- El único reloj que deja el runtime es `clock.json` (`observed_at_utc`, marca de la última lectura). Al parar tras 2 slots ese valor queda **antes** del fin de una ventana de más de 2 slots (las ventanas B y C tenían un plazo duro de 360 s).
- `compare_campaign_evidence` pide un corte terminal **posterior al fin de la ventana planificada**. Un corte sacado de `clock.json` en una parada temprana nunca cumple eso. Para no fabricar nada, el 18-dic no se inventó ningún corte (correcto).

Dato útil: el test existente (`tests/test_agent_native_mtf_campaign.py`, `pair_fixture`) ya prueba el caso feliz con **ventanas de 1 slot, adyacentes, con cortes iguales al fin de cada ventana**. Es decir, el código ya soporta ventanas cortas; lo que no encaja es una ventana más larga que las observaciones que se retienen.

## 2. Opciones

### Opción A — Ventanas del tamaño de la parada (sin cambiar código) — RECOMENDADA
Redefinir R4 empírico así:
1. Cada ventana del par tiene `slot_count = 2` (igual al límite de observaciones). Ya no hay slots «no ejecutados por diseño».
2. Un solo preregistro del par: **ambos planes declarados y con pins retenidos antes del primer inicio**, y una sola autorización escrita en #302 que nombra los dos.
3. Separación entre ventanas: o adyacentes (hueco 0) o con **descanso declarado de antemano** (por ejemplo 10 min = 10 slots) y escrito en el preregistro. El protocolo ya contempla «intervalos de descanso explícitos»; `compare_plan_windows` ya informa el hueco exacto y solo rechaza solapes. Recomiendo descanso declarado de 10 min: da tiempo a que el primer operador salga, a que el monitor termine y a que la CPU se asiente (el 18-dic hubo un pico de CPU al arrancar C). Adyacencia estricta con 2 slots dejaría ~55 s de margen, demasiado justo.
4. Cortes para el conciliador: «corte de revisión» = el instante UTC en que el revisor cierra la evidencia, siempre ≥ fin de la ventana (y el 2.º ≥ 1.º). Se declara como tal y se retiene (hora y pin). **No** se presenta como lectura del runtime. Como los artefactos originales ya están fijados por SHA, un corte posterior no cambia qué evidencia hay; solo declara «hasta aquí miré».
5. Se mantienen intactos: el resultado permitido (SOLO_REVIEW_READY o DEFERRED/FAILED), la cuarentena de conflictos, la separación de cadenas y que la salida del worker y la continuidad del runtime siguen sin verificarse.

Pros: cero cambios de código; usa la ruta oficial y las dos funciones tal como están; las 3 causas del DEFERRED quedan resueltas por diseño. Contras: requiere una enmienda de texto a la fila R4 del protocolo (§2) y a `R4_DOS_SESIONES.md`; el «corte» deja de ser una marca del runtime y pasa a ser una declaración del revisor (se acepta porque ya no hay slots faltantes que ocultar).

### Opción B — Cambiar el código: aceptar «parada temprana declarada»
Añadir a `compare_campaign_evidence` un modo opcional (`early_stop=True`) que acepte cortes anteriores al fin de ventana y marque los slots posteriores como `NOT_RUN_BY_DECLARED_STOP` en vez de `MISSING_EVIDENCE`.
Pros: refleja la realidad del runtime sin reinterpretar cortes. Contras: toca código vigente de reconciliación (superficie de auditoría, tests nuevos, revisión), introduce un estado nuevo que otras piezas deben entender, y relaja justo la defensa contra huecos encubiertos. Solo lo recomendaría si más adelante se quiere ventanas largas con parada temprana.

### Opción C — Ventanas completas, sin `--max-observations`
Correr cada ventana de 60 slots (o más) hasta el final, como en el piloto original. Pros: el código actual encaja. Contras: contradice la política de R2 que se acaba de acreditar (parada controlada tras 2), amplía mucho el tiempo de exposición y los recursos, y exige reabrir el diseño de seguridad. No recomendada.

### Opción D — Dejar R4 DEFERRED
Cerrar 14.1 con R4 diferido y declarar la limitación. Es válido y honesto, pero deja 14.1 sin dictamen empírico de continuidad. Es el plan B si no se quiere enmendar el protocolo.

## 3. Recomendación
**Opción A**, en dos pasos y sin ejecutar nada todavía:

1. Aprobar (o rechazar) por escrito en #302 la enmienda de texto: R4 = par de ventanas de 2 slots, ambos planes declarados antes del primer inicio, descanso declarado (10 min), cortes de revisión declarados. Con eso se hace un PR pequeño que actualiza §2 R4 del protocolo y `R4_DOS_SESIONES.md`.
2. Antes de cualquier ensayo, prueba offline (solo archivos, sin MT5): un test sintético con `slot_count=2`, descanso de 10 slots y cortes de revisión, para confirmar que `compare_plan_windows` y `compare_campaign_evidence` dan `CAMPAIGN_PAIR_REVIEW_REQUIRED` sin cambios de código. Ese test no existe aún (hoy solo hay ventanas de 1 slot); lo propondría en otro PR.

Después, y solo con plan nuevo, R0/R1 vigentes y autorización de Pablo en #302 para el par (marcador activo sin archivar: hace falta un U4 nuevo antes de otro ensayo), se puede planificar el par real. El calendario de sesiones BTC vigente sigue siendo un requisito (R4 §0.1).

## 4. Qué NO resuelve
- No prueba salida del worker ni continuidad del runtime ni origen/autenticación de fuente.
- No reemplaza a R5 (recursos y dictamen final).
- No convierte ninguna ventana ya ejecutada (B, C) en un par válido: B y C siguen DEFERRED.
- No hay independencia humana (propietario = operador = revisor), igual que en el resto de 14.1.

## 5. Decisión que se pide a Pablo
Elegir A, B, C o D. Si elige A, basta una línea en #302 («apruebo la enmienda R4 opción A») para que se prepare el PR de texto del paso 1.
