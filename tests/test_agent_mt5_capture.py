"""Read-only connector tests; no broker access."""
from types import SimpleNamespace

import pytest

from scripts.agent_mt5_capture import capture, inspect, verify_terminal
from scripts.agent_perception import build_world

NOW = 1440010


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    TIMEFRAME_M15 = 15
    TIMEFRAME_H1 = 60
    TIMEFRAME_H4 = 240

    def __init__(self):
        self.account = SimpleNamespace(trade_mode=0, server="TEST-DEMO", login=12345678)
        self.terminal = SimpleNamespace(connected=True, tradeapi_disabled=True, build=1)
        self.calls = []
        self.switch_after_read = False
        self.gap = False
        self.offset = 0
        self.tick_age = 0

    def account_info(self):
        return self.account

    def terminal_info(self):
        return self.terminal

    def symbol_info(self, symbol):
        return SimpleNamespace(visible=True) if symbol == "GOLD" else None

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(time=NOW+self.offset-self.tick_age)

    def copy_rates_from_pos(self, symbol, tf, pos, count):
        self.calls.append((symbol, tf, pos, count))
        if self.switch_after_read:
            self.account = SimpleNamespace(trade_mode=0, server="TEST-DEMO", login=99999)
        if symbol != "GOLD":
            return None
        seconds = tf*60
        end = (NOW+self.offset)//seconds*seconds
        result = []
        for i in range(count):
            start = end-(count-i)*seconds
            if self.gap and i < 10:
                start -= seconds
            price = 100+i*.3
            result.append({"time": start, "open": price, "high": price+.5,
                           "low": price-.5, "close": price+.1, "tick_volume": 100})
        return result


def test_permissions_and_account():
    mt5 = FakeMT5()
    assert verify_terminal(mt5, "TEST-DEMO", 12345678)[0] is mt5.account
    with pytest.raises(ValueError, match="server"):
        verify_terminal(mt5, "OTHER")
    mt5.terminal.tradeapi_disabled = False
    with pytest.raises(ValueError, match="Python API"):
        verify_terminal(mt5)
    mt5.terminal.tradeapi_disabled = True
    mt5.account.trade_mode = 2
    with pytest.raises(ValueError, match="DEMO"):
        verify_terminal(mt5)


def test_diagnostic_and_capture():
    mt5 = FakeMT5()
    diagnostic = inspect(mt5, ["GOLD", "BTCUSD"])
    assert diagnostic["account_suffix"] == "5678"
    assert not diagnostic["symbols"][1]["exists"]
    bundle, report, manifest = capture(mt5, ["GOLD"], 32, clock=lambda: NOW)
    assert all(call[2] == 1 for call in mt5.calls)
    assert len(bundle["series"]) == 3
    assert all(b["received_at"] == NOW for s in bundle["series"] for b in s["bars"])
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_CAPTURE"
    assert manifest["bundle_sha256"] == report["input_sha256"]
    assert not manifest["historical_receipt_times_verified"]


def test_partial_capture_and_account_switch():
    mt5 = FakeMT5()
    _, _, manifest = capture(mt5, ["GOLD", "BTCUSD"], 32, clock=lambda: NOW)
    assert manifest["status"] == "PARTIAL_OR_STALE_CAPTURE"
    assert len(manifest["missing_or_rejected_series"]) == 3
    mt5.switch_after_read = True
    with pytest.raises(ValueError, match="login"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW)


def test_gap_aware_mode_does_not_invent_bars():
    mt5 = FakeMT5()
    mt5.gap = True
    bundle, report, _ = capture(mt5, ["GOLD"], 32, clock=lambda: NOW)
    for frame in report["symbols"][0]["frames"].values():
        assert frame["observed_gap_count"] == 1
        assert not frame["session_gaps_verified"]
    bundle["schema"] = 1
    assert build_world(bundle, NOW)["status"] == "INSUFFICIENT_MARKET_DATA"


def test_observed_server_offset_and_h4_grid():
    mt5 = FakeMT5()
    mt5.offset = 7200
    mt5.tick_age = 1
    bundle, report, manifest = capture(mt5, ["GOLD"], 32, clock=lambda: NOW,
                                        server_offset_seconds=7200)
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_CAPTURE"
    assert manifest["clock_check_before"]["corrected_tick_age_seconds"] == 1
    assert manifest["server_offset_seconds"] == 7200
    assert not manifest["historical_offsets_verified"]
    frames = report["symbols"][0]["frames"]
    assert frames["H4"]["candle_grid_phase_seconds"] == 7200
    assert all(b["end"] <= NOW for s in bundle["series"] for b in s["bars"])
    with pytest.raises(ValueError, match="offset incorrect"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW)


