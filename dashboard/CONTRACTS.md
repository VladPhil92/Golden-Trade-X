# GTX Command Center — Contratos preliminares de presentación (UI-01)

Propuesta v0.1. Especificación de diseño, no esquema de producción ni implementación IPC. No crea API, procesos, permisos o integraciones operativas. Los contratos fuente existentes conservan autoridad. Los adaptadores futuros deben validar, no reinterpretar ni modificar datos originales.

## Snapshot de lectura

Cada snapshot se construye a partir de una fuente validada y un checkpoint explícito. No juntar fuentes distintas en un supuesto estado atómico; si existen varios checkpoints, presentarlos separadamente con identidad y alcance. Usar UTC ISO 8601 con offset Z, tiempos de origen/recepción cuando existan, y unidades explícitas. Nunca fabricar tiempos. Los IDs de cuenta visibles se enmascaran; el backend mantiene identidad exacta para validación.

| Campo | Tipo y semántica |
|---|---|
| schema_version | entero 1, desconocidos se rechazan |
| snapshot_id | identificador no vacío de snapshot; no autorización |
| scope | SYNTHETIC, HISTORICAL, SHADOW, BROKER_DEMO, BROKER_REAL_READ_ONLY o UNKNOWN |
| observed_at_utc | timestamp de evidencia o null si no existe |
| generated_at_utc | timestamp de generación del snapshot |
| source | identificador de contrato y versión, checkpoint y hash SHA-256 si disponibles |
| account | null o identidad enmascarada, servidor, divisa y tipo verificados; sin secretos |
| data_status | NOT_PROVIDED, VALID, STALE, INVALID, CONFLICT o UNKNOWN |
| connection | CONNECTED, DISCONNECTED o UNKNOWN; CONNECTED solo desde evidencia actual del backend |
| metrics | objetos con value (decimal serializado o null), unit, status, source_ref |
| decision | null o id, LONG/SHORT/NO_TRADE, tiempo, expiración, motivos y referencia de evidencia; no orden |
| permissions | órdenes DEMO=false, órdenes REAL=false, cambios de riesgo=false y promoción=false en todo fixture UI-01 |

Reglas: valores ausentes o no confiables se muestran como N/D; cero observado es distinto de null. Decimales finitos, moneda ISO identificada para valores monetarios; no sumar divisas sin conversión trazable. Estado VALID implica validación del contrato de entrada, no rentabilidad ni autorización. STALE/INVALID/CONFLICT no se muestra como dato vigente. Scope sintético o histórico nunca indica conexión viva ni resultados de cuenta. Un cambio de cuenta, build o política invalida vistas dependientes y cachés; no reutilizar el último valor como actual. No incluir contraseñas, tokens ni rutas privadas innecesarias. Un hash verifica identidad de bytes, no autenticidad independiente.

## Fuentes y adaptación

- CSV TradeLogger -> histórico, no balance/equity actual; conservar versión de parser y origen.
- Research schema_version=1 -> métricas experimentales; no acepta replay 14.3 por similitud.
- Journal verificado / 7A / 8A -> checkpoint y calidad de evidencia, no broker conectado.
- 9.12 -> scopes de cada sección; ejecución sintética separada de replay económico.
- 14.3 -> decisiones y abstenciones, no permiso ni órdenes.
- 14.4–14.8 -> futuras fuentes autorizadas de riesgo, bróker, reconciliación, salud y ledger; integraciones bloqueadas hasta sus dependencias.

## Acciones administrativas futuras (no implementadas)

Separar canal de lectura del canal privilegiado. Cada solicitud futura debe vincular request_id/idempotencia, identidad de operador autenticado, acción permitida, cuenta/build/política, fecha y expiración, estado esperado y evidencia. El backend valida de nuevo las condiciones y devuelve DENIED, PENDING_CONFIRMATION, APPLIED o UNKNOWN con referencia auditable; APPLIED solo tras confirmación verificable. No reintentar automáticamente UNKNOWN. Kill switch persistente, pausa y cierre de posiciones son acciones distintas. Cerrar ventana no emite órdenes ni equivale a parar. El frontend nunca cambia reservas, modelos, límites ni credenciales directamente. Capital real permanece bloqueado.

## Pruebas de contrato a implementar en UI-02/03

1. Fixture sintético visible como sintético y todas las acciones denegadas.
2. Valor null y cero se presentan de forma distinta.
3. Scope histórico con flag de conexión viva se rechaza.
4. Cambio de cuenta y checkpoint invalida snapshot anterior.
5. Versión desconocida, timestamp inválido, NaN, hash malformado, duplicado o conflicto no se normalizan silenciosamente.
6. Fuentes independientes no se mezclan; métricas de P&L requieren reconciliación y divisa.
7. Estado obsoleto no habilita controles; UNKNOWN no se muestra como éxito.
8. La interfaz se mantiene operativa con fuentes ausentes, sin contactar MT5 ni modificar journal.

Las pruebas de esta lista son requisitos pendientes, no resultados ejecutados. UI-01 termina con revisión de este contrato y de la auditoría, no con una afirmación de cobertura o ejecución.
