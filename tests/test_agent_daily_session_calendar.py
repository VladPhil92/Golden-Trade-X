"""Retained daily membership tests; all sessions and source identities synthetic."""
import copy
from pathlib import Path

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as cal
from tests.test_agent_timeframe_registry import profile


DAY = 86400
START = 864000


def fixture():
    p = profile()
    # Shortened, 23-hour and 25-hour declared sessions separated by gaps.
    rows = [{"start_utc": START, "end_utc": START+23*3600},
            {"start_utc": START+3*DAY, "end_utc": START+3*DAY+25*3600},
            {"start_utc": START+6*DAY, "end_utc": START+6*DAY+12*3600}]
    c = {"schema": 1, "model": cal.MODEL, "source": copy.deepcopy(p["source"]),
         "declared_at_utc": START-100, "coverage_start_utc": START,
         "coverage_end_utc": START+8*DAY, "sessions": rows}
    return p, c


def inputs(p, c):
    raw = tf.encoded(c)
    p = dict(p, calendar_sha256=tf.digest(raw))
    profile_raw = tf.encoded(p)
    return raw, profile_raw, tf.digest(profile_raw)


def observation(p, c, i=0, as_of=None):
    row = c["sessions"][i]
    end = row["end_utc"]
    return dict(row, timeframe="D1", source=copy.deepcopy(p["source"]),
                received_at_utc=end+1, as_of_utc=end+2 if as_of is None else as_of,
                calendar_sha256=tf.digest(tf.encoded(c)))


def run(p, c, o):
    return cal.verify_daily_boundary(*inputs(p, c), o)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_variable_length_daily_membership(index):
    p, c = fixture()
    o = observation(p, c, index)
    r = run(p, c, o)
    assert r["calendar_membership_verified"]
    assert r["stale_relative_to_declared_calendar"] is False
    assert r["nominal_stale"] is None
    assert not r["calendar_authentication_verified"]
    assert not r["calendar_completeness_verified"]
    assert not r["historical_receipt_verified"]
    assert not r["source_authentication_verified"]
    assert not r["acquisition_authorized"] and not r["new_order_authorized"]
    assert r == run(p, c, o)
    assert r["report_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in r.items() if k != "report_sha256"}))


def test_gap_does_not_create_phantom_candle_and_staleness_is_schedule_relative():
    p, c = fixture()
    o = observation(p, c, as_of=START+2*DAY)
    assert run(p, c, o)["stale_relative_to_declared_calendar"] is False
    o["as_of_utc"] = c["sessions"][1]["end_utc"]
    assert run(p, c, o)["stale_relative_to_declared_calendar"] is True
    o["as_of_utc"] = c["coverage_end_utc"]
    r = run(p, c, o)
    assert r["stale_relative_to_declared_calendar"] is None
    assert r["latest_declared_closed_end_utc"] is None
    assert not r["calendar_coverage_contains_cutoff"]
    o.update(start_utc=START+DAY, end_utc=START+2*DAY,
             received_at_utc=START+2*DAY+1)
    with pytest.raises(ValueError, match="absent"):
        run(p, c, o)


@pytest.mark.parametrize("change", ["overlap", "duplicate", "reorder", "outside",
                                     "long", "empty", "schema", "unknown"])
def test_malformed_calendar_rejected_even_when_repinned(change):
    p, c = fixture()
    if change == "overlap":
        c["sessions"][1]["start_utc"] = START+1
    elif change == "duplicate":
        c["sessions"].insert(1, dict(c["sessions"][0]))
    elif change == "reorder":
        c["sessions"].reverse()
    elif change == "outside":
        c["sessions"][-1]["end_utc"] = c["coverage_end_utc"]+1
    elif change == "long":
        c["sessions"][0]["end_utc"] = START+49*3600
    elif change == "empty":
        c["sessions"] = []
    elif change == "schema":
        c["schema"] = True
    else:
        c["calendar_authentication_verified"] = True
    with pytest.raises(ValueError):
        cal.parse_calendar(*inputs(p, c))


def test_digest_identity_and_declaration_availability():
    p, c = fixture()
    raw, profile_raw, sha = inputs(p, c)
    with pytest.raises(ValueError, match="digest mismatch"):
        cal.parse_calendar(raw+b" ", profile_raw, sha)
    c["source"]["account_binding_sha256"] = "c"*64
    with pytest.raises(ValueError, match="source identity"):
        cal.parse_calendar(*inputs(p, c))
    p, c = fixture()
    c["declared_at_utc"] = c["sessions"][0]["end_utc"]+2
    with pytest.raises(ValueError, match="unavailable at receipt"):
        run(p, c, observation(p, c))


def test_no_future_receipt_or_fixed_grid_fallback():
    p, c = fixture()
    o = observation(p, c)
    o["as_of_utc"] = o["end_utc"]
    with pytest.raises(ValueError, match="not closed"):
        run(p, c, o)
    o = observation(p, c)
    o["end_utc"] = START+DAY
    o["received_at_utc"] = START+DAY+1
    o["as_of_utc"] = START+DAY+2
    with pytest.raises(ValueError, match="absent"):
        run(p, c, o)


def test_bounded_bytes_and_duplicate_keys(monkeypatch):
    p, c = fixture()
    raw = tf.encoded(c)[:-1]+b',"schema":1}'
    profile_raw = tf.encoded(dict(p, calendar_sha256=tf.digest(raw)))
    with pytest.raises(ValueError, match="duplicate"):
        cal.parse_calendar(raw, profile_raw, tf.digest(profile_raw))
    monkeypatch.setattr(cal, "MAX_CALENDAR_BYTES", 1)
    with pytest.raises(ValueError, match="byte budget"):
        cal.parse_calendar(*inputs(p, c))


def test_calendar_registered_only_under_operator_capture():
    from scripts import agent_capability_contracts as contracts

    config = Path(cal.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items()
            if "scripts/agent_daily_session_calendar.py" in v["modules"]] == ["capture"]
    assert caps["capture"]["mode"] == "operator_only"
    assert "capture" not in allowed
