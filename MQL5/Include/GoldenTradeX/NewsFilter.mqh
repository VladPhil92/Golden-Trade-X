//+------------------------------------------------------------------+
//|                                                 NewsFilter.mqh   |
//|   Golden Trade X v2.62 — Filtro de noticias fail-safe           |
//+------------------------------------------------------------------+
//  Official-campaign data path:
//  EconomicCalendarData.mqh is generated from an immutable JSON contract.
//  When GTX_ECONOMIC_CALENDAR_APPROVED=true, exact BLS/Fed release dates are
//  used. While the checked-in contract remains DRAFT, exploratory/demo runs
//  retain the documented NFP/CPI proxy fallback and cannot become official
//  campaign evidence because the pre-campaign gate fails closed.
//
//  FOMC fallback 2025-2027: fechas de decisión verificadas contra la Federal
//  Reserve. Statement modelado a 14:00 US Eastern con DST.
//
//  Cobertura dual: V1 (2021-2025, aprobado) y el calendario 2026
//  (EconomicCalendarData2026.mqh, prefijo GTX2_). El calendario 2026 solo se
//  usa cuando GTX2_ECONOMIC_CALENDAR_APPROVED=true; mientras siga sin aprobar,
//  2026 permanece fuera de cobertura y aplica la politica fail-closed/warn.
//
//  El calendario 2027 (EconomicCalendarData2027.mqh, prefijo GTX3_) se usa
//  solo si GTX3_ECONOMIC_CALENDAR_APPROVED=true. Sus fechas FOMC son
//  tentativas (programadas por la Fed) hasta que la Fed las confirme.
//
//  Las ventanas se evalúan con timestamps absolutos, no minutos-del-día:
//  esto conserva correctamente buffers que cruzan medianoche.
//+------------------------------------------------------------------+
#property strict
#include <GoldenTradeX/EconomicCalendarData.mqh>
#include <GoldenTradeX/EconomicCalendarData2026.mqh>
#include <GoldenTradeX/EconomicCalendarData2027.mqh>

enum ENUM_NEWS_CALENDAR_POLICY
  {
   NEWS_CALENDAR_WARN = 0,
   NEWS_CALENDAR_FAIL_CLOSED = 1,
   NEWS_CALENDAR_FAIL_OPEN = 2
  };

