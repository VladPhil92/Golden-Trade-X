"""Isolated contract regressions; no MT5, scheduler or market evidence."""
import copy
import json

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_perception as legacy


def profile(name="SEVEN_FRAME_RESEARCH"):
    return {"schema": 1, "model": tf.MODEL, "profile": name,
            "source": {"server": "synthetic", "symbol": "GOLD",
                       "account_binding_sha256": "a"*64,
                       "clock_id": "UTC_UNIX_SECONDS"},
            "frames": [{"timeframe": k, "nominal_seconds": tf.FRAMES[k].nominal_seconds,
                        "boundary_kind": tf.FRAMES[k].boundary_kind,
                        "phase_seconds": None if k == "D1" else 0,
                        "initial_horizon_bars": 4} for k in tf.PROFILES[name]],
            "observation_interval_seconds": 60 if name == "SEVEN_FRAME_RESEARCH" else 900,
            "calendar_sha256": "b"*64 if name == "SEVEN_FRAME_RESEARCH" else None}


def parse(p):
    raw = tf.encoded(p)
    return tf.parse_profile(raw, tf.digest(raw))


def check(p, observation):
    raw = tf.encoded(p)
    return tf.validate_closed_boundary(raw, tf.digest(raw), observation)


def observation(p, name, *, duration=None, phase=0):
    seconds = tf.FRAMES[name].nominal_seconds
    start = 864000+phase
    end = start+(seconds if duration is None else duration)
    return {"timeframe": name, "source": copy.deepcopy(p["source"]),
            "start_utc": start, "end_utc": end, "received_at_utc": end+1,
            "as_of_utc": end+2,
            "calendar_sha256": p["calendar_sha256"] if name == "D1" else None}


def test_registry_immutable_and_legacy_unchanged():
    assert tuple(tf.FRAMES) == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    assert {k: tf.FRAMES[k].nominal_seconds for k in tf.PROFILES["LEGACY_THREE_FRAME"]} == legacy.TIMEFRAMES
    assert parse(profile("LEGACY_THREE_FRAME"))["frames"][0]["timeframe"] == "M15"
    assert parse(profile())["observation_interval_seconds"] == 60
    with pytest.raises(TypeError):
        tf.FRAMES["M2"] = tf.Frame(120, "FIXED_INTRADAY")
    with pytest.raises(ValueError, match="unsupported timeframe"):
        tf.frame("m1")


@pytest.mark.parametrize("name", tf.PROFILES["SEVEN_FRAME_RESEARCH"])
def test_all_frame_boundaries(name):
    p = profile()
    o = observation(p, name)
    result = check(p, o)
    assert result["timeframe"] == name
    assert result["nominal_stale"] is (None if name == "D1" else False)
    assert not result["calendar_membership_verified"]
    assert not result["acquisition_authorized"] and not result["new_order_authorized"]
    assert check(p, o) == result


@pytest.mark.parametrize("duration", [23*3600, 25*3600, 12*3600])
def test_daily_declared_session_does_not_infer_fixed_day(duration):
    p = profile()
    o = observation(p, "D1", duration=duration, phase=3600)
    assert check(p, o)["nominal_stale"] is None
    o["calendar_sha256"] = "c"*64
    with pytest.raises(ValueError, match="calendar mismatch"):
        check(p, o)


def test_nonzero_intraday_grid_and_stale():
    p = profile()
    row = next(r for r in p["frames"] if r["timeframe"] == "H4")
    row["phase_seconds"] = 7200
    o = observation(p, "H4", phase=7200)
    assert check(p, o)["nominal_stale"] is False
    o["as_of_utc"] = o["end_utc"]+14400
    assert check(p, o)["nominal_stale"] is True
    o["start_utc"] += 1
    with pytest.raises(ValueError, match="phase mismatch"):
        check(p, o)


@pytest.mark.parametrize("field,value", [
    ("schema", True), ("profile", "unrecognized"),
    ("observation_interval_seconds", 900), ("calendar_sha256", "0"*64),
    ("frames", []), ("frames", None),
])
def test_profile_rejects_invalid_fields(field, value):
    p = profile()
    p[field] = value
    with pytest.raises(ValueError):
        parse(p)


def test_duplicate_reordered_or_changed_frames_rejected():
    for change in ("duplicate", "reorder", "duration", "daily_phase", "horizon"):
        p = profile()
        rows = p["frames"]
        if change == "duplicate":
            rows[1] = copy.deepcopy(rows[0])
        elif change == "reorder":
            rows[0], rows[1] = rows[1], rows[0]
        elif change == "duration":
            rows[0]["nominal_seconds"] = 900
        elif change == "daily_phase":
            rows[-1]["phase_seconds"] = 0
        else:
            rows[0]["initial_horizon_bars"] = 8
        with pytest.raises(ValueError):
            parse(p)


def test_profile_hash_and_duplicate_json():
    raw = tf.encoded(profile())
    with pytest.raises(ValueError, match="digest mismatch"):
        tf.parse_profile(raw+b" ", tf.digest(raw))
    raw = raw[:-1]+b',"schema":1}'
    with pytest.raises(ValueError, match="duplicate profile"):
        tf.parse_profile(raw, tf.digest(raw))
    assert json.loads(tf.encoded(profile())) == profile()


@pytest.mark.parametrize("field", ["received_at_utc", "as_of_utc", "end_utc"])
def test_future_or_open_bar_rejected(field):
    p = profile()
    o = observation(p, "M1")
    o[field] = o["start_utc"]
    with pytest.raises(ValueError, match="not closed"):
        check(p, o)


