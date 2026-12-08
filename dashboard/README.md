# Dashboards de investigación

[index.html](index.html) consume CSV de TradeLogger offline; [research.html](research.html) consume el resumen JSON de research con schema_version 1. No son el Command Center operativo ni una interfaz de órdenes. El reporte GTX 14.3 de reconciliación no es automáticamente compatible con esos formatos; no cargarlo como si fuera P&L. El dashboard principal conserva Chart.js con integridad SRI y aviso cuando el CDN no está disponible. [Arquitectura](../docs/ARCHITECTURE.md) · [estado de validación](../docs/GTX_IMPLEMENTATION_STATUS.md).
