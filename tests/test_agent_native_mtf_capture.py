"""Fake MT5 native adapter regressions; no external terminal access."""
from types import SimpleNamespace

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_capture as capture
from tests.test_agent_daily_session_calendar import fixture, inputs, START


class FakeMT5:
    ACCOUNT_TRADE_MODE_DEMO = 0

    def __init__(self, now):
        self.now = now
        self.calls = []
        self.account = SimpleNamespace(server="synthetic", login=123,
                                       trade_mode=self.ACCOUNT_TRADE_MODE_DEMO)
        self.terminal = SimpleNamespace(connected=True, tradeapi_disabled=True)
        self.missing = None
        self.bad = None
        self.switch = False
        for name, native in tf.NATIVE_FRAME_IDS.items():
            setattr(self, "TIMEFRAME_"+name, native)

    def account_info(self):
        return self.account

    def terminal_info(self):
        return self.terminal

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(time=self.now)

    def copy_rates_from_pos(self, symbol, native, position, count):
        self.calls.append((symbol, native, position, count))
        if self.switch:
            self.account.login = 124
        name = next(name for name, value in tf.NATIVE_FRAME_IDS.items() if value == native)
        if name == self.missing:
            return None
        seconds = tf.FRAMES[name].nominal_seconds
        start = START if name == "D1" else self.now//seconds*seconds-seconds
        row = {"time": start, "open": 100., "high": 102., "low": 99.,
               "close": 101., "tick_volume": 7, "spread": 2, "real_volume": 0}
        if name == self.bad:
            row["time"] = self.now//seconds*seconds
        return [row]


def setup():
    p, c = fixture()
    source = dict(p["source"], account_binding_sha256=capture.account_binding("synthetic", 123))
    p["source"] = source
    c["source"] = dict(source)
    raw, pr, sha = inputs(p, c)
    now = c["sessions"][0]["end_utc"]+1
    return FakeMT5(now), pr, sha, raw


def run(mt5, pr, sha, raw, **kw):
    options = {"expected_server": "synthetic", "expected_login": 123,
               "server_offset_seconds": 0, "clock_reference": "BTCUSD",
               "clock": lambda: mt5.now, "sleep": lambda _: None}
    options.update(kw)
    return capture.capture(mt5, pr, sha, raw, **options)


