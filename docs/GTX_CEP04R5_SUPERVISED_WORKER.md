# CEP-04R.5 — Supervisión del trabajador durante un paso

Cuando el operador proporciona los tres controles de CEP-04R.4, el CLI pasa
el mismo guardián de recursos al proceso padre que espera al trabajador.
El padre consulta el diario antes del lanzamiento y aproximadamente cada
segundo mientras espera al trabajador, además de comprobarlo al terminar.
Una alerta o un diario inválido impide publicar el resultado del trabajador.
Si sigue activo, el padre solicita su terminación forzada y espera hasta
dos segundos para confirmar su salida. No se inicia otro trabajador.

El límite de tiempo del trabajador sigue siendo de hasta 40 segundos y
se restringe al tiempo restante del slot. El límite de dos observaciones
se conserva en el runtime. Sin controles R2 se conserva la ruta anterior.

## Límites

La terminación del trabajador Python no certifica la salida de MT5 ni de
otros procesos. Si no se confirma la terminación se devuelve
PARENT_TERMINATION_UNCONFIRMED y se requiere inspección del operador.
La creación de procesos, las lecturas del diario y el sistema de archivos
pueden demorar la supervisión. El diario sigue sin autenticación de origen.
Un intento interrumpido puede quedar incompleto y requiere revisión.

Las pruebas usan procesos locales sintéticos y dobles de prueba. No se ha
ejecutado una captura MT5 ni se autorizan nuevas adquisiciones, órdenes,
entrenamiento, reintentos o liberación de marcadores. #302 sigue DEFERRED;
14.2 permanece congelada.
