# GTX 14.1 / W02 — Evidencia de campaña y protocolo de resiliencia operativa

## Enmienda propuesta — validación unipersonal verificable (15 diciembre 2026)

Motivo: el propietario declara que GTX es un proyecto de una sola persona, que no habrá revisor humano externo y solicita eliminar ese bloqueo metodológico. No se permite presentar una segunda cuenta del mismo propietario como otra persona. Esta enmienda entra en vigor únicamente tras revisión exact-head, CI exigible e integración documentada; no tiene efecto retroactivo. Sustituye, exclusivamente para el ensayo de adquisición 14.1 DEMO de solo lectura y el incidente de §7, el requisito de un segundo humano por un **dictamen del propietario con verificación reproducible y limitación de independencia explícita**. Los requisitos de evidencia, límites, seguridad, permisos y secuencia R0–R5 permanecen. Las referencias históricas a un tercero en §2, §7 y §8 conservan su contexto; en modalidad unipersonal se aplica esta enmienda. Ninguna revisión de código equivale a observar el host.

### Procedimiento de aceptación unipersonal

| Paso | Control y evidencia exigida | Disposición |
|---|---|---|
| U0 — Identidad y alcance | Registrar propietario=operador=revisor humano, fecha UTC, SHA de software, alcance y limitaciones; revisión automatizada del código por herramienta separada y checks exactos. | No usar cuenta secundaria para declarar independencia. |
| U1 — Originales del incidente | Cotejar en privado plan/perfil/calendario y pins retenidos antes de iniciar, transcript y salida, cutoff, manifiesto/checkpoint, inventario, marcador original y copia. Ejecutar inspector canónico solo sobre copia detenida; conservar informe completo y SHA externo. | Si falta un original, pin previo o existe conflicto: DEFERRED. |
| U2 — Host y exclusividad | En una sesión dedicada y contemporánea inspeccionar procesos por ejecutable, argumentos relevantes, PID, propietario, sesión, inicio, otras instalaciones/sesiones, tareas programadas y rutas de arranque pertinentes; registrar errores de acceso y cobertura. Confirmar salida del operador/worker según transcript y registros, y compromiso de no iniciar otros escritores durante el procedimiento. Conservar resultados privados, fecha UTC y huellas; no exponer credenciales. | La ausencia de coincidencias de un filtro o un screenshot no basta. Si no puede resolverse una ambigüedad pertinente: DEFERRED. |
| U3 — Revisión separada en tiempo | Después de cerrar el paquete de evidencia, registrar su SHA-256 y fecha en #302 sin publicar originales. Reproducir verificaciones desde copia preservada en una segunda sesión, contra pins ya retenidos, con las herramientas canónicas; cotejar resultados con preregistro y registrar discrepancias. El propietario firma una declaración explícita de alcance y limitaciones. | Resultado permitido SOLO_REVIEW_READY o DEFERRED. No emitir un dictamen de tercero ni convertir un hash en autenticación externa. |
| U4 — Archivo supervisado | Solo si U0–U3 están completos y sin ambigüedades, solicitar autorización expresa y separada del propietario para el marcador exacto. Revalidar inmediatamente identidad, SHA, exclusividad y salida; conservar copia original y archivo sin sobrescritura; verificar bytes después. Si cambia cualquier condición, parar. | SOLO_ARCHIVE_APPROVED únicamente como autorización limitada registrada; no ejecutar por este documento, no borrar ni reanudar el runtime. |
| R0–R3 | Después de U4 concluido y main 4/4, usar review-preregistration existente con nuevo plan/calendario vigentes, pins separados y retenidos antes de la ejecución, identidad DEMO read-only, recursos y ventana verificados; R1 antes de R2, después R3 sobre copia detenida con autorización específica. | No reutilizar plan expirado; no capturar hasta autorización específica; sin órdenes ni entrenamiento. |
| R4–R5 | Dos sesiones prospectivas separadas, conciliación causal y recursos completos; reproducir artefactos con herramientas canónicas y cotejar cada criterio de §2 y Plan Maestro; publicar matriz de alcance, evidencias, resultados, incertidumbre y limitaciones. | Solo si todos los criterios técnicos se satisfacen: SOLO_VERIFIED_SCOPE para 14.1 read-only; si no, DEFERRED/FAILED. No es aceptación independiente ni G1–G5. |

