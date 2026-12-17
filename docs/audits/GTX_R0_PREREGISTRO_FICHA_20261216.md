# Ficha de preregistro R0 — ensayo R2 nuevo (borrador para firma)

Estado: **DEFERRED**. Esta ficha no es autorización ni script de lanzamiento. No inicia capturas,
entrenamiento, órdenes ni cambia el EA. Complementa [GTX_CEP03_R0_HANDOFF.md](../GTX_CEP03_R0_HANDOFF.md)
con el estado conocido al 2026-12-17 y las comprobaciones pendientes para una nueva ventana.
Referencias: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302),
[protocolo 14.1](../GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md). Solo DEMO.

## Estado conocido (repositorio, 2026-12-17)

| Elemento | Estado | Nota |
|---|---|---|
| Parada controlada (CEP-04J) | Gate nativo Windows pasado (3 passed, sha 8bf740f) | No acredita R2 por sí solo |
| Calendario 2026 | Aprobado y activo, solo DEMO | Termina 2026-12-31 |
| Calendario 2027 | **No existe** | El EA queda FAIL_CLOSED desde 2027-01-01; la ventana R0–R2 debe cerrar antes o esperar al calendario 2027 |
| Slippage (B3) | Calibrado (BTCUSD=2000, GOLD=60 pts) | InpMaxSpreadBps=15 en preset BTC DEMO (antes 10; ~9 bps observados) |
| U0–U2 | Parciales por capturas del operador (15-dic) | Exclusividad declarada, no certificada |
| U3 | [Ratificación del 15 de diciembre](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7746005448) | Reproducción y cotejo registrados en modalidad SOLO_OPERATOR, sin certificación independiente. |
| U4 | [Autorización condicionada](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7746081361) y archivo reportado el 15 de diciembre | La captura privada del operador muestra `CONTROLES U4 OK`, confirmación manual, `U4 ARCHIVE SUCCESS`, marcador activo falso y adquisición no autorizada. La huella mostrada coincide con la autorizada y con el [original conservado](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7739086092). |
| Calendario de sesiones de BTCUSD | [Cobertura declarada](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7747454553) hasta el 16 de diciembre a las 22:00 UTC, ya vencida | El calendario económico del EA no sustituye el calendario del bróker para el plan de captura. |

El SHA-256 del marcador histórico es `a83a2fb2931ca6f50e36f5dbcf25ae2d61af3b7531324acf1e7f31e55e766e52`. El cotejo es documental. No se inspeccionó directamente el equipo ni se verificaron los bytes actuales del archivo local. Conservar el archivo y la copia anterior. No repetir el movimiento ni aplicar el permiso histórico a otro marcador.

## Controles de la próxima sesión

| Campo | Valor | UTC | Evidencia / pin |
|---|---|---|---|
| SHA exacto de main y 4 workflows | _pendiente_ | | |
| Plan nuevo (ID, ventana prospectiva, presupuesto) | _pendiente_ | | |
| Perfil siete frames y calendario vigente (pins) | _pendiente_ | | |
| Reloj externo y offset de servidor | _pendiente_ | | |
| Terminal DEMO dedicado, bloqueo de trading externo | _pendiente_ | | |
| Inventario de escritores/procesos contemporáneo | _pendiente_ | | |
| Baseline CPU/RAM/disco y condiciones de interrupción | _pendiente_ | | |
| Punto de intervención R2 preregistrado | _pendiente_ | | |
| Pin externo del informe `review-preregistration` | _pendiente_ | | |

## Decisiones previas que necesita

1. Revalidar la custodia del archivo U4, la exclusividad y el estado actual del marcador. Si hay discrepancias, conservar y diferir.
2. Fijar una ventana futura con calendario de sesiones vigente, cierre D1 previo y revisión R0 reproducida antes del inicio. Verificar R1 antes de solicitar una autorización específica para R2.
3. Declaración propietario=operador=revisor, sin atribuir independencia humana.

La [política de recursos registrada](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7747864805) exige CPU de hasta 85 %, RAM disponible de al menos 1,5 GiB y disco disponible de al menos 5 GiB, con muestras cada 5 segundos. El objetivo de R2 es interrumpir tras dos observaciones completas de BTCUSD en un máximo de seis minutos. El [ensayo del 16 de diciembre](https://github.com/VladPhil92/Golden-Trade-X/issues/302#issuecomment-7772644867) agotó las seis posiciones y careció de informe consolidado de recursos. Las autorizaciones anteriores no cubren una nueva ejecución.

## Fuera de alcance

Ejecución de R0–R5, cambios en EA/presets/runtime/workflows, cierre de #302 o #227.
