"""CEP-01: regresiones offline de los tres defectos P0 de riesgo financiero.

Los modelos numéricos reproducen los contraejemplos originales (linealidad,
sin costes, sin MT5). Los anclajes de fuente verifican que el EA conserve las
invariantes de la remediación estática (orden de operaciones, reserva atómica,
margen fail-closed). La verificación nativa corresponde a MQL5/Scripts/Tests
(TestRiskManager.mq5, TestOrderManager.mq5), ejecutados en Windows/MT5 CI.
Estas pruebas no sustituyen un ensayo en DEMO.
"""
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ROOT / "MQL5" / "Include" / "GoldenTradeX"
EA = ROOT / "MQL5" / "Experts" / "GoldenTradeX" / "GoldenTradeX.mq5"


def test_stop_adjustment_source_anchor():
    """CEP-01-A remediado: geometría ejecutable final ANTES de RR, lote y envío."""
    ea = EA.read_text(encoding="utf-8-sig")
    order = (INCLUDE / "OrderManager.mqh").read_text(encoding="utf-8-sig")
    prepare = ea.index("orderMgr.PrepareExecutableStops(")
    assert prepare < ea.index("double initialRR =")
    assert prepare < ea.index("riskManager.CalculateLotSize(")
    assert ea.index("riskManager.CalculateLotSize(") < ea.index("orderMgr.OpenPosition(")
    start = order.index("bool OpenPosition(")
    end = order.index("bool ModifyPosition(", start)
    open_body = order[start:end]
    # OpenPosition no puede mover SL/TP después de que el llamador dimensionó.
    assert "SL/TP cambiaron tras el dimensionamiento" in open_body
    assert open_body.index("PrepareExecutableStops(symbol, type, price, sl, tp)") < open_body.index(
        "m_trade.PositionOpen(symbol, type, lots, price,"
    )


def test_modify_never_loosens_stop_source_anchor():
    order = (INCLUDE / "OrderManager.mqh").read_text(encoding="utf-8-sig")
    start = order.index("bool ModifyPosition(")
    end = order.index("bool ClosePosition(", start)
    body = order[start:end]
    assert "aflojaría el SL vigente" in body
    assert body.index("aflojaría el SL vigente") < body.index("m_trade.PositionModify(")


@pytest.mark.parametrize(
    "entry,stop,target,bid,ask,distance,side,final_stop,expected_loss,expected_rr",
    [
        ("101", "99", "105", "100", "101", "3", "BUY", "97", "200", "1"),
        ("100", "102", "96", "100", "101", "3", "SELL", "104", "200", "1"),
        ("101", "99", "105", "100", "101", "1", "BUY", "99", "100", "2"),
        ("100", "102", "96", "100", "101", "1", "SELL", "102", "100", "2"),
    ],
)
def test_stop_adjustment_counterexample(
    entry, stop, target, bid, ask, distance, side, final_stop, expected_loss, expected_rr
):
    entry, stop, target, bid, ask, distance = map(D, (entry, stop, target, bid, ask, distance))
    budget = D("100")
    # Synthetic linear P&L, unit multiplier, exact lot steps, no costs.
    lots = budget / abs(entry - stop)
    assert abs(target - entry) / abs(entry - stop) == D("2")
    adjusted_stop = min(stop, bid - distance) if side == "BUY" else max(stop, ask + distance)
    adjusted_target = max(target, bid + distance) if side == "BUY" else min(target, ask - distance)
    assert adjusted_stop == D(final_stop)
    actual_loss = lots * abs(entry - adjusted_stop)
    actual_rr = abs(adjusted_target - entry) / abs(entry - adjusted_stop)
    assert actual_loss == D(expected_loss)
    assert actual_rr == D(expected_rr)
    # Future pre-send invariant: size on adjusted geometry, not original.
    safe_lots = budget / abs(entry - adjusted_stop)
    assert safe_lots * abs(entry - adjusted_stop) <= budget


