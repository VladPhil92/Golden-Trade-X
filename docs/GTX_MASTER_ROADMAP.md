# Golden Trade X — Plan Maestro de Desarrollo y Lanzamiento

## CEP-04R.4 — Paradas R2 en el CLI (17 diciembre 2026)

#411 integrado en `c8f8eb5`. [Candidato en borrador](GTX_CEP04R4_CLI_STOPS.md): límite de dos observaciones, plazo duro y guardia de recursos conectados a `run`, opt-in y las tres juntas. Pruebas sintéticas; sin ensayo. #302 DEFERRED, 14.2 congelada.

## CEP-04R.3 — Guardia de recursos (17 diciembre 2026)

#410 integrado en `626222a`, cinco checks PR y cuatro postmerge aprobados. [Candidato offline de guardia](GTX_CEP04R3_RESOURCE_GUARD.md), integrado en #411. No conecta actuador; #302 DEFERRED, 14.2 congelada.

## CEP-04Q — Revisión del expediente prospectivo R0/R1 (17 de diciembre de 2026)

[Guía y comandos](GTX_CEP04Q_R1_EVIDENCE_REVIEW.md) · [Verificador](../scripts/cep04_r1_evidence_review.py) · [Pruebas](../tests/test_cep04_r1_evidence_review.py)

Candidato offline de 14.1. Vincula los originales y pins de R0 con el expediente de los cuatro casos Windows de exclusión cooperante, la revisión exacta declarada y el orden temporal previo a T − 80 s. Aprobaron 73 pruebas locales en Linux con unittest, incluidas diez nuevas. No acredita ejecución, exclusividad ni reloj externo. Pendientes CI y revisión del candidato. El operador debe renovar el calendario de sesiones, preparar R0 y conservar evidencia R1. #302 continúa DEFERRED.

## CEP-04P — Ensayo sintético de arranque y parada (17 de diciembre de 2026)

[Protocolo](GTX_CEP04P_LAUNCH_REHEARSAL.md) · [Verificador](../scripts/cep04_launch_rehearsal.py) · [Pruebas](../tests/test_cep04_launch_rehearsal.py)

