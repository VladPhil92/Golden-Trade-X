# CEP-04O — Revisión de la parada con el registro del monitor

En el [ensayo del 16 de diciembre](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7772644867) faltó el informe consolidado de recursos. [CEP-04N](GTX_CEP04N_TRANSITION.md) permite ensayar la decisión con dos muestras inyectadas. El [verificador CEP-04O](../scripts/cep04_monitored_stop.py) reconstruye esas muestras a partir del diario y del informe completo. El ensayo histórico sigue sin acreditar R2.

## Evidencia requerida

Usar dos copias detenidas, confiables y exclusivas del mismo plan prospectivo de seis minutos. Conservar los originales y las huellas independientes en privado. No apuntar a una campaña en ejecución.

| Entrada | Comprobación |
|---|---|
| Plan, perfil y calendario | La huella externa del plan vincula los originales. |
| Dos informes de inspección | Retener ambos campos internos `report_sha256` en orden y sus cortes UTC en segundos. El inspector vuelve a calcularlos. |
| Diario CEP-04B | Bytes completos del diario sellado, huella externa de transporte y mismo plan. Conservar cualquier prefijo interrumpido para diagnóstico. |
| Informe CEP-04C | Bytes JSON del campo `trace` y huella externa de esos bytes. El verificador canónico comprueba contenido, resumen, secuencia, tiempos y métricas. |
| Controles | Confirmación expresa de copias detenidas, controles y alcance del propietario. Son declaraciones del revisor. |
| Cotejo final | Informe de interrupción de la segunda copia, marcador y diario de parada CEP-04J. Se exigen los tres SHA-256 de transporte por separado. |

## Criterios de revisión

1. El intervalo declarado es de cinco segundos. La traza debe comenzar en la declaración del plan o después, al menos 80 segundos antes del inicio previsto. Debe alcanzar el segundo corte.
2. Cada fila del diario debe concordar con su medición y pertenecer al intervalo correspondiente del informe. Se aplican los límites de CPU, memoria y disco de CEP-04C a todas las filas, también entre los dos cortes. Una alerta impide acreditar una parada normal por objetivo.
3. Como criterio conservador de revisión offline se reutilizan los diez segundos de antigüedad máxima del modelo para detectar huecos, mediciones demasiado largas y desfase acumulado entre relojes. Se conservan la cadencia y los límites operativos aprobados.
4. Cada corte usa la última medición que ya había concluido al inicio del segundo UTC declarado. Una medición en curso queda excluida. Los registros posteriores pueden invalidar el expediente, pero nunca se usan como mediciones anteriores.
5. `review_monitored_transition` reconstruye las dos muestras y ejecuta CEP-04N. `review_monitored_stop` añade el cotejo CEP-04M y exige coincidencia de la segunda inspección y de los dos recibos. Una copia sustituida después de la decisión invalida la revisión.

## Alcance

`MONITORED_STOP_REVIEW_REQUIRED` indica consistencia estructural y conserva las huellas de las dos revisiones. El campo `signal_sent` describe exclusivamente lo que hizo el verificador. No hay envío de señales, adquisición, recuperación, reintentos ni órdenes. La integridad de las mediciones no demuestra autenticidad del equipo, cobertura continua, hora física de parada o salida de procesos. Cualquier discrepancia requiere conservar los originales para revisión manual.

Las [pruebas](../tests/test_cep04_stop_target.py) usan reloj, terminal, monitor y emisor sintéticos. Se ejecutan en el trabajo existente de Windows y en la suite general. Para reproducirlas, ejecutar `python -m pytest tests/test_cep04_stop_target.py tests/test_cep04_delivery.py -v`. El módulo no requiere una campaña real y mantiene los permisos de 14.1.