def test_stale_reference_and_invalid_offset():
    mt5 = FakeMT5()
    mt5.tick_age = 61
    with pytest.raises(ValueError, match="reference stale"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW)
    with pytest.raises(ValueError, match="multiple"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW, server_offset_seconds=7199)

def test_one_second_lead_retries_before_and_after_without_accepting_future():
    mt5 = FakeMT5()
    ages = iter([-1, 0, -1, 1])
    mt5.symbol_info_tick = lambda symbol: SimpleNamespace(time=NOW-next(ages))
    sleeps = []
    _, _, manifest = capture(mt5, ["GOLD"], 32, clock=lambda: NOW, sleep=sleeps.append)
    assert len(sleeps) == 2
    assert manifest["clock_check_before"]["corrected_tick_age_seconds"] == 0
    assert manifest["clock_check_after"]["corrected_tick_age_seconds"] == 1
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_CAPTURE"
    assert not manifest["new_order_authorized"]


def test_persistent_one_second_lead_fails_bounded_without_market_reads():
    from scripts.agent_mt5_capture import CLOCK_RETRY_DELAYS

    mt5 = FakeMT5()
    mt5.tick_age = -1
    sleeps = []
    with pytest.raises(ValueError, match="ahead by one second after bounded retries"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW, sleep=sleeps.append)
    assert tuple(sleeps) == CLOCK_RETRY_DELAYS
    assert not mt5.calls


@pytest.mark.parametrize("age", [-2, 61])
def test_large_lead_or_stale_quote_not_retried(age):
    mt5 = FakeMT5()
    mt5.tick_age = age
    sleeps = []
    with pytest.raises(ValueError, match="reference stale"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW, sleep=sleeps.append)
    assert not sleeps and not mt5.calls


def test_clock_retry_rechecks_account_and_permissions():
    mt5 = FakeMT5()
    mt5.tick_age = -1

    def switch(_):
        mt5.terminal.tradeapi_disabled = False

    with pytest.raises(ValueError, match="Python API"):
        capture(mt5, ["GOLD"], 32, clock=lambda: NOW, sleep=switch)
    assert not mt5.calls


def test_clock_retry_rejects_regression_even_if_quote_becomes_valid():
    mt5 = FakeMT5()
    ages = iter([NOW+1, NOW-1])
    mt5.symbol_info_tick = lambda symbol: SimpleNamespace(time=next(ages))
    times = iter([NOW, NOW-1])
    with pytest.raises(ValueError, match="host clock regressed"):
        capture(mt5, ["GOLD"], 32, clock=lambda: next(times), sleep=lambda _: None)
    assert not mt5.calls


@pytest.mark.parametrize("samples,reads", [
    ([NOW+1, NOW], 1),
    ([NOW, NOW+1, NOW, NOW+1, NOW+1, NOW+1], 2),
    ([NOW, NOW, NOW, NOW+1, NOW, NOW+1], 3),
    ([NOW, NOW, NOW, NOW, NOW+1, NOW], 3),
])
def test_full_capture_rejects_host_regression_across_stage_boundaries(samples, reads):
    # Every individual tick can be fresh, yet the overall capture chronology
    # is invalid. Some paths previously produced a complete artifact.
    mt5 = FakeMT5()
    times = iter(samples)
    with pytest.raises(ValueError, match="host clock regressed during capture"):
        capture(mt5, ["GOLD"], 32, clock=lambda: next(times))
    assert len(mt5.calls) == reads


def test_capture_allows_equal_and_increasing_host_samples():
    mt5 = FakeMT5()
    times = iter([NOW, NOW, NOW+1, NOW+1, NOW+2, NOW+2])
    bundle, _, manifest = capture(mt5, ["GOLD"], 32, clock=lambda: next(times))
    assert manifest["status"] == "COMPLETE_DESCRIPTIVE_CAPTURE"
    assert manifest["clock_check_before"]["host_utc"] == NOW
    assert manifest["clock_check_after"]["host_utc"] == NOW+2
    assert manifest["captured_at"] == NOW+2
    assert [s["bars"][0]["received_at"] for s in bundle["series"]] == [NOW, NOW+1, NOW+1]
    assert not manifest["new_order_authorized"]


