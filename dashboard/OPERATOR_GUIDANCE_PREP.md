# GTX Command Center — ayuda contextual del operador

Preparación independiente offline UI-03, asociada a GTX 15.7; no constituye una nueva fase numerada ni integración operativa. La única fase activa de la ruta crítica sigue siendo 14.1 / W02 / #302. El PR #337 de investigación fundamental conserva su rama y alcance.

## Entregable

`dashboard.module_catalog.present_operator_guidance(state)` reutiliza ShellState, View y el catálogo de doce vistas existentes. Devuelve propósito, limitación y dependencia de cada vista en español o inglés. No altera present_module ni el contrato de navegación existente. Los textos explican funcionalidades previstas; no certifican que estén disponibles ni describen el estado actual de GTX.

La ayuda distingue explícitamente datos no disponibles de cero, simulación de P&L real, hipótesis de órdenes, hash de autenticidad, resultado desconocido de fallo confirmado, y cierre de ventana de detención del motor. No proporciona comandos, solicita credenciales ni permite operaciones. Conexión UNKNOWN, integración NOT_INTEGRATED y permisos de órdenes, riesgo y promoción siempre false.

## Verificación

Desde la raíz del repositorio:
```text
python -m pytest -q tests/test_dashboard_operator_guidance.py tests/test_dashboard_module_catalog.py tests/test_dashboard_consolidated_contract.py
```

Se definen 87 casos nuevos: 72 combinaciones de vista/idioma/evidencia, 12 de traducción y tema, 3 de aislamiento, rechazo y compatibilidad. Son pruebas de software; no se afirma ejecución, rendimiento, accesibilidad nativa o aceptación Windows. Exact-head CI y revisión pendientes.

## Siguiente trabajo permitido

Revisar claridad de traducciones y textos, preparar casos offline de experiencia del usuario y conservar la compatibilidad de las doce vistas. La incorporación a un shell nativo sigue condicionada a UI-02 (benchmark, licencias, marca, revisión) y las dependencias del Plan Maestro. No se cambia toolkit, captura, workflow, bróker, configuración, permisos, automatización ni horizonte 15.10.