def test_wrong_source_unknown_frame_and_legacy_profile_isolation():
    p = profile("LEGACY_THREE_FRAME")
    with pytest.raises(ValueError, match="not selected"):
        check(p, observation(p, "M1"))
    o = observation(p, "M15")
    o["source"]["account_binding_sha256"] = "c"*64
    with pytest.raises(ValueError, match="source identity"):
        check(p, o)
    o = observation(p, "M15")
    o["timeframe"] = "M2"
    with pytest.raises(ValueError, match="unsupported timeframe"):
        check(p, o)


def test_timeframe_contract_catalogued_without_runtime_permission():
    from pathlib import Path
    from scripts import agent_capability_contracts as contracts

    root = Path(tf.__file__).resolve().parents[1]
    config = root / "config" / "intelligence"
    caps = contracts.registry((config / "capabilities.json").read_bytes())
    allowed = contracts.permissions((config / "permissions.json").read_bytes(), caps)
    owners = [key for key, value in caps.items()
              if "scripts/agent_timeframe_registry.py" in value["modules"]]
    assert owners == ["capture"]
    assert caps["capture"]["mode"] == "operator_only"
    assert "capture" not in allowed

def daily_fixture(durations=(23*3600, 25*3600)):
    p = profile()
    start = 864000
    rows = []
    for duration in durations:
        rows.append({"start_utc": start, "end_utc": start+duration})
        start += duration+2*86400  # explicit gap; no inferred daily candles
    calendar = {"schema": 1, "model": tf.CALENDAR_MODEL,
                "source": copy.deepcopy(p["source"]), "intervals": rows}
    return p, calendar


def retained_check(p, calendar, index=0, as_of=None):
    raw = tf.encoded(calendar)
    p["calendar_sha256"] = tf.digest(raw)
    profile_raw = tf.encoded(p)
    row = calendar["intervals"][index]
    o = {"timeframe": "D1", "source": copy.deepcopy(p["source"]), **row,
         "received_at_utc": row["end_utc"],
         "as_of_utc": row["end_utc"] if as_of is None else as_of,
         "calendar_sha256": p["calendar_sha256"]}
    return tf.validate_retained_daily_boundary(profile_raw, tf.digest(profile_raw), raw, o)


@pytest.mark.parametrize("duration", [12*3600, 23*3600, 25*3600])
def test_retained_variable_daily_membership(duration):
    p, calendar = daily_fixture((duration, 86400))
    result = retained_check(p, calendar)
    assert result["calendar_membership_verified"]
    assert result["end_utc"]-result["start_utc"] == duration
    assert result["later_declared_closes_at_cutoff"] == 0
    assert result["nominal_stale"] is None
    assert not result["calendar_authenticity_verified"]
    assert not result["calendar_completeness_verified"]
    assert not result["source_authentication_verified"]
    assert not result["acquisition_authorized"] and not result["new_order_authorized"]


def test_gap_and_later_declared_close_do_not_invent_bars():
    p, calendar = daily_fixture()
    end = calendar["intervals"][0]["end_utc"]
    last = calendar["intervals"][1]["end_utc"]
    assert retained_check(p, calendar, as_of=end+86400)["later_declared_closes_at_cutoff"] == 0
    result = retained_check(p, calendar, as_of=last)
    assert result["later_declared_closes_at_cutoff"] == 1
    assert not result["after_last_declared_close"]
    assert retained_check(p, calendar, as_of=last+1)["after_last_declared_close"]


@pytest.mark.parametrize("mutation", ["overlap", "duplicate", "reverse", "bool", "source", "oversize"])
def test_retained_calendar_rejects_invalid_inventory(mutation, monkeypatch):
    p, calendar = daily_fixture()
    rows = calendar["intervals"]
    if mutation == "overlap":
        rows[1]["start_utc"] = rows[0]["end_utc"]-1
    elif mutation == "duplicate":
        rows[1] = copy.deepcopy(rows[0])
    elif mutation == "reverse":
        rows.reverse()
    elif mutation == "bool":
        rows[1]["start_utc"] = True
    elif mutation == "source":
        calendar["source"]["account_binding_sha256"] = "c"*64
    else:
        monkeypatch.setattr(tf, "MAX_DAILY_INTERVALS", 1)
    with pytest.raises(ValueError):
        retained_check(p, calendar)


def test_calendar_pin_and_exact_membership_are_required():
    p, calendar = daily_fixture()
    raw = tf.encoded(calendar)
    p["calendar_sha256"] = tf.digest(raw)
    profile_raw = tf.encoded(p)
    pin = tf.digest(profile_raw)
    o = observation(p, "D1", duration=23*3600)
    with pytest.raises(ValueError, match="calendar digest"):
        tf.validate_retained_daily_boundary(profile_raw, pin, raw+b" ", o)
    o["start_utc"] += 1
    with pytest.raises(ValueError, match="absent from retained"):
        tf.validate_retained_daily_boundary(profile_raw, pin, raw, o)


def test_calendar_legacy_and_duplicate_json_rejected():
    p, calendar = daily_fixture()
    raw = tf.encoded(calendar)
    legacy_raw = tf.encoded(profile("LEGACY_THREE_FRAME"))
    with pytest.raises(ValueError, match="seven-frame"):
        tf.parse_daily_calendar(legacy_raw, tf.digest(legacy_raw), raw)
    raw = raw[:-1]+b',"schema":1}'
    p["calendar_sha256"] = tf.digest(raw)
    profile_raw = tf.encoded(p)
    with pytest.raises(ValueError, match="duplicate profile"):
        tf.parse_daily_calendar(profile_raw, tf.digest(profile_raw), raw)
