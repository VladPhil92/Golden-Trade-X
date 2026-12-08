# Dashboards de investigación

[index.html](index.html) consume CSV de TradeLogger offline; [research.html](research.html) consume el resumen JSON de research con schema_version 1. No son el Command Center operativo ni una interfaz de órdenes. El reporte GTX 14.3 de reconciliación no es automáticamente compatible con esos formatos; no cargarlo como si fuera P&L. El dashboard principal conserva Chart.js con integridad SRI y aviso cuando el CDN no está disponible. [Arquitectura](../docs/ARCHITECTURE.md) · [estado de validación](../docs/GTX_IMPLEMENTATION_STATUS.md).

## GTX Command Center — preparación UI-01

[Plan de desarrollo y auditoría de cinco interfaces](../docs/GTX_DASHBOARD_DEVELOPMENT_PLAN.md) · [Contratos preliminares de presentación](CONTRACTS.md).

Preparación offline vinculada a GTX 15.7. No es una aplicación operativa, no instala dependencias ni autoriza DEMO o capital real. Las interfaces existentes se conservan hasta validar su migración.

## UI-02 — sistema visual provisional

[Laboratorio visual offline](design/preview.html) · [Tokens y protocolo de validación](design/README.md). UI-01 (#256) y UI-02 (#258) están integrados; la aprobación de identidad y benchmark de escritorio siguen pendientes. El prototipo no conecta con MT5 ni representa datos de cuenta.
