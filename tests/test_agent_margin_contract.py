"""Synthetic terminal tests. No broker connection or order functions."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.agent_margin_contract import diagnose

NOW = 1796522400
OFFSET = 7200
FROZEN = (Path(__file__).resolve().parents[1] /
          "data/research/environment-freeze/XM/BTCUSD/execution_environment.approved.json").read_bytes()


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1

    def __init__(self):
        self.a = SimpleNamespace(trade_mode=0, server="XMGlobal-MT5 2", login=123,
                                 company="XM Global Limited", currency="USD", leverage=1000,
                                 margin_mode=2, balance=10000., equity=9999.,
                                 margin=20., margin_free=9979.)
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
        self.calls = []
        self.mode = "normal"

    def account_info(self):
        return self.a

    def terminal_info(self):
        return self.t

    def symbol_info(self, symbol):
        return self.info

    def symbol_info_tick(self, symbol):
        return self.tick

    def order_calc_margin(self, action, symbol, volume, price):
        self.calls.append(("margin", action, symbol, volume, price))
        if self.mode == "switch":
            self.a.login = 456
        if self.mode == "contract":
            self.info.volume_max = 5.
        if self.mode == "none":
            return None
        return 2.

    def order_calc_profit(self, action, symbol, volume, price, exit_price):
        self.calls.append(("profit", action, symbol, volume, price, exit_price))
        if self.mode == "bad_profit":
            return 1.
        return (exit_price-price)*volume*(1 if action == 0 else -1)


def run(m, **kwargs):
    args = dict(server=m.a.server, login=123, symbol="BTCUSD", volume=.02,
                adverse_ticks=100, offset=OFFSET, frozen_raw=FROZEN, clock=lambda: NOW)
    args.update(kwargs)
    return diagnose(m, **args)


def test_matches_frozen_and_uses_both_quote_sides():
    m = FakeMT5()
    r = run(m)
    assert r["frozen_environment_comparison"]["status"] == "OBSERVED_FIELDS_MATCH"
    assert r["calculations"][0]["reference_entry"] == 100.02
    assert r["calculations"][1]["reference_entry"] == 100.
    assert r["calculations"][0]["gross_adverse_pnl_account_currency"] == pytest.approx(-.02)
    assert r["calculations"][1]["gross_adverse_pnl_account_currency"] == pytest.approx(-.02)
    assert len(m.calls) == 4
    assert not r["new_order_authorized"] and not r["order_feasibility_verified"]
    assert not r["frozen_environment_comparison"]["official_attestation_verified"]
    assert "login" not in json.dumps(r)


def test_server_build_mismatch_not_silently_approved():
    m = FakeMT5()
    m.a.server = "XMGlobal-MT5 6"
    m.t.build = 6230
    r = run(m)
    assert r["frozen_environment_comparison"]["status"] == "MISMATCH"
    assert {x["field"] for x in r["frozen_environment_comparison"]["mismatches"]} == {
        "account_server", "mt5_build"}
    assert not r["new_order_authorized"]


@pytest.mark.parametrize("volume", [True, 0., .005, .015, 11., float("nan")])
def test_invalid_volume_rejected_before_calculation(volume):
    m = FakeMT5()
    with pytest.raises(ValueError, match="volume"):
        run(m, volume=volume)
    assert m.calls == []


@pytest.mark.parametrize("mode,reason", [("switch", "login"), ("contract", "changed"),
                                        ("none", "margin"), ("bad_profit", "negative gross")])
def test_inconsistent_calculations_rejected(mode, reason):
    m = FakeMT5()
    m.mode = mode
    with pytest.raises(ValueError, match=reason):
        run(m)


def test_permissions_and_freshness():
    m = FakeMT5()
    m.a.trade_mode = 2
    with pytest.raises(ValueError, match="DEMO"):
        run(m)
    m.a.trade_mode = 0
    m.t.tradeapi_disabled = False
    with pytest.raises(ValueError, match="Python API"):
        run(m)
    m.t.tradeapi_disabled = True
    m.tick.time -= 6
    m.tick.time_msc -= 6000
    with pytest.raises(ValueError, match="quote stale"):
        run(m)
    assert not m.calls


def test_ambiguous_frozen_contract_rejected():
    m = FakeMT5()
    with pytest.raises(ValueError, match="duplicate JSON key"):
        run(m, frozen_raw=b'{"schema_version":1,'+FROZEN.lstrip()[1:])
    assert not m.calls


def test_invalid_quote_geometry():
    m = FakeMT5()
    m.tick.ask = 99.
    with pytest.raises(ValueError, match="crossed quote"):
        run(m)
    m.tick.ask = 100.025
    with pytest.raises(ValueError, match="aligned"):
        run(m)
    assert not m.calls


def test_different_symbol_contract_rejected():
    m = FakeMT5()
    frozen = json.loads(FROZEN)
    frozen["symbol"] = "GOLD"
    with pytest.raises(ValueError, match="symbol differs"):
        run(m, frozen_raw=json.dumps(frozen).encode())
    assert not m.calls


def test_quote_ages_during_calculations():
    m = FakeMT5()
    calls = iter([NOW, NOW, NOW+6, NOW+6])
    def clock():
        return next(calls)
    # The after quote is stale despite the initial quote being fresh.
    with pytest.raises(ValueError, match="quote stale"):
        run(m, clock=clock)
