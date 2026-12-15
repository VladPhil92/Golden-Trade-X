# CEP-03 — Entrega R0: expediente prospectivo privado

Estado inicial: **DEFERRED**. Esta ficha no es autorización ni script de lanzamiento. Referencias: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302), [protocolo](GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md), [operador](AGENT_NATIVE_MTF_OPERATOR.md). Conservar la campaña anterior, el archivo U4 y sus pins; no modificar ni restaurar marcadores. No publicar identidad de cuenta, rutas privadas ni originales de mercado.

## Controles que deben documentarse por separado

| Control | Evidencia privada a conservar | Estado inicial |
|---|---|---|
| Software | SHA exacto de main, cuatro workflows push exitosos, checkout separado limpio, fecha UTC | Pendiente en host |
| Custodia | Originales U4 y archivo, pin previo, preservación del checkout antiguo | Reportado históricamente; revalidar |
| Ventana | Nuevo plan canónico, perfil siete frames, calendario del bróker vigente y cierre D1 previo, pins separados y fecha de declaración | Pendiente |
| Tiempo | Reloj externo, offset del servidor confirmado, fecha y ventana UTC; no inferir de zona local | Pendiente |
| Identidad | Terminal dedicado DEMO y bloqueo de trading externo Python; no adjuntar credenciales | Pendiente |
| Exclusión | Inventario contemporáneo de escritores, procesos/sesiones pertinentes y estado del marcador; si duda, detener sin borrar | Pendiente |
| Recursos | Política aprobada, baseline host CPU/RAM/disco, condiciones de interrupción y cobertura de muestreo | Pendiente |
| Secuencia | IDs y ventanas prospectivas separadas R1–R5, criterios de parada, método y autorización específica posterior | Pendiente |
| Informe | Original R0, pin externo, replay y segunda revisión antes del primer slot | Pendiente |

En cada fila registrar evidencia, fecha UTC, responsable y limitaciones. En modalidad unipersonal, declarar propietario=operador=revisor, sin atribuir independencia humana. No promover controles pendientes a verificados.

## Reproducción offline del informe

Usar primero el procedimiento existente `review-preregistration` sobre los originales de un nuevo plan prospectivo y conservar los bytes exactos de stdout en un archivo nuevo. Retener su SHA-256 fuera de ese archivo junto a los otros pins; no calcular un pin nuevo para justificar un original modificado. El módulo `scripts.cep03_r0_retained_review.review_retained_r0` recibe los cuatro originales como bytes, plan SHA, pins de perfil/calendario/informe y tiempo de segunda revisión UTC Unix entero. Se admite transporte UTF-8, UTF-8 BOM y UTF-16 con BOM, manteniendo exacto el hash de transporte. Usa la API R0 existente, no invoca el conector ni el runtime. El reporte derivado debe permanecer separado.

La igualdad del informe y una ventana todavía futura son comprobaciones estructurales. El tiempo es suministrado por el revisor; no prueba reloj externo, origen de los datos, identidad DEMO, exclusividad o custodia. El resultado permanece R0_RETAINED_REPORT_MATCH_REVIEW_REQUIRED. Si el plan expira, hay discordancia o cambia el host, detener y preparar nuevo preregistro; no reusar retrospectivamente ni iniciar captura. Los permisos de adquisición, entrenamiento y órdenes permanecen falsos. No se autoriza init, run, reinicio, liberación de marcador ni negociación.

## Pruebas

`python -m pytest -q tests/test_cep03_r0_retained_review.py` (24 instancias sintéticas previstas; ningún dato real ni terminal). La aprobación de pruebas y la integración del paquete no constituyen aceptación de R0 ni R1–R5. No cerrar #302. No cerrar #227 sin evidencia administrativa efectiva.