SOLO_REVIEW_READY, SOLO_ARCHIVE_APPROVED y SOLO_VERIFIED_SCOPE son etiquetas de registro documental, no códigos de salida, permisos de software o bypass. Se preservan los flags de revisión independiente existentes (falsos cuando no existe tercero). La autorización de archivo y la autorización de adquisición son actos separados, explícitos y registrados. Ningún resultado histórico o sintético se promueve retrospectivamente a prueba empírica. La separación de sesiones, pins y herramientas mejora trazabilidad pero no produce independencia humana ni garantiza ausencia universal de escritores.

### Continuidad de ingeniería sin el bloqueo humano

Mientras se reúne evidencia U0–U4, puede prepararse una única tarea offline acotada y sin dependencia de resultados operativos no acreditados (contratos, fixtures sintéticos, análisis estático o pruebas aisladas) que apoye la ruta crítica o prepare una interfaz posterior existente. Documentar por qué no depende de 14.1, no cambiar runtime, permisos, captura, EA o políticas financieras, y no declarar una fase posterior activa/aceptada. No usar datos incidentados como cohorte válida. Priorizar U0–U4 y no repetir tareas ya resueltas. Tras SOLO_VERIFIED_SCOPE y decisión del propietario registrada en #302 se permite avanzar a implementación offline de 14.2, manteniendo pendiente cualquier aceptación que requiera independencia real o evidencia adicional. G1–G5, DEMO transaccional, capital real y lanzamiento quedan fuera de esta excepción.

Fecha de corte: 2026-12-14 (Colombia). Base de software ejecutado: `573ce4f71dbe24fbd9da944ca92ce94f8c0cd4a8`. Referencia de aceptación: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302), [Plan Maestro](GTX_MASTER_ROADMAP.md), [operador nativo](AGENT_NATIVE_MTF_OPERATOR.md) y [CIV](GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md). Estado de fase: **DEFERRED**. Este documento es auxiliar de 14.1, no abre 14.7 ni 14.2, no modifica gates ni autoriza ensayos.

## 1. Evidencia de la campaña terminada del 14 de diciembre

BTCUSD, Windows, MT5 DEMO de solo lectura según registros del operador, 2026-12-14 19:31:10–20:31:10 UTC (14:31:10–15:31:10 Colombia), 60 slots de 60 s, siete temporalidades. El operador ejecutó los auditores oficiales sobre copia detenida. En esta intervención se reabrió el ZIP de 199 entradas, CRC correcto, se recalcularon los SHA-256 del plan/perfil/calendario/traza y se verificaron los 60 triples originales contra el informe terminal: coincidencia de bytes y longitud de artefactos, identidad de slot/plan, y cronología intento/captura/límite. No se ejecutó de nuevo el auditor canónico completo en el entorno del revisor. Los archivos originales y las vinculaciones de cuenta permanecen privados.

| Métrica | Resultado retenido |
|---|---|
| Estado del auditor terminal | TERMINAL_STRUCTURAL_SCREEN_COMPLETE |
| Slots completos/parciales/ausentes | 60/0/0; ningún slot pendiente |
| Intentos/artefactos/recibos cotejados | 60/60/60 |
| Witnesses por frame | 60 cada uno; 420 en total |
| Orígenes únicos M1/M5/M15/M30/H1/H4/D1 | 60/13/5/3/2/1/1; total 85 |
| Conflictos, rechazos, stale/unknown | 0 según auditor |
| Diferencia capture_as_of_utc − due_utc | 31 slots 0 s y 29 slots 1 s; no es latencia de red ni CPU |
| Corte terminal retenido | 1 s después del final previsto |
| Traza host | 249 muestras cada 15 s; 3720,687 s; separación máxima 15,016 s |
| Cobertura del intervalo por extremos de la traza | inicio −56,382 s; final +64,331 s |
| CPU host media / máximo observado | 10,54% / 60% |
| RAM disponible media / mínima | 2,37 / 1,83 GiB |
| Disco disponible mínimo | 183,29 GiB |
| Comparación con política registrada para el piloto | CPU <=85%, RAM >=1,5 GiB, disco >=5 GiB: extremos observados dentro de los límites; no aprobación automática |