Componente offline de 14.1. Reproduce R0, la solicitud de monitor y la decisión de arranque de BTCUSD con evidencia sintética. Verifica la misma decisión contra el diario sellado y dos observaciones completas hasta la solicitud de parada. Se aprobaron 63 pruebas locales de regresión en Linux, incluidas 17 nuevas. Integrado por [#402](https://github.com/VladPhil92/Golden-Trade-X/pull/402) en `5e2e87e8ee7f6348af607b0578a0b09c51f8a1a1` con los cuatro flujos posteriores aprobados. #302 continúa DEFERRED y 14.2 permanece congelada.

## CEP-04O — Revisión de la parada con el monitor de recursos (17 de diciembre de 2026)

[Contrato](GTX_CEP04O_MONITORED_STOP.md) · [Verificador](../scripts/cep04_monitored_stop.py) · [Pruebas](../tests/test_cep04_stop_target.py)

Componente offline de 14.1. Coteja el diario sellado con la traza completa, obtiene mediciones disponibles en cada corte y vincula la decisión de parada con la segunda copia y el diario de parada. Se aprobaron 46 pruebas locales en Linux, incluidas 17 nuevas. Integrado por [#396](https://github.com/VladPhil92/Golden-Trade-X/pull/396) en `0ebdb38bbd0b628fd22d4d011c019912a4040271`, con los cuatro flujos posteriores aprobados. No demuestra cobertura continua ni salida real de procesos. #302 sigue DEFERRED y 14.2 permanece congelada.

## CEP-04N — Decisión de parada tras dos observaciones (17 de diciembre de 2026)

[Contrato](GTX_CEP04N_TRANSITION.md) · [Verificador](../scripts/cep04_stop_target.py) · [Pruebas](../tests/test_cep04_stop_target.py) · [Ficha R0 actualizada](audits/GTX_R0_PREREGISTRO_FICHA_20261216.md)

Componente offline de 14.1. Dos copias sintéticas determinan el paso de observación a solicitud de parada. La prueba conecta los recibos verificados con el diario de una única entrega simulada y su revisión final. Se aprobaron 29 pruebas locales en Linux. Integrado por [#393](https://github.com/VladPhil92/Golden-Trade-X/pull/393) en `e4819d81b0f4933224962e1b9cbe73593bcc5fe4`, con los cuatro flujos posteriores aprobados. La evidencia histórica de U3/U4 quedó conciliada documentalmente. El calendario de sesiones debe renovarse y los controles del equipo deben repetirse antes de otro ensayo. #302 continúa DEFERRED.

## CEP-04M — Cotejo de la parada con dos observaciones completas (16 diciembre 2026)

[Verificador](../scripts/cep04_stop_target.py) · [Pruebas](../tests/test_cep04_stop_target.py) · [Contrato](GTX_CEP04M_STOP_TARGET.md)

Revisión offline de una copia detenida. Vincula los recibos originales de las dos primeras observaciones al diario de parada, exige siete marcos por observación y rechaza intervalos adicionales o incompletos. Diez pruebas nuevas y trece de entrega aprobadas localmente en Linux con datos sintéticos. Integrado por [#388](https://github.com/VladPhil92/Golden-Trade-X/pull/388) con cuatro flujos posteriores aprobados. El instante real de parada y la salida de los procesos siguen requiriendo comprobación externa. 14.1 / #302 permanece DEFERRED, sin activar 14.2.

## CEP-04L — Revisión posterior de entregas conservadas (16 diciembre 2026)

[Implementación](../scripts/cep04_delivery.py) · [Pruebas](../tests/test_cep04_delivery.py) · [Contrato](GTX_CEP04L_RECONCILIATION.md)

La revisión reconstruye el recibo desde el ZIP y las huellas externas, coteja sus bytes y verifica los dos enlaces en modo de lectura. Se aprobaron 13 pruebas locales en Linux. Integrado por [#387](https://github.com/VladPhil92/Golden-Trade-X/pull/387) en `04f15f86cdbf1124b46cddf88f09ffe2941bb7de`. Los cuatro flujos posteriores a la integración se completaron correctamente, incluido [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49889061162). La revisión deja 14.1 / #302 en DEFERRED y mantiene congelada 14.2.

## CEP-04K — Entrega offline de evidencia de parada (16 diciembre 2026)

[Implementación](../scripts/cep04_delivery.py) · [Pruebas](../tests/test_cep04_delivery.py) · [Contrato](GTX_CEP04K_DELIVERY.md)

La entrega une la verificación del manifiesto y ZIP, la reproducción del diario y la comprobación posterior de la publicación. Integrado por [#386](https://github.com/VladPhil92/Golden-Trade-X/pull/386) en `b6643b51dcd8ea71386415ac3c86a8fea0917bac`. Los cuatro flujos posteriores a la integración pasaron, incluido el trabajo de Windows en [CI](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49882809389). Sigue vigente 14.1 / #302 DEFERRED. Sin autorización de adquisición, entrenamiento u órdenes.

## CEP-04J — Diario de parada write-ahead y backend Windows (16 diciembre 2026)

Integrado por [#385](https://github.com/VladPhil92/Golden-Trade-X/pull/385) en `8bf740f` con cuatro workflows postmerge aprobados. Véanse el [runner y diario](../scripts/cep04_stop_runner.py), [backend Windows](../scripts/cep04_windows_stop.py), [pruebas](../tests/test_cep04_stop_runner.py), [contrato](GTX_CEP04J_STOP_RUNNER.md). La intención de parada se persiste (fsync) antes de la entrega; un fallo entre intención y entrega queda como `delivery_unknown` sin reintento. Un solo CTRL_BREAK a un grupo de procesos sintético; salida observada con handles abiertos antes de la entrega. El propietario ejecutó las tres pruebas nativas en Windows 11 sobre ese commit. Las tres pasaron y la revisión del diario confirmó una única entrega y la salida controlada de ambos procesos sintéticos. No acredita R2/R3, no integra el colector. #302/14.1 DEFERRED; sin capturas, órdenes, entrenamiento ni cambios de autoridad.


## CEP-04I — Endurecimiento de publicación nativa Windows (16 diciembre 2026)

#380 postmerge 4/4 success; #381 integrado en main `9ae3426a7a2eecbba840668f3dc2571833513087`, 4/4 exact-head y revisión Codex sin hallazgos sobre 13aa352; paso nativo NTFS aprobado en PR y postmerge, CI agregado postmerge aún pendiente al preparar candidato. [Adaptador endurecido](../scripts/cep04_windows_publication.py), [regresiones](../tests/test_cep04_windows_publication.py), [contrato](GTX_CEP04I_WINDOWS_HARDENING.md). Ruta local estricta, rechazo de componentes ambiguos, apertura de cada ancestro sin seguir reparse final y retención de handles sin delete-sharing; cotejo de volumen. Solo error 2 al abrir en lectura acredita ausencia, no fallos posteriores. 24 passed / 7 skipped en Linux (0.08 s); cinco blobs cotejados; cuatro nuevas pruebas nativas de junction e interrupción requieren Windows CI. No certifica durabilidad física, seguridad ante concurrencia hostil ni custodia independiente; conserva exigencia de directorio confiable/exclusivo. #382 no modificado. Pendiente CI/revisión exact-head, evidencia nativa y postmerge de base. Tras integración, evaluar contrato de entrega offline acotado y precondiciones nativas del colector sin conectarlo. #302/14.1 DEFERRED; sin capturas, órdenes, entrenamiento ni cambios de autoridad.


## CEP-04H — Candidato de publicación nativa Windows/NTFS (16 diciembre 2026)

#379 postmerge 4/4 success. #380 integrado en main `cd21caf13ac8cb1bc53f2a0217086d18fee65e57`, 4/4 exact-head y Codex sin hallazgos sobre 04ab051; postmerge pendiente. Candidato aislado [módulo](../scripts/cep04_windows_publication.py), [suite](../tests/test_cep04_windows_publication.py), [contrato](GTX_CEP04H_WINDOWS_PUBLICATION.md). Reutiliza verificador ZIP y nombres CEP-04G; handle de directorio local NTFS, CreateFileW sin seguir reparse final, identificación de volumen/archivo, CREATE_NEW, flush y hardlink sin reemplazo, diagnóstico sin retry. Linux 8 pruebas aprobadas, 3 nativas omitidas (0.06 s); cinco blobs cotejados. Se agrega suite al job Windows requerido de CI, sin debilitar gates. No certifica Windows hasta ejecutar pruebas nativas, ni resistencia a carreras adversarias, seguridad de ancestros, durabilidad física o integración del colector; exige directorio confiable/exclusivo. Pendiente postmerge de base, CI y revisión exact-head; siguiente paso: endurecer y validar nativamente reparse/fallos, antes de cualquier adaptación operativa. #302/14.1 DEFERRED; sin adquisición, órdenes, entrenamiento ni cambios de autoridad.


## CEP-04G — Publicación POSIX de evidencia verificada (16 diciembre 2026)

#379 integrado en main `1663c5de4f384d2c49ff000bf39b8c2fa4c07ec7`; cuatro workflows exact-head aprobados y Codex sin hallazgos. Candidato aislado [módulo](../scripts/cep04_publication.py), [pruebas](../tests/test_cep04_publication.py) y [contrato](GTX_CEP04G_POSIX_PUBLICATION.md). Reutiliza CEP-04E/F para rechazar ZIP antes de tocar almacenamiento; creación exclusiva, fsync, cotejo SHA-256, publicación por enlace duro sin reemplazo y diagnóstico mediante el mismo descriptor de directorio. 18/18 pytest sintéticos aprobados en Linux (0.09 s), cuatro blobs cotejados. Ambos nombres comparten inode; no son copias independientes. Directorio confiable y exclusivo, filesystem compatible; sin limpieza, reintento ni adopción automática. Windows explícitamente no soportado; no se certifica durabilidad física ni operación nativa. Pendiente postmerge de base, CI/revisión exact-head e integración. Próxima ingeniería tras aceptación: adaptador Windows/NTFS aislado y pruebas nativas de identidad, reparse points y publicación sin reemplazo. #302/14.1 DEFERRED; sin adquisición, órdenes, entrenamiento o cambios de autoridad.


## CEP-04F — Revisión offline acotada de ZIP (16 diciembre 2026)

#378 integrado en main `2feda9c4620ec30c746210e1f1c39902fae7153a` (4/4 workflows exact-head y Codex sin hallazgos). Se prepara candidato aislado [adaptador](../scripts/cep04_zip_review.py), [pruebas](../tests/test_cep04_zip_review.py) y [contrato](GTX_CEP04F_ZIP_REVIEW.md), reutilizando manifiesto CEP-04E y patrón de lectura sin extracción del verificador de escala existente, sin modificarlo. Pines externos ZIP/manifiesto, inventario exacto, rechazo de NUL/alias, entradas no regulares, flags/métodos no admitidos, presupuesto declarado y lectura acotada con CRC de zipfile. 34/34 pytest sintéticos aprobados (0.09 s), hashes Git cotejados de módulo, suite y dependencia integrada. Límites de prototipo, no certificación de consumo RAM ni de codificación ZIP exhaustiva. No lectura/escritura de originales ni extracción; no prueba autenticidad/custodia/aceptación. Pendiente postmerge de base, resolución de cola #377, CI y revisión exact-head. Siguiente trabajo tras integración: adquisición de bytes retenidos de archivo ordinario y publicación/recuperación offline verificable sin sobrescribir originales. #302/14.1 DEFERRED; sin capturas, órdenes, entrenamiento o cambio de autoridad.


## CEP-04E — Contrato offline de manifiesto de evidencia (16 diciembre 2026)

#376 integrado en main `9d4991b60d6049a631438bf437c9f44c39c8d617`; 4/4 workflows exact-head y revisión Codex sin hallazgos sobre cd9726d. Postmerge de base pendiente (2/4 success al preparar); #377 de calendario sigue separado, sin cambios. Se publica candidato aislado [módulo](../scripts/cep04_evidence_manifest.py), [pruebas](../tests/test_cep04_evidence_manifest.py) y [protocolo](GTX_CEP04E_EVIDENCE_MANIFEST.md): inventario esperado externo, bytes inmutables, manifiesto canónico SHA-256 sin autorreferencia, pin retenido separado, reconstrucción exacta y rechazo de rutas ambiguas, faltantes, duplicados y alteraciones. 29/29 pytest sintéticos aprobados (0.07 s); blobs publicados cotejados. Presupuestos conservadores de prototipo, no límites operativos aprobados. No se escribe ni lee archivo real, no se genera/extracción ZIP, no se acredita autenticidad, interrupción o aceptación operativa. Pendiente postmerge de base, resolución de cola, CI exact-head y revisión; siguiente paso tras integración: evaluar reutilización de empaquetado existente y adaptador ZIP acotado sin extracción. #302 / 14.1 DEFERRED; sin nuevas capturas, órdenes, entrenamiento ni modificación de autoridad.


## CEP-04D — Correctivo de coherencia previo a CEP-04E (16 diciembre 2026)

Base main `18c1c72c40d8079938a016da8a0a72648a7b1a2b` (#375, calendario de investigación sin aprobar). #374 integrado, cuatro workflows exact-head y cuatro postmerge success; el comentario Codex disponible corresponde al head anterior f413054, no al definitivo 30dcabe. Se corrige la aceptación ambigua de salida del worker antes de solicitud o confirmación de entrega: diferir y preservar sin reintento; salida worker-first tras confirmación válida, regresión diferida. [Contrato](GTX_CEP04D_STOP_HANDOFF.md). 25/25 pytest sintéticos aprobados en entorno aislado; blobs del módulo y pruebas cotejados con GitHub. Candidato único en `gtx/cep04d-worker-exit-guard-20261216`; pendiente CI de base completo, revisión exact-head, CI integral y eventual integración. No sustituye ensayo Windows ni prueba causal de parada. #302 / 14.1 DEFERRED; no nuevas capturas, entrenamiento, órdenes o cambios de autoridad. CEP-04E (empaquetado sin autorreferencia) sigue pendiente hasta revisión e integración del correctivo.


## CEP-04D — Contrato offline de entrega de parada (16 diciembre 2026)

Ampliación del único candidato CEP-04C, rama `gtx/cep04c-monitor-adapter`; [modelo de parada](../scripts/cep04_stop_handoff.py), 21 casos sintéticos aprobados con blobs de código cotejados y [protocolo](GTX_CEP04D_STOP_HANDOFF.md). Solicitud consultiva única, dos pins distintos, identidad de sesión, confirmación coherente de salida padre/worker, código 130 y marcador retenido; diferir ante timeout o contradicción. Gracia sintética de 5 s no autorizada como límite operativo. No es señal real, prueba de proceso Windows, verificación de tripletas ni persistencia de control. Pendiente CI exact-head, revisión e integración posterior. #302/14.1 DEFERRED; sin nuevas capturas, órdenes, entrenamiento o reintentos. Próximo componente aislado: validación de empaquetado de evidencia sin autorreferencia y sin modificar originales, después de revisión de candidato.


## CEP-04C — Adaptador de monitor offline (16 diciembre 2026)

Candidato sobre main `6b62f49a68ad2db9b4645bdfa9b949293bc63f1a` (#371 integrado, postmerge todavía pendiente al corte). Se prepara [adaptador de diario incremental](../scripts/cep04_monitor_adapter.py), 11 instancias sintéticas y [protocolo](GTX_CEP04C_MONITOR_ADAPTER.md). Conserva cada muestra antes de notificar recepción, registra alertas antes de diferir, y coteja el informe canónico antes del sello. No se modifica el monitor operativo, runtime, CLI ni EA; no se acredita cobertura continua o detención de procesos. Pendiente postmerge de base, CI y revisión del candidato. #302 / 14.1 continúa DEFERRED; sin capturas, entrenamiento ni órdenes. La siguiente preparación, tras revisión de este candidato, es el contrato de entrega de parada y comprobación de salida del worker con procesos sintéticos.


## CEP-03 — Consolidación offline del expediente R0 (15 diciembre 2026)

Base `99c00fe6d3990b634b238379f414747b106d8003` (#368), cuatro workflows postmerge success. CEP-02 ingeniería integrada; #227 sigue abierto por verificación nativa PowerShell y protección administrativa efectiva. CEP-03 es la única preparación offline; #302 / 14.1 W02 sigue DEFERRED. Se añade [reproducción aislada del informe R0 retenido](../scripts/cep03_r0_retained_review.py), que coteja SHA-256 de transporte, reproduce el informe mediante la función canónica con su fecha original, exige igualdad de JSON canónico (incluidos tipos y flags) y repite la pantalla prospectiva con un reloj suministrado no regresivo. Rechaza alteraciones, duplicados, pins incompatibles y ventanas iniciadas; 24 instancias de regresión previstas. No se modifica runtime, CLI de adquisición ni permisos; no se crea un nuevo lanzador. El resultado R0_RETAINED_REPORT_MATCH_REVIEW_REQUIRED no prueba reloj externo, custodia independiente, identidad DEMO, recursos o exclusividad ni autoriza capturas, entrenamiento u órdenes.

Antes de cualquier R0 operativo, completar [ficha de entrega y controles](GTX_CEP03_R0_HANDOFF.md), conservar archivo U4 y checkout anterior, usar una revisión exacta certificada y conservar originales y pins privados. No inventar calendario, offset, ventanas ni condiciones de recursos. La integración del paquete requiere cuatro gates exact-head, revisión y decisión del propietario, postmerge; no equivale a aceptación R0. CEP-04 permanece pendiente hasta decisión de continuidad documentada.


## CEP-02 — Auditoría de gobernanza offline (15 diciembre 2026)

CEP-01 integrado por #367, main `22893ec5da65efbdcff7318b36c7296a55a36c65`, cuatro workflows postmerge success; el expediente #366 permanece abierto para remediación nativa de riesgo financiero. CEP-02 es la única preparación offline actual, vinculada a [#227](https://github.com/VladPhil92/Golden-Trade-X/issues/227). Se incorpora [verificador de protección clásica](../scripts/cep02_verify_branch_protection.py), 28 fixtures aislados, y se reemplaza el configurador PowerShell por una entrada de solo lectura con política de aprobación explícita y propagación de estado. No se aplican reglas automáticamente, no se cambian gates y no se declara protección efectiva. Se preservan reglas más estrictas y exigencias de revisión independiente no acreditadas. [Protocolo y límites](../.github/GOVERNANCE.md#cep-02--verificación-de-protección-clásica-15-diciembre-2026). Candidato pendiente de CI exact-head, revisión, decisión de integración y postmerge. Requiere comprobación nativa del wrapper y evidencia administrativa efectiva separada antes de cerrar #227. #302 continúa DEFERRED; sin nuevas capturas, entrenamiento, órdenes o autoridad financiera; no activar CEP-03 hasta decisión de continuidad documentada.


## CEP-01 — Preparación correctiva offline de riesgo financiero (15 diciembre 2026)

Expediente [#366](https://github.com/VladPhil92/Golden-Trade-X/issues/366). Base inspeccionada [3c4210ed](https://github.com/VladPhil92/Golden-Trade-X/commit/3c4210edba48d9d82d0d20014811ddd8585dc427), cuatro workflows push success. Paquete único compatible con #365: análisis estático y fixtures sintéticos, sin dependencia de aceptación 14.1 ni de datos reales. No abre 14.4 ni modifica EA, runtime, presets, límites, workflow, permisos, órdenes, capturas o entrenamiento. #302 sigue DEFERRED y R0 es el siguiente paso operativo. G1–G5 permanecen sin acreditación.

| ID / prioridad | Evidencia estática y contraejemplo sintético | Invariante requerida para remediación futura |
|---|---|---|
| CEP-01-A / P0 | [EA 655–739](https://github.com/VladPhil92/Golden-Trade-X/blob/3c4210edba48d9d82d0d20014811ddd8585dc427/MQL5/Experts/GoldenTradeX/GoldenTradeX.mq5#L655-L739) dimensiona lote y RR antes de [OrderManager 103–130 y 245–277](https://github.com/VladPhil92/Golden-Trade-X/blob/3c4210edba48d9d82d0d20014811ddd8585dc427/MQL5/Include/GoldenTradeX/OrderManager.mqh#L245-L277), que puede alejar SL sin recalcular volumen. Modelo BUY/SELL: presupuesto 100, pérdida 200, RR 2 a 1. Controles sin ajuste conservan 100 y RR 2. | Geometría ejecutable final primero, después sizing, RR y margen; rechazo si el presupuesto o RR no se cumple; prueba de riesgo confirmado y tratamiento de slippage. |
| CEP-01-B / P0 | [RiskManager 319–353](https://github.com/VladPhil92/Golden-Trade-X/blob/3c4210edba48d9d82d0d20014811ddd8585dc427/MQL5/Include/GoldenTradeX/RiskManager.mqh#L319-L353): lectura/cálculo/escritura separados. Dos intenciones de 1% observan simultáneamente cap 1,5%; 2% supera cap. Otro interleaving registra 0,8% y 0,7% pero agrega solo 0,7%. | Reserva atómica por cuenta/intención antes del envío; reconciliar parciales/estados desconocidos y reinicios sin liberación ni reintento ciegos. |
| CEP-01-C / P0 | [RiskManager 399–425](https://github.com/VladPhil92/Golden-Trade-X/blob/3c4210edba48d9d82d0d20014811ddd8585dc427/MQL5/Include/GoldenTradeX/RiskManager.mqh#L399-L425): si OrderCalcMargin falla o el resultado no es positivo, omite guard y puede devolver volumen positivo. Modelo incluye false, cero, negativo y NaN; control válido positivo. | Rechazar margen no verificable o no finito y validar margen del volumen final; prueba nativa de fallo inyectado sin envío. |

Suite de caracterización: [test_cep01_financial_risk_characterization.py](../tests/test_cep01_financial_risk_characterization.py), 15 instancias previstas. Los anclajes al código legacy requieren revisión intencional y sustitución por regresiones nativas al corregir cada defecto; no son requisitos para perpetuar el comportamiento defectuoso. Modelos deliberadamente simplificados (P&L lineal, sin costes ni ejecución MT5), no reproducción del bróker ni prueba de remediación. Las pruebas que pasan confirman el contraejemplo, no su resolución. Aceptación del paquete: CI y revisión automatizada del head exacto, decisión del propietario y verificación postmerge; mantener #366 abierto para remediación y pruebas nativas antes de cualquier autorización transaccional. Estado del paquete en este documento: candidato pendiente de checks y revisión; no inferir aceptación de fase o de gates. CEP-02 y demás paquetes no se activan por este registro.


## Enmienda propuesta de gobernanza unipersonal — 15 diciembre 2026

El propietario solicita continuidad de desarrollo sin un segundo humano. La [enmienda de validación unipersonal](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md#enmienda-propuesta--validación-unipersonal-verificable-15-diciembre-2026) entra en vigor solo tras revisión exact-head, CI e integración. Establece verificación reproducible con declaración explícita propietario=operador=revisor, revisión automatizada de código y evidencia privada preservada, sin simular independencia mediante otra cuenta. Para 14.1 DEMO read-only, SOLO_VERIFIED_SCOPE permite cerrar únicamente el alcance técnico probado, tras R0–R5 y decisión registrada del propietario, sin certificar revisión humana independiente, sin acreditar G1–G5 ni autorizar operaciones. Mientras tanto se admite una sola preparación offline que no dependa de aceptación ni de datos no acreditados; 14.1 sigue única fase activa. Las notas históricas de congelación se interpretan en ese alcance limitado; no se avanza en aceptación dependiente. No se modifica el horizonte 15.10, los criterios técnicos, el interlock, los límites de riesgo, los gates financieros ni la autoridad para órdenes, entrenamiento o capital. Las exigencias de independencia real de validación financiera y de producción se mantienen explícitamente no satisfechas si no existe evidencia que las acredite.

## Corte operativo — 14 de diciembre de 2026 (Colombia)

Base de software ejecutada [573ce4f](https://github.com/VladPhil92/Golden-Trade-X/commit/573ce4f71dbe24fbd9da944ca92ce94f8c0cd4a8), cuatro workflows push exitosos. **Única fase activa 14.1 / W02 / [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302), DEFERRED.** Este corte prevalece sobre cortes históricos sin alterar criterios ni horizonte 15.10.

Campaña nativa BTCUSD en Windows/MT5 DEMO read-only: 60/60 slots completos, 420 witnesses, 85 orígenes únicos (60/13/5/3/2/1/1), sin conflictos ni slots parciales/ausentes según auditor. Revisión del ZIP original: CRC, pins y 60 triples cotejados; traza de 249 muestras con CPU máxima 60%, RAM libre mínima 1,83 GiB, disco libre mínimo 183,29 GiB; extremos observados dentro de límites del piloto. La traza es muestreo host, no medición exclusiva o continua; no implica autenticación de fuente ni aceptación independiente.

Consúltese el [dossier agregado y protocolo de resiliencia 14.1](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md), que separa los resultados de esta campaña de los pilotos e incidentes anteriores. Próxima secuencia vinculada a los criterios existentes: revisión offline/preregistro R0, exclusión cooperante R1, interrupción controlada R2 y recuperación R3, continuidad entre sesiones prospectivas R4, recursos y dictamen independiente R5. Los ensayos requieren autorización expresa y dedicada; este corte no inicia capturas ni autoriza entrenamiento, órdenes, capital o automatización. No avanzar a 14.2 ni 14.7 por inferencia. No se publica evidencia privada.

## Seguimiento posterior al merge #330 — 12 diciembre 2026 (Colombia)

Main [177f06ed](https://github.com/VladPhil92/Golden-Trade-X/commit/177f06ed395a037c45a7b320277a086d842b609c) contiene #330. Los cuatro workflows push del commit integrado finalizaron success: [CI 49048728336](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/49048728336), Security 49048728340, MQL5 Windows Verification 49048728287 y Reproducible Validation 49048728332. El log de CI registra 2751 pruebas aprobadas, 6 omitidas, 28 advertencias y 85.96% de cobertura configurada. Los tres archivos añadidos por #330 coinciden por SHA de blob con el candidato bc2c0793. Codex exact-head de #330 sin hallazgos; no hay revisión formal registrada y no se presume aceptación independiente retroactiva. Este seguimiento prevalece sobre los cortes históricos inferiores: #330 está integrado, no pendiente de merge. 14.1 / W02 / #302 sigue DEFERRED; se requiere evidencia empírica original Windows/MT5 DEMO read-only y dictamen independiente. #331 es el PR documental existente; cada nuevo head requiere sus propios checks y revisión. No se cambian criterios, gates, permisos ni horizonte 15.10.


## Corte anterior — 12 de diciembre de 2026 (Colombia)

Base inspeccionada: [8ecec098](https://github.com/VladPhil92/Golden-Trade-X/commit/8ecec0985709c5c83637bc6127e87e0ec922b73d). Las cuatro ejecuciones push de esa base (CI [48872928574](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48872928574), Security 48872927874, Reproducible Validation 48872928081 y MQL5 Windows Verification 48872927766) finalizaron success. Las referencias fechadas anteriores se preservan como historial, no como cola vigente.

**Única fase activa: 14.1 / W02 / [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302).** Implementación avanzada, aceptación operativa diferida. 14.2 y fases dependientes congeladas para nuevo desarrollo dependiente y aceptación. Se conserva el horizonte 15.10, todos los criterios y las autoridades originales.

| Paquete | Estado verificado al corte |
|---|---|
| #321–324 | MERGED: handoff, auditoría de recursos retenidos, piloto dual BTCUSD/GOLD y contraste MTF; no certifican fuente, continuidad o recursos de una campaña representativa |
| #325–326 | MERGED: diagnósticos clasificados sin retry y proyección compacta con validación de originales por paso; 90.900 a 45.450 verificaciones parent modeladas para 300 slots más cierre |
| #327–329 | MERGED: benchmark de snapshot, contexto perfil/calendario por artefacto y evidencia alojada; no caché confiable entre pasos |
| [#330](https://github.com/VladPhil92/Golden-Trade-X/pull/330) | IN_REVIEW, head bc2c0793acae552814a53561609096e88b7c0041; cinco workflows exitosos, cinco jobs de escala success, Codex exact-head sin hallazgos; reviews formales vacías, aceptación independiente explícita solicitada y pendiente. No contar como integrado. |
| 14.2 | #299 MERGED: origen causal congelado; la implementación previa no sustituye aceptación 14.1 ni habilita avance dependiente |
| 14.3 | Ensayos predictivo y económico sintéticos 100 documentados; el económico [#301](https://github.com/VladPhil92/Golden-Trade-X/issues/301) / [run 48187045464](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/48187045464) reporta pantalla estructural previa PASS en eed4b13, no aceptación de G1/G2 ni del main actual. |
| G1–G5 | 0/5 acreditados en este corte; G1/G2 pendientes de evidencia real y revisión, G3–G5 no autorizados. |

**Orden vinculante de ejecución conforme a criterios existentes (no nueva fase):**

1. Cerrar revisión independiente de #330 sobre su head exacto, comprobar nuevamente base, checks y compatibilidad antes de integrar; verificar post-merge. Si hay hallazgos, corregir el mismo PR.
2. Registrar evidencia del benchmark de campaña completa y sus límites, sin confundir simulación con desempeño del operador. No introducir un nuevo optimizador sin cuello de botella medido y regresión de integridad.
3. Consolidar y auditar fuera de línea los originales autorizados de campañas terminadas del operador (incluidos pilotos separados BTCUSD/GOLD cuando disponibles), con pin de plan anterior al inicio, perfil, calendario, checkout, status/audit terminal, recursos y logs; no inferir finalización ni recopilar credenciales. Verificar continuidad y huecos, disponibilidad temporal, exclusión/recuperación y recursos Windows según #302; distinguir muestras M1 únicas de slots repetidos y registrar incertidumbre.
4. Dictamen independiente por criterio de 14.1: VERIFIED_SCOPE solo con evidencia suficiente; si falta, DEFERRED y correctivo focalizado o ensayo posterior autorizado. Solo tras aceptación documentada se descongela 14.2; después 14.3, riesgo y demás dependencias según las tablas originales.

No cambiar captura, EA, órdenes, entrenamiento, permisos, límites, workflow, secretos ni automatización. No iniciar nuevos ensayos locales o servicios ni ampliar 15.10. Esta actualización es auxiliar documental y no aprueba ningún gate.


## Estado de referencia — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). Consultar [matriz de componentes y barras](GTX_COMPONENT_PROGRESS.md) y [mapa actualizado](REPOSITORY_MAP.md). #266/#270/#277/#280 integrados en 14.1; #281/#283 abiertos. #273–276/#278 integrados como preparación UI, #282 abierto. Predictivo sintético 100 documentado; economía 100 y G1/G2 no acreditados en esta revisión. Las secciones anteriores/inferiores son históricas cuando indican cortes previos; no se alteran criterios, numeración, dependencias ni permisos. 

**Versión del plan:** 2.0 · **Fecha de referencia:** 2026-12-06 (Colombia)  
**Horizonte cerrado:** GTX 15.10 · **Responsable de aprobación:** propietario del proyecto  
**Estado:** investigación experimental; validación financiera y autorización operativa pendientes.

Este documento establece el horizonte único y la ruta crítica de validación progresiva de la primera generación de GTX. Es la fuente de referencia para la planificación futura, no una certificación de rentabilidad, una autorización de ejecución ni una modificación de los controles técnicos vigentes. La numeración GTX identifica fases del roadmap y no versiones del EA.

## 1. Mandato y alcance

El objetivo es consolidar un sistema de investigación, inteligencia financiera y ejecución supervisada para MetaTrader 5, con evidencia reproducible, preservación del capital, control independiente del riesgo y eventual lanzamiento sujeto a aceptación. Se conserva la arquitectura constitucional de [GTX-FIO](AGENT_MASTER_SPECIFICATION.md), las restricciones de [README](../README.md) y los contratos oficiales de validación.

- No se crean ciclos GTX 16 ni nuevos roadmaps paralelos antes de cerrar GTX 15.10.
- El trabajo auxiliar se incorpora como requisito o subtarea de una fase existente. Los trabajos D1–D8 dejan de ser una secuencia autónoma.
- No se añade un módulo cuando una capacidad existente puede integrarse, corregirse o reutilizarse.
- Se privilegia la corrección, integración, eficiencia, trazabilidad y validación sobre el número de módulos.
- No hay objetivo de rentabilidad garantizada ni frecuencia mínima de trading. La abstención y la suspensión son resultados válidos.
- El propietario conserva control de inicio, parada, límites, presupuesto y permisos. No hay escalamiento autónomo de autoridad, adquisición de recursos ni autoaprobación de modelos.
- El interlock de capital real permanece deshabilitado por defecto. Este plan no autoriza modificarlo, enviar órdenes, activar servicios ni cambiar la sesión local de captura.

## 2. Línea base y estado de implementación

Corte histórico v1: commit [6de45f9](https://github.com/VladPhil92/Golden-Trade-X/commit/6de45f9f6e7cca63345de3714d24474da69b731f), con GTX 13.7 integrado. Los nombres resumidos de los primeros ciclos describen su alcance; no implican que cada obligación histórica esté resuelta.

| Ciclo | Alcance | Estado de implementación al corte |
|---|---|---|
| GTX 1–2 | Integridad cuantitativa, estrategias shadow y replay | Base implementada; conservar brechas de riesgo y campaña oficial |
| GTX 3–4 | Memoria, runtime, percepción MT5 y contexto | Base implementada; evidencia y entorno por verificar |
| GTX 5–6 | Aprendizaje, costes, riesgo y ejecución simulada | Base implementada; no certificación operativa |
| GTX 7–8 | Interfaces, resiliencia y laboratorio cuantitativo | Base implementada; integración y pruebas reales pendientes |
| GTX 9.1–9.12 | Inteligencia financiera integrada | Cierre de implementación [#168](https://github.com/VladPhil92/Golden-Trade-X/pull/168) |
| GTX 10.1–10.10 | Validación empírica e institucional | Cierre de implementación [#178](https://github.com/VladPhil92/Golden-Trade-X/pull/178); gates pendientes |
| GTX 11.1–11.10 | Preservación, pipeline, experimentos y auditoría | Cierre de implementación [#188](https://github.com/VladPhil92/Golden-Trade-X/pull/188) |
| GTX 12.1–12.10 | Inteligencia adaptativa | Cierre de implementación [#198](https://github.com/VladPhil92/Golden-Trade-X/pull/198); adaptación no autorizada |
| GTX 13.1–13.7 | Cartera, capital, sizing, margen, dependencia, colas, liquidez | Integrados [#199](https://github.com/VladPhil92/Golden-Trade-X/pull/199)–[#205](https://github.com/VladPhil92/Golden-Trade-X/pull/205) |
| GTX 13.8–15.10 | Consolidación restante | 23 subfases principales pendientes al corte |

GTX D1 ([#206](https://github.com/VladPhil92/Golden-Trade-X/pull/206)) es un aporte auxiliar, no una fase principal nueva. Las cuatro verificaciones del PR consultadas al corte reportan éxito; ello no acredita operación en Windows/MT5. Su incorporación requiere revisión de cambios, compatibilidad con main y evidencia del proceso de integración. Al corte v2 está fusionado, sin evidencia operativa local.

**Siguiente integración al corte histórico v1: GTX 13.8–14.1, en orden de dependencia.** La secuencia acordada sitúa Liquidity & Execution Optimization en 13.8 y Capital Preservation Engine en 13.9. Esto sustituye explícitamente la referencia anticipada a Capital Preservation como 13.8 en la documentación de liquidez. No altera el contenido de las fases ya integradas.

### Actualización de estado de implementación (corte 3934219)

| Fase | Implementación integrada | Estado de aceptación |
|---|---|---|
| 13.8 | [Liquidity & Execution Optimization](AGENT_EXECUTION_OPTIMIZATION.md) · [#208](https://github.com/VladPhil92/Golden-Trade-X/pull/208) | Replay hipotético; ejecución real no verificada |
| 13.9 | [Capital Preservation](AGENT_CAPITAL_PRESERVATION.md) · [#209](https://github.com/VladPhil92/Golden-Trade-X/pull/209) | Reservas y protección offline; no autorización |
| 13.10 | [Portfolio Stress Validation](AGENT_PORTFOLIO_STRESS_VALIDATION.md) · [#210](https://github.com/VladPhil92/Golden-Trade-X/pull/210) | Estrés sintético; evidencia económica pendiente |
| 14.1 | [Acquisition Runtime](AGENT_ACQUISITION_RUNTIME.md) · #211, #216, #221 | Catálogo y diagnósticos read-only; ensayo local sostenido pendiente |
| 14.2 | [Causal Data Intelligence](AGENT_CAUSAL_DATA_INTELLIGENCE.md) · #213–214 | Cohortes causales y procedencia; evidencia real pendiente |
| 14.3 | [Integrated Decision Engine](AGENT_INTEGRATED_DECISION_ENGINE.md) · #215, #217–220, #222, #224–226, #228 | Implementación parcial integrada; aceptación G2 pendiente |
| 14.4–14.10 | Riesgo independiente, gateway, reconciliación, resiliencia, ledger, forward DEMO, aceptación | Pendiente; no iniciar operación por inferencia |
| 15.1–15.10 | Auditoría, validación y candidato de lanzamiento | Pendiente de dependencias y evidencia |

Las líneas anteriores de la sección 2 y el corte v2 son históricas; no son el estado actual de los PR. #208–211 ya están integrados. La secuencia de trabajo actual es consolidar 14.3, ejecutar/validar el ensayo de 100 decisiones, evaluar capacidad medida y paridad económica prospectiva, cerrar brechas de evidencia e integrar 14.4 solo conforme a dependencias. Ver [estado verificable](GTX_IMPLEMENTATION_STATUS.md). Se conservan todos los criterios de aceptación, G1–G5 y horizonte 15.10.

### Ruta crítica actualizada — corte dad60a8 (7 de diciembre de 2026)

La [cola de cierre verificable 14.3](GTX_IMPLEMENTATION_STATUS.md#cola-de-cierre-143-vigente-para-este-corte) sustituye la cola histórica 3934219, no los criterios del Plan Maestro. #233 y #235–241 integrados; #242 y #243 abiertos al corte. La ingeniería debe concluir sus revisiones y compatibilidad antes de contar sus capacidades como integradas.

**Paquetes de cierre, sin nueva numeración de fases:**

| Paquete | Resultado exigible | Condición para avanzar |
|---|---|---|
| 14.3 — integridad | Calendario firmado, identidad V2, linaje, fronteras de replay y reconciliación adversarial coherentes | Revisiones independientes y checks del head exacto; regresiones de integración; sin falsos PASS |
| 14.3 — capacidad | Ejecución sintética 100, resultado reproducible, recursos observados y artefacto retenido verificable | Mismo contrato y límites; un ensayo de cuatro no sustituye al de 100 |
| 14.3 — paridad económica | Comparación económica V2 sobre mismo universo, política y costes; cobertura y nulos explícitos; baseline EA oficial separado y contrastado | Preregistro, evidencia original, ausencia de fuga temporal y revisión independiente; un PASS sintético no demuestra rentabilidad |
| 14.3 — aceptación G2 | Registro prospectivo de decisiones y rechazos antes del outcome; reproducción y trazabilidad, veredicto por requisito | G1/G2 evaluados contra evidencia real y controles vigentes; no órdenes |
| 14.4 — preparación | Inventario de interfaces existentes de riesgo, reserva, caducidad y exposición; casos de carrera, reinicio y kill switch | Diseño offline no modifica límites ni autoridad; integración dependiente solo conforme a sección 5 |

### Requisito de arquitectura multitemporal — solicitud del 8 de diciembre de 2026

Incorporar [el contrato multitemporal propuesto](GTX_MULTI_TIMEFRAME_CONTRACT.md) a 14.1 (adquisición y perfil versionado), 14.2 (cohorte causal) y 14.3 (hipótesis y paridad económica por horizonte). M1, M5, M15, M30, H1, H4 y D1 deben poder generar candidatos independientes y aportar contexto, con disponibilidad temporal explícita. La línea M15 vigente conserva evidencia y criterios; no equivale a aceptación multitemporal. El cierre integral 14.3 debe acreditar este requisito, sin sustituir criterios G1/G2, alterar captura activa ni ampliar el horizonte 15.10. 14.4–14.6 y 14.9/15.3–15.4 heredan identidad, exposición agregada y validación por horizonte. Diseño y tareas aisladas compatibles pueden avanzar mientras se completa la validación M15.

El ensayo manual de 100 orígenes predictivos y la integración económica de 100 orígenes son obligaciones distintas. No se presupone que existan 100 observaciones prospectivas reales ni que el ensayo sintético las sustituya. Si falta evidencia, conservar estado bloqueado y desarrollar únicamente tareas independientes compatibles. No se autoriza DEMO transaccional, capital real, cambio de captura, ni ampliación del horizonte 15.10.

## 3. Estados y definición de terminado

Cada fase mantiene dos dimensiones independientes: implementación y validación. No se deduce una de la otra.

| Estado de implementación | Significado |
|---|---|
| PENDING | Alcance aprobado; no se ha integrado código o evidencia documental suficiente |
| IN_REVIEW | PR abierto, alcance y controles identificados |
| MERGED | PR integrado; verificaciones exigidas para el commit documentadas |
| BLOCKED | Dependencia, conflicto o defecto impide continuar de forma segura |

| Estado de validación | Significado |
|---|---|
| NOT_PROVIDED | No hay evidencia original requerida |
| INSUFFICIENT | Evidencia disponible no supera los filtros preregistrados |
| REVIEW_REQUIRED | Conflictos, incertidumbre o deficiencias requieren revisión |
| FAILED | No se supera un criterio de aceptación |
| VERIFIED_SCOPE | Evidencia reproducida y criterio satisfecho para un alcance y versión concretos |
| NOT_APPLICABLE | Justificación explícita; nunca se utiliza para omitir un gate obligatorio |

Para cerrar la implementación de una fase: (1) necesidad y alcance claros, (2) auditoría de redundancia, (3) interfaces y dependencias compatibles, (4) pruebas positivas, negativas y de regresión pertinentes, (5) documentación operativa, limitaciones y evidencia trazable, (6) revisión y CI exigible en el commit exacto. Para cerrar su validación se requiere además el criterio específico de las tablas siguientes y evidencia suficiente. Una fase puede estar MERGED e INSUFFICIENT; la implementación posterior no convierte la validación anterior en aprobada.

Registrar por fase PR/commit, archivos y contratos afectados, dependencias, verificaciones, evidencia y hashes, resultado de aceptación, brechas y decisión del revisor. Nunca afirmar resultados de pruebas no ejecutadas.

## 4. GTX 13 — Autonomous Portfolio & Capital Management

Cierre del ciclo: una política de cartera investigable y reproducible, con costes, liquidez y límites de preservación explícitos. Los proxies de retorno no son P&L de cuenta.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 13.8 Liquidity & Execution Optimization | Evaluación de alternativas de ejecución hipotética sobre evidencia retenida; reutilizar 13.7, replay y costes | 13.7, 5D–5F | Mismo conjunto causal de oportunidades; comparar coste, cobertura, abstención y sensibilidad en escenarios congelados; separar spread de slippage/fills no observados; rechazar datos incompletos sin inventar precios. |
| 13.9 Capital Preservation Engine | Integrar controles independientes de capital, exposición, margen, drawdown y estados protectores; reutilizar 6, 13.2–13.6 | 13.8, 13.2–13.6 | Límites explícitos y conservadores, reservas pendientes no liberadas sin evidencia, latches y recuperación bajo control del propietario; pruebas de concurrencia, pérdidas, reinicio y evidencia faltante; sin aumento automático de riesgo. |
| 13.10 Portfolio Stress Validation | Matriz integrada de estrés y reconciliación de políticas, sin duplicar simuladores existentes | 13.8–13.9 | Misma política congelada, estrés conjunto de correlación, colas, costes, liquidez y margen; reconciliar exposiciones, incertidumbre y violaciones; producir veredicto por criterio y no una puntuación agregada. |

## 5. GTX 14 — Supervised Operational Deployment

Cierre del ciclo: integración operativa reproducible, inicialmente offline/sombra y, únicamente cuando proceda, DEMO supervisada. No se habilita dinero real.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 14.1 Production Runtime & Continuous Data Acquisition | Integrar runtime, R1, D1 y catálogo D3; coordinar sesiones y preservar evidencia sin migrar la captura activa | 13.10, R1, 11.1, PR #206 revisado | Plan retenido, sesiones consecutivas e independientes, checkpoints, no solapamientos ni backfill; bloqueo ante fallo, reinicio reproducible, exclusión de escritores cooperantes; ensayo Windows/MT5 DEMO con cierre y auditoría verificables. |
| 14.2 Real-Time & Historical Data Intelligence | Integrar D4/D5, gateway, contexto, histórico y contratos temporales | 14.1, 9.2, 11.2–11.3 | Dataset causal con origen y reloj explícitos, deduplicación, cuarentena de conflictos, cortes reproducibles; histórico retrospectivo separado de observaciones prospectivas; sin etiquetas o tiempos de recepción inventados. |
| 14.3 Integrated Decision Engine | Unificar percepción, modelos, candidatos, estrategia y explicabilidad | 14.2, 9.3–9.10, 12, 13 | Decisión determinista reproducible sobre entradas congeladas; traza de evidencia, alternativas, incertidumbre, coste y abstención; no emitir autorización ni órdenes. |
| 14.4 Independent Risk Guardian | Vincular intención expirable con límites duros y reserva atómica independiente | 14.3, 13.9, 6E | Pruebas de carreras, duplicados, restart, exposición agregada, identidad y caducidad; kill switch y bloqueo fail-closed; el decisor no cambia permisos ni límites. |
| 14.5 Broker Execution Gateway | Contrato tipado y adaptador de ejecución; primero replay/sintético; DEMO solo bajo autorización separada | 14.4, 6E, preflight, controles oficiales | Intención ligada a cuenta, build, política, evidencia y reserva; rechazo de señales caducadas; confirmación server-side y no reintentar resultados ambiguos; credenciales aisladas; sin live. |
| 14.6 Position & Order Reconciliation | Conciliar tickets, deals, posiciones, parciales y reservas persistentes | 14.5, 6E.3–6E.4 | Reconciliación exacta por identidad y volumen; tratar parciales, duplicados, resultados desconocidos, operaciones ajenas y reinicio; no liberar reservas ni inferir fills sin confirmación. |
| 14.7 Operational Resilience & Data Continuity | Integrar D2 y los módulos R1–R5: incidentes, salud, backups y supervisión | 14.1, 14.6 | Ensayos de interrupción, IPC, desconexión, reloj y restauración segura; continuidad y gaps explícitos, copias verificadas, parada del operador respetada; sin bypass ni recuperación automática no autorizada. |
| 14.8 Real-Time Financial Accounting | Integrar ledger, resultados, costes y exposición reconciliados | 14.6–14.7, 7C | Conciliar balance, equity, flujos, comisiones, swap, fees, FX si aplica e Initial R; distinguir estimación de resultado broker-side; unknown si faltan datos; no doble contabilización. |
| 14.9 Supervised Forward DEMO | Campaña prospectiva preregistrada de la misma política congelada | 14.3–14.8; validación predictiva/económica preliminar, gate oficial aplicable y permiso DEMO explícito | Plan fechado, duración/muestras/límites predefinidos, decisiones y resultados retenidos; revisión de incidentes y costes; evaluar ventanas completas sin seleccionar a posteriori. Si faltan prerrequisitos, solo sombra/sintético y validación bloqueada. |
| 14.10 Operational Acceptance Audit | Integrar veredicto técnico-operativo y brechas | 14.1–14.9 | Reproducir artefactos, controles y resultados; identificar fallos críticos, estado DEMO y obligaciones pendientes; no aprobar operación por la mera presencia de módulos. |

14.9 puede implementarse antes de que exista evidencia suficiente para completar su campaña. Las validaciones independientes de GTX 15 revisan el resultado; no sustituyen los filtros previos a una ejecución DEMO. Si estos filtros no están satisfechos, la campaña permanece bloqueada.

## 6. GTX 15 — Institutional Production Release

Cierre del ciclo: candidato institucional y decisión explícita de aceptación, rechazo o aplazamiento. No se garantiza que exista una política rentable ni se habilita automáticamente un lanzamiento.

| Fase | Entregable y reutilización prioritaria | Dependencias | Criterio de aceptación específico |
|---|---|---|---|
| 15.1 Integral Architecture Audit | Inventario de interfaces, dependencias y duplicaciones; reutilizar 9.1, 11.10, 12.10 | 14.10 | Contratos de extremo a extremo, trazabilidad, análisis de redundancias, eliminación solo con migración y pruebas; brechas críticas identificadas y resueltas antes del release. |
| 15.2 Security & Permissions Audit | Revisar superficie, supply chain, secretos, permisos, interlocks y segregación | 15.1, 14.4–14.7 | Threat model y pruebas de rechazo; dependencias verificadas, secretos no expuestos, permisos mínimos, controles de capital real intactos; ningún hallazgo crítico abierto para aceptación. |
| 15.3 Model Training & Independent Validation | Integrar D6/D7, datasets, features, ML, walk-forward, drift y champion/challenger | 14.2–14.3, 10, 11, 12, 15.1–15.2 | Preregistrar splits y mínimos; purga/embargo, holdout independiente, comparación contra baselines, incertidumbre/calibración y reproducibilidad en la misma política candidata; sin promoción automática. |
| 15.4 Net Profitability Validation | Validación económica independiente de política idéntica a la candidata | 15.3, 13.10, 14.8–14.9 | Resultados netos después de spread, slippage, comisiones, financiación, FX y costes operativos aplicables; OOS y forward bajo criterios congelados, sensibilidad y drawdown; expectativa neta positiva respaldada por evidencia suficiente o rechazo. |
| 15.5 Institutional Capital Stress Testing | Estrés integral de capital, liquidez y continuidad económica | 15.4, 13.10, 14.4 | Escenarios y límites predefinidos, reservas, pérdidas extremas y exposición correlacionada; reproducir resultados y respetar tolerancias; ninguna promesa de pérdida máxima. |
| 15.6 Operational Stability & Performance Optimization | Ensayos de carga, latencia, recursos, recuperación y estabilidad | 14.7, 15.1–15.5 | Presupuestos y umbrales preregistrados, pruebas prolongadas y de fallo en entorno representativo, métricas de CPU/RAM/disco/latencia; paridad de resultados antes/después de optimizar. |
| 15.7 Production Command Center | Unificar interfaces y monitor D8; reutilizar 7–9 | 14.8–14.10, 15.3–15.6 | Estados de datos, modelo, riesgo, permisos, incidentes, P&L y evidencia coherentes; controles y explicaciones verificables; mostrar ausencia de datos y permisos denegados. |
| 15.8 Software Packaging & Installation | Paquete reproducible y guía de instalación/actualización/desinstalación | 15.1–15.7 | Build identificado, hashes, dependencias, instalación limpia y rollback probado en plataforma objetivo; configuración segura por defecto; no desplegar sobre captura activa. |
| 15.9 Controlled Production Readiness | Dossier de gates, reconciliación y revisión de autorización | 15.1–15.8, 14.9–14.10 | Ocho requisitos independientes de la sección 9 satisfechos para el mismo candidato; sin fallos críticos; decisión documentada del propietario; ningún permiso implícito. |
| 15.10 Institutional Release Candidate | Congelar candidato, evidencia, versión, limitaciones y decisión final | 15.9 | Release reproducible con aprobación o veredicto NO-GO/DEFERRED; no etiquetar como listo si algún gate falta; no activar live; cerrar el ciclo de desarrollo y conservar backlog y obligaciones pendientes. |

## 7. Absorción de GTX D en el roadmap principal

D1–D8 son identificadores históricos de requisitos auxiliares, no nuevos hitos.

| Requisito | Fase propietaria | Estado inicial y actuación |
|---|---|---|
| D1 Coordinación continua | 14.1 | PR #206 integrado; verificar compatibilidad y entorno como dependencia auxiliar, no como siguiente ciclo |
| D2 Supervisión de continuidad | 14.7 | Reutilizar R1–R5 y resolver brechas verificadas |
| D3 Catálogo multi-campaña | 14.1 | Inventario y preservación por sesión; no fusionar cadenas originales |
| D4 Dataset multi-campaña | 14.2 | Derivación causal con lineage y conflictos explícitos |
| D5 Datos históricos | 14.2 | Reutilizar exportador y 11.3; límites de origen y cobertura |
| D6 Suficiencia estadística | 15.3 | Reutilizar auditoría 10.1 y filtros; evaluar clases, horizontes y ventanas |
| D7 Pipeline de entrenamiento | 15.3 | Reutilizar 11.2, 11.5, 12; experimentos reproducibles y revisión humana |
| D8 Monitor de calidad | 15.7 | Integrar controles en interfaz existente, no un dashboard duplicado |

Los requisitos imprescindibles pueden atenderse como PR auxiliares vinculados a su fase propietaria mientras progresa la línea principal, con justificación y sin alterar capturas activas. D2 no se despliega como fase independiente. Se conserva el código D1 y se documenta su estado sin renumerar PRs ni reescribir historia Git.

## 8. Tres líneas de ejecución, un único roadmap

| Línea | Actuación | Restricción |
|---|---|---|
| Ingeniería | Integrar 13.8–14.1; priorizar 14.2–14.8 y validación temprana 15.3/15.4 | Respetar dependencias; paralelizar actividades independientes; implementación no equivale a aceptación |
| Evidencia | Captura prospectiva, preservación, expansión retrospectiva y catálogo | No alterar base activa; no rellenar intervalos perdidos; no confundir retrospectiva con prospectiva |
| Validación | Auditoría, experimentos, pruebas DEMO y revisión económica | No aprobar con evidencia insuficiente; política/build/versiones congelados |

Contexto operativo reportado por el propietario al corte (no artefactos del repositorio ni atestación independiente): piloto legacy de 96 intervalos programados, 77 eventos de journal, 76 observaciones únicas y 20 escenarios resueltos no solapados, frente a un filtro preliminar de 200. El pipeline 11.2 produjo auditoría research-only con dataset/features/benchmark NOT_PROVIDED. Segunda campaña R1 independiente en curso según el último reporte local. Estos números deben verificarse contra los paquetes originales retenidos; no se declaran 96 observaciones válidas.

Objetivo inicial de adquisición: hasta 30 días de sesiones de 96 intervalos (2.880 slots teóricos), no una garantía de cobertura ni suficiencia. El filtro de 200 escenarios es solo un mínimo preliminar; también cuentan duración, clases, expansión, independencia y holdout. Mantener los datos y logs localmente o en almacenamiento autorizado; no incluir credenciales, datos de cuenta o bases privadas en GitHub. D1 no adopta la sesión existente. No instalar ni lanzar D1 hasta finalizar y preservar la campaña R1, revisar el PR y validar el entorno.

## 9. Gates de aceptación final

Se conservan los ocho requisitos independientes de [GTX 10.10](AGENT_INSTITUTIONAL_READINESS.md). Todos son obligatorios cuando se pretende aprobar un candidato para una revisión operativa:

1. Atestación independiente del release y del runtime exactos.
2. Atestación del origen, reloj e integridad/completitud de la evidencia pertinente.
3. Evidencia predictiva prospectiva preregistrada.
4. Validación estadística independiente.
5. Validación económica independiente de la misma política de despliegue.
6. Campaña oficial EA OOS, robustez y forward DEMO, con revisión [RC1](RC1_RELEASE_REVIEW.md).
7. Reconciliación actual de cuenta, margen, riesgo y broker.
8. Autorización operativa explícita y separada del propietario, con alcance y límites.

Para considerar un release aprobado, además: arquitectura integrada, ausencia de defectos críticos, adquisición persistente comprobada, explicabilidad, ejecución DEMO supervisada, reconciliación, recuperación, seguridad, instalación reproducible y documentación completa. Umbrales financieros, estadísticos y operativos específicos se preregistran antes de evaluar el holdout; no se ajustan para obtener un PASS. No se asigna porcentaje global de preparación ni se sustituyen requisitos con un CI verde.

Un PASS de revisión RC1 habilita exclusivamente revisión manual según su contrato, no live trading. Incluso al cerrar GTX 15.10, cualquier uso de capital real exigiría una autorización separada y los controles técnicos y operativos correspondientes. El presente roadmap nunca concede esa autoridad.

## 10. Control de cambios y cierre

Antes de abrir un PR de desarrollo, indicar fase propietaria, objetivo verificable, dependencias, reutilización prevista, impacto y criterios de aceptación. Mantener PRs acotados; no apilar sobre ramas sin revisar salvo dependencia explícita, y no fusionar sin checks exigibles, revisión y verificación del head exacto. Registrar cambios de fase y actualizar estado con enlaces y evidencia; no confundir código publicado con despliegue en el computador.

Los defectos bloqueantes pueden corregirse dentro de la fase afectada. Las mejoras no indispensables se registran en backlog, sin ampliar la numeración. Cambios de alcance o de criterio requieren justificación, impacto y aprobación expresa del propietario mediante PR documental; nunca pueden relajar controles ni alterar resultados retrospectivamente. No se abre GTX 16 automáticamente.

La acción inicial del corte v2 era ejecutar el Sprint 0 de la sección 15 y revisar #208–211. Al corte actualizado, esos PR están integrados; consultar el estado verificable de la sección 2 antes de ejecutar la siguiente tarea. La adquisición local continúa sin modificaciones. En GTX 15.10 se documenta la decisión final, incluso si es NO-GO o DEFERRED. Si la evidencia impide completar un gate, se conserva el estado y el trabajo correctivo necesario bajo la fase correspondiente, sin simular aprobación ni iniciar otro roadmap.

## 11. Ruta crítica y puertas de madurez v2

Corte v2: main [e1168ad](https://github.com/VladPhil92/Golden-Trade-X/commit/e1168ada93b40f95261b3d3ba2e58b57569d3bbf). D1 #206 y plan v1 #207 fusionados. PR [#208](https://github.com/VladPhil92/Golden-Trade-X/pull/208) (13.8), [#209](https://github.com/VladPhil92/Golden-Trade-X/pull/209) (13.9), [#210](https://github.com/VladPhil92/Golden-Trade-X/pull/210) (13.10), [#211](https://github.com/VladPhil92/Golden-Trade-X/pull/211) (14.1) abiertos y apilados en ese orden. Actualizar estado desde GitHub antes de cada acción. No confundir CI con prueba empírica. Secciones 1–10 conservan todos los criterios y restricciones; la ruta v2 reorganiza trabajo independiente, no elimina dependencias ni gates.

| Hito | Fases propietarias | Ventana objetivo desde aprobación | Puerta de aceptación y autoridad máxima |
|---|---|---|---|
| G1 Research | 13.8–14.2; experimentos tempranos 15.3/15.4 | días 1–15 | Evidencia preservada, dataset causal, auditoría de muestras, benchmark y replay económico reproducibles. Solo offline/read-only. |
| G2 Shadow | 14.3–14.4 | días 7–30 | Política congelada, decisiones LONG/SHORT/NO_TRADE y rechazos registrados antes del outcome, paridad y bloqueo ante datos obsoletos. Sin órdenes. |
| G3 Demo técnica | 14.5–14.8 | días 15–35 | G2 y preflight DEMO, reserva, reconciliación, idempotencia y parada probadas. Permiso separado del dueño para ensayos técnicos acotados, no campaña de rentabilidad. Sin capital real. |
| G4 Validated | 14.9–14.10, 15.1–15.6 | días 30–75+ | G3, filtros predictivos/económicos preliminares, gate oficial de entrada y permiso DEMO; OOS, robustez, forward formal de la misma política, auditoría independiente. |
| G5 Production Candidate | 15.7–15.10 | días 65–90+ | Paquete, rollback, aceptación 15.9 y ocho gates de sección 9. Dictamen GO para revisión, NO-GO o DEFERRED; nunca habilitación automática live. |

Las ventanas son objetivos, no garantías. El día 1 comienza al aprobar el PR documental. Si no hay evidencia suficiente se aplaza el gate, no se amplían permisos. La campaña oficial EA y el agente son líneas distintas; demostrar la misma política mediante fingerprint de build, datos, decisión, parámetros, riesgo y ejecución, no mediante la mera agregación de informes. Investigación temprana 15.3/15.4 no equivale al cierre de esas fases. Ningún resultado exploratorio permite seleccionar retrospectivamente el holdout.

## 12. Requisitos adicionales sin módulos redundantes

| Requisito | Fase propietaria | Entregable verificable |
|---|---|---|
| Strategy discovery | 14.3 / 15.3 | Comparar baseline EA, reglas simples, abstención y candidatos complejos en ventanas cronológicas comunes; seleccionar solo en IS; registrar universo de pruebas. |
| Ablación y contribución | 15.1 / 15.4 | Evaluar componente activado/desactivado con mismo universo, costes y política; retener mejoras y regresiones; no exigir módulos sin beneficio demostrable. |
| Oportunidades y abstenciones | 14.3 | Registrar candidatos aceptados y rechazados con motivos, incertidumbre y coste; outcomes posteriores separados; sin cuotas de trading. |
| Paridad end-to-end | 14.3–14.8 | Replay, shadow y DEMO con fixtures y fingerprints comunes; discrepancias cuantificadas y explicadas; bloquear diferencias críticas. |
| Calidad de ejecución | 14.5–14.6 | Medir latencia, spread, slippage, rechazos, parciales, duplicados y resultados desconocidos; reconciliar con broker y retener reservas inciertas. |
| Escalamiento controlado | 15.9–15.10 | Protocolo separado de autorización, límites, suspensión y rollback; no escalamiento autónomo, no live. |

Universo piloto propuesto: GOLD y BTCUSD del broker objetivo, símbolos exactos verificados y evaluados por separado. Comenzar con un candidato mínimo viable; conservar arquitectura multi-activo sin exigir expansión. Reutilizar herramientas existentes. Aplazar meta-learning operativo, optimización automática en producción, nuevos brokers, infraestructura distribuida y mejoras visuales no críticas; no aplazar seguridad, calidad de datos, controles de riesgo, reconciliación ni validación.

## 13. Evidencia, criterios cuantitativos y decisiones

Iniciar desde día 1 exportación histórica y campaña oficial de Strategy Tester usando ticks reales cuando aplique; separar retrospectiva, entrenamiento, selección, holdout y observación prospectiva. Preregistrar cobertura, splits, purga/embargo, número de candidatos, política de costes, tamaño efectivo de muestra, límites y reglas de rechazo antes de abrir holdout. Conservar datos originales, hashes y versiones. No reutilizar holdout para optimización. La campaña formal exige controles y permisos vigentes; no convertir templates DRAFT en aprobados por cambio de etiqueta.

Umbrales **propuestos**, pendientes de preregistro y revisión independiente, sin sustituir ni relajar las políticas oficiales: Profit Factor neto >= 1.30; expectativa neta positiva con incertidumbre y dependencia evaluadas; Sharpe anualizado >= 1.0 y Sortino >= 1.5 solo con frecuencia y duración adecuadas; drawdown máximo <= 10% sujeto a límites vigentes más estrictos; 200 escenarios no solapados como filtro inicial (no prueba de suficiencia); forward DEMO 30–60 días como ventana inicial, prolongable por insuficiencia. Cero duplicados o posiciones desprotegidas atribuibles al sistema, reconciliación del 100% de operaciones o bloqueo hasta resolver, cero defectos críticos abiertos. Reportar P&L neto, costes, exposición, estabilidad por régimen y sensibilidad. Si el intervalo de incertidumbre no permite defender la ventaja, DEFERRED o NO-GO; jamás garantizar retornos. La propuesta no modifica archivos de configuración ni aprueba umbrales.

## 14. Automatización de ingeniería y gobierno

**Instrumento subordinado de ejecución:** consultar [WBS y protocolo de ejecución](GTX_DEVELOPMENT_WBS.md) para el desglose de tareas, esfuerzo orientativo, responsables, dependencias, matriz de cierre y handoffs. Su adopción requiere revisión conforme a este Plan Maestro; no modifica fases, gates ni permisos.

### Propuesta transversal de consolidación, integración y validación (CIV)

El [Plan CIV](GTX_CONSOLIDATION_INTEGRATION_VALIDATION.md) organiza los trabajos pendientes de consolidación, interoperabilidad, evidencia, estabilización y aceptación dentro de las fases 14.1–15.10. Su adopción requiere aprobación expresa del propietario; no añade fases, modifica gates ni autoriza operaciones. Hasta su aprobación se mantienen las reglas vigentes de este Plan Maestro.

El desarrollador automatizado puede consultar main, PR, checks y roadmap, corregir defectos, implementar la siguiente tarea elegible, escribir pruebas y documentación y abrir PR acotados. En cada ejecución:
1. Leer el roadmap aprobado en main y comprobar estado, dependencias, PR existentes y gates del SHA exacto.
2. Priorizar un bloqueo crítico o una tarea elegible de la ruta crítica. No duplicar ramas/PR ni iniciar nuevas fases dependientes sobre cambios sin integrar salvo dependencia expresamente aprobada.
3. Reutilizar código, mantener controles e incluir pruebas positivas, negativas, regresión, trazabilidad y criterios pendientes. No afirmar pruebas no ejecutadas.
4. Publicar PR, informar resultados y bloqueos. Integrar solo cuando las revisiones requeridas e independientes y protecciones del repositorio lo permitan; no autoaprobar ni saltar checks. No modificar workflow/protecciones para obtener PASS.
5. Detener la tarea dependiente ante fallo, datos ausentes, permisos, intervención del operador o gate pendiente. Puede avanzar una tarea offline independiente compatible. No operar MT5 local ni modificar capturas activas, secretos, cuenta, límites o permisos. No emitir órdenes DEMO o reales. No abrir GTX 16. Al cerrar 15.10, detener nuevos desarrollos y presentar dictamen.

Registro por tarea: fase, prioridad, base/head SHA, PR, dependencias, CI y revisión, evidencia/artefactos, estado implementación y validación, bloqueo, próximo paso. Las automatizaciones programadas pueden revisar periódicamente; no garantizan acceso a GitHub/Windows ni tiempo de ejecución. Los cambios de alcance y autorización requieren decisión del propietario. No relajar gates para cumplir calendario.

## 15. Sprint 0 y cronograma de ejecución

| Orden | Responsable | Acción | Evidencia de cierre |
|---|---|---|---|
| 1 | Propietario | Aprobar Plan Maestro 2.0 mediante PR documental | Merge registrado |
| 2 | Ingeniería | Revisar #208–211 en orden; verificar checks exactos y dependencias; resolver conflictos | PR integrados con revisiones exigidas |
| 3 | Operador local | Preservar sesión de 96 slots finalizada y aportar manifiesto, digest, auditoría y conteos (sin credenciales); no alterar captura activa | Bundle 11.1 verificable |
| 4 | Ingeniería + operador | Validar 14.1 en Windows/MT5 DEMO read-only, iniciar nueva campaña autorizada después de preservar la anterior | Catálogo, logs, continuidad, procedencia |
| 5 | Investigación | Exportar histórico, auditar calidad, preparar 11.2/11.3 y materializar contratos de campaña oficial | Dataset, features, benchmark, manifest y preflight, estados explícitos |
| 6 | Ingeniería | Implementar 14.2 y 14.3; prueba de paridad y baseline | Decisiones trazables y replay reproducible |
| 7 | Ingeniería + operador | Preregistrar shadow, integrar 14.4–14.8, preparar DEMO técnica sin habilitarla | Gates G2/G3 y permiso separado |
| 8 | Revisor independiente | Evaluar campaña oficial y política congelada; completar GTX 15 según evidencia | Dossier y dictamen final |

Cadencia: días 1–7 consolidar evidencia e iniciar experimentos; días 7–30 shadow condicionado; días 15–35 DEMO técnica condicionada; días 30–75+ forward formal condicionado; días 65–90+ auditoría y candidato. Revisar semanalmente calidad, bloqueos, contribución, costes, defectos y avance por gates; no porcentaje global. Si la ventaja no se demuestra, priorizar diagnóstico y un nuevo experimento preregistrado con datos independientes bajo fase existente, o cerrar NO-GO. El horizonte 15.10 permanece fijo.

## Referencias normativas y técnicas

- [Especificación constitucional GTX-FIO](AGENT_MASTER_SPECIFICATION.md)
- [Institutional Readiness Assessment](AGENT_INSTITUTIONAL_READINESS.md)
- [Preservación de evidencia](AGENT_CAPTURE_EVIDENCE_PRESERVATION.md)
- [Pipeline empírico unificado](AGENT_UNIFIED_EMPIRICAL_PIPELINE.md)
- [Captura persistente R1](AGENT_CAPTURE_SESSION.md)
- [Expansión histórica](AGENT_HISTORICAL_DATA_EXPANSION.md)
- [Inteligencia de liquidez 13.7](AGENT_LIQUIDITY_INTELLIGENCE.md)
- [Auditoría institucional 11.10](AGENT_INSTITUTIONAL_RELEASE_AUDIT.md)
- [Revisión RC1](RC1_RELEASE_REVIEW.md)

## Requisito transversal — inteligencia financiera continua (8 diciembre 2026)

La solicitud del propietario se formaliza en [Continuous Market Intelligence & Learning](GTX_CONTINUOUS_MARKET_INTELLIGENCE.md): adquisición durante sesiones reales de observación, sesiones de investigación/entrenamiento programadas, fuentes MT5 e Internet aprobadas, procesamiento de noticias, análisis técnico/fundamental y fusión causal. Se asigna a 14.1–14.3, 14.7 y 15.2–15.7 según dependencias existentes. Es una especificación propuesta de ingeniería, no una capacidad operativa ya certificada ni una autorización de servicio, gastos, entrenamiento automático, promoción o trading. Se preservan gates, horizonte 15.10 y captura activa.
