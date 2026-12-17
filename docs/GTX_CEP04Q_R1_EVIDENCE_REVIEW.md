# CEP-04Q — Revisión de R0 y evidencia R1 antes del siguiente R2

Parte de 14.1/W02. No inicia una sesión, modifica un marcador o activa permisos. Usa el contrato de exclusión Windows ya existente y el [verificador R0](GTX_CEP03_R0_HANDOFF.md). La revisión añade comprobaciones estructurales para el expediente de una futura sesión BTCUSD de seis minutos.

## Estado y alcance

CEP-04P quedó integrado en [#402](https://github.com/VladPhil92/Golden-Trade-X/pull/402). Su ensayo usa datos y procesos simulados. Los cuatro flujos del commit integrado aprobaron. El calendario económico 2027 aprobado y cableado para DEMO en #404/#405 sustituye la indicación histórica de ausencia en la ficha de diciembre. Las reuniones FOMC siguen siendo tentativas. Ese calendario económico no acredita los horarios de sesión vigentes de BTCUSD del servidor XM DEMO ni el cierre D1 anterior.

El resultado de R1 debe permanecer separado de las evidencias U1–U4 y de los ensayos históricos. Un XML de pruebas aprobado en otro checkout o ventana no acredita por sí solo el R1 del nuevo plan. La revisión publicada aquí es una ayuda para el expediente y conserva explícitamente la incertidumbre de origen y ejecución.

## Secuencia del propietario

1. Conservar los originales de U4 y verificar custodia, identidad de marcador y exclusividad. No repetir el archivo histórico. Confirmar el calendario de sesiones de BTCUSD, cierre D1 previo, reloj externo, hora del servidor y terminal DEMO dedicado con trading externo de Python bloqueado. Revisar los recursos y los requisitos recogidos en la [ficha R0](audits/GTX_R0_PREREGISTRO_FICHA_20261216.md).
2. Elegir una ventana futura que permita completar R0, R1 y revisión antes de T − 80 segundos, donde T es la primera posición. Registrar el SHA de main verificado y los cuatro workflows exitosos. Conservar por separado los pins de plan, perfil, calendario e informe R0 original antes del ensayo de exclusión. Usar `review-preregistration`, conservar stdout original, y repetir la revisión antes de R1. Registrar ambos instantes en UTC. La revisión CEP-04Q reproducirá los resultados desde los bytes originales. Conservar además el resultado de la segunda revisión.
3. Solo con esos requisitos y autorización para la prueba aislada, ejecutar los cuatro casos R1 en un checkout separado y limpio del SHA aprobado. Usan `LOCALAPPDATA` temporal de pytest y procesos Python sintéticos. No requieren que MT5 esté abierto ni tocan el marcador operativo. Registrar la hora antes y después, código de salida, JUnit original y contexto. Conservar también el transcript de ejecución y el inventario privado del host. Si algún caso falla o se omite, conservar el intento y diferir. No repetir automáticamente.
4. Revisar los resultados retenidos con la herramienta offline. Si la ventana venció, conservar el expediente sin reinterpretar timestamps. Solicitar un dictamen y permiso R2 nuevos únicamente cuando se satisfagan los controles de [W02](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md).

### Revisión R0 (Windows)

Con el nuevo plan preparado y los pins externos ya fijados, usar la CLI existente en el checkout limpio. Guardar cada salida en una ubicación nueva y exclusiva y verificar código de salida. Registrar `review_as_of_utc` del primer informe y del segundo informe. El segundo instante debe ser distinto y posterior al primero.

```powershell
python -m scripts.agent_native_mtf_operator --plan $Plan --plan-sha256 $PlanPin --profile $Profile --calendar $Calendar review-preregistration --profile-sha256 $ProfilePin --calendar-sha256 $CalendarPin
```

Conservar el SHA-256 del primer informe como `$R0Pin`; el segundo informe permite contrastar el resultado antes de R1. La herramienta CEP-04Q vuelve a calcular R0 con ambos tiempos declarados y no acredita que esos informes hayan sido producidos realmente en esos instantes.

### Selección R1 (Windows)

Dentro del checkout aislado, después de R0, y con `$Evidence` definido como un directorio nuevo y exclusivo fuera del checkout y del runtime:

```powershell
$R1Start = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
python -m pytest tests/test_agent_native_mtf_operator.py -k "test_windows_native_lease_mutual_exclusion or test_windows_native_lease_abrupt_child_exit" -v --tb=short --junitxml (Join-Path $Evidence "r1.xml") --basetemp (Join-Path $Evidence "fixtures-r1")
$R1Exit = $LASTEXITCODE
$R1Finish = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
```

El inventario esperado comprende tres instancias de exclusión mutua (rutas legacy R1, D1 y acquisition-runtime frente a la nativa) y una de salida abrupta y conservación de marcador. Registrar `git rev-parse HEAD` y `git status --porcelain` antes de ejecutar. No usar un directorio anterior ni el directorio operativo. El XML debe contener exactamente cuatro resultados satisfactorios, sin skips, errores ni fallos.

### Contexto de revisión

Preparar un JSON nuevo con las siguientes claves exactas. Las huellas R0 y el SHA de checkout proceden de referencias ya fijadas antes de R1. El pin JUnit procede de los bytes originales después de R1. La hora de segunda revisión R0 debe ser posterior a la del informe R0 original y anterior o igual al inicio de R1. Usar segundos Unix UTC enteros.

| Clave | Valor |
|---|---|
| schema | 1 (entero) |
| model | GTX_CEP04Q_R1_CONTEXT_V1 |
| checkout_revision | SHA Git completo, minúsculas |
| plan_sha256, profile_sha256, calendar_sha256, r0_report_sha256 | Los cuatro pins retenidos por separado antes de R1 |
| r0_review_utc | Instante de la segunda revisión R0 |
| r1_started_utc, r1_finished_utc | $R1Start y $R1Finish |
| r1_exit_code | $R1Exit |
| junit_sha256 | SHA-256 del XML original |

Conservar el SHA-256 de los bytes del contexto por separado; puede obtenerse con `(Get-FileHash -Algorithm SHA256 -LiteralPath $Context).Hash.ToLowerInvariant()`. No sustituir un pin previamente retenido por el digest de un archivo cambiado. No incluir credenciales ni originales en el repositorio.

### Revisión offline

Usar `python -m scripts.cep04_r1_evidence_review --help`. Con los paths y pins originales definidos como variables de PowerShell:

```powershell
$ReviewUtc = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
python -m scripts.cep04_r1_evidence_review --plan $Plan --plan-sha256 $PlanPin --profile $Profile --profile-sha256 $ProfilePin --calendar $Calendar --calendar-sha256 $CalendarPin --r0-report $R0Report --r0-report-sha256 $R0Pin --junit (Join-Path $Evidence "r1.xml") --context $Context --context-sha256 $ContextPin --expected-checkout-revision $ExpectedRevision --as-of-utc $ReviewUtc
```

El resultado JSON se emite en stdout; conservarlo en una ubicación nueva y separada junto a su pin. No se sobrescriben archivos de entrada. Admite contexto UTF-8, UTF-8 con BOM o UTF-16 con BOM. La API reproduce R0 a la hora previa declarada y a la hora actual de revisión, coteja los pins previos contra el contexto y rechaza otro instrumento, duración, SHA o secuencia temporal. Reutiliza el inspector de inventario JUnit y sus límites de tamaño. El rechazo sale con código 2 y un diagnóstico acotado.

`R0_R1_STRUCTURE_REVIEW_REQUIRED` solo significa concordancia de la estructura contra las referencias aportadas. La herramienta no observa exclusividad, no autentica la procedencia del XML, no verifica el checkout ejecutado ni el reloj externo y no acredita la ejecución de R1. El dictamen corresponde al propietario. Cualquier duda sobre esos controles mantiene DEFERRED. Ninguna bandera de autorización cambia.

## Pruebas

`python -m pytest tests/test_cep04_r1_evidence_review.py -q` prueba concordancia y rechazos de contexto, pins, casos, timestamps, checkout y códigos de salida. No inicia procesos ni capturas. La suite de CI Windows incorpora estas pruebas de revisión.

No se modifica el EA, los presets, la gestión de marcadores ni los gates. [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302) sigue abierto y 14.2 permanece congelada.