La cifra 420 no representa velas nuevas; 85 orígenes son específicos de esta campaña. No sumar sin deduplicación con el piloto dual ni con la campaña interrumpida de 300 slots. Esta última sigue separada: 228 completos, 1 parcial, 1 ausencia ya exigible, 1 abierto al interrumpirse, 69 no exigibles; su inspección no prueba recuperación efectiva. La traza actual es muestreo del host, no uso exclusivo de GTX ni medición continua. La fuente de mercado, autenticidad del calendario, disponibilidad histórica original, salida inequívoca de todos los procesos, reserva de recursos y aceptación independiente no quedan certificadas por estos informes. El estado del informe de recursos es STRUCTURAL_REVIEW_REQUIRED.

### Referencias de integridad (sin publicar originales ni datos de cuenta)

- ZIP: `b68e4b25b4e27f3e0c7eed962fc33b85fc3fd64f7623c0f26e639fc589d8c4a3` (coincide con salida del operador).
- Plan: `6c3ea654021b408a934514d418c627045facc0c1c9218b193c6bedb07a17cb6b` (registrado en conversación antes del inicio; no attestation independiente externa).
- Perfil: `c38b973cb1b3c3e03770dd241b86626a2d8f6e382cc34b17a04752805748bce3`.
- Calendario: `e22b5ac845ee2447733e855560086dcf76db6470f5c8c30a9bf9e6be20393b56`.
- Traza: `d19d23a14408c440ee94184da40100cc96fb355f0e9db83696007aedccb360fd`.
- Auditor terminal (digest interno declarado): `8d45bb7a0fea9043abbca06bf2f761216dbae6ee92be0f85a3359245d53b70a5`.

El commit de software tiene cuatro workflows push success: CI 49282892550, Security 49282892519, MQL5 Windows Verification 49282892549, Reproducible Validation 49282892427. Esta evidencia no se transfiere a futuros heads.

## 2. Protocolo propuesto — no ejecutar todavía

La secuencia siguiente requiere autorización separada del operador, revisión de código y revisión de prerequisitos antes de cada ejecución. No es script de lanzamiento ni aceptación. Se mantienen las rutas oficiales de adquisición y exclusión cooperante; no crear un colector paralelo de mercado. No usar capital real ni enviar/modificar/cerrar órdenes. No interferir con posiciones, EAs o sesiones activas. Si no hay un terminal DEMO dedicado y aislado, detener la preparación.

