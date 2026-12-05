#property strict
#property script_show_inputs false
#include <GoldenTradeX/StrategyOrchestrator.mqh>

int g_pass = 0;
int g_fail = 0;

void AssertTrue(bool condition, string label)
  {
   if(condition) { g_pass++; Print("  PASS ", label); }
   else { g_fail++; Print("  FAIL ", label); }
  }

void BaseSnapshot(SGtxStrategySnapshot &s)
  {
   ZeroMemory(s);
   s.valid = true;
   s.atr = 2.0;
   s.priorLow = 90.0;
   s.priorHigh = 110.0;
   s.fastMean = 100.0;
   s.slowMean = 100.0;
   s.previousLow = 98.0;
   s.previousHigh = 102.0;
   s.previousClose = 100.0;
   s.open = 100.0;
   s.close = 100.0;
   s.high = 101.0;
   s.low = 99.0;
  }

void OnStart()
  {
   Print("=== TestStrategyOrchestrator BEGIN ===");
   SGtxStrategySnapshot s;
   BaseSnapshot(s);
   s.fastMean = 101.0;
   s.open = 101.0; s.close = 103.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_CONTINUATION, s) == 1,
              "bull continuation without crossover");
   s.fastMean = 99.0; s.open = 99.0; s.close = 97.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_CONTINUATION, s) == -1,
              "bear continuation without crossover");
   s.fastMean = s.slowMean;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_CONTINUATION, s) == 0,
              "continuation rejected without directional trend");

   BaseSnapshot(s);
   s.open = 109.0; s.close = 111.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_BREAKOUT, s) == 1, "upside breakout");
   s.open = 91.0; s.close = 89.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_BREAKOUT, s) == -1, "downside breakout");
   s.open = 109.0; s.close = 110.1;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_BREAKOUT, s) == 0, "breakout buffer enforced");

   BaseSnapshot(s);
   s.previousClose = 92.0; s.open = 92.0; s.close = 94.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_REVERSION, s) == 1, "range reversion buy");
   s.previousClose = 108.0; s.open = 108.0; s.close = 106.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_REVERSION, s) == -1, "range reversion sell");
   s.fastMean = 102.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_REVERSION, s) == 0, "reversion trend guard");

   BaseSnapshot(s);
   s.low = 89.0; s.open = 90.0; s.close = 92.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_SWEEP, s) == 1, "lower sweep reclaim");
   s.low = 99.0; s.high = 111.0; s.open = 110.0; s.close = 108.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_SWEEP, s) == -1, "upper sweep reclaim");
   s.low = 89.0;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_SWEEP, s) == 0, "two-sided sweep ambiguous");
   s.valid = false;
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_SWEEP, s) == 0, "invalid data blocked");

   MqlRates bars[];
   ArrayResize(bars, GTX_RESEARCH_LOOKBACK);
   for(int i=0; i<GTX_RESEARCH_LOOKBACK; i++)
     {
      bars[i].time = (datetime)(100000 - i*900);
      bars[i].open = 100.0; bars[i].high = 101.0;
      bars[i].low = 99.0; bars[i].close = 100.0;
     }
   bars[0].open = 100.0; bars[0].high = 121.0; bars[0].close = 120.0;
   AssertTrue(GtxBuildStrategySnapshot(bars, s), "valid closed series");
   AssertTrue(s.priorHigh == 101.0 && s.priorLow == 99.0 &&
              MathAbs(s.atr-2.0) < 1e-8 && MathAbs(s.fastMean-100.0)<1e-8 &&
              MathAbs(s.slowMean-100.0)<1e-8,
              "signal candle excluded from context and ATR");
   AssertTrue(GtxEvaluateResearchStrategy(GTX_RESEARCH_BREAKOUT, s) == 1, "closed snapshot breakout");
   bars[2].time = bars[1].time;
   AssertTrue(!GtxBuildStrategySnapshot(bars, s), "duplicate timestamp rejected");
   bars[2].time = (datetime)(100000-2*900);
   bars[2].high = 98.0;
   AssertTrue(!GtxBuildStrategySnapshot(bars, s), "invalid OHLC rejected");
   ArrayResize(bars, 2);
   AssertTrue(!GtxBuildStrategySnapshot(bars, s), "short history rejected");

   Print("=== TestStrategyOrchestrator END | PASS=", g_pass, " FAIL=", g_fail, " ===");
   if(g_fail == 0) Print(">>> ALL TESTS PASSED <<<");
   else Print(">>> ", g_fail, " TEST(S) FAILED <<<");
  }
