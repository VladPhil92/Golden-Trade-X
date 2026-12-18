# R4 — Propuesta: cambiar la regla del verificador para aceptar la parada tras 2 observaciones (BORRADOR)

Estado: **PROPUESTA / SOLO DOCUMENTO**. No cambia código, protocolo vigente, plantillas ni runtime. 14.1 sigue DEFERRED.
No autoriza ensayos, adquisición, archivo de marcador ni órdenes. Nada aquí se ejecutó contra un expediente real.

Alcance: solo la opción «cambiar la regla del verificador». El diseño alternativo (dos planes de 2 slots con descanso declarado, sin tocar el verificador) se trata en el hilo «Avanzar 14.1: repetir R2 y cerrar R3-R5» y no se repite aquí.

## 1. Problema (verificado en main 33be82b)
`compare_campaign_evidence` (`scripts/agent_native_mtf_campaign.py:366-370`) rechaza con `terminal campaign cutoffs required in order` si `corte1 < fin_ventana1`, `corte2 < fin_ventana2` o `corte2 < corte1`.
R2 usa `--max-observations 2` (fijo en 2) y para tras la 2.ª observación; el único reloj del runtime (`clock.json`, `observed_at_utc`) queda antes del fin de una ventana de más de 2 slots. Resultado: un par con parada temprana nunca pasa el verificador, y no se debe fabricar un corte.

## 2. Cambio propuesto (opt-in, el comportamiento actual no cambia)
Nuevo parámetro opcional `declared_stops` en `compare_campaign_evidence` (por defecto `None` = reglas actuales, idénticas byte a byte).

Cuando se da, para cada campaña se aporta un registro retenido: `{stop_reason: "OPERATOR_OBSERVATION_LIMIT", observations: 2, stop_utc: <clock.json observed_at_utc>}`.
Reglas nuevas, todas fail-closed:
1. `stop_utc` ≥ `declared_at_utc` del plan y `stop_utc` < fin de ventana (si no, se usa la regla actual).
2. Debe haber exactamente 2 artefactos retenidos (completos o parciales), en los slots ≤ slot de `stop_utc`; cualquier otro conteo → error.
3. El corte efectivo de cada campaña pasa a ser `stop_utc`; se sigue exigiendo `corte2 ≥ corte1` (el no solape de ventanas ya lo valida `compare_plan_windows`).
4. Los slots posteriores al corte efectivo se informan como nuevo estado `NOT_RUN_BY_DECLARED_STOP` (no `MISSING_EVIDENCE` ni `NOT_DUE`) y **no cuentan como completos**: `all_planned_slots_complete` sigue en `false`.
5. El informe añade `declared_stop_used: true`, los dos `stop_utc` y la distancia entre el primer `stop_utc` y el inicio del segundo; el estado sigue siendo `CAMPAIGN_PAIR_REVIEW_REQUIRED` y todos los flags de autorización y verificación siguen en `false`.
6. `reconcile()` se reutiliza con el corte efectivo; no se acepta ningún informe previo como entrada.

## 3. Riesgos y por qué es la segunda opción
- Toca código vigente de reconciliación y añade un estado nuevo que otras piezas (ledger, plantillas R4/R5) deben ignorar o entender.
- Relaja justo la defensa contra huecos encubiertos; solo es aceptable porque el estado nuevo es distinto y nunca se suma a «completo».
- `stop_utc` viene de `clock.json`, que es una marca local del runtime sin custodia independiente: mismo límite que el resto de 14.1 (propietario = operador = revisor).
- No prueba salida del worker, continuidad del runtime ni autenticación de fuente.

## 4. Plan de implementación si se aprueba (PR separado, con tests)
Tests nuevos en `tests/test_agent_native_mtf_campaign.py` sobre `pair_fixture` ampliado a `slot_count=3` con parada tras 2: caso feliz; `stop_utc` ≥ fin de ventana; conteo de artefactos ≠ 2; `stop_utc` anterior a la declaración; `corte2 < corte1`; sin `declared_stops` el comportamiento y el hash del informe no cambian; determinismo del `report_sha256`. Enmienda de texto en §5 del protocolo y en `R4_DOS_SESIONES.md`. Sigue haciendo falta, antes de un ensayo real: plan del par declarado antes del primer inicio, R0/R1 vigentes, U4 nuevo (marcador sin archivar) y autorización escrita de Pablo en #302.

## 5. Recomendación sobre esta opción
Esta opción es la única que acepta como corte la marca real de `clock.json` tras la parada. El diseño de ventanas de 2 slots (otro hilo) **no** evita por sí solo el bloqueo: con `--max-observations 2` el runtime para justo después de retener la 2.ª observación, así que `clock.json` queda antes de `start_utc + 120` y el verificador sin cambios lo rechaza igual. Ese diseño solo funciona si se aprueba aparte un mecanismo para obtener un corte terminal real (por ejemplo, un corte de revisión declarado por el revisor, posterior al fin de ventana, que no es una lectura del runtime). Por eso las dos vías exigen una decisión de Pablo: cambiar el verificador (esta opción) o aprobar un corte de revisión declarado.
