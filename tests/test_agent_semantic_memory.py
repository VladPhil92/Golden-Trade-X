"""Semantic evaluation uses only later, separately archived closed-bar outcomes."""
import copy

import pytest

from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES
from scripts.agent_runtime import stop
from scripts.agent_semantic_memory import evidence_report

NOW = 1440010


def payload(now, server="TEST-DEMO", change_target=False):
    series = []
    for tf, seconds in TIMEFRAMES.items():
        end = now // seconds * seconds
        bars = []
        for i in range(32):
            start = end - (32-i)*seconds
            close = 10000-start/900*.4
            o = close+.2
            if change_target and tf == "M15" and start == 1440900:
                o = close-.2
            bars.append({"start": start, "end": start+seconds, "received_at": now,
                         "open": o, "high": max(o, close)+.1, "low": min(o, close)-.1,
                         "close": close, "tick_volume": 100})
        series.append({"symbol": "BTCUSD", "timeframe": tf, "source": "MT5:"+server, "bars": bars})
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}
    report = build_world(bundle, now)
    check = {"reference": "BTCUSD", "raw_tick_time": now-1, "host_utc": now,
             "corrected_tick_utc": now-1, "corrected_tick_age_seconds": 1}
    manifest = {"source": "MT5", "server": server, "server_offset_seconds": 0,
                "captured_at": now, "status": "COMPLETE_DESCRIPTIVE_CAPTURE",
                "capture_errors": [], "missing_or_rejected_series": [],
                "new_order_authorized": False, "clock_check_before": check,
                "clock_check_after": check, "bundle_sha256": report["input_sha256"]}
    return {"capture_manifest": manifest, "perception": bundle, "original_report": report}


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def archive(j, event_id, data, archived_at=None):
    def evaluate(config, previous):
        return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "MARKET_OBSERVATION_ARCHIVED",
                "new_order_authorized": False, "resource_acquisition_authorized": False,
                "world_model": data["original_report"]}
    return j.transact(event_id, "CYCLE", archived_at or data["original_report"]["as_of"], data, evaluate)


def test_later_full_bar_only_and_read_only(journal):
    archive(journal, "a", payload(NOW))
    first = evidence_report(journal)
    assert first["outcomes"][0]["status"] == "PENDING"
    assert first["outcomes"][0]["target_start"] == 1440900
    assert first["outcomes"][0]["target_end"] == 1441800
    archive(journal, "b", payload(NOW+900))
    assert evidence_report(journal)["outcomes"][0]["status"] == "PENDING"
    archive(journal, "c", payload(NOW+1800))
    report = evidence_report(journal)
    row = report["outcomes"][0]
    assert row["hypothesis"] == "CONTINUATION_DOWN"
    assert row["status"] == "RESOLVED" and row["directional_hit"] is True
    assert row["outcome_event_id"] == "c"
    assert row["outcome_available_at"] == NOW+1800
    assert not report["calibration_verified"] and not report["profitability_verified"]
    assert report["groups"][0]["resolved_nonflat"] == 1
    assert len(journal.history()) == 4


def test_duplicate_and_source_isolation(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "duplicate", payload(NOW+1))
    archive(journal, "other", payload(NOW+1800, server="OTHER"))
    report = evidence_report(journal)
    assert report["duplicates_excluded"] == 1
    assert report["outcomes"][0]["status"] == "PENDING"


def test_late_archival_is_not_prospective(journal):
    archive(journal, "late", payload(NOW), archived_at=NOW+1800)
    archive(journal, "later", payload(NOW+1801))
    assert evidence_report(journal)["outcomes"][0]["status"] == "ARCHIVED_TOO_LATE"


def test_conflicting_outcome_not_counted(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+1800))
    archive(journal, "c", payload(NOW+2700, change_target=True))
    report = evidence_report(journal)
    assert report["outcomes"][0]["status"] == "CONFLICTING_OUTCOME"
    assert report["groups"][0]["resolved_nonflat"] == 0


def test_tampered_archive_rejected(journal):
    bad = copy.deepcopy(payload(NOW))
    bad["capture_manifest"]["clock_check_after"]["corrected_tick_age_seconds"] = 12
    archive(journal, "bad", bad)
    report = evidence_report(journal)
    assert report["unique_observations"] == 0
    assert "clock evidence" in report["rejected_archives"][0]["reason"]


def test_shutdown_read_only_history(journal):
    archive(journal, "a", payload(NOW))
    stop(journal, "stop", NOW+1)
    report = evidence_report(journal)
    assert report["current_state"] == "SHUTDOWN"
    assert report["unique_observations"] == 1
    assert not report["new_order_authorized"]
    assert len(journal.history()) == 3
