"""Local health diagnostics, no MT5 or financial actions."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_system_health as health
from scripts import agent_capture_session as session
from scripts.agent_memory import Journal

START = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"session.sqlite"
    session.initialize(p, CONFIG, now=START-10, start=START, slots=2,
                       server="TEST", login=123, offset=0)
    return p


def host():
    return {"platform": "test", "cpu_used_percent": 10.,
            "memory": health.capacity(100, 70),
            "journal_volume": health.capacity(10*1024**3, 8*1024**3),
            "pid_status": "NOT_REQUESTED", "process_identity_verified": False}


def report(db, now):
    return health.assess(host(), health.inspect_journal(db, now), now)


@pytest.mark.parametrize("first,second,expected", [
    ((10, 100), (30, 200), 80.),
    ((10, 100), (10, 100), None),
    ((10, 100), (9, 200), None),
    ((10, 100), (111, 200), None),
])
def test_cpu_delta(first, second, expected):
    assert health.utilization(first, second) == expected


@pytest.mark.parametrize("total,available", [(0, 0), (10, 11), (True, 0), (10, -1)])
def test_invalid_capacity(total, available):
    with pytest.raises(ValueError):
        health.capacity(total, available)


def test_windows_probe_with_mock_counters(db, monkeypatch):
    counters = iter([(10, 100), (30, 200)])
    monkeypatch.setattr(health, "windows_cpu", lambda: next(counters))
    monkeypatch.setattr(health, "windows_memory", lambda: (100, 70))
    monkeypatch.setattr(health, "windows_pid", lambda pid: "PID_OBSERVED")
    monkeypatch.setattr(health.shutil, "disk_usage",
                        lambda p: SimpleNamespace(total=1000, free=900))
    pauses = []
    r = health.probe(db, 42, system="Windows", sleep=pauses.append)
    assert r["cpu_used_percent"] == 80. and pauses == [.25]
    assert r["memory"]["used_percent"] == 30.
    assert r["pid_status"] == "PID_OBSERVED"
    assert not r["process_identity_verified"]


def _windows_probe(db, monkeypatch, counters):
    monkeypatch.setattr(health, "windows_cpu", lambda: next(counters))
    monkeypatch.setattr(health, "windows_memory", lambda: (100, 70))
    monkeypatch.setattr(health.shutil, "disk_usage",
                        lambda p: SimpleNamespace(total=1000, free=900))
    pauses = []
    return health.probe(db, system="Windows", sleep=pauses.append), pauses


def test_stuck_cpu_counter_is_retried(db, monkeypatch):
    counters = iter([(10, 100), (10, 100), (30, 200)])
    r, pauses = _windows_probe(db, monkeypatch, counters)
    assert r["cpu_used_percent"] == 80. and pauses == [.25, .25]


def test_cpu_stays_unavailable_after_bounded_retries(db, monkeypatch):
    counters = iter([(10, 100)] * 4 + [(30, 200)])
    r, pauses = _windows_probe(db, monkeypatch, counters)
    assert r["cpu_used_percent"] is None and pauses == [.25] * health.CPU_SAMPLE_ATTEMPTS
    assert next(counters) == (30, 200)


def test_idle_counter_stuck_once_is_retried(db, monkeypatch):
    counters = iter([(10, 100), (10, 200), (30, 300)])
    r, pauses = _windows_probe(db, monkeypatch, counters)
    assert r["cpu_used_percent"] == 80. and pauses == [.25, .25]


def test_idle_counter_stuck_always_keeps_full_load_reading(db, monkeypatch):
    counters = iter([(10, 100), (10, 200), (10, 300), (10, 400), (50, 500)])
    r, pauses = _windows_probe(db, monkeypatch, counters)
    assert r["cpu_used_percent"] == 100. and pauses == [.25] * health.CPU_SAMPLE_ATTEMPTS
    assert next(counters) == (50, 500)


def test_real_full_load_still_reads_high_without_idle_stall(db, monkeypatch):
    counters = iter([(10, 100), (11, 200)])
    r, pauses = _windows_probe(db, monkeypatch, counters)
    assert r["cpu_used_percent"] == 99. and pauses == [.25]


def test_unavailable_metrics_not_zero(db, monkeypatch):
    def unavailable(*args):
        raise OSError("unavailable")
    monkeypatch.setattr(health, "linux_cpu", unavailable)
    monkeypatch.setattr(health, "linux_memory", unavailable)
    monkeypatch.setattr(health, "linux_pid", unavailable)
    monkeypatch.setattr(health.shutil, "disk_usage", unavailable)
    h = health.probe(db, 42, system="Linux", sleep=lambda _: None)
    assert h["cpu_used_percent"] is None and h["memory"] is None and h["journal_volume"] is None
    r = health.assess(h, health.inspect_journal(db, START), START)
    assert {"CPU_UNAVAILABLE", "MEMORY_UNAVAILABLE", "DISK_UNAVAILABLE",
            "PID_REQUIRES_REVIEW"} <= set(r["review_flags"])


def test_resource_thresholds_and_no_authorization(db):
    h = host()
    h.update(cpu_used_percent=90., memory=health.capacity(100, 10),
             journal_volume=health.capacity(1000, 500))
    r = health.assess(h, health.inspect_journal(db, START), START)
    assert {"HIGH_CPU_SAMPLE", "HIGH_MEMORY_USAGE", "LOW_DISK_HEADROOM"} <= set(r["review_flags"])
    assert not r["new_order_authorized"] and not r["automatic_recovery_authorized"]


def test_overdue_and_read_only(db):
    before = Journal(db).history()
    r = report(db, START+121)
    assert r["journal"]["session"]["next_slot_overdue"]
    assert "SLOT_OVERDUE" in r["review_flags"]
    assert r["journal"]["checkpoint"]["event_hash"] == before[-1]["event_hash"]
    assert Journal(db).history() == before


def test_completed_session_discloses_gaps_without_live_staleness(db):
    for _ in range(2):
        session.step(db, 123, Path("unused"), clock=lambda: START+2000)
    r = report(db, START+5000)
    assert r["journal"]["session"]["state"] == "COMPLETE"
    assert r["journal"]["session"]["recorded_coverage_percent"] == 0.
    assert "RECORDED_COVERAGE_GAPS" in r["review_flags"]
    assert "NO_VALID_OBSERVATION" not in r["review_flags"]


def test_legacy_journal_does_not_infer_schedule(tmp_path):
    p = tmp_path/"legacy.sqlite"
    Journal(p).initialize(CONFIG, START)
    r = report(p, START)
    assert r["journal"]["session"] is None
    assert r["journal"]["event_count"] == 1
    assert not r["live_connection_verified"]


def test_invalid_future_or_missing_journal_never_created(db, tmp_path):
    missing = tmp_path/"missing.sqlite"
    for path, now in ((missing, START), (db, START-11)):
        r = report(path, now)
        assert "JOURNAL_UNVERIFIED" in r["review_flags"]
        assert r["journal"]["checkpoint"] is None
    assert not missing.exists()


def test_hash_valid_invalid_session_is_unverified(db):
    Journal(db).transact("wrong-slot", "CYCLE", START, {},
                         lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
    assert health.inspect_journal(db, START)["verification"] == "UNVERIFIED"


def test_invalid_pid_rejected_before_sampling(db):
    for pid in (0, -1, True, 2**31):
        with pytest.raises(ValueError, match="PID"):
            health.probe(db, pid)


def admission(sample=None, **kw):
    options = dict(observed_at_utc=START, as_of_utc=START+5, task="RESEARCH",
                   acquisition_active=False, max_sample_age_seconds=10,
                   max_cpu_percent=80, min_memory_free_bytes=30,
                   min_disk_free_bytes=1024**3, requested_memory_bytes=40,
                   requested_disk_bytes=7*1024**3)
    options.update(kw)
    return health.resource_admission(host() if sample is None else sample, **options)


def test_resource_admission_exact_headroom_and_no_authority():
    result = admission()
    assert result["status"] == "RESOURCE_SCREEN_PASS"
    assert result["projected_memory_headroom_bytes"] == 30
    assert result["projected_disk_headroom_bytes"] == 1024**3
    assert not result["task_launch_authorized"]
    assert not result["resource_enforcement_active"]
    assert not result["training_authorized"]
    assert result == admission()


@pytest.mark.parametrize("task", ["ACQUISITION", "OFFLINE_AUDIT", "RESEARCH", "TRAINING"])
def test_resource_admission_defers_during_declared_acquisition(task):
    result = admission(task=task, acquisition_active=True)
    assert result["status"] == "DEFER_AND_REVIEW"
    assert "ACTIVE_ACQUISITION_REQUIRES_EXCLUSIVE_PRIORITY" in result["review_flags"]
    assert not result["process_exclusion_verified"]


def test_resource_admission_over_budget_and_expired():
    sample = host()
    sample["cpu_used_percent"] = 80
    result = admission(sample, as_of_utc=START+11, requested_memory_bytes=41,
                       requested_disk_bytes=7*1024**3+1)
    assert result["status"] == "DEFER_AND_REVIEW"
    assert set(result["review_flags"]) == {
        "CPU_CEILING_REACHED", "MEMORY_HEADROOM_INSUFFICIENT",
        "DISK_HEADROOM_INSUFFICIENT", "RESOURCE_SAMPLE_EXPIRED"}


def test_resource_admission_missing_metrics_not_zero():
    sample = host()
    sample.update(cpu_used_percent=None, memory=None, journal_volume=None)
    result = admission(sample)
    assert set(result["review_flags"]) == {"CPU_UNAVAILABLE", "MEMORY_UNAVAILABLE", "DISK_UNAVAILABLE"}
    assert result["projected_memory_headroom_bytes"] is None
    assert result["projected_disk_headroom_bytes"] is None


@pytest.mark.parametrize("policy", [
    {"as_of_utc": START-1}, {"max_sample_age_seconds": 301},
    {"max_cpu_percent": float("nan")}, {"max_cpu_percent": True},
    {"requested_memory_bytes": -1}, {"requested_disk_bytes": 2**63},
    {"acquisition_active": 1}, {"task": "ORDER"},
])
def test_resource_admission_rejects_invalid_policy(policy):
    with pytest.raises(ValueError):
        admission(**policy)


def test_resource_admission_rejects_inconsistent_counters():
    sample = host()
    sample["memory"]["used_percent"] = 0
    with pytest.raises(ValueError, match="inconsistent resource"):
        admission(sample)


def test_resource_admission_report_digest_and_input_immutability():
    import hashlib
    from copy import deepcopy

    sample = host()
    original = deepcopy(sample)
    result = admission(sample)
    digest = result.pop("report_sha256")
    assert digest == hashlib.sha256(json.dumps(
        result, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True).encode("utf-8")).hexdigest()
    assert sample == original


def trace_fixture(tmp_path, *, durations=(250000000, 250000000, 250000000),
                  hosts=None):
    now = [0]
    waits = []
    durations = iter(durations)
    observations = iter(hosts if hosts is not None else [host() for _ in range(3)])

    def read_host(_):
        now[0] += next(durations)
        return next(observations)

    def sleep(seconds):
        waits.append(seconds)
        now[0] += round(seconds*10**9)

    options = dict(samples=3, interval_seconds=1, read_host=read_host,
                   wall_ns=lambda: START*10**9+now[0],
                   monotonic_ns=lambda: now[0], sleep=sleep)
    return tmp_path/"unused.sqlite", options, waits


def test_resource_trace_preserves_actual_spacing_and_summary(tmp_path):
    anchor, options, waits = trace_fixture(tmp_path)
    result = health.resource_trace(anchor, **options)
    assert waits == [.75, .75]
    assert [x["start_elapsed_ns"] for x in result["samples"]] == [0, 10**9, 2*10**9]
    assert result["elapsed_ns"] == 2250000000
    assert result["summary"]["max_sampled_cpu_percent"] == 10
    assert result["summary"]["min_sampled_available_memory_bytes"] == 70
    assert not result["continuous_coverage_verified"]
    assert not result["collector_resource_usage_verified"]
    assert not result["training_authorized"]
    assert not anchor.exists()


def test_resource_trace_no_catchup_after_slow_probe(tmp_path):
    anchor, options, waits = trace_fixture(tmp_path, durations=(2500000000, 250000000, 250000000))
    result = health.resource_trace(anchor, **options)
    assert waits == [.75]
    assert [r["start_elapsed_ns"] for r in result["samples"]] == [0, 2500000000, 3500000000]
    assert result["max_start_spacing_ns"] == 2500000000


def test_resource_trace_missing_counters_not_imputed(tmp_path):
    missing = host()
    missing.update(cpu_used_percent=None, memory=None, journal_volume=None)
    anchor, options, _ = trace_fixture(tmp_path, hosts=[missing]*3)
    result = health.resource_trace(anchor, **options)
    assert result["summary"] == {
        "cpu_observations": 0, "memory_observations": 0, "disk_observations": 0,
        "max_sampled_cpu_percent": None, "min_sampled_available_memory_bytes": None,
        "min_sampled_available_disk_bytes": None}


@pytest.mark.parametrize("policy", [
    {"samples": True}, {"samples": 1}, {"samples": 361},
    {"interval_seconds": 0}, {"interval_seconds": 61},
])
def test_resource_trace_rejects_invalid_schedule(tmp_path, policy):
    anchor, options, _ = trace_fixture(tmp_path)
    options.update(policy)
    with pytest.raises(ValueError, match="invalid resource trace schedule"):
        health.resource_trace(anchor, **options)


def test_resource_trace_refuses_clock_regression(tmp_path):
    anchor, options, _ = trace_fixture(tmp_path)
    wall = iter([START*10**9, START*10**9-1])
    options["wall_ns"] = lambda: next(wall)
    with pytest.raises(ValueError, match="observation clock regressed"):
        health.resource_trace(anchor, **options)


def test_resource_trace_refuses_inconsistent_counters(tmp_path):
    bad = host()
    bad["memory"]["used_percent"] = 0
    anchor, options, _ = trace_fixture(tmp_path, hosts=[bad]*3)
    with pytest.raises(ValueError, match="inconsistent trace capacity"):
        health.resource_trace(anchor, **options)


def test_resource_trace_cli_never_reads_journal(tmp_path, monkeypatch):
    anchor, options, _ = trace_fixture(tmp_path)
    output = tmp_path/"trace.json"
    original = health.resource_trace
    monkeypatch.setattr(health, "resource_trace", lambda path, **_: original(path, **options))
    monkeypatch.setattr(health, "inspect_journal", lambda *_: pytest.fail("unexpected journal read"))
    monkeypatch.setattr("sys.argv", ["health", "--db", str(anchor), "--output",
                                    str(output), "--trace-samples", "3",
                                    "--trace-interval-seconds", "1"])
    health.main()
    assert json.loads(output.read_text())["model"] == health.TRACE_MODEL
    retained = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        health.main()
    assert exc.value.code == 2 and output.read_bytes() == retained


def retained_trace(report):
    import hashlib
    payload = {k: v for k, v in report.items() if k != "report_sha256"}
    report["report_sha256"] = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True).encode("utf-8")).hexdigest()
    raw = json.dumps(report, indent=2).encode("utf-8")
    return raw, hashlib.sha256(raw).hexdigest()


def test_offline_trace_verification_roundtrip(tmp_path):
    anchor, options, _ = trace_fixture(tmp_path)
    report = health.resource_trace(anchor, **options)
    raw, pin = retained_trace(report)
    result = health.verify_resource_trace(raw, pin)
    assert result["summary"] == report["summary"]
    assert result["all_metrics_observed"]
    assert result["mean_sampled_cpu_percent"] == 10
    assert result["mean_sampled_available_memory_bytes"] == 70
    assert result["source_sha256"] == pin
    assert not any(result[k] for k in health.TRACE_AUTHORITY_FLAGS)
    assert result == health.verify_resource_trace(raw, pin)


@pytest.mark.parametrize("defect", ["summary", "authority", "spacing", "clock",
                                   "sequence", "capacity", "missing_row", "platform"])
def test_trace_verifier_rejects_rehashed_invalid_reports(tmp_path, defect):
    anchor, options, _ = trace_fixture(tmp_path)
    report = health.resource_trace(anchor, **options)
    rows = report["samples"]
    if defect == "summary":
        report["summary"]["cpu_observations"] = 2
    elif defect == "authority":
        report["acquisition_authorized"] = True
    elif defect == "spacing":
        rows[1]["start_elapsed_ns"] -= 1
    elif defect == "clock":
        rows[1]["started_utc_ns"] = rows[0]["started_utc_ns"]
    elif defect == "sequence":
        rows[1]["sequence"] = True
    elif defect == "capacity":
        rows[1]["memory"]["used_percent"] = 0
    elif defect == "missing_row":
        rows.pop()
    elif defect == "platform":
        rows[1]["platform"] = "other"
    with pytest.raises(ValueError):
        health.verify_resource_trace(*retained_trace(report))


def test_trace_verifier_missing_metrics_remain_unknown(tmp_path):
    missing = host()
    missing.update(cpu_used_percent=None, memory=None, journal_volume=None)
    anchor, options, _ = trace_fixture(tmp_path, hosts=[missing]*3)
    result = health.verify_resource_trace(*retained_trace(health.resource_trace(anchor, **options)))
    assert not result["all_metrics_observed"]
    assert result["mean_sampled_cpu_percent"] is None
    assert result["mean_sampled_available_memory_bytes"] is None


def test_trace_verifier_byte_pin_and_internal_digest(tmp_path):
    import hashlib
    anchor, options, _ = trace_fixture(tmp_path)
    raw, pin = retained_trace(health.resource_trace(anchor, **options))
    with pytest.raises(ValueError, match="external digest"):
        health.verify_resource_trace(raw+b" ", pin)
    altered = json.loads(raw)
    altered["report_sha256"] = "0"*64
    bad = json.dumps(altered).encode()
    with pytest.raises(ValueError, match="internal digest"):
        health.verify_resource_trace(bad, hashlib.sha256(bad).hexdigest())


def test_trace_verifier_rejects_duplicate_keys(tmp_path):
    import hashlib
    raw = b'{"schema":1,"schema":1}'
    with pytest.raises(ValueError, match="duplicate"):
        health.verify_resource_trace(raw, hashlib.sha256(raw).hexdigest())


def test_trace_verify_cli_is_offline_and_preserves_input(tmp_path, monkeypatch, capsys):
    anchor, options, _ = trace_fixture(tmp_path)
    raw, pin = retained_trace(health.resource_trace(anchor, **options))
    path = tmp_path/"trace.json"
    path.write_bytes(raw)
    monkeypatch.setattr(health, "probe", lambda *_: pytest.fail("unexpected host probe"))
    monkeypatch.setattr(health, "inspect_journal", lambda *_: pytest.fail("unexpected journal read"))
    monkeypatch.setattr("sys.argv", ["health", "--verify-trace", str(path), "--trace-sha256", pin])
    health.main()
    assert json.loads(capsys.readouterr().out)["source_sha256"] == pin
    assert path.read_bytes() == raw
