# Automatización y gobernanza

## CEP-02 — Verificación de protección clásica, 15 diciembre 2026

Paquete offline [#227](https://github.com/VladPhil92/Golden-Trade-X/issues/227). No se modifican reglas reales, gates ni permisos. La antigua entrada `scripts/configure-governance.ps1` (ruta relativa a este documento) ahora es **solo lectura**: se retira el PUT automático para no sobrescribir protecciones existentes o reducirlas por defecto. El propietario realiza cualquier cambio administrativo de forma separada en Settings > Branches/Rulesets; conservar controles más estrictos y no aplicar cambios si hay reglas desconocidas. La comparación exige seleccionar explícitamente el número de aprobaciones; 0 no es autorización de reducirlo ni certifica revisión independiente. #227 contiene el requisito histórico de aprobación independiente, que requiere conciliación expresa antes de cualquier aplicación.

Desde la raíz del repositorio, con Python y GitHub CLI autenticado con acceso de lectura a protección:

```powershell
python scripts/cep02_verify_branch_protection.py --approvals 1
# Alternativa de solo lectura, mismo contrato:
powershell -NoProfile -File .github/scripts/configure-governance.ps1 -RequiredApprovals 1
```

El valor 1 es una comparación con el requisito histórico, no una modificación. Códigos de salida: 0 = CLASSIC_SETTINGS_MATCH (solo campos clásicos evaluados), 1 = MISMATCH, 2 = UNVERIFIED. Si falla la invocación del wrapper, no hay verificación. El verificador exige protección, gates estrictos CI/MQL5/Reproducibility/Security, administración sin bypass clásico, resolución de conversaciones, force push y eliminación desactivados, y los campos de revisión definidos; no certifica rulesets, identidad del proveedor de checks, efectividad transaccional ni independencia humana. Un 403 no demuestra protección ausente. Inspeccionar también reglas efectivas y sus bypass por separado con acceso administrativo, preservar evidencia saneada y registrar decisión del propietario. No compartir tokens.

Pruebas aisladas: `python -m pytest -q tests/test_cep02_verify_branch_protection.py`. 28 escenarios con respuestas simuladas; no consultan la API real. El wrapper requiere comprobación nativa PowerShell; no se afirma realizada en la preparación local. No declarar protección efectiva ni cerrar #227 por aprobar fixtures. 14.1 y #302 permanecen DEFERRED, sin autorización de adquisición, entrenamiento ni órdenes.


## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). 22 archivos; 1/4 workflows exactos exitoso, 3 en curso al corte. No alterar gates. [Matriz de avance](../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

[CI](workflows/ci.yml), [Security](workflows/security.yml), [MQL5 Windows](workflows/mql5-windows.yml) y [Reproducible Validation](workflows/reproducibility.yml) son los cuatro controles de integración. #226 separa main pushes y PRs, sin alterar jobs ni permisos; Security conserva su programación. [Signed Campaign Scale](workflows/signed-campaign-scale.yml) prueba 4 ante cambios relevantes y admite 100 manualmente tras integración. Los workflows de materialización y campaña oficial requieren sus precondiciones propias. [CODEOWNERS](CODEOWNERS), [Dependabot](dependabot.yml) y [scripts de gobernanza](scripts/) describen controles deseados; no prueban protección administrativa efectiva. Consulte [estado](../docs/GTX_IMPLEMENTATION_STATUS.md). No introducir secretos ni lanzar campañas financieras como parte de una actualización documental.

## Workflows versionados
- [calendar-approval-freeze-pr.yml](workflows/calendar-approval-freeze-pr.yml)
- [ci.yml](workflows/ci.yml)
- [freeze-demo-execution-environment-approval.yml](workflows/freeze-demo-execution-environment-approval.yml)
- [freeze-economic-calendar-approval.yml](workflows/freeze-economic-calendar-approval.yml)
- [materialize-demo-execution-environment.yml](workflows/materialize-demo-execution-environment.yml)
- [materialize-economic-calendar.yml](workflows/materialize-economic-calendar.yml)
- [materialize-robustness-template.yml](workflows/materialize-robustness-template.yml)
- [mql5-windows.yml](workflows/mql5-windows.yml)
- [official-validation-campaign.yml](workflows/official-validation-campaign.yml)
- [reproducibility.yml](workflows/reproducibility.yml)
- [security.yml](workflows/security.yml)
- [signed-campaign-scale.yml](workflows/signed-campaign-scale.yml)
- [strategy-tester-ablation.yml](workflows/strategy-tester-ablation.yml)
- [strategy-tester-research.yml](workflows/strategy-tester-research.yml)
