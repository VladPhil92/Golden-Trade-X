//+------------------------------------------------------------------+
//|                                           TestRiskManager.mq5   |
//|   Golden Trade X — Tests unitarios para CRiskManager            |
//+------------------------------------------------------------------+
//  Verifica contratos observables de la API pública. No accede a
//  miembros private ni modifica encapsulación productiva para facilitar tests.
//  CalculateLotSize/DD completos permanecen como integration/Strategy Tester.
//+------------------------------------------------------------------+
#property strict
#property script_show_inputs false
#include <GoldenTradeX/RiskManager.mqh>

static int g_pass = 0;
static int g_fail = 0;

void AssertTrue(bool cond, string label)
  {
   if(cond) { g_pass++; Print("  PASS  ", label); }
   else     { g_fail++; Print("  FAIL  ", label); }
  }

void AssertFalse(bool cond, string label) { AssertTrue(!cond, label); }
void AssertEq(double a, double b, string label)
  { AssertTrue(MathAbs(a-b) < 1e-9, label); }

//+------------------------------------------------------------------+
void OnStart()
  {
   Print("=== TestRiskManager BEGIN ===");

   // Magic de test dedicado para no colisionar con presets productivos.
   const ulong testMagic = 992630;
   CRiskManager rm;
   rm.Init(1.0, 4.0, 1, 350, testMagic, 3, 8.0);

   // Una ganancia deja el contador observable en estado limpio aunque exista
   // una GlobalVariable residual de una ejecución anterior.
   rm.RegisterTradeResult(1.0);
   AssertEq(rm.GetPositionSizeMultiplier(), 1.0,
            "Multiplicador = 1.0 con estado limpio");
   AssertFalse(rm.IsConsecutiveLossLimitReached(),
               "Limite NO alcanzado con estado limpio");

   //--- Spread normalizado: permite comparar instrumentos con escalas de precio distintas.
   double btcSpreadBps = rm.CalculateSpreadBps(80000.0, 80040.0);
   AssertTrue(MathAbs(btcSpreadBps - 4.9987503124) < 0.000001,
              "BTC spread 40 sobre ~80020 equivale a ~4.999 bps");
   AssertTrue(rm.CalculateSpreadBps(0.0, 1.0) == DBL_MAX,
              "Spread BPS invalido falla cerrado");

   //--- Pérdidas consecutivas observadas por sus efectos públicos
   rm.RegisterTradeResult(-10.0);
   AssertEq(rm.GetPositionSizeMultiplier(), 1.0,
            "Multiplicador = 1.0 con 1 perdida");
   AssertFalse(rm.IsConsecutiveLossLimitReached(),
               "Limite NO alcanzado con 1 perdida");

   rm.RegisterTradeResult(-5.0);
   AssertEq(rm.GetPositionSizeMultiplier(), 0.75,
            "Multiplicador = 0.75 con 2 perdidas");
   AssertFalse(rm.IsConsecutiveLossLimitReached(),
               "Limite NO alcanzado con 2 perdidas");

   rm.RegisterTradeResult(-1.0);
   AssertEq(rm.GetPositionSizeMultiplier(), 0.75,
            "Multiplicador = 0.75 con 3 perdidas");
   AssertTrue(rm.IsConsecutiveLossLimitReached(),
              "Limite alcanzado con 3 perdidas");

   rm.RegisterTradeResult(20.0);
   AssertEq(rm.GetPositionSizeMultiplier(), 1.0,
            "Ganancia restaura multiplicador a 1.0");
   AssertFalse(rm.IsConsecutiveLossLimitReached(),
               "Ganancia libera limite de perdidas consecutivas");

   //--- Portfolio Risk Cap: API pública e idempotencia
   CRiskManager portfolio;
   portfolio.Init(1.0, 4.0, 1, 350, testMagic + 1, 3, 8.0);
   portfolio.InitPortfolioCap(true, 1.5);

   // ReconcilePortfolioRisk() del Init elimina reservas fake huérfanas de
   // ejecuciones anteriores. Release adicional debe ser idempotente.
   portfolio.ReleaseOpenRisk(990001);
   portfolio.ReleaseOpenRisk(990002);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.0,
            "PortfolioRisk inicia/reconcilia en 0");

   portfolio.RegisterOpenRisk(990001, 0.8);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.8,
            "PortfolioRisk tras primer registro = 0.8%");
   AssertEq(portfolio.GetAvailablePortfolioRisk(), 0.7,
            "Disponible = 1.5 - 0.8 = 0.7%");

   // Re-registrar la MISMA identidad debe reemplazar su reserva, no duplicarla.
   portfolio.RegisterOpenRisk(990001, 0.6);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.6,
            "RegisterOpenRisk es idempotente por POSITION_IDENTIFIER");

   portfolio.RegisterOpenRisk(990002, 0.5);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 1.1,
            "PortfolioRisk suma dos identidades = 1.1%");
   AssertEq(portfolio.GetAvailablePortfolioRisk(), 0.4,
            "Disponible = 1.5 - 1.1 = 0.4%");

   portfolio.ReleaseOpenRisk(990001);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.5,
            "Liberar primera identidad conserva segunda reserva");

   portfolio.ReleaseOpenRisk(990001);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.5,
            "ReleaseOpenRisk duplicado es idempotente");

   portfolio.ReleaseOpenRisk(990002);
   AssertEq(portfolio.GetPortfolioRiskUsed(), 0.0,
            "Liberar todas las reservas vuelve a 0");

   // Cap desactivado: ningún registro debe alterar presupuesto compartido.
   CRiskManager capOff;
   capOff.Init(1.0, 4.0, 1, 350, testMagic + 2, 3, 8.0);
   capOff.InitPortfolioCap(false, 1.5);
   capOff.RegisterOpenRisk(990003, 0.9);
   AssertEq(capOff.GetPortfolioRiskUsed(), 0.0,
            "Cap OFF: RegisterOpenRisk no acumula");

   //--- CEP-01-C: margen no verificable falla cerrado (nunca "sin restricción")
   AssertTrue(rm.MarginGuardAllows(true, 125.0), "Margen positivo verificado se admite");
   AssertFalse(rm.MarginGuardAllows(false, 125.0), "OrderCalcMargin fallido se rechaza");
   AssertFalse(rm.MarginGuardAllows(true, 0.0), "Margen cero se rechaza");
   AssertFalse(rm.MarginGuardAllows(true, -1.0), "Margen negativo se rechaza");
   AssertFalse(rm.MarginGuardAllows(true, MathSqrt(-1.0)), "Margen NaN se rechaza");
   AssertFalse(rm.MarginGuardAllows(false, 0.0), "Fallo con margen cero se rechaza");

   //--- CEP-01-B: reserva atómica previa al envío respeta el cap agregado
   CRiskManager reserve;
   reserve.Init(1.0, 4.0, 1, 350, testMagic + 3, 3, 8.0);
   reserve.InitPortfolioCap(true, 1.5);
   AssertEq(reserve.GetPortfolioRiskUsed(), 0.0, "Reserva: parte de 0");
   AssertTrue(reserve.ReservePortfolioRisk(1.0), "Primera reserva 1.0% bajo cap 1.5% se admite");
   AssertFalse(reserve.ReservePortfolioRisk(1.0), "Segunda reserva 1.0% superaría el cap y se rechaza");
   AssertEq(reserve.GetPortfolioRiskUsed(), 1.0, "Reserva rechazada no altera el agregado");
   AssertFalse(reserve.ReservePortfolioRisk(0.0), "Reserva de riesgo 0 se rechaza");
   AssertFalse(reserve.ReservePortfolioRisk(-0.5), "Reserva negativa se rechaza");
   AssertTrue(reserve.ReservePortfolioRisk(0.5), "Reserva que alcanza exactamente el cap se admite");
   reserve.CancelPortfolioReservation(0.5);
   AssertEq(reserve.GetPortfolioRiskUsed(), 1.0, "Cancelar reserva devuelve su riesgo");
   reserve.CommitPortfolioRisk(990101, 1.0, 0.9);
   AssertEq(reserve.GetPortfolioRiskUsed(), 0.9, "Commit sustituye la reserva por el riesgo real");
   reserve.CommitPortfolioRisk(990101, 1.0, 0.9);
   AssertEq(reserve.GetPortfolioRiskUsed(), 0.9, "Commit repetido es idempotente");
   reserve.ReleaseOpenRisk(990101);
   AssertEq(reserve.GetPortfolioRiskUsed(), 0.0, "Liberar la posición devuelve el agregado a 0");

   CRiskManager reserveOff;
   reserveOff.Init(1.0, 4.0, 1, 350, testMagic + 5, 3, 8.0);
   reserveOff.InitPortfolioCap(false, 1.5);
   AssertTrue(reserveOff.ReservePortfolioRisk(5.0), "Cap OFF: reserva siempre admitida");
   AssertEq(reserveOff.GetPortfolioRiskUsed(), 0.0, "Cap OFF: reserva no toca estado compartido");

   //--- Reservas en vuelo visibles entre instancias; la propia se descarta al reiniciar
   CRiskManager resA;
   resA.Init(1.0, 4.0, 1, 350, testMagic + 6, 3, 8.0);
   resA.InitPortfolioCap(true, 1.5);
   AssertTrue(resA.ReservePortfolioRisk(1.0), "Instancia A reserva 1.0%");
   CRiskManager resB;
   resB.Init(1.0, 4.0, 1, 350, testMagic + 7, 3, 8.0);
   resB.InitPortfolioCap(true, 1.5);   // reconcilia al iniciar
   AssertEq(resB.GetPortfolioRiskUsed(), 1.0,
            "Reconciliar otra instancia no borra la reserva en vuelo de A");
   AssertFalse(resB.ReservePortfolioRisk(1.0), "B no puede reservar sobre la reserva de A");
   resA.CancelPortfolioReservation(1.0);
   AssertEq(resB.GetPortfolioRiskUsed(), 0.0, "Cancelar la reserva de A libera el agregado");
   AssertTrue(resA.ReservePortfolioRisk(1.0), "A reserva de nuevo 1.0%");
   CRiskManager resA2;
   resA2.Init(1.0, 4.0, 1, 350, testMagic + 6, 3, 8.0);   // reinicio de A
   resA2.InitPortfolioCap(true, 1.5);
   AssertEq(resA2.GetPortfolioRiskUsed(), 0.0,
            "Reinicio de la misma instancia descarta su reserva en vuelo sin posiciones");

   //--- Reinicio manual del Kill Switch: exige confirmación explícita
   CRiskManager ks;
   ks.Init(1.0, 4.0, 1, 350, testMagic + 8, 3, 8.0);
   ks.SetKillSwitch(true);
   AssertTrue(ks.IsKillSwitchActive(), "Kill Switch activado");
   AssertFalse(GtxResetKillSwitch(testMagic + 8, false), "Reinicio sin confirmación se rechaza");
   CRiskManager ksCheck;
   ksCheck.Init(1.0, 4.0, 1, 350, testMagic + 8, 3, 8.0);
   AssertTrue(ksCheck.IsKillSwitchActive(), "Kill Switch persiste tras reinicio sin confirmar");
   AssertTrue(GtxResetKillSwitch(testMagic + 8, true), "Reinicio confirmado sin posiciones se acepta");
   AssertFalse(ks.IsKillSwitchActive(), "El reinicio se propaga al RiskManager en ejecucion sin reiniciar el EA");
   CRiskManager ksAfter;
   ksAfter.Init(1.0, 4.0, 1, 350, testMagic + 8, 3, 8.0);
   AssertFalse(ksAfter.IsKillSwitchActive(), "Kill Switch inactivo tras reinicio confirmado");

   //--- Pérdidas consecutivas sobreviven a un reinicio dentro de la misma semana
   CRiskManager first;
   first.Init(1.0, 4.0, 1, 350, testMagic + 4, 3, 8.0);
   first.RegisterTradeResult(1.0);
   first.RegisterTradeResult(-1.0);
   first.RegisterTradeResult(-1.0);
   first.RegisterTradeResult(-1.0);
   AssertTrue(first.IsConsecutiveLossLimitReached(), "Limite alcanzado antes del reinicio");
   CRiskManager restarted;
   restarted.Init(1.0, 4.0, 1, 350, testMagic + 4, 3, 8.0);
   AssertTrue(restarted.IsConsecutiveLossLimitReached(),
              "Reinicio en la misma semana conserva el limite de perdidas consecutivas");
   restarted.RegisterTradeResult(1.0);

   Print("=== TestRiskManager END | PASS=", g_pass, " FAIL=", g_fail, " ===");
   if(g_fail == 0) Print(">>> ALL TESTS PASSED <<<");
   else            Print(">>> ", g_fail, " TEST(S) FAILED <<<");
  }
//+------------------------------------------------------------------+
