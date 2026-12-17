"""Synthetic CEP-04R.4 stops: no terminal, no MT5, no real clock or sleep."""
import pytest

from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as rt
from scripts import cep04_resource_journal as j
from scripts.cep04r_resource_guard import NS
from tests.test_agent_native_mtf_operator import arguments

PIN = "a" * 64
START = 1000


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def outcome(now, complete=0):
    return {"status": "SLOT_RETAINED", "reconciliation": {
        "as_of_utc": now, "counts": {"COMPLETE_ARTIFACT": complete, "PARTIAL_ARTIFACT": 0}}}


def run(monkeypatch, clock, outcomes, **options):
    monkeypatch.setattr(rt.campaign, "parse_plan",
                        lambda *a: {"start_utc": START, "slot_count": 6})
    calls = iter(outcomes)

    def fake_step(*a, **kw):
        result = next(calls)
        clock.now = result["reconciliation"]["as_of_utc"]
        return result
    monkeypatch.setattr(rt, "step", fake_step)
    return rt.run_foreground(None, None, None, None, None, None, expected_server=None,
                             expected_login=None, clock_reference=None, clock=clock,
                             sleep=clock.sleep, **options)


def snapshot(*samples):
    raw, prev = j.line("header", 0, j.ZERO, {
        "schema": 1, "plan_sha256": PIN, "requested_samples": 90})
    for seq, (stamp, cpu) in enumerate(samples, 1):
        line, prev = j.line("sample", seq, prev, {
            "utc_ns": int(stamp * NS), "cpu_percent": cpu,
            "memory_bytes": 2**31, "disk_bytes": 6 * 2**30})
        raw += line
    return raw


def test_deadline_validation():
    for bad in (True, START, START - 1, START + 361, 1000.0, "1360"):
        with pytest.raises(ValueError):
            rt._stop_deadline(bad, START)
    rt._stop_deadline(None, START)
    rt._stop_deadline(START + 360, START)


def test_deadline_stops_before_a_step(monkeypatch):
    clock = Clock(START + 100)
    with pytest.raises(rt.DeadlineReached):
        run(monkeypatch, clock, [], stop_deadline_utc=START + 60)


def test_slot_ending_after_deadline_is_not_started(monkeypatch):
    clock = Clock(START + 70)
    with pytest.raises(rt.DeadlineReached):
        run(monkeypatch, clock, [], stop_deadline_utc=START + 90)


def test_deadline_seen_during_guarded_wait(monkeypatch):
    clock = Clock(START)
    with pytest.raises(rt.DeadlineReached):
        run(monkeypatch, clock, [outcome(START + 1)], stop_deadline_utc=START + 60)
    assert clock.now == START + 60


def test_guarded_wait_polls_in_short_intervals(monkeypatch):
    clock = Clock(START)
    polls = []
    sleeper = clock.sleep
    clock.sleep = lambda s: (polls.append(s), sleeper(s))
    with pytest.raises(rt.ObservationLimitReached):
        run(monkeypatch, clock, [outcome(START + 1, 1), outcome(START + 61, 2)],
            observation_limit=2, stop_deadline_utc=START + 120, stop_check=lambda: None)
    assert polls and max(polls) <= rt.STOP_POLL_SECONDS


def test_stop_check_failure_prevents_next_step(monkeypatch):
    clock = Clock(START)
    seen = []

    def check():
        seen.append(clock.now)
        if len(seen) >= 3:
            raise ValueError("alert")

    steps = []
    monkeypatch.setattr(rt.campaign, "parse_plan", lambda *a: {"start_utc": START, "slot_count": 6})
    monkeypatch.setattr(rt, "step", lambda *a, **k: steps.append(1) or outcome(START + 1))
    with pytest.raises(ValueError):
        rt.run_foreground(None, None, None, None, None, None, expected_server=None,
                          expected_login=None, clock_reference=None, clock=clock,
                          sleep=clock.sleep, stop_check=check)
    assert len(steps) == 1


def test_unguarded_wait_unchanged(monkeypatch):
    clock = Clock(START)
    calls = []
    clock.sleep = lambda s: calls.append(s)
    with pytest.raises(rt.ObservationLimitReached):
        run(monkeypatch, clock, [outcome(START + 1, 1), outcome(START + 61, 2)],
            observation_limit=2)
    assert calls == [59]


def test_snapshot_reader_drops_torn_tail_and_rejects_bad_files(tmp_path):
    path = tmp_path / "monitor.jsonl"
    good = snapshot((100, 20))
    path.write_bytes(good + b'{"kind":"sam')
    assert operator.read_monitor_snapshot(path) == good
    for content in (b"", b"no newline"):
        path.write_bytes(content)
        if content:
            assert operator.read_monitor_snapshot(path) == b""
        else:
            with pytest.raises(ValueError):
                operator.read_monitor_snapshot(path)
    with pytest.raises(ValueError):
        operator.read_monitor_snapshot(tmp_path / "missing")
    path.write_bytes(b"x" * (j.MAX_BYTES + 1))
    with pytest.raises(ValueError):
        operator.read_monitor_snapshot(path)


