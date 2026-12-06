"""Read-only preflight regression tests; no MT5 installation required."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_demo_preflight as pre
from scripts import agent_execution_state as es
from scripts import agent_risk_reservation as risk

NOW = 1800000000
OFFSET = 7200
FROZEN = (Path(__file__).resolve().parents[1] /
          "data/research/environment-freeze/XM/BTCUSD/execution_environment.approved.json").read_bytes()


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0

    def __init__(self):
        self.a = SimpleNamespace(trade_mode=0, server="XMGlobal-MT5 2", login=123,
                                 company="XM Global Limited", currency="USD", leverage=1000,
                                 margin_mode=2, balance=10000., equity=10000.,
                                 margin=0., margin_free=10000.)
        self.t = SimpleNamespace(connected=True, tradeapi_disabled=True, build=6204)
        self.info = SimpleNamespace(name="BTCUSD", visible=True, point=.01, digits=2,
                                    trade_contract_size=1., trade_tick_size=.01,
                                    trade_tick_value=.01, trade_tick_value_profit=.01,
                                    trade_tick_value_loss=.01, volume_min=.01, volume_max=10.,
                                    volume_step=.01, volume_limit=0., margin_initial=0.,
                                    margin_maintenance=0., trade_calc_mode=0, trade_mode=4,
                                    trade_stops_level=0, trade_freeze_level=0, order_mode=127,
                                    filling_mode=3, currency_base="BTC", currency_profit="USD",
                                    currency_margin="USD")
        self.tick = SimpleNamespace(time=NOW+OFFSET, time_msc=(NOW+OFFSET)*1000,
                                    bid=100., ask=100.02)
        self.positions = ()
        self.orders = ()
        self.calls = []

    def account_info(self):
        return self.a

    def terminal_info(self):
        return self.t

    def symbol_info(self, symbol):
        return self.info

    def symbol_info_tick(self, symbol):
        return self.tick

    def positions_get(self):
        self.calls.append("positions")
        return self.positions

    def orders_get(self):
        self.calls.append("orders")
        return self.orders


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"rehearsal.sqlite"
    es.initialize(p, {"model": es.VERSION, "risk_config": {
        "model": risk.VERSION, "scope_id": "test", "limits": {
            "risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
            "max_portfolio_risk_bps": 100, "max_concurrent_positions": 2}}}, NOW-1)
    return p


def complete(db):
    for i, req in enumerate([
        {"operation": "PREPARE", "intent_id": "a", "symbol": "BTCUSD",
         "side": "BUY", "requested_units": 20000, "risk_bps": 50},
        {"operation": "RECORD_ATTEMPT", "intent_id": "a"},
        {"operation": "RESOLVE_SYNTHETIC", "intent_id": "a", "evidence_id": "review"},
        {"operation": "HALT"},
    ]):
        es.apply(db, "event-"+str(i), req, NOW)


def run(m, db, **kwargs):
    args = dict(server=m.a.server, login=123, symbol="BTCUSD", offset=OFFSET,
                frozen_raw=FROZEN, operator_acknowledged=True, clock=lambda: NOW)
    args.update(kwargs)
    return pre.preflight(m, db, **args)


def test_consistent_observations_never_authorize(db):
    complete(db)
    m = FakeMT5()
    before = es.status(db)
    r = run(m, db)
    assert r["status"] == "READ_ONLY_CHECKS_CONSISTENT"
    assert not r["execution_ready"] and not r["new_order_authorized"]
    assert r["mandatory_unresolved_requirements"]
    assert m.calls == ["positions", "orders", "positions", "orders"]
    assert es.status(db) == before


def test_empty_rehearsal_is_not_completed(db):
    r = run(FakeMT5(), db)
    assert r["status"] == "OBSERVATIONS_REQUIRE_REVIEW"
    assert "REHEARSAL_NOT_HALTED" in r["review_flags"]
    assert "NO_RESOLVED_SYNTHETIC_REHEARSAL" in r["review_flags"]


def test_unresolved_rehearsal_risk_retained(db):
    es.apply(db, "prepare", {"operation": "PREPARE", "intent_id": "a",
                            "symbol": "BTCUSD", "side": "BUY",
                            "requested_units": 20000, "risk_bps": 50}, NOW)
    r = run(FakeMT5(), db)
    assert "REHEARSAL_RISK_REMAINS" in r["review_flags"]
    assert r["rehearsal"]["nominal_usage"]["reserved_bps"] == 50


def test_account_wide_positions_orders_and_margin_block_review(db):
    complete(db)
    m = FakeMT5()
    m.positions = (SimpleNamespace(ticket=9),)
    m.orders = (SimpleNamespace(ticket=10),)
    m.a.margin = 1.
    r = run(m, db)
    assert set(r["review_flags"]) == {"OPEN_ACCOUNT_POSITIONS", "PENDING_ACCOUNT_ORDERS",
                                      "NONZERO_USED_MARGIN"}


def test_frozen_environment_mismatch(db):
    complete(db)
    m = FakeMT5()
    m.a.server = "XMGlobal-MT5 6"
    m.t.build = 6230
    assert "FROZEN_ENVIRONMENT_MISMATCH" in run(m, db)["review_flags"]


@pytest.mark.parametrize("rows", [None, (SimpleNamespace(ticket=True),),
                                  (SimpleNamespace(ticket=2), SimpleNamespace(ticket=2))])
def test_bad_inventory_rejected(db, rows):
    m = FakeMT5()
    m.positions = rows
    with pytest.raises(ValueError, match="inventory"):
        run(m, db)


def test_inventory_changes_are_reported(db):
    m = FakeMT5()
    rows = iter([(), (SimpleNamespace(ticket=2),)])
    m.positions_get = lambda: next(rows)
    r = run(m, db)
    assert "ACCOUNT_INVENTORY_CHANGED" in r["review_flags"]
    assert not r["inventory_ticket_sets_equal"]


def test_account_switch_during_read_rejected(db):
    m = FakeMT5()
    def changed():
        m.a.login = 456
        return ()
    m.orders_get = changed
    with pytest.raises(ValueError, match="login"):
        run(m, db)


def test_rehearsal_changes_during_read_rejected(db):
    m = FakeMT5()
    def changed():
        es.apply(db, "halt", {"operation": "HALT"}, NOW)
        return ()
    m.orders_get = changed
    # The second call retries the same event, not a new transition.
    with pytest.raises(ValueError, match="checkpoint changed"):
        run(m, db)


def test_acknowledgement_and_demo_permissions(db):
    m = FakeMT5()
    with pytest.raises(ValueError, match="acknowledgement"):
        run(m, db, operator_acknowledged=False)
    m.a.trade_mode = 2
    with pytest.raises(ValueError, match="DEMO"):
        run(m, db)
    m.a.trade_mode = 0
    m.t.tradeapi_disabled = False
    with pytest.raises(ValueError, match="Python API"):
        run(m, db)
    assert not m.calls


def test_quote_freshness(db):
    m = FakeMT5()
    m.tick.time -= 6
    m.tick.time_msc -= 6000
    with pytest.raises(ValueError, match="quote stale"):
        run(m, db)
