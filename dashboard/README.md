# Dashboards de investigación

## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). 30 archivos; UI-01 integrado, UI-02 herramientas y ensamblador #278 integrados; benchmark nativo/identidad/licencia pendientes. UI-03 preparación #264/#274–276; #282 abierto; no shell aceptado. [Matriz de avance](../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

[index.html](index.html) consume CSV de TradeLogger offline; [research.html](research.html) consume el resumen JSON de research con schema_version 1. No son el Command Center operativo ni una interfaz de órdenes. El reporte GTX 14.3 de reconciliación no es automáticamente compatible con esos formatos; no cargarlo como si fuera P&L. El dashboard principal conserva Chart.js con integridad SRI y aviso cuando el CDN no está disponible. [Arquitectura](../docs/ARCHITECTURE.md) · [estado de validación](../docs/GTX_IMPLEMENTATION_STATUS.md).

## GTX Command Center — preparación UI-01

[Plan de desarrollo y auditoría de cinco interfaces](../docs/GTX_DASHBOARD_DEVELOPMENT_PLAN.md) · [Contratos preliminares de presentación](CONTRACTS.md).

Preparación offline vinculada a GTX 15.7. No es una aplicación operativa, no instala dependencias ni autoriza DEMO o capital real. Las interfaces existentes se conservan hasta validar su migración.

## UI-02 — sistema visual provisional

[Laboratorio visual offline](design/preview.html) · [Tokens y protocolo de validación](design/README.md). UI-01 (#256) y UI-02 (#258) están integrados; la aprobación de identidad y benchmark de escritorio siguen pendientes. El prototipo no conecta con MT5 ni representa datos de cuenta.

## Estado consolidado y siguiente prueba en Windows

Corte verificable [7c67fed](https://github.com/VladPhil92/Golden-Trade-X/commit/7c67fed6749ba5d43d10d7c7860021f470b5d4cf). Preparación integrada: #264 [modelo](PRESENTATION_PREP.md), #273 [referencias de marca](design/REFERENCE_EVIDENCE.md), #274 [catálogo](MODULE_CATALOG_PREP.md), #276 [navegación](NAVIGATION_PREP.md). #268, #271 y #272 integran el evaluador, recolector y diagnóstico funcional. #275 y #278 continúan abiertos al corte. Integración de archivos no equivale a aceptación independiente. El logo original no está distribuido como activo de producción. No hay ejecutable nativo ni conexión al bróker.

Prueba conjunta offline propuesta (146 casos definidos; no se afirma ejecución local):

    python -m pytest tests/test_dashboard_consolidated_contract.py -q

**Ruta crítica del operador:** cuando no se afecte una captura activa, usar un checkout de pruebas separado y ejecutar primero el diagnóstico Tkinter:

    py -3.12 -m dashboard.benchmark.tk_candidate --smoke

Consultar [diagnóstico nativo](benchmark/NATIVE_SMOKE.md), [protocolo comparativo](benchmark/README.md), [recolección](benchmark/WINDOWS_COLLECTION.md) y [evaluación](benchmark/EVIDENCE.md). Qt solo después de aprobación de versión/licencia en entorno aislado. No instalar dependencias en producción ni lanzar los dos candidatos simultáneamente. Un diagnóstico exitoso no acredita recursos, DPI, accesibilidad, licencias o aceptación UI-02. Las mediciones y revisiones pendientes siguen bloqueando UI-03 nativa; no alterar las capturas ni los gates. Mantener resultados y logs locales, sin credenciales.