| ID / caso | Diseño y evidencia esperada | Criterio de revisión |
|---|---|---|
| R0 — Preregistro | Congelar revisión exacta, plan/perfil/calendario y pins independientes retenidos antes de empezar; confirmar identidad DEMO, bloqueo de trading externo Python, reloj externo y offset fresco, volumen, procesos, límites/recursos y ventanas UTC. Definir identificadores separados y presupuesto de cada ensayo. | Sin ambigüedad de identidad, tiempo, permisos ni procesos; no reutilizar calendario expirado. No iniciar si falta un requisito. |
| R1 — Exclusión cooperante | Primero revisar pruebas sintéticas y contrato de lease de operador y rutas legacy. En entorno Windows aislado y autorizado, comprobar rechazo de un segundo escritor cooperante con marcador real, sin abrir otra conexión de adquisición ni alterar el runtime activo. Usar una prueba aislada del mecanismo de exclusión si no se puede garantizar rechazo previo al acceso de mercado. | Rechazo observable, marcador y dueño preservados, ningún artefacto adicional, sin borrado de locks, sin extrapolar a mutex de sistema o procesos no cooperantes. |
| R2 — Interrupción controlada | Campaña de ensayo separada, corta y futura, con punto de intervención preregistrado. Solo sobre el colector de prueba, una interrupción del operador o una falla IPC simulada controlada; no cortar internet global ni matar MT5/Windows. Registrar hora, código de salida, diagnóstico, estado de child/parent y marcador; conservar antes/después. | Fallo visible y fail-closed, ningún dato incierto adoptado, no retry automático; probar salida del worker. Si no puede confirmarse parada, conservar y aislar. |
| R3 — Recuperación verificable | Sobre copia detenida ejecutar inspect-interruption con plan original/pins y confirmación de parada; verificar inventario y tripletas. Verificar restauración en ubicación nueva solo con procedimiento soportado y autorización independiente; si no existe ruta soportada de recuperación, documentar defecto focalizado sin adoptar ni borrar evidencia. | Diferenciar completos, parciales, ausentes y no exigibles; igualdad de originales y consistencia cronológica; ningún backfill, no reanudación silenciosa ni limpieza automática. Una inspección sola no demuestra reinicio. |
| R4 — Continuidad entre sesiones | Nueva ventana prospectiva independiente, adyacente a otra ventana previamente planificada y autorizada, sin solapamiento de slots. Preservar ambos planes y cadenas, registrar intervalos de descanso o indisponibilidad explícitos, comparar catálogo/ledger y deduplicar por origen con disponibilidad causal. La ventana ya terminada del 14/12 no puede prolongarse retrospectivamente. | Dos sesiones consecutivas con reconciliación explícita, ningún origen conflictivo sin cuarentena, ningún gap encubierto ni recepción inventada. |
| R5 — Recursos y dictamen | Muestreo host por ventana completa, límites preregistrados, timestamps y evidencias de procesos; si el criterio requiere medición específica del colector, preparar medición separada y revisada. Verificación de pins, comparación con límites, revisión por tercero independiente de todos los criterios del Plan Maestro/CIV. | Declarar VERIFIED_SCOPE solo por criterio probado; insuficiencias = DEFERRED, fallos = revisión/correctivo focalizado. No aprobar gates por agregación de porcentajes. |

Para cada caso, conservar una ficha con alcance, revisión exacta, autorización específica, ambiente, plan y pins, ventana, método, resultado esperado/observado, artefactos, código de salida, límites y decisión. Mantener logs privados; publicar solamente métricas agregadas y hashes no sensibles. Ante error: detener el ensayo conforme al procedimiento, preservar originales y locks, no reintentar ni reiniciar automáticamente. No ejecutar ninguna de estas pruebas con el presente cambio documental.

## 3. Dictamen de alcance y siguiente trabajo

- Estructura de campaña 60 slots y correspondencia de evidencia: VERIFIED_SCOPE (solo alcance estructural del expediente).
- Recursos observados: dentro de límites registrados para ese piloto; aceptación formal y uso exclusivo del colector pendientes.
- Recuperación efectiva/reinicio, exclusión operativa, continuidad entre sesiones independientes, autenticación de fuente y dictamen independiente: DEFERRED.
- Siguiente trabajo elegible: revisión offline de R0–R4, preregistro de un ensayo aislado y decisión explícita del propietario; después, y solo si se autoriza, ejecución. No hay necesidad de repetir sin cambios la campaña de una hora.
- 14.1 continúa activa y #302 abierta. 14.2 y fases dependientes permanecen congeladas para avance dependiente/aceptación. Horizonte 15.10 intacto. Adquisición nueva, entrenamiento, órdenes, promoción, capital y automatización no autorizados.

## 4. R4-A — Revisión offline de dos ventanas nativas

El catálogo legado D1/R1 valida sus propios diarios; la memoria MTF
agrupa observaciones por perfil/calendario, no acredita independencia ni
continuidad de planes. Para el primer par R4 se añade una pantalla
offline acotada al mismo perfil, calendario y offset retenidos:
`agent_native_mtf_campaign.compare_plan_windows(first_raw, first_sha,
second_raw, second_sha, profile_raw, calendar_raw)`.