class CNewsFilter
  {
private:
   bool  m_enabled;
   int   m_bufferBefore;
   int   m_bufferAfter;
   int   m_serverOffset;
   int   m_offsetDateKey;
   bool  m_calendarWarned;
   ENUM_NEWS_CALENDAR_POLICY m_policy;

   static const int FOMC_FIRST_YEAR;
   static const int FOMC_LAST_YEAR;

   void DetectServerOffset()
     {
      // TimeTradeServer() es válido con el mercado cerrado; TimeCurrent() es la
      // hora del último tick y arrojaría un offset erróneo en fin de semana.
      datetime serverNow = TimeTradeServer();
      if(serverNow <= 0) serverNow = TimeCurrent();
      m_serverOffset = (int)MathRound((double)(serverNow - TimeGMT()) / 3600.0);
      MqlDateTime dt;
      TimeToStruct(TimeCurrent(), dt);
      m_offsetDateKey = dt.year * 10000 + dt.mon * 100 + dt.day;
     }

   void RefreshServerOffsetIfNeeded()
     {
      MqlDateTime dt;
      TimeToStruct(TimeCurrent(), dt);
      int key = dt.year * 10000 + dt.mon * 100 + dt.day;
      if(key != m_offsetDateKey) DetectServerOffset();
     }

   int DayOfWeekForDate(int year, int mon, int day)
     {
      MqlDateTime x;
      ZeroMemory(x);
      x.year = year; x.mon = mon; x.day = day; x.hour = 12;
      datetime t = StructToTime(x);
      TimeToStruct(t, x);
      return x.day_of_week;
     }

   int FirstSunday(int year, int mon)
     {
      int dow = DayOfWeekForDate(year, mon, 1);
      return 1 + ((7 - dow) % 7);
     }

   bool IsUsEasternDst(int year, int mon, int day)
     {
      if(mon < 3 || mon > 11) return false;
      if(mon > 3 && mon < 11) return true;
      if(mon == 3)
        {
         int secondSunday = FirstSunday(year, 3) + 7;
         return day >= secondSunday;
        }
      return day < FirstSunday(year, 11);
     }

   int EasternToUtcHour(int year, int mon, int day, int easternHour)
     { return easternHour + (IsUsEasternDst(year, mon, day) ? 4 : 5); }

   datetime EventServerTime(int year, int mon, int day, int utcHour, int minute)
     {
      MqlDateTime x;
      ZeroMemory(x);
      x.year = year; x.mon = mon; x.day = day;
      x.hour = utcHour; x.min = minute;
      datetime utcCivil = StructToTime(x);
      return utcCivil + (datetime)(m_serverOffset * 3600);
     }

   bool InAbsoluteWindow(datetime nowServer, datetime eventServer)
     {
      if(eventServer <= 0) return false;
      datetime start = eventServer - (datetime)(m_bufferBefore * 60);
      datetime finish = eventServer + (datetime)(m_bufferAfter * 60);
      return nowServer >= start && nowServer <= finish;
     }

   int IsoDateKey(string isoUtc)
     {
      if(StringLen(isoUtc) < 10) return 0;
      int year = (int)StringToInteger(StringSubstr(isoUtc, 0, 4));
      int mon = (int)StringToInteger(StringSubstr(isoUtc, 5, 2));
      int day = (int)StringToInteger(StringSubstr(isoUtc, 8, 2));
      if(year <= 0 || mon < 1 || mon > 12 || day < 1 || day > 31) return 0;
      return year * 10000 + mon * 100 + day;
     }

   bool DateKeyInRange(int nowKey, string startIso, string endIso)
     {
      int startKey = IsoDateKey(startIso);
      int endKey = IsoDateKey(endIso);
      if(startKey <= 0 || endKey <= 0 || endKey < startKey) return false;
      return nowKey >= startKey && nowKey <= endKey;
     }

   bool UseCalendar2026(int year, int mon, int day)
     {
      if(!GTX2_ECONOMIC_CALENDAR_APPROVED) return false;
      return DateKeyInRange(year * 10000 + mon * 100 + day,
                            GTX2_ECONOMIC_CALENDAR_START_UTC,
                            GTX2_ECONOMIC_CALENDAR_END_UTC);
     }

   bool UseCalendar2027(int year, int mon, int day)
     {
      if(!GTX3_ECONOMIC_CALENDAR_APPROVED) return false;
      return DateKeyInRange(year * 10000 + mon * 100 + day,
                            GTX3_ECONOMIC_CALENDAR_START_UTC,
                            GTX3_ECONOMIC_CALENDAR_END_UTC);
     }

   bool CalendarCoverageAvailableAt(datetime serverTime)
     {
      datetime utcCivil = serverTime - (datetime)(m_serverOffset * 3600);
      MqlDateTime dt;
      TimeToStruct(utcCivil, dt);

      if(UseCalendar2026(dt.year, dt.mon, dt.day)) return true;
      if(UseCalendar2027(dt.year, dt.mon, dt.day)) return true;
      if(GTX_ECONOMIC_CALENDAR_APPROVED)
        {
         int nowKey = dt.year * 10000 + dt.mon * 100 + dt.day;
         return DateKeyInRange(nowKey, GTX_ECONOMIC_CALENDAR_START_UTC,
                               GTX_ECONOMIC_CALENDAR_END_UTC);
        }
      return dt.year >= FOMC_FIRST_YEAR && dt.year <= FOMC_LAST_YEAR;
     }

   bool HandleMissingCalendarCoverage(datetime nowServer)
     {
      if(CalendarCoverageAvailableAt(nowServer)) return false;
      if(!m_calendarWarned)
        {
         m_calendarWarned = true;
         datetime utcCivil = nowServer - (datetime)(m_serverOffset * 3600);
         MqlDateTime dt;
         TimeToStruct(utcCivil, dt);
         Print("NewsFilter: CALENDAR_COVERAGE_MISSING año=", dt.year,
               " exact_coverage=", GTX_ECONOMIC_CALENDAR_START_UTC,
               "..", GTX_ECONOMIC_CALENDAR_END_UTC,
               " fallback=", FOMC_FIRST_YEAR, "-", FOMC_LAST_YEAR,
               " calendar_id=", GTX_ECONOMIC_CALENDAR_ID,
               " calendar_2026_id=", GTX2_ECONOMIC_CALENDAR_ID,
               " calendar_2026_approved=", (GTX2_ECONOMIC_CALENDAR_APPROVED ? "true" : "false"),
               " calendar_2027_id=", GTX3_ECONOMIC_CALENDAR_ID,
               " calendar_2027_approved=", (GTX3_ECONOMIC_CALENDAR_APPROVED ? "true" : "false"),
               " approved=", (GTX_ECONOMIC_CALENDAR_APPROVED ? "true" : "false"),
               " policy=", (int)m_policy,
               ". Evidencia oficial requiere cobertura exacta para el timestamp evaluado.");
        }
      return m_policy == NEWS_CALENDAR_FAIL_CLOSED;
     }

   bool IsNfpProxyDate(const MqlDateTime &dt)
     { return dt.day_of_week == 5 && dt.day <= 7; }

   bool IsCpiProxyDate(const MqlDateTime &dt)
     {
      return dt.day >= 10 && dt.day <= 15 &&
             (dt.day_of_week == 2 || dt.day_of_week == 3);
     }

   bool IsNfpReleaseDate(const MqlDateTime &dt)
     {
      if(UseCalendar2026(dt.year, dt.mon, dt.day))
         return GTX2_IsExactNfpReleaseDate(dt.year, dt.mon, dt.day);
      if(UseCalendar2027(dt.year, dt.mon, dt.day))
         return GTX3_IsExactNfpReleaseDate(dt.year, dt.mon, dt.day);
      if(GTX_ECONOMIC_CALENDAR_APPROVED)
         return GTX_IsExactNfpReleaseDate(dt.year, dt.mon, dt.day);
      return IsNfpProxyDate(dt);
     }

   bool IsCpiReleaseDate(const MqlDateTime &dt)
     {
      if(UseCalendar2026(dt.year, dt.mon, dt.day))
         return GTX2_IsExactCpiReleaseDate(dt.year, dt.mon, dt.day);
      if(UseCalendar2027(dt.year, dt.mon, dt.day))
         return GTX3_IsExactCpiReleaseDate(dt.year, dt.mon, dt.day);
      if(GTX_ECONOMIC_CALENDAR_APPROVED)
         return GTX_IsExactCpiReleaseDate(dt.year, dt.mon, dt.day);
      return IsCpiProxyDate(dt);
     }

   bool IsFomcDecisionDate(int year, int mon, int day)
     {
      if(UseCalendar2026(year, mon, day))
         return GTX2_IsExactFomcDecisionDate(year, mon, day);
      if(UseCalendar2027(year, mon, day))
         return GTX3_IsExactFomcDecisionDate(year, mon, day);
      if(GTX_ECONOMIC_CALENDAR_APPROVED)
         return GTX_IsExactFomcDecisionDate(year, mon, day);
      if(year == 2025)
         return((mon==1&&day==29)||(mon==3&&day==19)||(mon==5&&day==7)||
                (mon==6&&day==18)||(mon==7&&day==30)||(mon==9&&day==17)||
                (mon==10&&day==29)||(mon==12&&day==10));
      if(year == 2026)
         return((mon==1&&day==28)||(mon==3&&day==18)||(mon==4&&day==29)||
                (mon==6&&day==17)||(mon==7&&day==29)||(mon==9&&day==16)||
                (mon==10&&day==28)||(mon==12&&day==9));
      if(year == 2027)
         return((mon==1&&day==27)||(mon==3&&day==17)||(mon==4&&day==28)||
                (mon==6&&day==9)||(mon==7&&day==28)||(mon==9&&day==15)||
                (mon==10&&day==27)||(mon==12&&day==8));
      return false;
     }

   bool IsNfpWindowAt(datetime nowServer)
     {
      for(int offset = -1; offset <= 1; offset++)
        {
         datetime candidate = nowServer + (datetime)(offset * 86400);
         MqlDateTime dt;
         TimeToStruct(candidate, dt);
         if(!IsNfpReleaseDate(dt)) continue;
         int utcHour = EasternToUtcHour(dt.year, dt.mon, dt.day, 8);
         datetime ev = EventServerTime(dt.year, dt.mon, dt.day, utcHour, 30);
         if(InAbsoluteWindow(nowServer, ev)) return true;
        }
      return false;
     }

   bool IsCpiWindowAt(datetime nowServer)
     {
      for(int offset = -1; offset <= 1; offset++)
        {
         datetime candidate = nowServer + (datetime)(offset * 86400);
         MqlDateTime dt;
         TimeToStruct(candidate, dt);
         if(!IsCpiReleaseDate(dt)) continue;
         int utcHour = EasternToUtcHour(dt.year, dt.mon, dt.day, 8);
         datetime ev = EventServerTime(dt.year, dt.mon, dt.day, utcHour, 30);
         if(InAbsoluteWindow(nowServer, ev)) return true;
        }
      return false;
     }

   bool IsFomcWindowAt(datetime nowServer)
     {
      for(int offset = -1; offset <= 1; offset++)
        {
         datetime candidate = nowServer + (datetime)(offset * 86400);
         MqlDateTime dt;
         TimeToStruct(candidate, dt);
         if(!CalendarCoverageAvailableAt(candidate)) continue;
         if(!IsFomcDecisionDate(dt.year, dt.mon, dt.day)) continue;
         int utcHour = EasternToUtcHour(dt.year, dt.mon, dt.day, 14);
         datetime ev = EventServerTime(dt.year, dt.mon, dt.day, utcHour, 0);
         if(InAbsoluteWindow(nowServer, ev)) return true;
        }
      return false;
     }

   bool Evaluate(datetime nowServer)
     {
      if(HandleMissingCalendarCoverage(nowServer)) return true;
      if(IsNfpWindowAt(nowServer)) return true;
      if(IsCpiWindowAt(nowServer)) return true;
      if(IsFomcWindowAt(nowServer)) return true;
      return false;
     }

public:
   void Init(bool enabled, int bufferMinsBefore, int bufferMinsAfter,
             ENUM_NEWS_CALENDAR_POLICY policy = NEWS_CALENDAR_WARN)
     {
      m_enabled = enabled;
      m_bufferBefore = MathMax(0, bufferMinsBefore);
      m_bufferAfter = MathMax(0, bufferMinsAfter);
      m_policy = policy;
      m_calendarWarned = false;
      m_offsetDateKey = 0;
      DetectServerOffset();
     }

   void SetServerOffset(int offset)
     {
      m_serverOffset = offset;
      m_offsetDateKey = -1;
     }

   bool IsNewsBlocked()
     {
      if(!m_enabled) return false;
      RefreshServerOffsetIfNeeded();
      return Evaluate(TimeCurrent());
     }

   bool IsNewsBlockedAt(datetime t)
     {
      if(!m_enabled) return false;
      return Evaluate(t);
     }

   void PrintStatus()
     {
      datetime now = TimeCurrent();
      Print("NewsFilter | ServerOffset=UTC", (m_serverOffset >= 0 ? "+" : ""),
            m_serverOffset,
            " | Policy=", (int)m_policy,
            " | CalendarID=", GTX_ECONOMIC_CALENDAR_ID,
            " | CalendarApproved=", (GTX_ECONOMIC_CALENDAR_APPROVED ? "SI" : "NO"),
            " | Calendar2026ID=", GTX2_ECONOMIC_CALENDAR_ID,
            " | Calendar2026Approved=", (GTX2_ECONOMIC_CALENDAR_APPROVED ? "SI" : "NO"),
            " | Calendar2027ID=", GTX3_ECONOMIC_CALENDAR_ID,
            " | Calendar2027Approved=", (GTX3_ECONOMIC_CALENDAR_APPROVED ? "SI" : "NO"),
            " | Bloqueado=", (IsNewsBlocked() ? "SI" : "NO"),
            " | NFP=", (IsNfpWindowAt(now) ? "SI" : "NO"),
            " | FOMC=", (IsFomcWindowAt(now) ? "SI" : "NO"),
            " | CPI=", (IsCpiWindowAt(now) ? "SI" : "NO"));
     }
  };

const int CNewsFilter::FOMC_FIRST_YEAR = 2025;
const int CNewsFilter::FOMC_LAST_YEAR = 2027;
//+------------------------------------------------------------------+
