# GTX 14.2: contrato escrito del conjunto de datos (BORRADOR, solo documento)

Fecha: 19-dic-2026. Estado: BORRADOR aprobado por el propietario como tarea offline unica (19-dic-2026). 14.2 sigue CONGELADA: este texto no la activa, no es codigo, no lee runtime ni ZIP reales, no autoriza adquisicion, entrenamiento, ordenes ni Algo Trading.
Por que no depende de 14.1: solo fija reglas en papel a partir de documentos ya existentes (`AGENT_HISTORICAL_TRAINING_DATASET.md`, `AGENT_NATIVE_MTF_LEDGER.md`, `AGENT_OFFICIAL_PUBLICATION_LEDGER.md`, `GTX_MULTI_TIMEFRAME_CONTRACT.md` y el criterio de 14.2 del Plan Maestro). Cualquier implementacion exige SOLO_VERIFIED_SCOPE de 14.1 y decision de Pablo en #302.

## 1. Objetivo
Convertir evidencia capturada en un conjunto de datos causal, sin trampas de tiempo, sin duplicados y reproducible. Un dato entra solo si puede probarse que estaba disponible antes del instante en que se usaria.

## 2. Unidad de datos
- Una fila = un origen causal (una vela cerrada de un marco temporal M1, M5, M15, M30, H1, H4 o D1).
- `row_id` = hash del evento de origen. Sin `row_id` estable, la fila se rechaza.
- Caracteristicas (entradas) y etiquetas (resultados) viven en estructuras separadas y se unen solo por `row_id`.

## 3. Campos obligatorios de cada fila
| Campo | Regla |
|---|---|
| `row_id` | hash canonico del origen; unico en todo el conjunto |
| `source` | servidor, simbolo, offset horario fijo; sin identidad de fuente se rechaza |
| `timeframe` | uno de los siete marcos del perfil vigente |
| `bar_open_utc`, `bar_close_utc` | enteros UTC; `bar_close_utc` > `bar_open_utc` |
| `available_at_utc` | instante desde el cual el dato era conocible; nunca anterior a `bar_close_utc` |
| `provenance` | hash del archivo o barra de origen, hash del plan, hash del perfil y del calendario |
| `quality_flags` | lista cerrada de banderas (ver seccion 7); son metadatos, NO entradas de modelo |
| `features` | solo la lista permitida del contrato vigente (ver seccion 4) |
| `label` | opcional; con su propio `label_available_at_utc` y hashes de las barras que lo resolvieron |

## 4. Disponibilidad causal
1. Una caracteristica solo usa datos con `available_at_utc` anterior al instante de decision de esa fila.
2. Las etiquetas nunca entran en el vector de entrada ni como metadato mezclado con entradas.
3. Las etiquetas aun no resueltas quedan nulas en su particion; no se rellenan con archivos posteriores.
4. No hay escalado, imputacion, seleccion de variables ni normalizacion ajustados entre particiones.
5. Horizontes de etiquetado sin solapamiento; la reserva de horizonte se mantiene aunque el origen no se resuelva.

## 5. Origen y separacion de datos
- Retrospectivo (historico) y prospectivo (capturas nuevas) son particiones distintas y nunca se mezclan.
- Una particion posterior empieza al menos 24 h despues del corte anterior; los cortes son estrictamente crecientes (seq + hash).
- Datos de ensayos, incidentes (campana del 14-dic, ventanas de prueba R2 a R5) y datos sinteticos NO cuentan como cohorte valida. Los sinteticos llevan marca explicita y no se mezclan con evidencia real.

## 6. Deduplicacion y conflictos
- Se deduplica por origen (mismo `row_id`) entre campanas; nunca se suman conteos sin deduplicar.
- Si dos versiones del mismo origen difieren, ambas van a cuarentena (`QUARANTINED_CONFLICT`); no se elige una.
- Se prohibe inventar horas de recepcion, etiquetas o filas faltantes (sin backfill).

## 7. Criterios de rechazo (lista cerrada)
Falta de `row_id`, de identidad de fuente o de `provenance`; `available_at_utc` anterior al cierre de barra; hash que no coincide con el pin retenido; cohorte construida con datos posteriores al corte; fila repetida con contenido distinto sin pasar por cuarentena; marco temporal fuera del perfil; dato de incidente o sintetico sin marca; revision de una fila ya resuelta en una particion anterior.

## 8. Informe de salida (obligatorio)
Conteos de filas aceptadas, con etiqueta nula, en cuarentena y rechazadas (por motivo); huella de cada particion; limites declarados; y la leyenda "no prueba independencia, significancia ni rentabilidad".

## 9. Muestras minimas de referencia
Se conservan los pisos de 10.3 solo como pantalla (200 origenes resueltos de entrenamiento, 100 de evaluacion, 30/20 por clase, 7 dias por ventana). Pasarlos no demuestra independencia ni OOS oficial.

## 10. Fuera de alcance
Cambios al EA, presets, permisos o captura; uso de datos reales; 14.3 en adelante; adquisicion, entrenamiento, ordenes.

## 11. Estado
Documento unico de la excepcion de trabajo offline del protocolo 14.1. No se enlaza desde la hoja de ruta ni cambia su estado: #302 sigue DEFERRED y 14.2 congelada.
