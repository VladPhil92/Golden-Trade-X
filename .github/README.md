# Automatización y gobernanza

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
