# Configuración versionada

## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). 42 archivos; conservar políticas y presets congelados; reconciliar contratos MTF sin modificar permisos. [Matriz de avance](../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

- Baseline: [GoldenTradeX.set](GoldenTradeX.set) y perfiles de investigación en [research/](research/). No modificar riesgo ni activar trading real.
- [intelligence/](intelligence/): [capabilities](intelligence/capabilities.json) y [permissions](intelligence/permissions.json); catálogo de investigación, no tokens de autoridad.
- [campaign_requirements.lock](campaign_requirements.lock): dependencias directas exactas de campañas.
- [official_validation_campaign.json](official_validation_campaign.json): genérico, con referencias de ejemplo y build provisional. Las variantes [XM GOLD](official_validation_campaign.xm_gold.json) y [XM BTCUSD](official_validation_campaign.xm_btcusd.json) tienen alcance broker único, no validación empírica. Requieren preflight, attestation runtime y evidencia. [Políticas y calendario](../docs/L4_OFFICIAL_OOS_CAMPAIGN.md) no se alteran por actualización documental.

## Archivos del corte
- [GoldenTradeX.set](GoldenTradeX.set)
- [GoldenTradeX_XAGUSD.set](GoldenTradeX_XAGUSD.set)
- [ablation_matrix.example.json](ablation_matrix.example.json)
- [ablation_matrix.v1.json](ablation_matrix.v1.json)
- [campaign_requirements.lock](campaign_requirements.lock)
- [daily_opportunity_policy.example.json](daily_opportunity_policy.example.json)
- [demo/GoldenTradeX_BTCUSD_DEMO.set](demo/GoldenTradeX_BTCUSD_DEMO.set)
- [demo/GoldenTradeX_GOLD_DEMO.set](demo/GoldenTradeX_GOLD_DEMO.set)
- [economic_calendar.example.json](economic_calendar.example.json)
- [economic_calendar.v1.json](economic_calendar.v1.json)
- [execution_environment.example.json](execution_environment.example.json)
- [execution_environment.xm_btcusd.v1.json](execution_environment.xm_btcusd.v1.json)
- [execution_environment.xm_gold.v1.json](execution_environment.xm_gold.v1.json)
- [experiment.example.json](experiment.example.json)
- [forward_demo_plan.example.json](forward_demo_plan.example.json)
- [forward_demo_policy.example.json](forward_demo_policy.example.json)
- [forward_demo_policy.v1.json](forward_demo_policy.v1.json)
- [intelligence/capabilities.json](intelligence/capabilities.json)
- [intelligence/permissions.json](intelligence/permissions.json)
- [official_validation_campaign.example.json](official_validation_campaign.example.json)
- [official_validation_campaign.json](official_validation_campaign.json)
- [official_validation_campaign.xm_btcusd.json](official_validation_campaign.xm_btcusd.json)
- [official_validation_campaign.xm_gold.json](official_validation_campaign.xm_gold.json)
- [promotion_policy.example.json](promotion_policy.example.json)
- [promotion_policy.v1.json](promotion_policy.v1.json)
- [rc1_release_bundle.example.json](rc1_release_bundle.example.json)
- [research/GoldenTradeX_BTCUSD_M15.experimental.set](research/GoldenTradeX_BTCUSD_M15.experimental.set)
- [research/GoldenTradeX_GOLD_M15_adaptive.experimental.set](research/GoldenTradeX_GOLD_M15_adaptive.experimental.set)
- [research/GoldenTradeX_XM_GOLD_BTC_MultiStrategy_Shadow.set](research/GoldenTradeX_XM_GOLD_BTC_MultiStrategy_Shadow.set)
- [research/GoldenTradeX_v31_Shadow_AOnly.set](research/GoldenTradeX_v31_Shadow_AOnly.set)
- [research/GoldenTradeX_v32_XM_GOLD_BTC_Shadow.set](research/GoldenTradeX_v32_XM_GOLD_BTC_Shadow.set)
- [research/agent_capital_preservation.example.json](research/agent_capital_preservation.example.json)
- [research/agent_runtime.example.json](research/agent_runtime.example.json)
- [research/strategy_shadow_replay.example.json](research/strategy_shadow_replay.example.json)
- [research_manifest.example.json](research_manifest.example.json)
- [robustness_plan.example.json](robustness_plan.example.json)
- [robustness_policy.example.json](robustness_policy.example.json)
- [robustness_policy.v1.json](robustness_policy.v1.json)
- [robustness_policy.xm_single.v1.json](robustness_policy.xm_single.v1.json)
- [robustness_template.example.json](robustness_template.example.json)
- [robustness_template.xm_single.v1.json](robustness_template.xm_single.v1.json)
- [walk_forward_plan.example.json](walk_forward_plan.example.json)
- [walk_forward_plan.v1.json](walk_forward_plan.v1.json)

## CMI-02.2 — External financial sources

[Descriptive registry V1](external_financial_sources.v1.json) · [contract and offline report](../docs/AGENT_EXTERNAL_SOURCE_REGISTRY.md). Not an executable allowlist, provider approval, subscription or schedule.