def test_seven_native_frames_exact_closed_position_and_no_authority():
    mt5, pr, sha, raw = setup()
    report = run(mt5, pr, sha, raw)
    assert report["status"] == "SEVEN_FRAME_PILOT_COMPLETE"
    assert [row["observation"]["timeframe"] for row in report["frames"]] == list(tf.FRAMES)
    assert mt5.calls == [("GOLD", i, 1, 1) for i in tf.NATIVE_FRAME_IDS.values()]
    daily = report["frames"][-1]
    assert daily["observation"]["end_utc"]-daily["observation"]["start_utc"] == 23*3600
    assert daily["boundary"]["calendar_membership_verified"]
    assert all(row["observation"]["received_at_utc"] == mt5.now for row in report["frames"])
    for flag in ("training_authorized", "acquisition_authorized", "new_order_authorized",
                 "source_authentication_verified", "historical_offsets_verified"):
        assert report[flag] is False
    assert report["report_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in report.items() if k != "report_sha256"}))


@pytest.mark.parametrize("mode,reason", [("missing", "NATIVE_CLOSED_BAR_UNAVAILABLE"),
                                        ("bad", "INVALID_NATIVE_CLOSED_BAR_OR_BOUNDARY")])
def test_partial_capture_preserves_other_frames(mode, reason):
    mt5, pr, sha, raw = setup()
    setattr(mt5, mode, "M1")
    r = run(mt5, pr, sha, raw)
    assert r["status"] == "PARTIAL_OR_STALE_PILOT"
    assert r["rejected"] == {"M1": reason}
    assert len(r["frames"]) == 6


@pytest.mark.parametrize("mode", ["account", "tradeapi", "real", "native", "calendar", "pin"])
def test_preflight_rejects_without_queries(mode):
    mt5, pr, sha, raw = setup()
    kw = {}
    if mode == "account":
        mt5.account.login = 124
    elif mode == "tradeapi":
        mt5.terminal.tradeapi_disabled = False
    elif mode == "real":
        mt5.account.trade_mode = 1
    elif mode == "native":
        mt5.TIMEFRAME_M5 = mt5.TIMEFRAME_M1
    elif mode == "calendar":
        raw += b" "
    else:
        kw["expected_login"] = 124
    with pytest.raises((ValueError, TypeError)):
        run(mt5, pr, sha, raw, **kw)
    assert not mt5.calls


def test_account_switch_aborts_whole_capture():
    mt5, pr, sha, raw = setup()
    mt5.switch = True
    with pytest.raises(ValueError, match="unexpected account login"):
        run(mt5, pr, sha, raw)
    assert len(mt5.calls) == 1


def test_registry_ownership():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    config = Path(capture.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items()
            if "scripts/agent_native_mtf_capture.py" in v["modules"]] == ["capture"]
    assert caps["capture"]["mode"] == "operator_only"
    assert "capture" not in allowed


def publish(tmp_path, mt5, pr, sha, raw, name="capture.json"):
    return capture.capture_to_file(
        tmp_path/name, mt5, pr, sha, raw,
        expected_server="synthetic", expected_login=123,
        server_offset_seconds=0, clock_reference="BTCUSD",
        clock=lambda: mt5.now, sleep=lambda _: None)


def test_exclusive_artifact_preserves_original_inputs_and_report(tmp_path):
    import json

    mt5, pr, sha, raw = setup()
    result = publish(tmp_path, mt5, pr, sha, raw)
    stored = (tmp_path/"capture.json").read_bytes()
    data = json.loads(stored)
    assert data["profile_utf8"].encode("utf-8") == pr
    assert data["calendar_utf8"].encode("utf-8") == raw
    assert data["profile_sha256"] == sha
    assert data["calendar_sha256"] == tf.digest(raw)
    assert data["artifact_payload_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in data.items() if k != "artifact_payload_sha256"}))
    assert result["artifact_sha256"] == tf.digest(stored)
    assert result["capture_sha256"] == data["capture"]["report_sha256"]
    assert result["artifact_bytes"] == len(stored)
    assert not data["training_authorized"] and not data["new_order_authorized"]
    assert len(mt5.calls) == 7
    with pytest.raises(FileExistsError):
        publish(tmp_path, mt5, pr, sha, raw)
    assert len(mt5.calls) == 7
    assert (tmp_path/"capture.json").read_bytes() == stored


def test_partial_artifact_is_retained_without_claiming_complete(tmp_path):
    import json

    mt5, pr, sha, raw = setup()
    mt5.missing = "M1"
    result = publish(tmp_path, mt5, pr, sha, raw)
    data = json.loads((tmp_path/"capture.json").read_bytes())
    assert result["status"] == "PARTIAL_OR_STALE_PILOT"
    assert data["capture"]["rejected"] == {"M1": "NATIVE_CLOSED_BAR_UNAVAILABLE"}
    assert len(data["capture"]["frames"]) == 6


def test_capture_failure_or_publication_budget_never_leaves_final_file(tmp_path, monkeypatch):
    mt5, pr, sha, raw = setup()
    mt5.switch = True
    with pytest.raises(ValueError, match="unexpected account login"):
        publish(tmp_path, mt5, pr, sha, raw)
    assert not list(tmp_path.iterdir())
    mt5, pr, sha, raw = setup()
    monkeypatch.setattr(capture, "MAX_ARTIFACT_BYTES", 1)
    with pytest.raises(ValueError, match="output budget"):
        publish(tmp_path, mt5, pr, sha, raw)
    assert not list(tmp_path.iterdir())

@pytest.mark.parametrize("malformed", [123, object(), {"unexpected": 1}])
def test_malformed_native_container_is_partial_not_success(malformed):
    mt5, pr, sha, raw = setup()
    original = mt5.copy_rates_from_pos

    def rates(symbol, native, position, count):
        result = original(symbol, native, position, count)
        return malformed if native == mt5.TIMEFRAME_M1 else result

    mt5.copy_rates_from_pos = rates
    report = run(mt5, pr, sha, raw)
    assert report["status"] == "PARTIAL_OR_STALE_PILOT"
    assert report["rejected"] == {"M1": "INVALID_NATIVE_CLOSED_BAR_OR_BOUNDARY"}
    assert len(report["frames"]) == 6
    assert not report["training_authorized"] and not report["new_order_authorized"]


def test_frame_that_ages_during_sweep_is_not_fresh_at_final_cutoff():
    mt5, pr, sha, raw = setup()
    original = mt5.copy_rates_from_pos

    def rates(symbol, native, position, count):
        if native == mt5.TIMEFRAME_M5:
            mt5.now += 60
        return original(symbol, native, position, count)

    mt5.copy_rates_from_pos = rates
    report = run(mt5, pr, sha, raw)
    first = report["frames"][0]
    assert first["observation"]["timeframe"] == "M1"
    assert first["observation"]["as_of_utc"] - first["observation"]["received_at_utc"] == 60
    assert first["boundary"]["nominal_stale"] is True
    assert first["fresh_relative_to_declared_geometry"] is False
    assert "M1" in report["stale_or_unknown_frames"]
    assert report["status"] == "PARTIAL_OR_STALE_PILOT"


def test_missing_output_parent_rejected_before_native_queries(tmp_path):
    mt5, pr, sha, raw = setup()
    with pytest.raises(FileNotFoundError, match="output directory"):
        publish(tmp_path, mt5, pr, sha, raw, name="missing/capture.json")
    assert not mt5.calls
    assert not list(tmp_path.iterdir())


def test_swapped_native_constants_rejected_before_queries():
    mt5, pr, sha, raw = setup()
    mt5.TIMEFRAME_M1, mt5.TIMEFRAME_M5 = mt5.TIMEFRAME_M5, mt5.TIMEFRAME_M1
    with pytest.raises(ValueError, match="native timeframe identifier mismatch"):
        run(mt5, pr, sha, raw)
    assert not mt5.calls


@pytest.mark.parametrize("missing", [None, "M1"])
def test_producer_verifier_ledger_roundtrip(tmp_path, missing):
    from scripts import agent_native_mtf_evidence as evidence
    from scripts import agent_native_mtf_ledger as ledger

    mt5, pr, sha, raw = setup()
    mt5.missing = missing
    receipt = publish(tmp_path, mt5, pr, sha, raw)
    artifact = (tmp_path/"capture.json").read_bytes()
    pin = receipt["artifact_sha256"]
    screen = evidence.verify(artifact, pin, sha, tf.digest(raw))
    assert screen["verified_frame_count"] == (6 if missing else 7)
    report = ledger.consolidate([(artifact, pin), (artifact, pin)], sha, tf.digest(raw), mt5.now)
    assert report["unique_origins"] == screen["verified_frame_count"]
    assert report["duplicate_artifact_count"] == 1
    assert not report["training_authorized"]
