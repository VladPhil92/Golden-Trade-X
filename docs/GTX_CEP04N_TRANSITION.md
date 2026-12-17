# CEP-04N — Decisión de parada después de dos observaciones

El [ensayo anterior](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7772644867) terminó las seis posiciones en lugar de interrumpirse tras dos. CEP-04M comprueba la copia final. La función [review_transition](../scripts/cep04_stop_target.py) comprueba el paso intermedio que debe originar la solicitud. Usa dos copias detenidas y controles suministrados, por lo que se puede ensayar sin acceso al PC del operador ni aceptación operativa de 14.1.

## Entradas y comprobaciones

- Dos copias confiables, exclusivas e inmóviles del mismo plan de seis minutos. La primera contiene la posición 1 y la segunda las posiciones 1 y 2. Ambas requieren confirmación expresa. No apuntar a un directorio en ejecución.
- Bytes del plan, perfil y calendario con la huella externa del plan. Para cada copia conservar por separado el campo `report_sha256` del inspector canónico. Es la huella interna del informe, distinta del SHA-256 del transporte de PowerShell.
- Una muestra CEP-04 por copia, con hora igual al corte de su reloj guardado, recursos, alcance y controles. Los tres recuentos de entrada deben ser cero. El verificador los deriva de los originales y aplica la política del modelo. Los indicadores de salida y conservación del marcador quedan en falso durante este tramo.

Se comprueban los siete marcos por posición y la continuidad exacta del intento, artefacto y recibo de la primera. Un hueco, un conflicto, una posición adicional o una escritura interrumpida impiden declarar que se alcanzó el objetivo. Se espera `OBSERVE` en el primer corte y `REQUEST_STOP` por `TARGET` en el segundo. Cualquier discrepancia detiene la revisión. Preservar los archivos para diagnóstico.

## Alcance

El resultado `TRANSITION_REVIEW_REQUIRED` contiene las huellas de los dos recibos en orden. La función no envía señales. En las [pruebas](../tests/test_cep04_stop_target.py), el ejecutor CEP-04J usa esas huellas con un emisor simulado y un diario nuevo. La parada satisfactoria se coteja mediante CEP-04M. Un error de entrega deja el resultado diferido sin segundo intento.

El modelo parte de una ejecución simulada en curso. No demuestra lanzamiento, continuidad del monitor, identidad del host, oportunidad real de la señal ni salida de procesos. No modifica el colector, el terminal ni los permisos. Para probarlo se utiliza `python -m pytest tests/test_cep04_stop_target.py -v`.