Reutiliza los parsers y controles de autoría, incluidos cobertura del
calendario y cierre diario previo; rechaza pin incorrecto, plan duplicado,
ventanas solapadas/invertidas y offset diferente. Informa extremos UTC,
hueco exacto en segundos y slots, adyacencia, y si ambas declaraciones
preceden al primer inicio. Un hueco o declaración tardía no se ocultan;
la salida siempre exige revisión y contiene un digest reproducible.
No se publica ni crea ningún runtime, no consulta MT5 ni acepta informes
de ejecución como sustituto de originales.

Esta pantalla no verifica custodia independiente, orden real de
ejecución, salida del predecesor, ausencia de huecos dentro de cada
ventana, continuidad de mercado ni origen de las observaciones. Dos
ventanas adyacentes pueden tener cierre del primer operador posterior
al inicio del segundo: no deben solaparse procesos para satisfacer
la adyacencia. Registrar cualquier transición no observada como hueco;
no reconstruir recepción. Mantener cada cadena original y usar auditor
terminal y ledger por separado. R4 empírico requiere revisión y
autorización separadas tras R1–R3. No se modifica ningún gate.

## 5. R4-B — Comparación offline de evidencias originales

`agent_native_mtf_campaign.compare_campaign_evidence` recibe los bytes
y pins de dos planes distintos, perfil/calendario compartidos, las
listas originales (slot, bytes, SHA-256) y los dos cortes terminales
retenidos. Reutiliza R4-A, la reconciliación por campaña y el ledger
canónico; exige cortes terminales ordenados y presupuestos agregados,
rechaza un artefacto repetido, asignado a otro slot o alterado. Los
informes de cada campaña permanecen separados. El ledger derivado
deduplica orígenes, conserva witnesses y señala variantes conflictivas,
incluidas las compartidas entre campañas. Los huecos del plan y las
ausencias de evidencia se mantienen distintos; se informa la diferencia
entre el primer corte y el inicio del segundo. El informe es reproducible
y no autoriza ninguna operación.

Esta API de investigación offline no lee directorios ni valida recibos,
checkpoints o salida de procesos: solo acepta inventarios de originales
y cortes suministrados por el revisor. Requiere auditoría de las cadenas
originales por separado, custodia independiente, evidencia de transición
y revisión empírica antes de aceptar R4. No confundir origen compartido
con una vela nueva, ni adyacencia de plan con continuidad operativa.
Límite conjunto: 512 artefactos y 64 MiB de entrada, sujeto al límite de
salida del ledger. No entrenar, reanudar, rellenar huecos ni abrir 14.2.
Diez instancias de regresión sintética cubren deduplicación, hueco,
parcial, conflicto, inventario vacío, asignación, pin, corte y presupuesto.

## 6. R5-C — Verificación exacta del informe local preregistrado

La selección R1-A/R2-A/R3-A de 15 casos corresponde exclusivamente al
checkout operativo `573ce4f71dbe24fbd9da944ca92ce94f8c0cd4a8`. El
conteo global de pytest no basta: un XML con 15 pruebas distintas o
duplicadas podría aparentar éxito. La API offline
`agent_native_mtf_operator.review_local_resilience_report(raw,
expected_sha256, checkout_revision=...)` exige bytes originales
UTF-8 (máximo 256 KiB), pin externo, revisión declarada exacta,
una suite y las 15 identidades de prueba con sus parámetros concretos.
Rechaza inventario distinto, duplicados, ausencias, fallos, errores,
omisiones y declaraciones XML innecesarias. No conecta a MT5 ni escribe
archivos. El informe derivado no expone stdout, hostname ni rutas.

Conservar además logs, salida del proceso, revisión verificada en el
host, hora, plataforma, marker antes/después y hashes independientes.
El XML por sí solo no autentica ejecución ni plataforma; el estado
siempre requiere revisión. No se transfiere este inventario a futuras
revisiones, que deben preregistrarse por separado. Veinticuatro instancias
sintéticas de regresión cubren el caso positivo, inventario falso, XML
inválido y metadatos anidados. Los elementos properties solo admiten
hijos property sin descendientes; system-out/system-err solo texto.
No se ignoran subárboles que puedan ocultar pruebas o resultados. No se han ejecutado las 15 pruebas locales del operador con
este cambio, ni se modifica el criterio de aceptación.

