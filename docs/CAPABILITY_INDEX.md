# GTX — Índice de capacidades

Inventario derivado de [capabilities.json](../config/intelligence/capabilities.json) en 3934219: 77 grupos, 113 módulos distintos. Todos los módulos registrados existían y todos los agent_*.py estaban registrados en ese corte. Las dependencias son de planificación, no un grafo de imports ni permisos.

| ID | Modo | Módulos | Requisitos |
|---|---|---|---|
| `perception` | offline | [agent_perception.py](../scripts/agent_perception.py) | — |
| `capture_orchestrator` | operator_only | [agent_capture_orchestrator.py](../scripts/agent_capture_orchestrator.py) | `capture` |
| `capture` | operator_only | [agent_broker_ticks.py](../scripts/agent_broker_ticks.py), [agent_capture_session.py](../scripts/agent_capture_session.py), [agent_margin_contract.py](../scripts/agent_margin_contract.py), [agent_mt5_capture.py](../scripts/agent_mt5_capture.py) | — |
| `memory` | operator_only | [agent_control.py](../scripts/agent_control.py), [agent_memory.py](../scripts/agent_memory.py), [agent_runtime.py](../scripts/agent_runtime.py) | — |
| `semantic` | offline | [agent_evidence_explanations.py](../scripts/agent_evidence_explanations.py), [agent_evidence_extraction.py](../scripts/agent_evidence_extraction.py), [agent_semantic_memory.py](../scripts/agent_semantic_memory.py) | — |
| `cognition` | offline | [agent_cognition.py](../scripts/agent_cognition.py) | `perception` |
| `historical` | offline | [agent_correlation_intelligence.py](../scripts/agent_correlation_intelligence.py), [agent_historical_market.py](../scripts/agent_historical_market.py) | — |
| `comparative` | offline | [agent_comparative_backtesting.py](../scripts/agent_comparative_backtesting.py), [agent_cost_resilience.py](../scripts/agent_cost_resilience.py), [agent_strategy_comparison.py](../scripts/agent_strategy_comparison.py) | — |
| `learning` | offline | [agent_frozen_learning.py](../scripts/agent_frozen_learning.py), [agent_performance_intelligence.py](../scripts/agent_performance_intelligence.py), [agent_predictive_drift.py](../scripts/agent_predictive_drift.py), [agent_regime_adaptation.py](../scripts/agent_regime_adaptation.py) | `semantic` |
| `optimization` | offline | [agent_bayesian_optimization.py](../scripts/agent_bayesian_optimization.py) | `comparative` |
| `quantitative` | offline | [agent_evaluation_registration.py](../scripts/agent_evaluation_registration.py), [agent_integrated_evaluation.py](../scripts/agent_integrated_evaluation.py), [agent_statistical_validation.py](../scripts/agent_statistical_validation.py), [agent_strategy_ensemble.py](../scripts/agent_strategy_ensemble.py) | `comparative` |
| `stress` | offline | [agent_adversarial_market.py](../scripts/agent_adversarial_market.py), [agent_capital_stress.py](../scripts/agent_capital_stress.py), [agent_joint_adversarial_capital.py](../scripts/agent_joint_adversarial_capital.py), [agent_joint_capital_stress.py](../scripts/agent_joint_capital_stress.py) | `comparative` |
| `capital` | offline | [agent_capital_efficiency.py](../scripts/agent_capital_efficiency.py), [agent_dynamic_equity.py](../scripts/agent_dynamic_equity.py), [agent_financial_reporting.py](../scripts/agent_financial_reporting.py), [agent_portfolio_allocation.py](../scripts/agent_portfolio_allocation.py), [agent_portfolio_risk.py](../scripts/agent_portfolio_risk.py) | `comparative` |
| `execution_rehearsal` | operator_only | [agent_demo_preflight.py](../scripts/agent_demo_preflight.py), [agent_execution_state.py](../scripts/agent_execution_state.py), [agent_order_reconciliation.py](../scripts/agent_order_reconciliation.py), [agent_risk_reservation.py](../scripts/agent_risk_reservation.py) | — |
| `operations` | operator_only | [agent_backup_integrity.py](../scripts/agent_backup_integrity.py), [agent_incident_intelligence.py](../scripts/agent_incident_intelligence.py), [agent_operational_supervisor.py](../scripts/agent_operational_supervisor.py), [agent_system_health.py](../scripts/agent_system_health.py) | — |
| `interface` | operator_only | [agent_command_center.py](../scripts/agent_command_center.py), [agent_contextual_dialogue.py](../scripts/agent_contextual_dialogue.py), [agent_conversational_query.py](../scripts/agent_conversational_query.py), [agent_desktop.py](../scripts/agent_desktop.py), [agent_intelligence_core.py](../scripts/agent_intelligence_core.py) | — |
| `registry` | operator_only | [agent_capability_audit.py](../scripts/agent_capability_audit.py), [agent_capability_contracts.py](../scripts/agent_capability_contracts.py), [agent_capability_registry.py](../scripts/agent_capability_registry.py) | — |
| `official_context` | operator_only | [agent_official_context.py](../scripts/agent_official_context.py) | — |
| `evidence_gateway` | operator_only | [agent_evidence_gateway.py](../scripts/agent_evidence_gateway.py) | — |
| `intelligence_orchestrator` | operator_only | [agent_intelligence_orchestrator.py](../scripts/agent_intelligence_orchestrator.py) | — |
| `dynamic_world` | offline | [agent_dynamic_world.py](../scripts/agent_dynamic_world.py) | `perception` |
| `scenario_intelligence` | offline | [agent_scenario_intelligence.py](../scripts/agent_scenario_intelligence.py) | `dynamic_world` |
| `probabilistic_intelligence` | operator_only | [agent_probabilistic_intelligence.py](../scripts/agent_probabilistic_intelligence.py), [agent_scenario_cohort.py](../scripts/agent_scenario_cohort.py) | — |
| `strategy_selection` | operator_only | [agent_strategy_selection.py](../scripts/agent_strategy_selection.py) | — |
| `adversarial_intelligence` | operator_only | [agent_adversarial_intelligence.py](../scripts/agent_adversarial_intelligence.py) | — |
| `decision_intelligence` | operator_only | [agent_decision_intelligence.py](../scripts/agent_decision_intelligence.py) | — |
| `experience_learning` | operator_only | [agent_experience_learning.py](../scripts/agent_experience_learning.py) | — |
| `execution_intelligence` | operator_only | [agent_execution_intelligence.py](../scripts/agent_execution_intelligence.py) | — |
| `institutional_command_center` | operator_only | [agent_institutional_command_center.py](../scripts/agent_institutional_command_center.py) | — |
| `empirical_evidence_audit` | operator_only | [agent_empirical_evidence_audit.py](../scripts/agent_empirical_evidence_audit.py) | — |
| `high_performance_replay` | operator_only | [agent_high_performance_replay.py](../scripts/agent_high_performance_replay.py) | — |
| `historical_training_dataset` | operator_only | [agent_historical_training_dataset.py](../scripts/agent_historical_training_dataset.py) | — |
| `advanced_feature_engineering` | operator_only | [agent_advanced_feature_engineering.py](../scripts/agent_advanced_feature_engineering.py) | — |
| `machine_learning_benchmark` | operator_only | [agent_ml_benchmark.py](../scripts/agent_ml_benchmark.py) | — |
| `walk_forward` | operator_only | [agent_walk_forward.py](../scripts/agent_walk_forward.py) | — |
| `statistical_robustness` | operator_only | [agent_statistical_robustness.py](../scripts/agent_statistical_robustness.py) | — |
| `capital_efficiency_validation` | operator_only | [agent_capital_efficiency_validation.py](../scripts/agent_capital_efficiency_validation.py) | — |
| `prospective_demo_validation` | operator_only | [agent_prospective_demo_validation.py](../scripts/agent_prospective_demo_validation.py) | — |
| `institutional_readiness` | operator_only | [agent_institutional_readiness.py](../scripts/agent_institutional_readiness.py) | — |
| `capture_evidence_preservation` | operator_only | [agent_capture_evidence_preservation.py](../scripts/agent_capture_evidence_preservation.py) | — |
| `unified_empirical_pipeline` | operator_only | [agent_unified_empirical_pipeline.py](../scripts/agent_unified_empirical_pipeline.py) | — |
| `historical_data_expansion` | operator_only | [agent_historical_data_expansion.py](../scripts/agent_historical_data_expansion.py) | — |
| `computational_benchmark` | operator_only | [agent_computational_benchmark.py](../scripts/agent_computational_benchmark.py) | — |
| `model_training_experiment` | operator_only | [agent_model_training_experiment.py](../scripts/agent_model_training_experiment.py) | — |
| `model_economic_integration` | operator_only | [agent_model_economic_integration.py](../scripts/agent_model_economic_integration.py) | — |
| `independent_evidence_attestation` | operator_only | [agent_independent_evidence_attestation.py](../scripts/agent_independent_evidence_attestation.py) | — |
| `research_worker_guard` | operator_only | [agent_research_worker_guard.py](../scripts/agent_research_worker_guard.py) | — |
| `prospective_shadow_campaign` | operator_only | [agent_prospective_shadow_campaign.py](../scripts/agent_prospective_shadow_campaign.py) | — |
| `institutional_release_audit` | operator_only | [agent_institutional_release_audit.py](../scripts/agent_institutional_release_audit.py) | — |
| `advanced_market_regime` | operator_only | [agent_advanced_market_regime.py](../scripts/agent_advanced_market_regime.py) | — |
| `predictive_model_drift` | operator_only | [agent_predictive_model_drift.py](../scripts/agent_predictive_model_drift.py) | — |
| `contextual_strategy_selection` | operator_only | [agent_contextual_strategy_selection.py](../scripts/agent_contextual_strategy_selection.py) | — |
| `adaptive_parameter_optimization` | operator_only | [agent_adaptive_parameter_optimization.py](../scripts/agent_adaptive_parameter_optimization.py) | — |
| `champion_challenger` | operator_only | [agent_champion_challenger.py](../scripts/agent_champion_challenger.py) | — |
| `controlled_incremental_learning` | operator_only | [agent_controlled_incremental_learning.py](../scripts/agent_controlled_incremental_learning.py) | — |
| `experimental_meta_learning` | operator_only | [agent_experimental_meta_learning.py](../scripts/agent_experimental_meta_learning.py) | — |
| `uncertainty_intelligence` | operator_only | [agent_uncertainty_intelligence.py](../scripts/agent_uncertainty_intelligence.py) | — |
| `explainable_financial_intelligence` | operator_only | [agent_explainable_financial_intelligence.py](../scripts/agent_explainable_financial_intelligence.py) | — |
| `adaptive_intelligence_validation` | operator_only | [agent_adaptive_intelligence_validation.py](../scripts/agent_adaptive_intelligence_validation.py) | — |
| `multi_asset_intelligence` | operator_only | [agent_multi_asset_intelligence.py](../scripts/agent_multi_asset_intelligence.py) | — |
| `dynamic_capital_allocation` | operator_only | [agent_dynamic_capital_allocation.py](../scripts/agent_dynamic_capital_allocation.py) | — |
| `advanced_position_sizing` | operator_only | [agent_advanced_position_sizing.py](../scripts/agent_advanced_position_sizing.py) | — |
| `leverage_margin_intelligence` | operator_only | [agent_leverage_margin_intelligence.py](../scripts/agent_leverage_margin_intelligence.py) | — |
| `portfolio_correlation_intelligence` | operator_only | [agent_portfolio_correlation_intelligence.py](../scripts/agent_portfolio_correlation_intelligence.py) | — |
| `tail_risk_management` | operator_only | [agent_tail_risk_management.py](../scripts/agent_tail_risk_management.py) | — |
| `liquidity_intelligence` | operator_only | [agent_liquidity_intelligence.py](../scripts/agent_liquidity_intelligence.py) | — |
| `execution_optimization` | operator_only | [agent_execution_optimization.py](../scripts/agent_execution_optimization.py) | `liquidity_intelligence` |
| `capital_preservation` | operator_only | [agent_capital_preservation.py](../scripts/agent_capital_preservation.py) | `memory`, `execution_rehearsal`, `leverage_margin_intelligence` |
| `portfolio_stress_validation` | operator_only | [agent_portfolio_stress_validation.py](../scripts/agent_portfolio_stress_validation.py) | `capital_preservation`, `execution_optimization`, `leverage_margin_intelligence` |
| `acquisition_runtime` | operator_only | [agent_acquisition_runtime.py](../scripts/agent_acquisition_runtime.py) | `capture_orchestrator`, `capture_evidence_preservation` |
| `causal_data_intelligence` | operator_only | [agent_causal_data_intelligence.py](../scripts/agent_causal_data_intelligence.py) | `acquisition_runtime`, `capture_evidence_preservation`, `evidence_gateway`, `historical_data_expansion`, `historical_training_dataset` |
| `integrated_decision_engine` | operator_only | [agent_integrated_decision_engine.py](../scripts/agent_integrated_decision_engine.py) | `causal_data_intelligence`, `probabilistic_intelligence` |
| `integrated_signed_decision_parity` | operator_only | [agent_integrated_signed_parity.py](../scripts/agent_integrated_signed_parity.py) | `integrated_decision_engine`, `independent_evidence_attestation` |
| `integrated_economic_replay` | operator_only | [agent_integrated_economic_replay.py](../scripts/agent_integrated_economic_replay.py) | `integrated_decision_engine`, `strategy_selection` |
| `campaign_capture_coverage` | operator_only | [agent_campaign_capture_coverage.py](../scripts/agent_campaign_capture_coverage.py) | `integrated_campaign_registration`, `integrated_campaign_reconciliation`, `capture_evidence_preservation` |
| `integrated_campaign_registration` | operator_only | [agent_integrated_campaign_registration.py](../scripts/agent_integrated_campaign_registration.py) | `integrated_signed_decision_parity`, `integrated_decision_engine`, `independent_evidence_attestation` |
| `integrated_campaign_reconciliation` | operator_only | [agent_integrated_campaign_reconciliation.py](../scripts/agent_integrated_campaign_reconciliation.py) | `integrated_campaign_registration`, `causal_data_intelligence`, `probabilistic_intelligence` |

No ejecutar desde este índice. Consultar el [contrato del registro](AGENT_CAPABILITY_REGISTRY.md), la [política de permisos](../config/intelligence/permissions.json) y [estado](GTX_IMPLEMENTATION_STATUS.md).
