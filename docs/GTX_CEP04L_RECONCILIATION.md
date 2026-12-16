# CEP-04L — Revisión posterior de evidencia de parada

El operador puede comprobar una [entrega CEP-04K](GTX_CEP04K_DELIVERY.md) conservada sin ejecutar de nuevo la publicación. El directorio local debe seguir siendo confiable y exclusivo. Los archivos originales quedan fuera del repositorio.

## En el momento de la entrega

Conservar el resultado satisfactorio de `deliver` mediante `receipt_bytes(resultado)`. El formato es JSON ASCII con claves ordenadas, sin espacios de separación y con un LF final. Guardar su SHA-256 hexadecimal en minúsculas por separado, junto con el inventario esperado y las huellas del ZIP, manifiesto, plan y diario. La aplicación que llama a la función se encarga de la custodia. Sin recibo y huella previos queda pendiente la revisión manual.

## En una sesión posterior

Pasar a `reconcile` los bytes retenidos del ZIP, el directorio absoluto, los argumentos originales de verificación, `receipt` y `expected_receipt_sha256`. La [prueba de lectura](../tests/test_cep04_delivery.py) muestra cómo hacerlo con evidencia sintética.

1. Verificar la huella del recibo y su longitud de 1 a 4096 bytes.
2. Revalidar ZIP, inventario, manifiesto y diario de parada con los valores conservados. Comparar el recibo reconstruido byte por byte para rechazar también claves duplicadas, tipos intercambiados y diferencias de formato.
3. Inspeccionar los nombres pendiente y definitivo mediante el adaptador POSIX o NTFS. Ambos deben coincidir con la huella del ZIP y compartir identidad de archivo entre sí.

Cualquier discrepancia requiere preservar los archivos y revisar el caso. La función carece de pasos de publicación, reparación, limpieza y reintento. El resultado `RECONCILED_REVIEW_REQUIRED` acredita consistencia en el momento de la inspección. Dos enlaces comparten almacenamiento. La revisión no prueba identidad histórica del archivo, autenticidad del origen, custodia independiente ni durabilidad física. Tampoco otorga permisos para capturas, entrenamiento u órdenes.
