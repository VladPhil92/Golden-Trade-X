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

## Análisis del ensayo R2 del 17-dic (causa confirmada con las horas del ZIP forense)

Fuente: listado de archivos con hora de escritura (COT) que Pablo aportó del paquete `GTX-R2-Forensic-20261217-144202`; el contenido de los archivos no se revisó. El ensayo obtuvo 4 artefactos completos frente al máximo autorizado de 2.

| Hora | Hecho |
|---|---|
| 14:34:10 | Slot 2: artefacto y recibo (segunda observación completa). |
| 14:35:11 | Slot 3: intento y artefacto en el mismo segundo. |
| 14:36:10-11 | Slot 4: intento, artefacto y recibo. Último archivo del runtime. |
| 14:36:15 | Última escritura de `colector-transcript.txt`. |
| 14:36:30 | Última muestra de `monitor.jsonl` y `monitor-alert.txt` (CPU 87,5 %). |

1. En el commit del ensayo (7ce9ad8) `run` llamaba a `run_foreground` sin ningún límite. La parada tras dos observaciones dependía de interrumpir a mano.
2. Cada captura tarda alrededor de un segundo, así que la segunda observación quedó completa a las 14:34:10 y la interrupción debía llegar antes de las 14:35:11. Llegó tras el slot 4, hacia las 14:36:15, unos dos minutos tarde.
3. La alerta de CPU (14:36:30) es **posterior** al último artefacto (14:36:11). No causó los artefactos de más; correspondería al momento de la interrupción o a lo que ocurrió después. No se atribuye a ningún proceso. (Una versión anterior de este documento situaba la alerta dentro del slot 4: era incorrecto.)

Causa raíz: **ausencia de parada automática en el CLI**, más una interrupción manual tardía. Con CEP-04R.4 el CLI habría parado a las 14:34:10 sin intervención. Falta aún revisar el contenido de `colector-transcript.txt` y `monitor.jsonl` para explicar la alerta de CPU.

#302 DEFERRED; 14.2 congelada. No se ejecutó ningún ensayo.