def stop_check(tmp_path, clock, raw):
    path = tmp_path / "monitor.jsonl"
    path.write_bytes(raw)

    class Args:
        monitor_journal = path
    return operator.build_stop_check(Args, PIN, clock), path


def test_resource_stop_latches_on_alert_and_stale_and_empty(tmp_path):
    clock = Clock(105)
    check, path = stop_check(tmp_path, clock, snapshot((100, 20), (104.5, 30)))
    check()
    path.write_bytes(snapshot((100, 20), (104.5, 30), (105, 87.5)))
    with pytest.raises(operator.worker.DiagnosticError) as error:
        check()
    assert error.value.code == "OPERATOR_RESOURCE_STOP"
    path.write_bytes(snapshot((100, 20), (104.5, 30), (105, 20)))
    with pytest.raises(operator.worker.DiagnosticError):
        check()  # latched
    clock = Clock(200)
    check, _ = stop_check(tmp_path, clock, snapshot((100, 20)))
    with pytest.raises(operator.worker.DiagnosticError):
        check()  # stale
    check, _ = stop_check(tmp_path, Clock(100), b"no newline")
    with pytest.raises(operator.worker.DiagnosticError):
        check()  # empty after torn-tail trim


def test_sample_after_integer_second_does_not_false_stop(tmp_path):
    clock = Clock(100.4)
    check, _ = stop_check(tmp_path, clock, snapshot((100.3, 20)))
    check()


def run_args(tmp_path, *extra):
    p, argv = arguments(tmp_path)
    return p, operator.parser().parse_args(argv + [
        "run", "--runtime", str(tmp_path / "rt"), "--terminal", "terminal64.exe",
        "--clock-reference", "BTCUSD", "--confirm-dedicated-demo", *extra])


@pytest.mark.parametrize("extra", [
    ("--max-observations", "2"), ("--stop-deadline-utc", "5"), ("--monitor-journal", "m"),
    ("--max-observations", "2", "--stop-deadline-utc", "5")])
def test_partial_r2_controls_rejected(tmp_path, extra):
    _, args = run_args(tmp_path, *extra)
    with pytest.raises(ValueError):
        operator.r2_guard_options(args, {}, PIN, time_zero)


def time_zero():
    return 0


def test_only_two_observations_accepted_by_parser(tmp_path):
    with pytest.raises(SystemExit):
        run_args(tmp_path, "--max-observations", "3")


def test_run_passes_all_three_controls(tmp_path, monkeypatch):
    p, args = run_args(tmp_path, "--max-observations", "2",
                       "--stop-deadline-utc", "1360", "--monitor-journal", str(tmp_path / "m"))
    _, _, _, _, profile = operator.inputs(args)
    monkeypatch.setattr(operator, "is_windows", lambda: True)
    monkeypatch.setattr(operator, "status", lambda *a: None)
    monkeypatch.setattr(operator.worker, "terminal_path", lambda path: path)
    monkeypatch.setattr(operator.capture, "account_binding",
                        lambda server, login: profile["source"]["account_binding_sha256"])
    monkeypatch.setattr(operator, "lease_directory", lambda: tmp_path)
    seen = {}
    monkeypatch.setattr(operator.runtime, "run_foreground",
                        lambda *a, **kw: seen.update(kw) or {"status": "SYNTHETIC_ONLY"})
    operator.execute(args, clock=lambda: p["start_utc"] - 30, prompt=lambda _: "123")
    assert seen["observation_limit"] == 2 and seen["stop_deadline_utc"] == 1360
    assert callable(seen["stop_check"])


def test_run_without_controls_is_unchanged(tmp_path, monkeypatch):
    p, args = run_args(tmp_path)
    assert operator.r2_guard_options(args, {}, PIN, time_zero) == {}


@pytest.mark.parametrize("error,code,exit_code", [
    (rt.ObservationLimitReached("x"), "OPERATOR_OBSERVATION_LIMIT", 3),
    (rt.DeadlineReached("x"), "OPERATOR_DEADLINE", 3),
    (operator.worker.DiagnosticError("OPERATOR_RESOURCE_STOP"), "OPERATOR_RESOURCE_STOP", 3),
    (ValueError("x"), "OPERATOR_REJECTED", 2)])
def test_main_maps_stops(monkeypatch, capsys, error, code, exit_code):
    def boom(args):
        raise error
    monkeypatch.setattr(operator, "execute", boom)
    assert operator.main(["--plan", "a", "--plan-sha256", PIN, "--profile", "b",
                          "--calendar", "c", "preflight"]) == exit_code
    assert code in capsys.readouterr().err
