"""Isolated native connector tests with synthetic worker and simulated faults."""
from functools import partial
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_timeframe_registry as tf
from scripts import agent_native_mtf_worker as connector
from scripts import agent_native_mtf_runtime as runtime
from tests.test_agent_native_mtf_capture import setup as terminal_setup
from tests.test_agent_native_mtf_runtime import setup as runtime_setup


def install_worker(monkeypatch, mt5):
    mt5.initializations = []
    mt5.shutdowns = 0

    def initialize(path, **options):
        mt5.initializations.append((path, options))
        return True

    def shutdown():
        mt5.shutdowns += 1

    mt5.initialize = initialize
    mt5.shutdown = shutdown

    def run(command, **options):
        assert command[1:4] == ["-m", "scripts.agent_native_mtf_worker", "--worker"]
        assert options["shell"] is False
        assert options["stdout"] == options["stderr"] == subprocess.DEVNULL
        assert 1 <= options["timeout"] <= connector.MAX_TIMEOUT_SECONDS
        connector.worker(Path(command[-1]), connector.decode(options["input"]), mt5,
                         clock=lambda: mt5.now, sleep=lambda _: None)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(connector.subprocess, "run", run)


def collect(tmp_path, mt5, pr, sha, cr, terminal):
    return connector.collect(tmp_path/"capture.json", pr, sha, cr,
                             terminal=terminal, expected_server="synthetic",
                             expected_login=123, server_offset_seconds=0,
                             clock_reference="BTCUSD", deadline_utc=mt5.now+30,
                             clock=lambda: mt5.now)


def test_worker_roundtrip_and_parent_publication(tmp_path, monkeypatch):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    receipt = collect(tmp_path, mt5, pr, sha, cr, terminal)
    assert receipt["artifact_sha256"] == tf.digest((tmp_path/"capture.json").read_bytes())
    assert len(mt5.calls) == 7 and mt5.shutdowns == 1
    assert mt5.initializations == [(str(terminal.resolve()), {"timeout": 10000})]
    assert not receipt["new_order_authorized"]


@pytest.mark.parametrize("failure", ["timeout", "nonzero", "missing"])
def test_rejected_worker_never_publishes(tmp_path, monkeypatch, failure):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()

    def run(command, **options):
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return SimpleNamespace(returncode=2 if failure == "nonzero" else 0)

    monkeypatch.setattr(connector.subprocess, "run", run)
    with pytest.raises(ValueError):
        collect(tmp_path, mt5, pr, sha, cr, terminal)
    assert not (tmp_path/"capture.json").exists()
    assert not mt5.calls


def test_runtime_uses_isolated_collector_and_blocks_uncertain_retry(tmp_path, monkeypatch):
    root, raw, sha, pr, cr, mt5, start = runtime_setup(tmp_path)
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    isolated = partial(connector.collect, terminal=terminal)

    def step():
        return runtime.step(root, raw, sha, pr, cr, None,
                            expected_server="synthetic", expected_login=123,
                            clock_reference="BTCUSD", clock=lambda: mt5.now,
                            sleep=lambda _: None, collector=isolated)

    mt5.now = start
    assert step()["status"] == "SLOT_RETAINED"
    assert len(mt5.calls) == 7

    def timeout(command, **options):
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(connector.subprocess, "run", timeout)
    mt5.now = start+60
    with pytest.raises(ValueError, match="isolated connector timeout"):
        step()
    assert (root/"slot-002.attempt.json").exists()
    assert not (root/"slot-002.receipt.json").exists()
    mt5.now = start+120
    with pytest.raises(ValueError, match="ambiguous interrupted slot"):
        step()
    assert len(mt5.calls) == 7


