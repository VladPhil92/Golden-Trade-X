"""Broker tick capture contract tests with fake MT5; no live account access."""
import hashlib
from types import SimpleNamespace

import pytest

from scripts.agent_broker_ticks import capture_ticks, save_capture
from scripts.strategy_shadow_replay import parse_ticks

NOW = 1796518800
OFFSET = 7200
START, END = NOW-900, NOW-300


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0
    COPY_TICKS_ALL = 0

    def __init__(self):
        self.account = SimpleNamespace(server="TEST-DEMO", login=123, trade_mode=0)
        self.terminal = SimpleNamespace(connected=True, tradeapi_disabled=True, build=6230)
        self.calls = []
        self.mode = "normal"

    def account_info(self):
        return self.account

    def terminal_info(self):
        return self.terminal

    def symbol_info(self, symbol):
        return SimpleNamespace(visible=True)

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(time=NOW+OFFSET-1)

    def copy_ticks_range(self, symbol, start, end, flags):
        self.calls.append((symbol, start, end, flags))
        def row(ms, bid=100, ask=100.1):
            return dict(time=ms//1000, time_msc=ms, bid=bid, ask=ask, flags=6)
        result = [row(start*1000+1), row(start*1000+250), row(end*1000+1)]
        if self.mode == "conflict":
            result.insert(1, row(start*1000+1, 100.05, 100.2))
        if self.mode == "duplicate":
            result.insert(1, dict(result[0]))
        if self.mode == "invalid":
            result[0]["bid"] = 0
        if self.mode == "empty":
            return []
        if self.mode == "outside":
            result[0] = row(start*1000-1)
        if self.mode == "unsorted":
            result.reverse()
        if self.mode == "switch":
            self.account.login = 456
        if self.mode == "failure":
            return None
        return result


def run(fake, **kwargs):
    args = dict(server="TEST-DEMO", login=123, symbol="BTCUSD", start_utc=START,
                end_utc=END, offset=OFFSET, clock=lambda: NOW)
    args.update(kwargs)
    return capture_ticks(fake, **args)


def test_raw_clock_half_open_chunks_and_replay():
    mt5 = FakeMT5()
    raw, replay, m = run(mt5)
    assert mt5.calls == [("BTCUSD", START+OFFSET, START+OFFSET+300, 0),
                         ("BTCUSD", START+OFFSET+300, END+OFFSET, 0)]
    assert m["raw_rows"] == 4
    assert m["chunks"][0]["excluded_end_boundary_rows"] == 1
    assert m["status"] == "REPLAY_SCHEMA_COMPATIBLE_UNVERIFIED"
    series = parse_ticks(replay, "TEST-DEMO")["BTCUSD"]
    assert len(series) == 4 and series[0].time_ms == (START+OFFSET)*1000+1
    assert m["raw_sha256"] == hashlib.sha256(raw).hexdigest()
    assert m["replay_sha256"] == hashlib.sha256(replay).hexdigest()
    assert not m["historical_offsets_verified"] and not m["new_order_authorized"]


@pytest.mark.parametrize("mode,issue", [
    ("conflict", "AMBIGUOUS_SAME_MILLISECOND_QUOTES"),
    ("invalid", "INVALID_BID_ASK"),
    ("empty", "EMPTY_CHUNK"),
])
def test_diagnostic_only(mode, issue):
    mt5 = FakeMT5()
    mt5.mode = mode
    raw, replay, m = run(mt5)
    assert raw and replay is None
    assert m["status"] == "DIAGNOSTIC_ONLY" and issue in m["issues"]


def test_identical_quote_duplicates_preserved():
    mt5 = FakeMT5()
    mt5.mode = "duplicate"
    _, replay, m = run(mt5)
    assert m["raw_rows"] == 6
    assert m["same_millisecond_same_quote_rows"] == 2
    assert len(parse_ticks(replay, "TEST-DEMO")["BTCUSD"]) == 4


@pytest.mark.parametrize("mode,reason", [
    ("outside", "outside requested"), ("unsorted", "chronological"),
    ("switch", "login"), ("failure", "request failed"),
])
def test_bad_source_rejected(mode, reason):
    mt5 = FakeMT5()
    mt5.mode = mode
    with pytest.raises(ValueError, match=reason):
        run(mt5)


def test_permissions_and_window():
    mt5 = FakeMT5()
    mt5.terminal.tradeapi_disabled = False
    with pytest.raises(ValueError, match="Python API"):
        run(mt5)
    mt5.terminal.tradeapi_disabled = True
    mt5.account.trade_mode = 2
    with pytest.raises(ValueError, match="DEMO"):
        run(mt5)
    mt5.account.trade_mode = 0
    with pytest.raises(ValueError, match="one hour"):
        run(mt5, start_utc=NOW-7200)
    with pytest.raises(ValueError, match="60 seconds"):
        run(mt5, end_utc=NOW)
    with pytest.raises(ValueError, match="offset incorrect"):
        run(mt5, offset=0)


def test_exclusive_export(tmp_path):
    raw, replay, m = run(FakeMT5())
    folder = tmp_path/"capture"
    save_capture(folder, raw, replay, m)
    assert (folder/"ticks.csv").read_bytes() == replay
    assert (folder/"tick-manifest.json").is_file()
    with pytest.raises(FileExistsError):
        save_capture(folder, raw, replay, m)

def test_extended_lookback_requires_explicit_mode_and_is_bounded():
    old = NOW-3*86400
    with pytest.raises(ValueError, match="24 hours"):
        run(FakeMT5(), start_utc=old, end_utc=old+600)
    mt5 = FakeMT5()
    raw, replay, manifest = run(mt5, start_utc=old, end_utc=old+600,
                                extended_history=True)
    assert raw and replay
    assert manifest["schema"] == 2
    assert manifest["historical_acquisition_mode"] == "EXTENDED_RETROSPECTIVE"
    assert manifest["maximum_lookback_seconds"] == 7*86400
    assert manifest["historical_clock_policy"] == "CURRENT_OFFSET_HYPOTHESIS_NOT_HISTORICALLY_ATTESTED"
    assert manifest["chunks"][0]["received_at_utc"] == NOW
    assert not manifest["historical_offsets_verified"]
    assert not manifest["historical_receipt_times_verified"]
    assert not manifest["new_order_authorized"]
    assert mt5.calls[0][1] == old+OFFSET
    with pytest.raises(ValueError, match="7 days"):
        run(FakeMT5(), start_utc=NOW-7*86400-1,
            end_utc=NOW-7*86400+599, extended_history=True)
    with pytest.raises(ValueError, match="one hour"):
        run(FakeMT5(), start_utc=old, end_utc=old+3601, extended_history=True)
    with pytest.raises(ValueError, match="explicit boolean"):
        run(FakeMT5(), extended_history=1)


def test_extended_mode_preserves_permissions_and_freshness():
    old = NOW-3*86400
    mt5 = FakeMT5()
    mt5.account.trade_mode = 2
    with pytest.raises(ValueError, match="DEMO"):
        run(mt5, start_utc=old, end_utc=old+600, extended_history=True)
    mt5.account.trade_mode = 0
    mt5.terminal.tradeapi_disabled = False
    with pytest.raises(ValueError, match="Python API"):
        run(mt5, start_utc=old, end_utc=old+600, extended_history=True)
    mt5.terminal.tradeapi_disabled = True
    with pytest.raises(ValueError, match="offset incorrect"):
        run(mt5, start_utc=old, end_utc=old+600, extended_history=True, offset=0)
    assert not mt5.calls


def test_extended_cli_requires_stopped_collectors_before_mt5(monkeypatch, tmp_path, capsys):
    from scripts import agent_broker_ticks as ticks

    monkeypatch.setattr("sys.argv", ["ticks", "--server", "TEST-DEMO", "--login", "123",
                                    "--server-offset-seconds", str(OFFSET),
                                    "--start-utc", str(NOW-3*86400),
                                    "--end-utc", str(NOW-3*86400+600),
                                    "--output-dir", str(tmp_path/"new"), "--extended-history"])
    with pytest.raises(SystemExit) as exc:
        ticks.main()
    assert exc.value.code == 2
    assert "all collectors have stopped" in capsys.readouterr().err
    assert not (tmp_path/"new").exists()

def test_capture_rejects_clock_regression_between_chunks():
    mt5 = FakeMT5()
    times = iter([NOW, NOW, NOW+2, NOW+1, NOW+3])
    with pytest.raises(ValueError, match="host clock regressed between chunks"):
        run(mt5, clock=lambda: next(times))
    assert len(mt5.calls) == 2


@pytest.mark.parametrize("extended", [False, True])
def test_capture_rejects_terminal_build_change_even_on_mutable_info(extended):
    class ChangingBuild(FakeMT5):
        def copy_ticks_range(self, *args):
            rows = super().copy_ticks_range(*args)
            self.terminal.build += 1
            return rows

    mt5 = ChangingBuild()
    with pytest.raises(ValueError, match="terminal build changed"):
        run(mt5, extended_history=extended)
    assert len(mt5.calls) == 1
