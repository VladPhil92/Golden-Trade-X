//+------------------------------------------------------------------+
//|                                   GoldenTradeX_ResetKillSwitch.mq5 |
//|   Golden Trade X — Reinicio MANUAL y conciliado del Kill Switch   |
//+------------------------------------------------------------------+
//  Uso (solo tras conciliar con el bróker la causa del kill switch):
//    1. Verifique en el terminal que NO hay posiciones/órdenes huérfanas.
//    2. Ejecute este script en cualquier gráfico con InpConfirm=true y el
//       mismo InpMagicNumber del EA.
//  Se rechaza si existen posiciones abiertas con esa magic.
//+------------------------------------------------------------------+
#property strict
#property script_show_inputs
#include <GoldenTradeX/RiskManager.mqh>

input ulong InpMagicNumber = 920260;
input bool  InpConfirm     = false;

void OnStart()
  {
   if(GtxResetKillSwitch(InpMagicNumber, InpConfirm))
      Alert("GoldenTradeX: Kill Switch reiniciado para magic=", (string)InpMagicNumber);
   else
      Print("GoldenTradeX: Kill Switch SIN cambios (confirmación ausente o posiciones abiertas).");
  }
//+------------------------------------------------------------------+
