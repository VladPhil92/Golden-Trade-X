// Golden Trade X — independent closed-bar candidates, research only.
#ifndef GOLDENTRADEX_STRATEGY_ORCHESTRATOR_MQH
#define GOLDENTRADEX_STRATEGY_ORCHESTRATOR_MQH
#property strict

#define GTX_RESEARCH_STRATEGY_COUNT 4
#define GTX_RESEARCH_LOOKBACK 31

enum ENUM_GTX_RESEARCH_STRATEGY
  {
   GTX_RESEARCH_CONTINUATION = 0,
   GTX_RESEARCH_BREAKOUT = 1,
   GTX_RESEARCH_REVERSION = 2,
   GTX_RESEARCH_SWEEP = 3
  };

struct SGtxStrategySnapshot
  {
   bool valid;
   datetime signalTime;
   double open;
   double high;
   double low;
   double close;
   double previousHigh;
   double previousLow;
   double previousClose;
   double priorHigh;
   double priorLow;
   double fastMean;
   double slowMean;
   double atr;
  };

string GtxResearchStrategyName(const ENUM_GTX_RESEARCH_STRATEGY strategy)
  {
   switch(strategy)
     {
      case GTX_RESEARCH_CONTINUATION: return "TREND_CONTINUATION_V1";
      case GTX_RESEARCH_BREAKOUT: return "RANGE_BREAKOUT_V1";
      case GTX_RESEARCH_REVERSION: return "MEAN_REVERSION_V1";
      case GTX_RESEARCH_SWEEP: return "LIQUIDITY_SWEEP_V1";
      default: return "UNKNOWN";
     }
  }

// Series order: index 0 is the last CLOSED bar; all context excludes it.
bool GtxBuildStrategySnapshot(const MqlRates &bars[], SGtxStrategySnapshot &out)
  {
   ZeroMemory(out);
   if(ArraySize(bars) < GTX_RESEARCH_LOOKBACK) return false;
   for(int i = 0; i < GTX_RESEARCH_LOOKBACK; i++)
     {
      if(bars[i].time <= 0 || (i > 0 && bars[i].time >= bars[i-1].time)) return false;
      if(!MathIsValidNumber(bars[i].open) || !MathIsValidNumber(bars[i].high) ||
         !MathIsValidNumber(bars[i].low) || !MathIsValidNumber(bars[i].close)) return false;
      if(bars[i].low <= 0 || bars[i].high < MathMax(bars[i].open, bars[i].close) ||
         bars[i].low > MathMin(bars[i].open, bars[i].close)) return false;
     }
   out.signalTime = bars[0].time;
   out.open = bars[0].open;
   out.high = bars[0].high;
   out.low = bars[0].low;
   out.close = bars[0].close;
   out.previousHigh = bars[1].high;
   out.previousLow = bars[1].low;
   out.previousClose = bars[1].close;
   out.priorHigh = bars[1].high;
   out.priorLow = bars[1].low;
   for(int i = 1; i <= 30; i++)
     {
      out.slowMean += bars[i].close / 30.0;
      if(i <= 10) out.fastMean += bars[i].close / 10.0;
      if(i <= 20)
        {
         out.priorHigh = MathMax(out.priorHigh, bars[i].high);
         out.priorLow = MathMin(out.priorLow, bars[i].low);
        }
      if(i <= 14)
        {
         double tr = MathMax(bars[i].high - bars[i].low,
                             MathMax(MathAbs(bars[i].high - bars[i+1].close),
                                     MathAbs(bars[i].low - bars[i+1].close)));
         out.atr += tr / 14.0;
        }
     }
   out.valid = MathIsValidNumber(out.atr) && out.atr > 0 &&
               out.priorHigh > out.priorLow &&
               MathIsValidNumber(out.fastMean) && MathIsValidNumber(out.slowMean);
   return out.valid;
  }

// Returns direction only. Constants define pre-registered research hypotheses,
// not calibrated probabilities, live signals or expected returns.
int GtxEvaluateResearchStrategy(const ENUM_GTX_RESEARCH_STRATEGY strategy,
                                const SGtxStrategySnapshot &s)
  {
   if(!s.valid || !MathIsValidNumber(s.atr) || s.atr <= 0) return 0;
   double trend = (s.fastMean - s.slowMean) / s.atr;
   double body = (s.close - s.open) / s.atr;
   double width = s.priorHigh - s.priorLow;
   if(width <= 0 || !MathIsValidNumber(trend) || !MathIsValidNumber(body)) return 0;
   bool buy = false;
   bool sell = false;
   switch(strategy)
     {
      case GTX_RESEARCH_CONTINUATION:
         buy = trend >= 0.25 && s.previousLow <= s.fastMean &&
               s.close > s.previousHigh && body >= 0.2 && s.close > s.fastMean;
         sell = trend <= -0.25 && s.previousHigh >= s.fastMean &&
                s.close < s.previousLow && body <= -0.2 && s.close < s.fastMean;
         break;
      case GTX_RESEARCH_BREAKOUT:
         buy = s.close > s.priorHigh + 0.1*s.atr && body >= 0.3;
         sell = s.close < s.priorLow - 0.1*s.atr && body <= -0.3;
         break;
      case GTX_RESEARCH_REVERSION:
         if(MathAbs(trend) > 0.2 || width < 2.0*s.atr) return 0;
         buy = s.previousClose <= s.priorLow + 0.2*width &&
               s.close > s.previousClose && s.close < s.priorLow + 0.5*width && body >= 0.1;
         sell = s.previousClose >= s.priorHigh - 0.2*width &&
                s.close < s.previousClose && s.close > s.priorLow + 0.5*width && body <= -0.1;
         break;
      case GTX_RESEARCH_SWEEP:
         buy = s.low < s.priorLow - 0.1*s.atr &&
               s.close > s.priorLow && s.close < s.priorHigh && body > 0;
         sell = s.high > s.priorHigh + 0.1*s.atr &&
                s.close < s.priorHigh && s.close > s.priorLow && body < 0;
         // Reject a candle sweeping both extremes: direction is ambiguous.
         if(s.low < s.priorLow && s.high > s.priorHigh) return 0;
         break;
      default: return 0;
     }
   if(buy == sell) return 0;
   return buy ? 1 : -1;
  }

class CStrategyOrchestrator
  {
public:
   bool Snapshot(const string symbol, const ENUM_TIMEFRAMES tf,
                 const datetime decisionBar, SGtxStrategySnapshot &out, string &reason)
     {
      ZeroMemory(out);
      reason = "BAR_DATA_UNAVAILABLE";
      int seconds = PeriodSeconds(tf);
      if(seconds <= 0 || decisionBar <= 0) return false;
      if(iTime(symbol, tf, 0) != decisionBar)
        {
         reason = "SYMBOL_BAR_NOT_SYNCHRONIZED";
         return false;
        }
      MqlRates bars[];
      ArraySetAsSeries(bars, true);
      if(CopyRates(symbol, tf, 1, GTX_RESEARCH_LOOKBACK, bars) != GTX_RESEARCH_LOOKBACK)
         return false;
      if(bars[0].time != decisionBar - seconds || iTime(symbol, tf, 0) != decisionBar)
        {
         reason = "CLOSED_BAR_STALE_OR_CHANGED";
         return false;
        }
      if(!GtxBuildStrategySnapshot(bars, out))
        {
         reason = "INVALID_OHLC_OR_ATR";
         return false;
        }
      reason = "";
      return true;
     }
  };

#endif