def test_portfolio_source_anchor():
    """CEP-01-B remediado: reserva compare-and-set previa al envío."""
    risk = (INCLUDE / "RiskManager.mqh").read_text(encoding="utf-8-sig")
    ea = EA.read_text(encoding="utf-8-sig")
    assert "GlobalVariableSetOnCondition(m_gvPortfolioRiskKey, next, used)" in risk
    # El patrón lectura/cálculo/escritura no atómico ya no existe.
    assert "GetPortfolioRiskUsed() - previous + riskPct" not in risk
    assert "GlobalVariableSet(m_gvPortfolioRiskKey, total)" not in risk
    assert ea.index("riskManager.ReservePortfolioRisk(") < ea.index("orderMgr.OpenPosition(")
    assert "riskManager.CommitPortfolioRisk(" in ea
    # Resultado incierto conserva la reserva; solo se cancela con rechazo demostrado.
    assert "if(!uncertain)" in ea and "CancelPortfolioReservation(reservedRiskPct)" in ea


def test_two_intents_can_admit_more_than_the_cap():
    cap, request, used = D("1.5"), D("1.0"), D("0")
    # Both actors see the same account total before either reserves.
    a_available = cap - used
    b_available = cap - used
    assert request <= a_available and request <= b_available
    assert request + request > cap
    # Serial admission rejects a second unchanged intent.
    assert request > cap - request


def test_concurrent_registration_can_lose_an_update():
    used, a, b = D("0"), D("0.8"), D("0.7")
    a_total, b_total = used + a, used + b
    # Both read before the first write; then B overwrites the aggregate.
    total = a_total
    assert total == a
    total = b_total
    position_records = {"A": a, "B": b}
    assert total == D("0.7")
    assert sum(position_records.values()) == D("1.5")
    assert total < sum(position_records.values())


def test_margin_source_anchor():
    """CEP-01-C remediado: margen no verificable rechaza el volumen."""
    risk = (INCLUDE / "RiskManager.mqh").read_text(encoding="utf-8-sig")
    start = risk.index("double CalculateLotSize(")
    end = risk.index("bool MarginGuardAllows(", start)
    sizing = risk[start:end]
    assert "OrderCalcMargin(ordType, symbol, lots, entryPrice, marginReq) && marginReq > 0)" not in sizing
    assert "if(!MarginGuardAllows(marginCalcOk, marginReq))" in sizing
    guard = sizing.index("if(!MarginGuardAllows(")
    assert sizing[guard:].index("return 0;") < sizing[guard:].index("return NormalizeDouble(lots, decimals);")


def test_weekly_restore_keeps_consecutive_losses_source_anchor():
    risk = (INCLUDE / "RiskManager.mqh").read_text(encoding="utf-8-sig")
    start = risk.index("void UpdateWeek()")
    end = risk.index("void UpdateMonth()", start)
    body = risk[start:end]
    restore = body[: body.index("return;")]
    assert "m_consecutiveLosses = 0" not in restore
    assert "GlobalVariableSet(m_gvConsecLossKey, 0.0);" in body


def test_valid_positive_margin_enters_guard():
    ok, margin, cap = True, 200.0, 100.0
    assert ok and margin > 0
    assert margin > cap
    assert 1.0 * cap / margin == 0.5


def test_remediated_geometry_sizes_on_final_stop():
    entry, final_stop, budget = D("101"), D("97"), D("100")
    lots = budget / abs(entry - final_stop)
    assert lots * abs(entry - final_stop) <= budget


def test_compare_and_set_admission_never_exceeds_cap():
    cap, used = D("1.5"), D("0")
    admitted = []
    for request in (D("1.0"), D("1.0"), D("0.5")):
        # Cada admisión relee el total vigente (compare-and-set con reintento).
        if used + request <= cap:
            used += request
            admitted.append(request)
    assert admitted == [D("1.0"), D("0.5")]
    assert used <= cap


@pytest.mark.parametrize("ok,margin", [(False, 0.0), (False, 10.0), (True, 0.0), (True, -1.0), (True, float("nan"))])
def test_unverifiable_margin_is_rejected_by_model(ok, margin):
    allowed = ok and margin == margin and margin > 0
    assert not allowed