def health(mt5, **kw):
    from scripts.agent_mt5_capture import connection_health

    options = {"expected_server": "TEST-DEMO", "expected_login": 12345678,
               "offset": 0, "reference": "BTCUSD", "clock": lambda: NOW}
    options.update(kw)
    return connection_health(mt5, **options)


@pytest.mark.parametrize("mode,status", [
    ("fresh", "REFERENCE_FRESH"),
    ("disconnected", "TERMINAL_DISCONNECTED"),
    ("missing_terminal", "TERMINAL_OR_ACCOUNT_UNAVAILABLE"),
    ("missing_account", "TERMINAL_OR_ACCOUNT_UNAVAILABLE"),
    ("real", "NON_DEMO_ACCOUNT"),
    ("api_enabled", "PYTHON_TRADING_NOT_BLOCKED"),
    ("server", "ACCOUNT_SERVER_MISMATCH"),
    ("login", "ACCOUNT_LOGIN_MISMATCH"),
    ("no_quote", "REFERENCE_UNAVAILABLE"),
    ("stale", "REFERENCE_STALE_OR_OFFSET_MISMATCH"),
    ("future", "REFERENCE_FUTURE_OR_OFFSET_MISMATCH"),
    ("ipc_error", "DIAGNOSTIC_READ_UNVERIFIED"),
])
def test_connection_health_classifies_without_bar_reads(mode, status):
    mt5 = FakeMT5()
    if mode == "disconnected":
        mt5.terminal.connected = False
    elif mode == "missing_terminal":
        mt5.terminal = None
    elif mode == "missing_account":
        mt5.account = None
    elif mode == "real":
        mt5.account.trade_mode = 2
    elif mode == "api_enabled":
        mt5.terminal.tradeapi_disabled = False
    elif mode == "server":
        mt5.account.server = "OTHER"
    elif mode == "login":
        mt5.account.login = 99999
    elif mode == "no_quote":
        mt5.symbol_info_tick = lambda _: None
    elif mode == "stale":
        mt5.tick_age = 61
    elif mode == "future":
        mt5.tick_age = -1
    elif mode == "ipc_error":
        def unavailable(_):
            raise OSError("private error detail")
        mt5.symbol_info_tick = unavailable
    report = health(mt5)
    assert report["status"] == status
    assert report["fresh_reference_observed"] is (mode == "fresh")
    assert not report["internet_outage_verified"]
    assert not report["root_cause_verified"]
    assert not report["automatic_reconnect_authorized"]
    assert not report["new_order_authorized"] and not report["training_authorized"]
    assert not mt5.calls
    assert "private error detail" not in str(report)
    assert "12345678" not in str(report)


def test_connection_health_rechecks_identity_after_tick():
    mt5 = FakeMT5()
    def switched(_):
        mt5.account.login = 99999
        return SimpleNamespace(time=NOW)
    mt5.symbol_info_tick = switched
    result = health(mt5)
    assert result["status"] == "ACCOUNT_LOGIN_MISMATCH"
    assert not result["demo_identity_and_api_block_observed"]
    assert not result["fresh_reference_observed"]


def test_connection_health_rejects_host_clock_regression():
    mt5 = FakeMT5()
    timestamps = iter([NOW, NOW, NOW-1])
    result = health(mt5, clock=lambda: next(timestamps))
    assert result["status"] == "HOST_CLOCK_REGRESSION"
    assert not result["fresh_reference_observed"]


def test_connection_health_detects_aging_during_verification():
    mt5 = FakeMT5()
    timestamps = iter([NOW, NOW, NOW+61])
    result = health(mt5, clock=lambda: next(timestamps))
    assert result["status"] == "REFERENCE_STALE_DURING_CHECK"
    assert not result["fresh_reference_observed"]


@pytest.mark.parametrize("policy", [{"offset": 1}, {"expected_login": True},
                                     {"expected_server": ""}, {"reference": ""}])
def test_connection_health_rejects_invalid_policy_before_terminal_access(policy):
    mt5 = FakeMT5()
    mt5.account_info = lambda: pytest.fail("unexpected terminal access")
    with pytest.raises(ValueError, match="invalid explicit connection"):
        health(mt5, **policy)
