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


def test_performance_pinned_and_resolved(journal, monkeypatch):
    from scripts.agent_performance_intelligence import report
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+900))
    archive(journal, "c", payload(NOW+1800))
    before = journal.history()
    original = Journal.history
    reads = []
    def count_reads(self, *args, **kwargs):
        reads.append(1)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Journal, "history", count_reads)
    r = report(journal.path, NOW+1800)
    assert reads == [1]
    m = r["directional"]["segments"][0]["overall"]
    assert m["resolved_nonflat"] == 1 and m["hits"] == 1
    assert m["confusion_matrix"]["true_down"] == 1
    assert m["balanced_accuracy"] is None
    assert m["same_resolved_windows_baselines"]["always_down_accuracy"] == 1.
    assert not m["meets_descriptive_sample_floor"]
    assert r["actual_account_pnl"] is None
    assert r["separate_cost_replay"]["status"] == "NOT_PROVIDED"
    assert r["journal_checkpoint"]["event_hash"] == before[-1]["event_hash"]
    assert original(journal) == before
    assert not r["new_order_authorized"]


def test_performance_conflict_excluded(journal):
    from scripts.agent_performance_intelligence import report
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+1800))
    archive(journal, "c", payload(NOW+2700, change_target=True))
    r = report(journal.path, NOW+2700)
    m = r["directional"]["segments"][0]["overall"]
    assert m["status_counts"]["CONFLICTING_OUTCOME"] == 1
    assert m["resolved_nonflat"] == 0 and m["accuracy"] is None


def metric_row(start, actual, predicted, server="TEST", regime="TREND_UP"):
    return {"server": server, "symbol": "BTCUSD", "offset": 0,
            "target_start": start, "target_end": start+900, "as_of": start-890,
            "archived_at": start-880, "outcome_available_at": start+910,
            "observed_direction": actual, "expected_direction": predicted,
            "directional_hit": actual == predicted, "status": "RESOLVED",
            "regimes": {"M15": regime, "H1": "TREND_DOWN", "H4": "TREND_DOWN"}}


def test_performance_confusion_and_common_baselines():
    from scripts.agent_performance_intelligence import metrics
    rows = [metric_row(1440900+i*900, a, p)
            for i, (a, p) in enumerate([(1, 1), (1, -1), (-1, 1), (-1, -1), (1, 1)])]
    r = metrics(rows)
    assert r["confusion_matrix"] == {"true_up": 2, "true_down": 1, "false_up": 1, "false_down": 1}
    assert r["accuracy"] == .6
    assert r["balanced_accuracy"] == pytest.approx((2/3+.5)/2)
    assert r["same_resolved_windows_baselines"]["advantage_vs_always_up"] == 0.
    assert not r["statistical_significance_verified"]


def test_performance_duplicate_targets_quarantined_across_regimes():
    from scripts.agent_performance_intelligence import summarize
    rows = [metric_row(1440900, 1, 1), metric_row(1440900, 1, -1, regime="TREND_DOWN"),
            metric_row(1440900, -1, -1, server="OTHER")]
    segments = summarize(rows)
    assert segments[0]["overall"]["hits"] == 1
    assert segments[1]["overall"]["duplicate_target_rows_excluded"] == 2
    assert segments[1]["overall"]["accuracy"] is None
    assert segments[1]["regime_groups"] == []


def test_performance_rejects_late_resolved():
    from scripts.agent_performance_intelligence import metrics
    row = metric_row(1440900, 1, 1)
    row["archived_at"] = row["target_start"]
    with pytest.raises(ValueError, match="directional evidence"):
        metrics([row])


def test_performance_empty_and_future(journal):
    from scripts.agent_performance_intelligence import report
    r = report(journal.path, NOW)
    assert r["directional"]["segments"] == []
    with pytest.raises(ValueError, match="timestamp"):
        report(journal.path, NOW-101)


def test_performance_replay_separate_and_explicit(monkeypatch):
    from scripts import agent_performance_intelligence as p
    with pytest.raises(ValueError, match="four bounded"):
        p.optional_replay((b"x",))
    def fake(*args):
        assert args == (b"a", b"b", b"c", b"d")
        return {"status": "EXPLORATORY_COST_SENSITIVITY_ONLY", "segments": [],
                "input_provenance": {}, "input_provenance_sha256": "a"*64,
                "scenario_inputs": {}, "limitations": []}
    monkeypatch.setattr(p, "resilience_report", fake)
    result = p.optional_replay((b"a", b"b", b"c", b"d"))
    assert not result["linked_to_journal_checkpoint"]
    assert result["actual_account_pnl"] is None