## 7. R3 — Entrega al revisor del incidente de lanzamiento del 15/12

Este anexo operacionaliza R2/R3 del protocolo, no crea otro gate ni
cambia R4-A/R4-B. Referencias: [incidente y custodia](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7736544253),
[comprobación local](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7736589921),
[41 casos locales](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7737505860)
y [cierre del validador](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7737837041).
Estos enlaces registran comprobaciones anteriores; no son un dictamen
independiente del host. El revisor debe cotejar los originales en custodia
privada, no confiar únicamente en los comentarios o capturas.

### Alcance y resultado pendiente

- El incidente reportado ocurrió antes de la primera adquisición: espera
  de 324 segundos frente al límite de 60, salida 2, cero tripletas y
  seis slots NOT_DUE al corte. El marcador global quedó retenido.
- PR #355 corrige el lanzamiento prematuro; PR #356 amplía la revisión
  estructural del informe local. Se han comunicado 15+41 casos locales
  sintéticos aprobados. Ninguno prueba una recuperación efectiva de MT5.
- Decisión actual: **DEFERRED**. No se dispone de dictamen independiente
  de salida del operador y ausencia de escritores pertinentes. No se
  autoriza archivar el marcador, iniciar otro ensayo ni reanudar el anterior.

### Ficha de revisión (completar fuera del repositorio)

| Campo | Evidencia requerida |
|---|---|
| Identidad y alcance del revisor | Persona distinta del ejecutor, fecha UTC, acceso a originales y al host; declarar relación y limitaciones. |
| Revisión y plan | SHA exacto del checkout del incidente, bytes originales del plan, perfil y calendario y pins retenidos antes de la ejecución. |
| Cronología | Transcript original, código de salida, cutoff y hora prevista; comprobar que el incidente precede a la primera ventana. |
| Inventario y cadena | Recomputar SHA-256 de los originales y copias, revisar manifiesto y checkpoint, ausencia de intentos, recibos o artefactos ambiguos. |
| Marcador | Cotejar bytes del marcador global actual y copia preservada con el pin retenido; no sustituir ni editar el archivo. |
| Procesos | Comprobación independiente, contemporánea, de finalización de operador/worker y ausencia de colectores pertinentes. Identificar procesos mediante ejecutable, propietario, PID y hora de inicio cuando sea accesible; revisar otras sesiones/instalaciones y tareas programadas relevantes. El filtro por nombre aislado y la ausencia de python.exe no son prueba universal. No detener procesos ajenos ni cerrar MT5 por inferencia. |
| Exclusividad | Confirmar con operador y otros usuarios pertinentes que no se iniciarán escritores durante la revisión y posible archivo supervisado. Si no puede garantizarse, diferir. |
| Dictamen | ARCHIVE_MARKER_APPROVED o DEFERRED; razones, hallazgos, alcance temporal, evidencia revisada y responsable. |
| Autorización | Aprobación explícita del propietario para el archivo supervisado del marcador identificado, separada de cualquier permiso de adquisición. |

No publicar nombres privados, identificadores de cuenta, rutas de usuario,
comandos completos de procesos ni credenciales. Conservar evidencia
detallada y dictamen en custodia privada; registrar solo alcance,
limitaciones, resultado y digests no sensibles en #302.

### Secuencia tras la revisión

1. Si falta evidencia o existe duda de propiedad/procesos, mantener
   DEFERRED y conservar todo. No generar certificados sintéticos para
   sustituir observación del host.
2. Si el dictamen y autorización son favorables, revalidar inmediatamente
   exclusividad, identidad y bytes del marcador. Preparar un procedimiento
   separado de archivo manual sin sobrescritura, conservar original y
   copia, y verificar la identidad del archivo archivado. Si cambia el
   estado entre revisión y acción, detenerse. Este anexo no es un
   comando de desbloqueo ni implementa la operación.