def test_catalog_operator_only():
    from scripts import agent_capability_contracts as contracts

    config = Path(connector.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_worker.py" in v["modules"]] == ["capture"]
    assert "capture" not in allowed


def test_consistent_but_wrong_worker_clock_reference_is_rejected(tmp_path, monkeypatch):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    original = connector.worker

    def other_reference(staging, request, mt5, **options):
        return original(staging, dict(request, reference="GOLD"), mt5, **options)

    install_worker(monkeypatch, mt5)
    monkeypatch.setattr(connector, "worker", other_reference)
    with pytest.raises(ValueError, match="clock reference mismatch"):
        collect(tmp_path, mt5, pr, sha, cr, terminal)
    assert len(mt5.calls) == 7
    assert mt5.shutdowns == 1
    assert not (tmp_path/"capture.json").exists()


@pytest.mark.parametrize("delta", [-1, 30])
def test_prepublication_clock_regression_or_expiration_rejected(tmp_path, monkeypatch, delta):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    times = iter([mt5.now, mt5.now, mt5.now+delta])
    with pytest.raises(ValueError, match="publication clock or deadline rejected"):
        connector.collect(tmp_path/"capture.json", pr, sha, cr,
                          terminal=terminal, expected_server="synthetic",
                          expected_login=123, server_offset_seconds=0,
                          clock_reference="BTCUSD", deadline_utc=mt5.now+30,
                          clock=lambda: next(times))
    assert len(mt5.calls) == 7
    assert mt5.shutdowns == 1
    assert not (tmp_path/"capture.json").exists()

def test_foreground_isolated_campaign_three_slots(tmp_path, monkeypatch):
    root, raw, sha, pr, cr, mt5, start = runtime_setup(tmp_path)
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    mt5.now = start-1
    waits = []

    def sleeper(seconds):
        waits.append(seconds)
        mt5.now += seconds

    result = runtime.run_foreground(root, raw, sha, pr, cr, None,
                                    expected_server="synthetic", expected_login=123,
                                    clock_reference="BTCUSD", clock=lambda: mt5.now,
                                    sleep=sleeper, collector=partial(connector.collect, terminal=terminal))
    assert result["status"] == "CAMPAIGN_ELAPSED"
    assert result["reconciliation"]["counts"]["COMPLETE_ARTIFACT"] == 3
    assert len(mt5.calls) == 21
    assert len(mt5.initializations) == mt5.shutdowns == 3
    assert waits == [1, 60, 60, 60]
    assert len(list(root.glob("slot-*.receipt.json"))) == 3
    assert not result["training_authorized"] and not result["new_order_authorized"]


def test_foreground_isolated_timeout_stops_campaign_without_retry(tmp_path, monkeypatch):
    root, raw, sha, pr, cr, mt5, start = runtime_setup(tmp_path)
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    original = connector.subprocess.run
    mt5.now = start
    waits = []
    launches = []

    def run(command, **options):
        launches.append(mt5.now)
        if len(launches) == 2:
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return original(command, **options)

    def sleeper(seconds):
        waits.append(seconds)
        mt5.now += seconds

    monkeypatch.setattr(connector.subprocess, "run", run)
    args = (root, raw, sha, pr, cr, None)
    options = dict(expected_server="synthetic", expected_login=123,
                   clock_reference="BTCUSD", clock=lambda: mt5.now, sleep=sleeper,
                   collector=partial(connector.collect, terminal=terminal))
    with pytest.raises(ValueError, match="isolated connector timeout"):
        runtime.run_foreground(*args, **options)
    assert launches == [start, start+60] and waits == [60]
    assert len(mt5.calls) == 7
    prior = {p.name: p.read_bytes() for p in root.glob("slot-001.*")}
    assert len(prior) == 3
    assert (root/"slot-002.attempt.json").is_file()
    assert not (root/"slot-002.artifact.json").exists()
    assert not (root/"slot-002.receipt.json").exists()
    assert not list(root.glob("slot-003.*"))
    mt5.now = start+120
    with pytest.raises(ValueError, match="ambiguous interrupted slot"):
        runtime.run_foreground(*args, **options)
    assert launches == [start, start+60]
    assert {p.name: p.read_bytes() for p in root.glob("slot-001.*")} == prior


@pytest.mark.parametrize("exit_code,expected", [
    (20,"WORKER_REQUEST"), (21,"WORKER_DEPENDENCY"), (22,"MT5_INITIALIZATION"),
    (23,"WORKER_SWEEP"), (24,"MT5_SHUTDOWN"), (25,"WORKER_RECEIPT"),
    (26,"WORKER_CLOCK"), (130,"WORKER_INTERRUPTED"), (99,"WORKER_UNKNOWN"),
])
def test_worker_exit_classification_never_publishes(tmp_path, monkeypatch, exit_code, expected):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    monkeypatch.setattr(connector.subprocess, "run",
                        lambda *a, **kw: SimpleNamespace(returncode=exit_code))
    with pytest.raises(connector.DiagnosticError) as caught:
        collect(tmp_path, mt5, pr, sha, cr, terminal)
    assert caught.value.code == expected
    assert not (tmp_path/"capture.json").exists()


def test_stage_redacts_exception_and_preserves_existing_classification():
    with pytest.raises(connector.DiagnosticError) as caught:
        with connector.stage("WORKER_REQUEST"):
            with connector.stage("MT5_INITIALIZATION"):
                raise RuntimeError("PRIVATE login=123 path=C:/secret")
    assert caught.value.code == "MT5_INITIALIZATION"
    assert "PRIVATE" not in str(caught.value)
    assert caught.value.__suppress_context__
    assert connector.failure_record("PRIVATE")["code"] == "WORKER_UNKNOWN"


@pytest.mark.parametrize("failure,expected", [
    ("initialize","MT5_INITIALIZATION"), ("sweep","WORKER_SWEEP"),
    ("shutdown","MT5_SHUTDOWN"),
])
def test_worker_stage_failure_no_receipt(tmp_path, monkeypatch, failure, expected):
    mt5, pr, sha, cr = terminal_setup()
    terminal = tmp_path/"terminal64.exe"
    terminal.touch()
    install_worker(monkeypatch, mt5)
    staging = tmp_path/"staging"
    staging.mkdir()
    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE")
    if failure == "initialize":
        mt5.initialize = fail
    elif failure == "sweep":
        monkeypatch.setattr(connector.capture, "capture_to_file", fail)
    else:
        mt5.shutdown = fail
    request = {"schema": 1, "profile_utf8": pr.decode(), "calendar_utf8": cr.decode(),
               "profile_sha256": sha, "terminal": str(terminal), "server": "synthetic",
               "login": 123, "offset": 0, "reference": "BTCUSD", "deadline_utc": mt5.now+30}
    with pytest.raises(connector.DiagnosticError) as caught:
        connector.worker(staging, request, mt5, clock=lambda: mt5.now, sleep=lambda _: None)
    assert caught.value.code == expected
    assert "PRIVATE" not in str(caught.value)
    assert not (staging/"receipt.json").exists()
    if failure == "sweep":
        assert mt5.shutdowns == 1
