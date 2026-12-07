"""Synthetic integrated protection tests; no live journal or broker."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from scripts import agent_capital_preservation as cp
from scripts import agent_risk_reservation as risk
from scripts.agent_memory import Journal

NOW = 1800000000


def config():
    return {"model": cp.MODEL, "source_type": "SYNTHETIC", "currency": "USD",
            "initial_capital_cents": 100000,
            "owner_policy": {"max_drawdown_pct": 10, "caution_drawdown_pct": 5,
                             "min_runway_days": 0, "max_snapshot_age_seconds": 60,
                             "demo_authorized": False},
            "reservation_config": {"model": risk.VERSION, "scope_id": "synthetic",
                                   "limits": {"risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
                                              "max_portfolio_risk_bps": 100, "max_concurrent_positions": 3}},
            "margin_policy": {"margin_rates_bps": {"BTCUSD": 1000, "GOLD": 1000},
                              "minimum_free_margin_bps": 1000, "minimum_margin_level_bps": 10000,
                              "maximum_gross_leverage_bps": 20000, "stress_cost_bps": 10}}


@pytest.fixture
def db(tmp_path):
    path = tmp_path/"synthetic.sqlite"
    cp.initialize(path, config(), NOW)
    return path


def financial(equity=100000, observed=NOW+1):
    return {"observed_at": observed, "period_days": 1, "equity_cents": equity,
            "net_trading_pnl_cents": 0, "infrastructure_cost_cents": 0, "operating_reserve_cents": 0}


def reserve(db, name, *, equity=100000, notional=10000, symbol="BTCUSD", observed=NOW+1):
    req = {"operation": "RESERVE", "reservation_id": name, "symbol": symbol, "risk_bps": 50,
           "notional_cents": notional, "financial": financial(equity, observed)}
    return cp.apply(db, "reserve-"+name, req, NOW+1)


def assess(db, name, equity):
    return cp.apply(db, name, {"operation": "ASSESS", "financial": financial(equity)}, NOW+1)


def snapshot(db):
    return cp.status(db)["snapshot"]


def test_concurrent_writers_share_reservation_cap(db):
    barrier = Barrier(4)

    def compete(i):
        barrier.wait(timeout=10)
        return reserve(db, str(i))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(compete, range(4)))
    s = snapshot(db)
    assert s["reservation_snapshot"]["usage"]["reserved_bps"] == 50
    assert s["gross_notionals_by_symbol_cents"]["BTCUSD"] == 10000
    assert not s["new_order_authorized"]


def test_drawdown_latch_and_restart(db):
    reserve(db, "first")
    assess(db, "loss", 90000)
    assert snapshot(db)["state"] == "CAPITAL_PRESERVATION"
    assess(db, "recovery", 110000)
    assert snapshot(db)["state"] == "CAPITAL_PRESERVATION"
    assert snapshot(db)["notionals_cents"] == {"first": 10000}
    assert not snapshot(db)["reset_authorized"]


def test_peak_and_declining_equity_budget(db):
    assess(db, "peak", 101000)
    assert snapshot(db)["high_water_cents"] == 101000
    reserve(db, "declining", equity=99999)
    s = snapshot(db)
    assert s["reason"] == "PROPOSED_EXPOSURE_OR_MARGIN_REJECTED"
    assert s["notionals_cents"] == {}
    assert s["high_water_cents"] == 101000


def test_proposed_margin_rejection_and_missing_snapshot(db):
    reserve(db, "large", notional=500000)
    assert snapshot(db)["reason"] == "PROPOSED_EXPOSURE_OR_MARGIN_REJECTED"
    assert snapshot(db)["notionals_cents"] == {}
    reserve(db, "stale", observed=NOW-100)
    assert snapshot(db)["reason"] == "INVALID_OR_STALE_SYNTHETIC_EVIDENCE"
    assert not snapshot(db)["synthetic_reservation_held"]


def test_uncertain_retained_and_stop(db):
    first = reserve(db, "a")
    assert first["event"]["output"]["synthetic_reservation_held"]
    assert reserve(db, "a")["idempotent"]
    cp.apply(db, "uncertain", {"operation": "MARK_UNCERTAIN", "reservation_id": "a"}, NOW+1)
    cp.apply(db, "stop", {"operation": "STOP"}, NOW+1)
    assert snapshot(db)["state"] == "SHUTDOWN"
    assert snapshot(db)["reservation_snapshot"]["reservations"]["a"]["status"] == "UNCERTAIN"
    with pytest.raises(ValueError, match="no release"):
        cp.apply(db, "release", {"operation": "RESOLVE_SIMULATED", "reservation_id": "a"}, NOW+1)
    assert snapshot(db)["notionals_cents"] == {"a": 10000}
    assert not snapshot(db)["reservation_release_authorized"]


def test_wrong_journal_and_semantic_tamper(tmp_path, db):
    other = tmp_path/"capture.sqlite"
    Journal(other).initialize({"other": True}, NOW)
    before = Journal(other).history()
    with pytest.raises(ValueError):
        assess(other, "wrong", 100000)
    assert Journal(other).history() == before
    with pytest.raises(FileExistsError):
        cp.initialize(db, config(), NOW)
    Journal(db).transact("wrong", "CYCLE", NOW+1, {"operation": "STOP"},
                         lambda c, p: cp.genesis())
    with pytest.raises(ValueError, match="semantic replay"):
        cp.status(db)