3. Solo después del archivo revisado y del postmerge aprobado, evaluar
   R0 de un ensayo nuevo y separado: calendario vigente, pins, recursos,
   identidad DEMO dedicada y bloqueo de órdenes. Conservar checkout y
   runtime previos. No reutilizar el plan expirado.
4. Preregistrar seis slots y la intervención después de dos completos.
   Preparar e inicializar antes del inicio; esperar externamente sin
   lease hasta una ventana compatible con el límite de 60 s. Si falla
   algún control o el tiempo vence, detener y preservar, sin retry.
5. Solo con autorización específica de nueva adquisición, ejecutar el
   ensayo mediante la ruta oficial. Revisar salida, cadena retenida y
   copia detenida. Una interrupción visible sin salida inequívoca del
   worker no acredita R3. No reanudar automáticamente.
6. R4 empírico posterior: dos planes independientes y revisión de la
   transición. No iniciar el segundo escritor para forzar adyacencia;
   registrar huecos. R5 emite el alcance comprobado, no un GO implícito.

Este anexo no requiere repetir las 56 pruebas locales ya comunicadas,
no cambia código, permisos, política, datos, horizonte 15.10 ni
automatización. 14.1 sigue DEFERRED y 14.2 permanece congelada.


## 8. R3-D — Restauración offline de evidencia retenida (candidato)

La API `restore_stopped_evidence` y el subcomando `restore-evidence`
reconstruyen en un directorio nuevo los bytes de una copia detenida,
incluidos tripletas completas, archivos parciales, checkpoint y lock si
existen, sin adoptar datos ambiguos. Exigen confirmaciones explícitas de
copia detenida y restauración offline y un pin de inspección retenido
independientemente. Reutilizan el inspector canónico antes y después,
verifican tamaño y SHA-256 de cada archivo copiado y publican
`restore-complete.json` solo tras las comprobaciones. Los originales se
mantienen intactos; ante fallo se conserva el destino parcial sin sello.
No se sobrescribe un destino ni se escribe dentro del origen.
Todos los nombres del runtime se prefijan con `retained-`; la carpeta
restaurada carece de manifest.json y clock.json operativos y no puede
usarse directamente como runtime. No se libera ningún marcador global,
no se cambia el reloj, no se reconstruyen receipts faltantes ni se
habilita un reinicio. La equivalencia por bytes no garantiza una
instantánea atómica frente a escritores no cooperantes ni durabilidad
ante pérdida de energía.

Uso futuro exclusivamente sobre copia detenida revisada, con
autorización específica e independiente conforme a §7, no sobre el
runtime operativo. Ejemplo de contrato (rutas y pin son marcadores
de posición, no un comando listo para ejecutar):

    python -m scripts.agent_native_mtf_operator --plan PLAN --plan-sha256 PIN --profile PROFILE --calendar CALENDAR restore-evidence --runtime STOPPED_COPY --destination NEW_EVIDENCE_DIR --inspection-sha256 INSPECTION_PIN --confirm-stopped-copy --confirm-offline-restore

Las confirmaciones no son atestaciones de salida de procesos ni
autorizaciones por sí solas. El ensayo sintético y la restauración
offline no acreditan recuperación operativa/reinicio empírico R3.
No cambia §7 ni la aceptación 14.1 (DEFERRED); no iniciar adquisición.


La prueba integrada sintética R3 cubre dos variantes (interrupción
entre slots e intento parcial después de dos tripletas completas):
restauración en destino no ejecutable, exclusión por marcador retenido,
nuevo plan no solapado y adquisición simulada solo tras una acción de
archivo manual en un directorio desechable del fixture. La acción del
fixture no implementa un desbloqueo productivo, no simula un dictamen
independiente y no toca LOCALAPPDATA. Comprueba que origen, archivo
offline y marcador archivado conservan exactamente sus bytes y que el
plan nuevo no rellena el slot anterior. No sustituye el ensayo empírico
R2/R3, ni autoriza ejecutar el ejemplo.
