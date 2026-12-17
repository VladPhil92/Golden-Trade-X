# CEP-04R.4 — Paradas R2 en el CLI oficial

Candidato en borrador. Conecta al subcomando `run` del CLI oficial (`scripts/agent_native_mtf_operator.py`) tres paradas opt-in, que se exigen **las tres juntas o ninguna**:

| Opción | Efecto |
|---|---|
| `--max-observations 2` | Reutiliza el límite CEP-04R: no se inicia una tercera observación (completa o parcial). |
| `--stop-deadline-utc <epoch>` | Plazo duro, entero, dentro de 360 s tras el inicio del plan. No se inicia un slot que terminaría después del plazo. |
| `--monitor-journal <ruta>` | Lee el diario del monitor persistente y aplica `ResourceGuard` (CEP-04R.3): alerta (CPU > 85 %, RAM, disco), hueco o muestra de más de 10 s, regresión o diario inválido. El fallo queda enclavado. |

Los controles se comprueban antes de cada paso y cada 5 s durante las esperas entre slots. Códigos de salida: 3 = parada controlada (`OPERATOR_OBSERVATION_LIMIT`, `OPERATOR_DEADLINE`, `OPERATOR_RESOURCE_STOP`), 2 = rechazo, 130 = interrupción del operador. Todas exigen revisión; ninguna autoriza reintento, reanudar, liberar el marcador, adquisición, entrenamiento ni órdenes.

## Límites conocidos

- Las paradas actúan **entre pasos**. Un paso en curso (hasta 60 s, collector nativo) no se interrumpe desde este proceso: una alerta de CPU a mitad de un slot detiene antes del siguiente, no durante. La parada dura de un paso en curso sigue siendo el supervisor CEP-04J/N/O.
- Una última línea parcial del diario se descarta al leer (escritura concurrente normal); un monitor muerto se detecta por la regla de 10 s.
- El diario no está autenticado; es la misma limitación de CEP-04R.3.

## Análisis del ensayo R2 del 17-dic (hipótesis, no verificada)

Fuente: resumen en #302, no el ZIP original. El ensayo obtuvo 4 artefactos completos frente al máximo autorizado de 2.

1. En el commit del ensayo (7ce9ad8) `run` llamaba a `run_foreground` **sin ningún límite**: el único tope era el largo del plan (6 slots de 60 s). La parada tras dos observaciones dependía solo de que el operador interrumpiera a mano. Con slots a 14:33:10, 14:34:10, 14:35:10 y 14:36:10, la segunda observación completa quedó disponible hacia 14:34:10 y había menos de 60 s para interrumpir antes del tercero.
2. Cuatro artefactos completos implican que se completaron los slots 1 a 4; la alerta de CPU (87,5 % a las 14:36:30) cae 20 s después del inicio del slot 4. No hubo parada automática por recursos: no existía.
3. `OPERATOR_INTERRUPTED` indica que la interrupción llegó después del cuarto artefacto. Por qué tardó (reacción manual, o Ctrl+C retenido mientras el collector nativo bloqueaba) no se puede saber sin los marcas de tiempo del ZIP forense.
4. No se atribuye la alerta de CPU a ningún proceso concreto.

Causa raíz probable: **ausencia de enforcement automático en el CLI**, no un fallo del límite en sí. Para confirmarlo hace falta cotejar en el ZIP `GTX-R2-Forensic-20261217-144202` las horas de cada `receipt` y la hora de la interrupción.

#302 DEFERRED; 14.2 congelada. No se ejecutó ningún ensayo.
