# Plantilla de dictamen post-ensayo (R2 y posteriores)

Estado: PLANTILLA. Se rellena después de cada ensayo. Claude puede preparar el borrador; la disposición y la firma son de Pablo.

## 1. Antes del lanzamiento: transcripción y línea base
En PowerShell, antes de lanzar (guardar fuera del repo, en la carpeta de evidencia):

    Start-Transcript -Path "<evidencia>\transcript-<fecha>.txt" -Append
    # al terminar todo, incluida la parada y el inventario "después":
    Stop-Transcript

## 2. Inventario de procesos ANTES (justo antes de T − 80 s)
Registrar fecha UTC y guardar el archivo. No se publican líneas de comando completas.

    $p = Get-CimInstance Win32_Process | ForEach-Object {
      $o = Invoke-CimMethod -InputObject $_ -MethodName GetOwner -ErrorAction SilentlyContinue
      [pscustomobject]@{ Pid=$_.ProcessId; PPid=$_.ParentProcessId; Name=$_.Name; Session=$_.SessionId
        Start=$_.CreationDate; Exe=$_.ExecutablePath; Owner=$o.User; Cmd=$_.CommandLine } }
    $p | Export-Csv "<evidencia>\procesos-antes.csv" -NoTypeInformation
    (Get-Date).ToUniversalTime().ToString("o") | Out-File "<evidencia>\procesos-antes.utc.txt"
    Get-ScheduledTask | Where-Object State -ne Disabled | Select TaskName,TaskPath,State | Export-Csv "<evidencia>\tareas-antes.csv" -NoTypeInformation
    query user > "<evidencia>\sesiones-antes.txt"

## 3. Inventario de procesos DESPUÉS (tras salida del CLI)
Mismo bloque con nombres `-despues`. Luego comparar:

    $a = Import-Csv "<evidencia>\procesos-antes.csv"; $d = Import-Csv "<evidencia>\procesos-despues.csv"
    Compare-Object $a $d -Property Pid,Name,Start | Sort-Object Pid

Lo que importa: ¿hay `python.exe` (o su lanzador de venv) o proceso hijo del CLI nacido después de T que siga vivo? ¿`terminal64.exe` sigue como al inicio (no se cierra MT5)?
Aviso: filtrar por nombre o la ausencia de `python.exe` no es prueba universal (protocolo §7). Registrar errores de acceso y cobertura.

## 4. Cuerpo del dictamen
| Campo | Contenido |
|---|---|
| Identidad (U0) | Propietario = operador = revisor; fecha UTC; SHA de software del ensayo y de la revisión |
| Plan | SHA-256 del plan, perfil, calendario; inicio y plazo (unix y UTC); autorización en #302 (enlace) |
| Evidencia | Nombre del ZIP, tamaño, SHA-256; transcript; procesos antes/después |
| Resultado del CLI | Código de salida, código de estado, nº de artefactos, recibos (bytes/SHA), sin slot extra, `retry_authorized=false` |
| Monitor | Muestras, cadena de hashes, traza sellada (sí/no), máximos/mínimos, alertas |
| Marcador | Retenido (SHA), sin archivar / archivado con autorización |
| Salida del worker/hijo | **Confirmada / no confirmada**, con la prueba exacta (transcript + inventario) |
| Limitaciones | Una corrida, unipersonal, parada entre pasos (no dentro de un slot), host no observado más allá de lo registrado, etc. |
| Disposición | **ELEGIR UNA**: DEFERRED o SOLO_REVIEW_READY. Nunca "aceptado" ni "independiente" |
| No autoriza | Adquisición, entrenamiento, órdenes, reintento, apertura de 14.2 |

## 5. Texto corto para #302
> Dictamen <R#> (unipersonal), ensayo <fecha UTC>. Plan <pin corto>. Software <sha>. CLI salió con <código/estado> tras <n> observaciones; recibos <coinciden/no>. Monitor: <n> muestras, traza <sellada/no>, alertas <n>. Procesos antes/después: worker/hijo <salió/no demostrado>. Marcador <estado>. Evidencia: <ZIP>, SHA-256 <hash>. Limitaciones: <...>. Disposición: <DEFERRED | SOLO_REVIEW_READY>. No autoriza adquisición, entrenamiento ni órdenes. 14.1 sigue DEFERRED.
