# CEP-04M — Cotejo de la parada con las observaciones conservadas

La función [review_target](../scripts/cep04_stop_target.py) revisa una copia detenida, local, confiable y de uso exclusivo. Se invoca después de preservar la evidencia. No controla procesos ni se conecta al colector.

## Entradas

El revisor aporta la confirmación explícita de copia detenida, su directorio y los bytes originales del plan, perfil, calendario, informe de interrupción, marcador y diario de parada. Debe conservar de forma independiente las huellas SHA-256 del plan, informe, marcador y diario. La huella del plan vincula el perfil y el calendario. Si existe una [entrega CEP-04L](GTX_CEP04L_RECONCILIATION.md), se deben usar las mismas huellas externas del plan y del diario.

## Qué se comprueba

1. El plan abarca seis intervalos de un minuto. El diario CEP-04J se reproduce para ese plan y termina en parada controlada, sin cola de datos ni entrega incierta.
2. El verificador canónico del incidente compara el marcador y el informe con la copia. Una segunda inspección debe reproducir la misma huella interna del informe.
3. Solo las posiciones 1 y 2 tienen intento, artefacto y recibo verificados. Ambas cubren los siete marcos temporales sin conflictos de origen. Las cuatro siguientes aún no son exigibles según el reloj conservado. Se rechazan intentos parciales y escrituras de reloj interrumpidas.
4. Las dos huellas de la entrada `begin` del diario son los SHA-256 de los bytes originales de `slot-001.receipt.json` y `slot-002.receipt.json`, en ese orden. No se sustituyen por huellas de artefactos, por un recuento declarado ni por JSON reformateado.

Si algo falla, preservar los originales para revisión manual. El resultado `STOP_TARGET_MATCH_REVIEW_REQUIRED` acredita consistencia interna de la copia con el diario. El reloj conservado no acredita el instante real de la señal. La salida de los procesos, la autenticidad, los recursos del equipo y el alcance del permiso requieren evidencia adicional. El resultado no acepta R2/R3 ni permite retirar el marcador, reanudar, adquirir datos, entrenar u operar.

Las [pruebas sintéticas](../tests/test_cep04_stop_target.py) usan el terminal simulado del repositorio y un emisor de parada simulado. Se ejecutan mediante `python -m pytest tests/test_cep04_stop_target.py -v`.
