# MetaTrader 5 — EA y módulos

## Actualización de inventario — 8 diciembre 2026

Corte [f33f06c](https://github.com/VladPhil92/Golden-Trade-X/commit/f33f06c05537d92aff18a33682e7b92a75c0293a). 46 archivos; verificación Windows del head en curso. El baseline M15 no certifica decisiones independientes en siete marcos. [Matriz de avance](../docs/GTX_COMPONENT_PROGRESS.md) · [Inventario completo](../docs/REPOSITORY_COMPONENT_INVENTORY.md). Secciones inferiores conservan su corte histórico.

El EA oficial [GoldenTradeX.mq5](Experts/GoldenTradeX/GoldenTradeX.mq5) conserva versión 2.64; [GoldenTradeXOpportunityShadow.mq5](Experts/GoldenTradeX/GoldenTradeXOpportunityShadow.mq5) es investigación shadow, no ejecución autorizada. [Includes](Include/GoldenTradeX/) separan señales, riesgo, ejecución, estado, calendario y telemetría; [tests MQL5](Scripts/Tests/) se compilan y ejecutan por el workflow Windows. No sustituirlos por las hipótesis Python de GTX 14.3. Mantener `InpAllowRealTrading=false`, presets y límites intactos. Ver [arquitectura](../docs/ARCHITECTURE.md) y [campaña oficial](../docs/L4_OFFICIAL_OOS_CAMPAIGN.md).

## Módulos y verificación
- [AdaptiveAnalysisEngine.mqh](Include/GoldenTradeX/AdaptiveAnalysisEngine.mqh)
- [ConfidenceEngine.mqh](Include/GoldenTradeX/ConfidenceEngine.mqh)
- [EconomicCalendarData.mqh](Include/GoldenTradeX/EconomicCalendarData.mqh)
- [EquityCurveFilter.mqh](Include/GoldenTradeX/EquityCurveFilter.mqh)
- [FibonacciEngine.mqh](Include/GoldenTradeX/FibonacciEngine.mqh)
- [HealthMonitor.mqh](Include/GoldenTradeX/HealthMonitor.mqh)
- [MarketRegimeEngine.mqh](Include/GoldenTradeX/MarketRegimeEngine.mqh)
- [MultiSymbolOpportunityScanner.mqh](Include/GoldenTradeX/MultiSymbolOpportunityScanner.mqh)
- [NewsFilter.mqh](Include/GoldenTradeX/NewsFilter.mqh)
- [OpportunityRanker.mqh](Include/GoldenTradeX/OpportunityRanker.mqh)
- [OpportunityTelemetry.mqh](Include/GoldenTradeX/OpportunityTelemetry.mqh)
- [OrderManager.mqh](Include/GoldenTradeX/OrderManager.mqh)
- [PartialTakeProfit.mqh](Include/GoldenTradeX/PartialTakeProfit.mqh)
- [PortfolioCorrelationGovernor.mqh](Include/GoldenTradeX/PortfolioCorrelationGovernor.mqh)
- [PositionStateManager.mqh](Include/GoldenTradeX/PositionStateManager.mqh)
- [ResearchTelemetry.mqh](Include/GoldenTradeX/ResearchTelemetry.mqh)
- [RiskManager.mqh](Include/GoldenTradeX/RiskManager.mqh)
- [SessionFilter.mqh](Include/GoldenTradeX/SessionFilter.mqh)
- [SetupAAdapter.mqh](Include/GoldenTradeX/SetupAAdapter.mqh)
- [SignalEngine.mqh](Include/GoldenTradeX/SignalEngine.mqh)
- [SmartMoneyEngine.mqh](Include/GoldenTradeX/SmartMoneyEngine.mqh)
- [StrategyOrchestrator.mqh](Include/GoldenTradeX/StrategyOrchestrator.mqh)
- [StrategyResearchTelemetry.mqh](Include/GoldenTradeX/StrategyResearchTelemetry.mqh)
- [TradeLogger.mqh](Include/GoldenTradeX/TradeLogger.mqh)
- [GoldenTradeX_ResetKillSwitch.mq5](Scripts/GoldenTradeX_ResetKillSwitch.mq5): reinicio manual y confirmado del Kill Switch; rechaza si hay posiciones abiertas de la magic.
- [TestAdaptiveAnalysis.mq5](Scripts/Tests/TestAdaptiveAnalysis.mq5)
- [TestExecutionLifecycle.mq5](Scripts/Tests/TestExecutionLifecycle.mq5)
- [TestFibonacci.mq5](Scripts/Tests/TestFibonacci.mq5)
- [TestHealthMonitor.mq5](Scripts/Tests/TestHealthMonitor.mq5)
- [TestIntegration.mq5](Scripts/Tests/TestIntegration.mq5)
- [TestMarketRegime.mq5](Scripts/Tests/TestMarketRegime.mq5)
- [TestMultiSymbolOpportunityScanner.mq5](Scripts/Tests/TestMultiSymbolOpportunityScanner.mq5)
- [TestNewsFilter.mq5](Scripts/Tests/TestNewsFilter.mq5)
- [TestOpportunityRanker.mq5](Scripts/Tests/TestOpportunityRanker.mq5)
- [TestOrderManager.mq5](Scripts/Tests/TestOrderManager.mq5)
- [TestPortfolioCorrelationGovernor.mq5](Scripts/Tests/TestPortfolioCorrelationGovernor.mq5)
- [TestPositionState.mq5](Scripts/Tests/TestPositionState.mq5)
- [TestPositionStateRestartStage1.mq5](Scripts/Tests/TestPositionStateRestartStage1.mq5)
- [TestPositionStateRestartStage2.mq5](Scripts/Tests/TestPositionStateRestartStage2.mq5)
- [TestResearchTelemetry.mq5](Scripts/Tests/TestResearchTelemetry.mq5)
- [TestRiskManager.mq5](Scripts/Tests/TestRiskManager.mq5)
- [TestSessionFilter.mq5](Scripts/Tests/TestSessionFilter.mq5)
- [TestSignalClosedBar.mq5](Scripts/Tests/TestSignalClosedBar.mq5)
- [TestStrategyOrchestrator.mq5](Scripts/Tests/TestStrategyOrchestrator.mq5)
