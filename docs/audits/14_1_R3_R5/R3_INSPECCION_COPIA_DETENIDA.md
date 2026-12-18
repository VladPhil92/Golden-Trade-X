# R3 — Inspección de la copia detenida (plantilla de procedimiento)

Estado: BORRADOR. Requiere autorización específica de Pablo en #302 antes de ejecutar (protocolo §2 fila R0–R3).
R3 **no** prueba reinicio ni recuperación operativa: una inspección sola no demuestra reinicio.

## 0. Precondiciones (todas deben cumplirse; si falla una: DEFERRED)
1. El ensayo R2 terminó y el CLI salió (código y transcript guardados).
2. Inventario de procesos "después" hecho (ver DICTAMEN_POST_ENSAYO_PLANTILLA §3) y sin colector/worker/hijo vivo.
3. Compromiso escrito de no iniciar otros escritores durante el procedimiento.
4. Plan, perfil y calendario originales, con los pins retenidos **antes** del inicio.
5. Checkout limpio en el SHA del ensayo (el mismo del plan). Python 3.12.
6. Autorización de R3 escrita por Pablo en #302 (no la redacta Claude).

## 1. Copia (solo lectura sobre el original)
PowerShell, rutas a sustituir. El runtime original **no se toca**.

    Get-ChildItem "<runtime-original>" -Recurse -Force | Get-FileHash -Algorithm SHA256 | Export-Csv "<hashes-original-antes.csv>"
    Copy-Item "<runtime-original>" "<runtime-copia-r3>" -Recurse
    Get-ChildItem "<runtime-copia-r3>" -Recurse -Force | Get-FileHash -Algorithm SHA256 | Export-Csv "<hashes-copia.csv>"

Comparar ambos CSV (nombre relativo + hash). Si difieren: DETENER, DEFERRED.
Se conserva el marcador `native-mtf-campaign.lock` tal cual (no archivar, no mover).

## 2. Inspector canónico sobre la copia

    python -m scripts.agent_native_mtf_operator `
      --plan "<plan.json>" --plan-sha256 "<sha-plan>" `
      --profile "<perfil.json>" --calendar "<calendario.json>" `
      inspect-interruption --runtime "<runtime-copia-r3>" --confirm-stopped-copy `
      > "<salida-r3.json>"
    (Get-FileHash "<salida-r3.json>" -Algorithm SHA256).Hash.ToLower()

Esto no es `status`, `audit`, `init`, `run` ni `restore-evidence`. No ejecutar esos.
Guardar la salida completa y su SHA-256 fuera del repositorio; en #302 solo digests.

## 3. Qué comprobar en la salida
| Punto | Esperado en un ensayo "2 observaciones y parada" |
|---|---|
| Tripletas completas | 2 (slot-001, slot-002) |
| Slots restantes | NOT_DUE o ausentes según corte; ninguno PARTIAL_ARTIFACT |
| Inventario | Nombres, tamaños y SHA-256 iguales a los recibos y al ZIP |
| Marcador | Reportado y preservado, no liberado |
| Corte (`clock.json`) | Consistente con la hora de la parada (cronología) |
| Entradas inesperadas | Ninguna (si las hay, el inspector rechaza) |
Distinguir con palabras: completos, parciales, ausentes, no exigibles. Cualquier diferencia: anotarla, no corregirla.

## 4. Cotejo
Comparar contra el preregistro (plan, límites) y contra el ZIP de evidencia del ensayo. Sin backfill, sin limpieza, sin reanudación.

## 5. Restauración (`restore-evidence`): NO incluida
Solo con procedimiento soportado y autorización independiente (protocolo §8 y §7). Si Pablo la quiere, es otra plantilla y otra autorización.
Si no existe ruta soportada para lo que se necesita, se documenta el defecto focalizado sin adoptar ni borrar evidencia.

## 6. Resultado permitido
SOLO_REVIEW_READY (R3 inspección consistente, alcance limitado) o DEFERRED. Nunca "recuperación demostrada".
Registrar en #302: fecha UTC, SHA del checkout, SHA del ZIP, SHA de la salida, coincide/no coincide, limitaciones, declaración propietario=operador=revisor.
