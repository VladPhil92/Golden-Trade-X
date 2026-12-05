// Independent strategy observations; no execution or fill simulation.
#ifndef GOLDENTRADEX_STRATEGY_RESEARCH_TELEMETRY_MQH
#define GOLDENTRADEX_STRATEGY_RESEARCH_TELEMETRY_MQH
#property strict
#include <GoldenTradeX/StrategyOrchestrator.mqh>

class CStrategyResearchTelemetry
  {
public:
   bool Log(const ulong magic, const string symbol, const ENUM_TIMEFRAMES tf,
            const datetime decisionBar, const datetime observedAt,
            const SGtxStrategySnapshot &snapshot, const bool dataValid, const string dataReason)
     {
      if(StringLen(symbol) == 0 || observedAt <= 0) return false;
      MqlTick tick;
      ZeroMemory(tick);
      bool quoteValid = SymbolInfoTick(symbol, tick) &&
                        tick.time >= decisionBar && tick.time <= observedAt &&
                        observedAt - tick.time <= 60 &&
                        MathIsValidNumber(tick.bid) && MathIsValidNumber(tick.ask) &&
                        tick.bid > 0 && tick.ask >= tick.bid;
      MqlDateTime dt;
      TimeToStruct(observedAt, dt);
      string file = StringFormat("GoldenTradeX_strategy_shadow_v1_%I64d_%I64u_%04d.csv",
                                 AccountInfoInteger(ACCOUNT_LOGIN), magic, dt.year);
      int handle = FileOpen(file, FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
      if(handle == INVALID_HANDLE) return false;
      if(FileSize(handle) == 0)
         FileWrite(handle, "Schema", "Server", "Account", "Magic", "Symbol", "Timeframe",
                   "DecisionBar", "ObservedAt", "SignalBar", "Strategy", "Direction",
                   "DataValid", "QuoteValid", "Reason", "SignalClose", "ATR",
                   "PriorHigh", "PriorLow", "FastMean", "SlowMean", "Bid", "Ask", "QuoteTime");
      if(!FileSeek(handle, 0, SEEK_END))
        {
         FileClose(handle);
         return false;
        }
      bool ok = true;
      for(int i = 0; i < GTX_RESEARCH_STRATEGY_COUNT; i++)
        {
         ENUM_GTX_RESEARCH_STRATEGY strategy = (ENUM_GTX_RESEARCH_STRATEGY)i;
         int direction = dataValid ? GtxEvaluateResearchStrategy(strategy, snapshot) : 0;
         string reason = !dataValid ? dataReason : (!quoteValid ? "QUOTE_UNAVAILABLE_OR_STALE" :
                         (direction == 0 ? "NO_SIGNAL" : "RESEARCH_CANDIDATE"));
         // Even when quote is stale, retain the pattern direction for diagnostics.
         // The quote-valid flag prevents treating such observations as executable.
         if(FileWrite(handle, 1, AccountInfoString(ACCOUNT_SERVER),
                      AccountInfoInteger(ACCOUNT_LOGIN), magic, symbol, (int)tf,
                      (long)decisionBar, (long)observedAt, (long)snapshot.signalTime,
                      GtxResearchStrategyName(strategy), direction,
                      dataValid ? 1 : 0, quoteValid ? 1 : 0, reason,
                      snapshot.close, snapshot.atr, snapshot.priorHigh, snapshot.priorLow,
                      snapshot.fastMean, snapshot.slowMean,
                      quoteValid ? tick.bid : 0.0, quoteValid ? tick.ask : 0.0,
                      quoteValid ? (long)tick.time : 0) == 0) ok = false;
        }
      FileFlush(handle);
      FileClose(handle);
      return ok;
     }
  };

#endif
