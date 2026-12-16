# Ficha de preregistro R0 — ensayo R2 nuevo (borrador para firma)

Estado: **DEFERRED**. Esta ficha no es autorización ni script de lanzamiento. No inicia capturas,
entrenamiento, órdenes ni cambia el EA. Complementa [GTX_CEP03_R0_HANDOFF.md](../GTX_CEP03_R0_HANDOFF.md)
con el estado conocido al 2026-12-16 y los campos que solo el propietario puede llenar.
Referencias: [#302](https://github.com/VladPhil92/Golden-Trade-X/issues/302),
[protocolo 14.1](../GTX_14_1_RESILIENCE_VALIDATION_PROTOCOL.md). Solo DEMO.

## Estado conocido (repositorio, 2026-12-16)

| Elemento | Estado | Nota |
|---|---|---|
| Parada controlada (CEP-04J) | Gate nativo Windows pasado (3 passed, sha 8bf740f) | No acredita R2 por sí solo |
| Calendario 2026 | Aprobado y activo, solo DEMO | Termina 2026-12-31 |
| Calendario 2027 | **No existe** | El EA queda FAIL_CLOSED desde 2027-01-01; la ventana R0–R2 debe cerrar antes o esperar al calendario 2027 |
| Slippage (B3) | Calibrado (BTCUSD=2000, GOLD=60 pts) | Aviso: InpMaxSpreadBps=10 en preset BTC vs ~9 bps observados |
| U0–U2 | Parciales por capturas del operador (15-dic) | Exclusividad declarada, no certificada |
| U3 | Pin del expediente registrado (ZIP 21641 B); revisión en segunda sesión pendiente | |
| U4 | No autorizado | Requisito previo de R0–R3 según protocolo |

## Campos a completar por el propietario (no inventar)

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

1. U3 completada y U4 autorizada por escrito en #302 (o decisión registrada de que no aplica).
2. Fecha de ensayo respecto al fin del calendario 2026.
3. Declaración propietario=operador=revisor, sin atribuir independencia humana.

## Fuera de alcance

Ejecución de R0–R5, cambios en EA/presets/runtime/workflows, cierre de #302 o #227.
