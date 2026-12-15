"""CEP-01: offline characterization of the pinned legacy EA risk defects.

These tests reproduce counterexamples in deliberately small models, not in
MetaTrader. Source anchors prevent silently applying the models to a changed
implementation. A future remediation PR must replace the affected baseline
anchors with native regression tests and retain the desired invariants.
Passing this suite means the counterexamples are reproducible, not fixed.
"""
from decimal import Decimal as D
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ROOT / "MQL5" / "Include" / "GoldenTradeX"
EA = ROOT / "MQL5" / "Experts" / "GoldenTradeX" / "GoldenTradeX.mq5"


def test_stop_adjustment_source_anchor():
    ea = EA.read_text(encoding="utf-8-sig")
    order = (INCLUDE / "OrderManager.mqh").read_text(encoding="utf-8-sig")
    assert ea.index("double initialRR =") < ea.index("riskManager.CalculateLotSize(")
    assert ea.index("riskManager.CalculateLotSize(") < ea.index("orderMgr.OpenPosition(")
    start = order.index("bool OpenPosition(")
    assert start < order.index("EnforceStopsLevel(symbol, type, sl, tp);", start)
    assert order.index("EnforceStopsLevel(symbol, type, sl, tp);", start) < order.index(
        "m_trade.PositionOpen(symbol, type, lots, price,", start
    )
    assert "slAdj = bid - d;" in order
    assert "slAdj = ask + d;" in order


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
    risk = (INCLUDE / "RiskManager.mqh").read_text(encoding="utf-8-sig")
    start = risk.index("void RegisterOpenRisk(")
    end = risk.index("void ReleaseOpenRisk(", start)
    register = risk[start:end]
    assert "GetPortfolioRiskUsed() - previous + riskPct" in register
    assert register.index("GlobalVariableSet(m_gvPortfolioRiskKey, total)") < register.index(
        "GlobalVariableSet(key, riskPct)"
    )
    assert "double available = GetAvailablePortfolioRisk();" in risk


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
    risk = (INCLUDE / "RiskManager.mqh").read_text(encoding="utf-8-sig")
    start = risk.index("double CalculateLotSize(")
    end = risk.index("double CalcRiskPctForPosition(", start)
    sizing = risk[start:end]
    assert "if(OrderCalcMargin(ordType, symbol, lots, entryPrice, marginReq) && marginReq > 0)" in sizing
    assert sizing.index("if(OrderCalcMargin(") < sizing.index("return NormalizeDouble(lots, decimals);")


@pytest.mark.parametrize(
    "ok,margin",
    [(False, 0.0), (False, 10.0), (True, 0.0), (True, -1.0), (True, float("nan"))],
)
def test_unknown_margin_skips_legacy_guard(ok, margin):
    lots = 1.0
    # Current branch is skipped; the positive volume can reach the return.
    assert not (ok and margin > 0)
    assert lots > 0


def test_valid_positive_margin_enters_guard():
    ok, margin, cap = True, 200.0, 100.0
    assert ok and margin > 0
    assert margin > cap
    assert 1.0 * cap / margin == 0.5
