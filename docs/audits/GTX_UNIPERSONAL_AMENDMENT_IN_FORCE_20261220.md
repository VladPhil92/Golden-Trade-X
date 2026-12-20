# Declaración de vigencia — enmienda unipersonal 14.1 (20 diciembre 2026)

Estado: **declaración documental**. No modifica código, comandos, marcadores, pins ni gates.

## 1. Qué se declara

La enmienda "validación unipersonal verificable" del protocolo de resiliencia
([GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md](../GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md))
y sus referencias en el roadmap, el operador nativo y la matriz de integración se
declaran **vigentes**. Sus encabezados conservan la palabra "propuesta" para no romper
los enlaces internos existentes; a partir de esta declaración se leen como vigentes
dentro del alcance de la sección 3.

## 2. Condiciones de entrada en vigor y su cumplimiento

El texto de la enmienda exige: revisión exact-head, CI exigible e integración documentada.

| Condición | Evidencia |
|---|---|
| Integración | PR #365, fusionado el 2026-12-15 18:10 UTC, commit de fusión `3c4210edba48d9d82d0d20014811ddd8585dc427` (head `0f57bdb5fddb1f7859c000fd6195b9ea7509168e`) |
| Revisión exact-head y CI | los registrados en el PR #365 (verificar allí; este documento no los reproduce) |
| Autorización del propietario para esta declaración | mensaje escrito del propietario en el hilo del proyecto, 2026-12-19 5:02 p. m. COT (respuesta "sí" a "¿Autorizas por escrito el PR de documentación que declara vigente la enmienda unipersonal?") |

## 3. Alcance (sin ampliación)

- Solo el ensayo de adquisición 14.1 DEMO de solo lectura y el incidente de §7 del protocolo.
- Propietario = operador = revisor, declarado; ninguna segunda cuenta cuenta como otra persona.
- Los requisitos de evidencia, límites, seguridad, permisos y la secuencia R0–R5 permanecen.
- `SOLO_REVIEW_READY` y `SOLO_VERIFIED_SCOPE` son etiquetas documentales: no son aceptación independiente, no acreditan G1–G5 y no autorizan adquisición, entrenamiento, órdenes, Algo Trading ni reintento.
- No aplica a gates financieros, DEMO transaccional, capital real, cambios de autoridad ni a afirmaciones de independencia externa.
- Sin efecto retroactivo: los resultados de R2–R5 ya publicados en #302 conservan las disposiciones limitadas con que se publicaron.

## 4. Estado de 14.1 a la fecha

14.1 permanece **DEFERRED**. Esta declaración no cambia esa disposición ni descongela 14.2.
Quedan abiertos, entre otros: continuidad de captura entre ventanas, traza de recursos por
ventana completa en un mismo par, causa de las alertas de recursos del monitor, evidencia
de salida del worker, y la revisión independiente externa que el propietario ha decidido solicitar.
