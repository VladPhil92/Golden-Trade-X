# CEP-04K — Entrega offline de evidencia de parada

La función `scripts.cep04_delivery.deliver` recibe una ruta absoluta a un directorio existente, local, confiable y exclusivo, y bytes inmutables del ZIP. El operador conserva por separado el inventario esperado y las huellas SHA-256 del ZIP, manifiesto, plan y diario. Los nombres de los argumentos aparecen en el [ejemplo ejecutable](../tests/test_cep04_delivery.py).

El inventario incluye `stop.jsonl` en la raíz y excluye `manifest.json`, que debe estar en el ZIP con la representación canónica CEP-04E. El ZIP de diagnóstico original de PowerShell se conserva aparte. Sus JSON y su diario se pueden revisar sin convertir ese archivo en una entrega CEP-04K.

1. CEP-04F verifica los bytes, inventario y manifiesto sin extraer archivos. CEP-04J reproduce el diario con el plan externo. Solo se admite una parada controlada completa, sin cola ni entrega incierta.
2. El adaptador POSIX o Windows NTFS vuelve a validar los bytes antes de crear el archivo pendiente y el enlace definitivo sin sobrescritura.
3. Se vuelve a inspeccionar el directorio. Ambos nombres deben compartir identidad y coincidir con el hash esperado durante la publicación y en la inspección posterior. Dos enlaces comparten almacenamiento. El contrato requiere exclusividad durante todo el procedimiento y no garantiza durabilidad física ni protección ante cambios concurrentes hostiles.

Ante una excepción se conservan los archivos existentes para diagnóstico manual. No hay reintento, adopción, reparación ni borrado automático. Un recibo `DELIVERY_REVIEW_REQUIRED` omite rutas, nombres de miembros y datos de cuenta. No certifica autenticidad, custodia independiente, aceptación de 14.1 ni permisos de operación.

Pruebas con datos sintéticos en ambos sistemas mediante `python -m pytest tests/test_cep04_delivery.py -v`. No se generan señales de consola ni se utiliza MT5.
