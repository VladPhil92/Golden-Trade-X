"""Synthetic runner/journal checks everywhere; native process cases only on Windows."""
import contextlib
import hashlib
import json
import os
import subprocess
import sys
import time

import pytest

from scripts import cep04_stop_runner as r
from scripts.cep04_resource_journal import ZERO, line

def H(s):
    return hashlib.sha256(s.encode()).hexdigest()


PLAN, PARENT, WORKER = H("plan"), H("parent"), H("worker")
RECEIPTS = (H("r1"), H("r2"))


class Clock:
    def __init__(self):
        self.now = 1_000

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += int(seconds * 1e9)


class Fake:
    """Exits `after` polls after delivery; scenario flags bend the behaviour."""

    def __init__(self, after=2, deliver_ok=True, exit_code=130, early_exit=False,
                 never_exit=False, deliver_raises=False, stable=True):
        self.__dict__.update(locals())
        self.delivered = 0
        self.polls_after = 0

    def deliver(self):
        self.delivered += 1
        if self.deliver_raises:
            raise OSError("synthetic")
        return self.deliver_ok

    def snapshot(self):
        done = self.early_exit or (not self.never_exit and self.delivered
                                   and self.polls_after >= self.after)
        if self.delivered:
            self.polls_after += 1
        return {"marker_plan": PLAN, "parent_exited": bool(done), "workers_exited": bool(done),
                "inventory_stable": self.stable, "exit_code": self.exit_code if done else None}


def go(tmp_path, fake):
    clock, path = Clock(), tmp_path / "stop.jsonl"
    with r.StopJournal(path, PLAN) as j:
        out = r.run(fake, j, PLAN, PARENT, WORKER, RECEIPTS, clock, clock.sleep)
    return out, r.inspect_bytes(path.read_bytes(), PLAN), path


def test_controlled_stop_delivers_once(tmp_path):
    fake = Fake()
    out, rep, _ = go(tmp_path, fake)
    assert out == "STOPPED_REVIEW_REQUIRED" and fake.delivered == 1
    assert rep["delivery_recorded"] and not rep["delivery_unknown"]
    assert rep["final"] == {"phase": "STOPPED_REVIEW_REQUIRED"}
    assert not rep["new_order_authorized"]


@pytest.mark.parametrize("fake,reason", [
    (Fake(deliver_ok=False), "delivery_failed"),
    (Fake(deliver_raises=True), "delivery_error"),
])
def test_delivery_failure_defers_without_retry(tmp_path, fake, reason):
    out, rep, _ = go(tmp_path, fake)
    assert out == "DEFERRED" and fake.delivered == 1 and rep["final"]["reason"] == reason
    # An exception may follow a partial effect; only a clean False means "not sent".
    assert rep["delivery_unknown"] is (reason == "delivery_error")


def test_exit_before_request_defers(tmp_path):
    out, _, _ = go(tmp_path, Fake(early_exit=True))
    assert out == "DEFERRED"


def test_wrong_exit_code_unstable_inventory_and_timeout_defer(tmp_path):
    for name in "abc":
        (tmp_path / name).mkdir()
    assert go(tmp_path / "a", Fake(exit_code=0))[0] == "DEFERRED"
    assert go(tmp_path / "b", Fake(stable=False))[0] == "DEFERRED"
    assert go(tmp_path / "c", Fake(never_exit=True))[0] == "DEFERRED"


def test_crash_between_intent_and_delivery_is_visible(tmp_path):
    path = tmp_path / "j.jsonl"
    with r.StopJournal(path, PLAN) as j:
        j.record("begin", {"requested_ns": 1, "parent": PARENT, "worker_scope": WORKER,
                           "receipts": list(RECEIPTS)})
        j.record("intent", {})
    rep = r.inspect_bytes(path.read_bytes(), PLAN)
    assert rep["delivery_unknown"] and rep["status"] == "INCOMPLETE_REVIEW_REQUIRED"


def test_journal_rejects_tamper_duplicate_intent_and_reuse(tmp_path):
    _, _, path = go(tmp_path, Fake())
    raw = path.read_bytes()
    with pytest.raises(ValueError):
        r.inspect_bytes(raw.replace(b'"ok":true', b'"ok":fals'), PLAN)
    with pytest.raises(ValueError):
        r.inspect_bytes(raw, H("other plan"))
    with pytest.raises(FileExistsError):
        r.StopJournal(path, PLAN)
    p2 = tmp_path / "dup.jsonl"
    with r.StopJournal(p2, PLAN) as j:
        j.record("intent", {})
        j.record("intent", {})
    with pytest.raises(ValueError):
        r.inspect_bytes(p2.read_bytes(), PLAN)


def test_run_refuses_other_plan_and_used_journal(tmp_path):
    clock = Clock()
    with r.StopJournal(tmp_path / "a.jsonl", PLAN) as j:
        fake = Fake()
        with pytest.raises(ValueError):
            r.run(fake, j, H("plan B"), PARENT, WORKER, RECEIPTS, clock, clock.sleep)
        assert fake.delivered == 0 and j.count == 1
        j.record("begin", {})
        with pytest.raises(ValueError):
            r.run(fake, j, PLAN, PARENT, WORKER, RECEIPTS, clock, clock.sleep)
        assert fake.delivered == 0


def test_begin_persists_identities_and_receipts(tmp_path):
    _, rep, _ = go(tmp_path, Fake())
    assert rep["begin"]["parent"] == PARENT and rep["begin"]["worker_scope"] == WORKER
    assert rep["begin"]["receipts"] == list(RECEIPTS)


def chain(records, tail=b""):
    previous, out = ZERO, b""
    for seq, (kind, payload) in enumerate(records):
        raw, previous = line(kind, seq, previous, payload)
        out += raw
    return out + tail


HDR = ("header", {"schema": 1, "plan_sha256": PLAN})
BEGIN = ("begin", {"requested_ns": 1, "parent": PARENT, "worker_scope": WORKER,
                   "receipts": list(RECEIPTS)})
OBS = ("observation", {"phase": "DELIVERY_REQUESTED", "action": "REQUEST_STOP_ONCE",
                       "now_ns": 2, "parent_exited": False, "workers_exited": False,
                       "exit_code": None, "delivery_confirmed": False,
                       "marker_plan": PLAN, "inventory_stable": False})
EXIT_OBS = ("observation", {**OBS[1], "phase": "STOPPED_REVIEW_REQUIRED",
                            "action": "PRESERVE", "now_ns": 3, "parent_exited": True,
                            "workers_exited": True, "exit_code": 130,
                            "delivery_confirmed": True, "inventory_stable": True})
INTENT = ("intent", {})
DELIV = ("delivery", {"ok": True, "effect_unknown": False})
STOPPED = ("final", {"phase": "STOPPED_REVIEW_REQUIRED"})
DEFER = ("final", {"phase": "DEFERRED", "reason": "model_deferred"})


@pytest.mark.parametrize("records", [
    [HDR, BEGIN, DELIV, INTENT],                       # delivery before intent
    [HDR, BEGIN, STOPPED],                             # stopped with no intent/delivery
    [HDR, BEGIN, INTENT, STOPPED],                     # stopped without delivery
    [HDR, OBS],                                        # observation before begin
    [HDR, HDR, BEGIN],                                 # repeated header
    [HDR, BEGIN, BEGIN],                               # repeated begin
    [HDR, BEGIN, INTENT, DELIV, INTENT],               # duplicate intent
    [HDR, BEGIN, ("final", {"phase": "STOPPED_REVIEW_REQUIRED", "x": 1})],
    [HDR, BEGIN, ("final", {"phase": "WHATEVER", "reason": "x"})],
    [HDR, BEGIN, INTENT, ("delivery", {"ok": False, "effect_unknown": False}),
     ("final", {"phase": "DEFERRED", "reason": "model_deferred"})],  # incoherent terminal
    [HDR, BEGIN, ("begin", {})],
    [HDR, ("begin", {**BEGIN[1], "parent": "nothex"})],
    [HDR, BEGIN, STOPPED, OBS],                        # data after final
    [HDR, BEGIN, INTENT, DELIV, STOPPED, DEFER],
])
def test_inspect_rejects_hash_correct_but_ungrammatical_journals(records):
    with pytest.raises(ValueError):
        r.inspect_bytes(chain(records), PLAN)


def test_inspect_accepts_valid_and_classifies_tails_conservatively():
    ok = [HDR, BEGIN, OBS, INTENT, DELIV, EXIT_OBS, STOPPED]
    rep = r.inspect_bytes(chain(ok), PLAN)
    assert rep["status"] == "COMPLETE_REVIEW_REQUIRED" and not rep["delivery_unknown"]
    torn = r.inspect_bytes(chain(ok, b'{"kind":"fin'), PLAN)
    assert torn["status"] == "INCOMPLETE_REVIEW_REQUIRED" and torn["uncommitted_tail_bytes"] == 12
    cut = r.inspect_bytes(chain([HDR, BEGIN, INTENT], b'{"kind":"deliv'), PLAN)
    assert cut["delivery_unknown"] and cut["status"] == "INCOMPLETE_REVIEW_REQUIRED"
    dfr = r.inspect_bytes(chain([HDR, BEGIN, DEFER]), PLAN)
    assert dfr["status"] == "COMPLETE_REVIEW_REQUIRED" and not dfr["intent_recorded"]


@pytest.mark.parametrize("records", [
    [HDR, BEGIN, INTENT, DELIV, STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "exit_code": 0}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "marker_plan": None}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "inventory_stable": False}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "workers_exited": False}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "delivery_confirmed": False}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, ("observation", {**EXIT_OBS[1], "now_ns": 0}), STOPPED],
    [HDR, BEGIN, OBS, INTENT, DELIV, EXIT_OBS, EXIT_OBS, STOPPED],
    [HDR, ("begin", {**BEGIN[1], "receipts": [RECEIPTS[0]] * 2}),
     OBS, INTENT, DELIV, EXIT_OBS, STOPPED],
])
def test_hash_correct_claimed_stop_requires_model_replay(records):
    with pytest.raises(ValueError):
        r.inspect_bytes(chain(records), PLAN)


def test_injected_fsync_failure_poisons_and_blocks_further_writes(tmp_path, monkeypatch):
    j = r.StopJournal(tmp_path / "f.jsonl", PLAN)
    monkeypatch.setattr(r.os, "fsync", lambda fd: (_ for _ in ()).throw(OSError("fsync")))
    with pytest.raises(OSError):
        j.record("begin", BEGIN[1])
    monkeypatch.undo()
    with pytest.raises(ValueError):
        j.record("observation", OBS[1])
    j.close()


def test_injected_short_write_poisons(tmp_path):
    j = r.StopJournal(tmp_path / "s.jsonl", PLAN)
    real = j.stream

    class Short:
        closed = False

        def write(self, raw):
            return len(raw) - 1

        def fileno(self):
            return real.fileno()

    j.stream = Short()
    with pytest.raises(OSError):
        j.record("begin", BEGIN[1])
    with pytest.raises(ValueError):
        j.record("observation", OBS[1])
    real.close()


def test_cumulative_byte_budget_enforced_before_append(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "MAX_BYTES", 600)
    path = tmp_path / "b.jsonl"
    with r.StopJournal(path, PLAN) as j:
        with pytest.raises(ValueError):
            for _ in range(20):
                j.record("observation", OBS[1])
        assert j.bytes <= 600 and path.stat().st_size == j.bytes
        assert not j.poisoned




def test_wrong_plan_and_reused_journal_never_deliver(tmp_path):
    fake, clock = Fake(), Clock()
    with r.StopJournal(tmp_path / "bind.jsonl", H("other")) as j:
        with pytest.raises(ValueError, match="exact plan"):
            r.run(fake, j, PLAN, PARENT, WORKER, RECEIPTS, clock, clock.sleep)
        assert j.count == 1
    with r.StopJournal(tmp_path / "reuse.jsonl", PLAN) as j:
        j.record("begin", {})
        with pytest.raises(ValueError, match="fresh journal"):
            r.run(fake, j, PLAN, PARENT, WORKER, RECEIPTS, clock, clock.sleep)
    assert fake.delivered == 0


def test_writer_enforces_byte_budget_before_append(tmp_path, monkeypatch):
    path = tmp_path / "budget.jsonl"
    with r.StopJournal(path, PLAN) as j:
        original = path.read_bytes()
        monkeypatch.setattr(r, "MAX_BYTES", len(original))
        with pytest.raises(ValueError, match="byte budget"):
            j.record("begin", {})
        assert j.count == 1 and not j.poisoned
    assert path.read_bytes() == original


def test_fsync_failure_poisoned_no_delivery(tmp_path, monkeypatch):
    fake, clock = Fake(), Clock()
    with r.StopJournal(tmp_path / "fsync.jsonl", PLAN) as j:
        def fail(_fd):
            raise OSError("synthetic fsync failure")
        monkeypatch.setattr(r.os, "fsync", fail)
        with pytest.raises(OSError, match="fsync failure"):
            r.run(fake, j, PLAN, PARENT, WORKER, RECEIPTS, clock, clock.sleep)
        assert j.poisoned
        with pytest.raises(ValueError, match="unavailable"):
            j.record("intent", {})
    assert fake.delivered == 0


def test_failed_delivery_remains_uncertain_and_tail_incomplete(tmp_path):
    _, rep, path = go(tmp_path, Fake(deliver_raises=True))
    assert rep["delivery_recorded"] and rep["delivery_unknown"]
    report = r.inspect_bytes(path.read_bytes() + b"partial", PLAN)
    assert report["status"] == "INCOMPLETE_REVIEW_REQUIRED"
    assert report["delivery_unknown"]


def test_backend_inventory_is_read_after_exit_and_twice(tmp_path):
    """Logic check with injected handles; runs on any OS (module imports lazily-safe)."""
    from scripts import cep04_windows_stop as w

    class Handle:
        def __init__(self, on_exited=None):
            self.on_exited, self.done = on_exited, True

        def exited(self):
            if self.on_exited:
                self.on_exited()
            return self.done

        def exit_code(self):
            return 130

    b = object.__new__(w.WindowsStopBackend)
    (tmp_path / "marker.txt").write_text(PLAN)
    b.marker_path, b.evidence_dir = tmp_path / "marker.txt", tmp_path
    # Evidence written while the exit is being observed must not look stable.
    calls = {"n": 0}

    def write_late():
        calls["n"] += 1
        (tmp_path / f"late{calls['n']}.txt").write_text("x")

    b.parent, b.worker = Handle(write_late), Handle()
    snap = b.snapshot()
    assert snap["parent_exited"] and snap["workers_exited"] and snap["inventory_stable"]
    # A file changing between the two post-exit listings is unstable.
    original = b._inventory
    state = {"n": 0}

    def flapping():
        state["n"] += 1
        return (("f", str(state["n"])),)

    b._inventory = flapping
    assert b.snapshot()["inventory_stable"] is False
    b._inventory = original
    b.worker.done = False
    assert b.snapshot()["inventory_stable"] is False and b.snapshot()["exit_code"] == 130


def test_backend_marker_is_read_after_exits(tmp_path):
    from scripts import cep04_windows_stop as w

    marker = tmp_path / "m.txt"
    marker.write_text(PLAN)

    class Handle:
        def __init__(self, hook=None):
            self.hook = hook

        def exited(self):
            if self.hook:
                self.hook()
            return True

        def exit_code(self):
            return 130

    b = object.__new__(w.WindowsStopBackend)
    b.marker_path, b.evidence_dir = marker, tmp_path / "ev"
    (tmp_path / "ev").mkdir()
    b.parent = Handle(lambda: marker.write_text(H("other plan")))  # replaced during shutdown
    b.worker = Handle()
    snap = b.snapshot()
    assert snap["marker_plan"] == H("other plan")  # the persisted marker is the post-exit one


def test_backend_bounded_inventory_and_marker(tmp_path, monkeypatch):
    from scripts import cep04_windows_stop as w

    b = object.__new__(w.WindowsStopBackend)
    b.evidence_dir = tmp_path
    b.marker_path = tmp_path / "marker"
    b.marker_path.write_bytes(PLAN.encode("ascii") + b"\r\n")
    assert b._marker() == PLAN
    assert len(b._inventory()) == 1
    b.marker_path.write_bytes(PLAN.encode("ascii") + b"   ")
    with pytest.raises(ValueError):
        b._marker()
    b.marker_path.write_text(PLAN)
    (tmp_path / "too_large").write_bytes(b"x" * 100)
    monkeypatch.setattr(w, "MAX_FILE_BYTES", 80)
    with pytest.raises(ValueError, match="byte budget"):
        b._inventory()
    monkeypatch.setattr(w, "MAX_FILES", 1)
    with pytest.raises(ValueError, match="inventory budget"):
        b._inventory()


def test_bounded_read_rejects_changed_metadata(tmp_path, monkeypatch):
    from scripts import cep04_windows_stop as w

    path = tmp_path / "evidence"
    path.write_bytes(b"abc")
    actual = w._regular_snapshot
    calls = []

    def changed(info, limit):
        result = actual(info, limit)
        calls.append(result)
        if len(calls) == 3:
            return (*result[:-1], result[-1] + 1)
        return result

    monkeypatch.setattr(w, "_regular_snapshot", changed)
    with pytest.raises(ValueError, match="changed during read"):
        w._bounded_read(path, 8)


def test_snapshot_ignores_windows_ctime_jitter_only_on_windows(monkeypatch):
    import stat
    from types import SimpleNamespace
    from scripts import cep04_windows_stop as w

    def info(ctime):
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=3, st_dev=1, st_ino=2,
                               st_mtime_ns=5, st_ctime_ns=ctime)

    monkeypatch.setattr(w, "_COMPARE_CTIME", False)  # Windows behaviour
    assert w._regular_snapshot(info(10), 8) == w._regular_snapshot(info(11), 8)
    # Every other field still counts.
    other = info(10)
    other.st_mtime_ns = 6
    assert w._regular_snapshot(info(10), 8) != w._regular_snapshot(other, 8)
    monkeypatch.setattr(w, "_COMPARE_CTIME", True)  # POSIX behaviour
    assert w._regular_snapshot(info(10), 8) != w._regular_snapshot(info(11), 8)


def test_bounded_read_rejects_nonregular_entry(tmp_path):
    from scripts import cep04_windows_stop as w

    with pytest.raises(ValueError, match="unexpected evidence file"):
        w._bounded_read(tmp_path, 64)


def test_worker_cannot_be_replaced_after_attachment(monkeypatch):
    from scripts import cep04_windows_stop as w

    b = object.__new__(w.WindowsStopBackend)
    b.worker = object()
    b.parent = object()
    b._sent = False

    def unexpected_open(*args):
        pytest.fail("must not open a replacement worker handle")

    monkeypatch.setattr(w, "ProcessHandle", unexpected_open)
    with pytest.raises(RuntimeError, match="attachment unavailable"):
        b.attach_worker(123)


@pytest.mark.parametrize("parent_done,worker_done", [(True, False), (False, True), (True, True)])
def test_delivery_refuses_already_exited_process(parent_done, worker_done):
    from types import SimpleNamespace
    from scripts import cep04_windows_stop as w

    def unexpected_signal(*args):
        pytest.fail("must not signal after observed exit")

    b = object.__new__(w.WindowsStopBackend)
    b._sent = False
    b.parent = SimpleNamespace(exited=lambda: parent_done)
    b.worker = SimpleNamespace(exited=lambda: worker_done, pid=123)
    b.process = SimpleNamespace(pid=456)
    b._k = SimpleNamespace(GenerateConsoleCtrlEvent=unexpected_signal)
    with pytest.raises(RuntimeError, match="already exited"):
        b.deliver()
    assert b._sent is False


@pytest.mark.parametrize("created,parent_pid", [(9, 456), (11, 789)])
def test_synthetic_cleanup_refuses_unverified_discovered_child(monkeypatch, created, parent_pid):
    from types import SimpleNamespace
    from scripts import cep04_windows_stop as w

    events = []

    class Candidate:
        pid = 123

        def creation_time(self):
            return created

        def wait(self, milliseconds):
            return False

        def terminate(self):
            pytest.fail("must never terminate a process with unverified identity")

        def close(self):
            events.append("closed")

    b = object.__new__(w.WindowsStopBackend)
    b._terminable = True
    b.parent = SimpleNamespace(pid=456, creation_time=lambda: 10)
    b.worker = None
    monkeypatch.setattr(w, "_children_of", lambda pid: [123])
    monkeypatch.setattr(w, "ProcessHandle", lambda *args: Candidate())
    monkeypatch.setattr(w, "_parent_of", lambda pid: parent_pid)
    with pytest.raises(OSError, match="identity not verified"):
        b.cleanup_synthetic()
    assert events == ["closed"]


# ---- native Windows: synthetic processes only, never MT5 ----
# A venv python.exe is a launcher that spawns the real interpreter as a CHILD, which would
# break lineage checks; spawn the base interpreter directly.
PY = getattr(sys, "_base_executable", sys.executable)
WORKER_SRC = (
    "import signal,sys,time,pathlib\n"
    "signal.signal(signal.SIGBREAK, lambda *a: sys.exit(130))\n"
    "pathlib.Path(sys.argv[1]).write_text('1')\n"   # readiness AFTER the handler is installed
    "while True: time.sleep(0.05)\n")

PARENT_SRC = """
import signal, subprocess, sys, time, pathlib
d = pathlib.Path(sys.argv[1]); plan = sys.argv[2]
worker = subprocess.Popen([sys.executable, "-c", sys.argv[3], str(d / "worker.ready")])
(d / "worker.pid").write_text(str(worker.pid))
def stop(*_):
    worker.wait(timeout=3)
    sys.exit(130)
signal.signal(signal.SIGBREAK, stop)
while not (d / "worker.ready").exists():
    time.sleep(0.02)
(d / "marker.txt").write_text(plan)
(d / "ready").write_text("1")
while True:
    time.sleep(0.05)
"""


def _console_attached():
    import ctypes
    buf = (ctypes.c_uint32 * 4)()
    return ctypes.WinDLL("kernel32").GetConsoleProcessList(buf, 4) > 0


def _write_evidence(case, result, info):
    """Print (and optionally persist) per-case evidence: exact SHA, platform, hashes."""
    import platform
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                             timeout=10, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        sha = "unknown"
    journal = info.get("journal_path")
    transport = None
    if journal is not None and os.path.exists(journal):
        with open(journal, "rb") as fh:
            transport = hashlib.sha256(fh.read()).hexdigest()
    record = {"case": case, "result": result, "git_sha": sha, "python": sys.version,
              "platform": platform.platform(), "journal_transport_sha256": transport,
              **{k: v for k, v in info.items() if k != "journal_path"},
              "journal": str(journal) if journal else None}
    print("CEP04J_NATIVE_EVIDENCE " + json.dumps(record, sort_keys=True, default=str))
    target = os.environ.get("GTX_CEP04J_EVIDENCE_DIR")
    if target:
        with open(os.path.join(target, f"{case}.json"), "x", encoding="ascii") as fh:
            json.dump(record, fh, sort_keys=True, default=str)


@contextlib.contextmanager
def native_case(case):
    """Every outcome, including failures before any process exists, is recorded."""
    info = {"stage": "start"}
    try:
        yield info
    except BaseException as exc:
        info["failure"] = f"{type(exc).__name__}: {exc}"[:300]
        _write_evidence(case, "FAIL", info)
        raise
    else:
        _write_evidence(case, "PASS", info)


def _cleanup(backend, info):
    """Retained handles, bounded waits; nothing is released before exit is confirmed.

    A cleanup failure is recorded in the evidence. It never replaces an exception
    already in flight (the original result is kept); with none in flight it fails the case.
    """
    in_flight = sys.exc_info()[0] is not None
    try:
        info["cleanup"] = backend.cleanup_synthetic()
    except Exception as exc:  # noqa: BLE001 - recorded, see docstring
        info["cleanup_error"] = f"{type(exc).__name__}: {exc}"[:300]
        if not in_flight:
            raise
    finally:
        backend.close()


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows control path")
def test_native_ctrl_break_stops_synthetic_group(tmp_path):
    from scripts import cep04_windows_stop as w
    with native_case("ctrl_break_stops_group") as info:
        # No console means the gate stays DEFERRED: fail loudly, never skip into a false PASS.
        info["console_attached"] = _console_attached()
        assert info["console_attached"], "no console attached; native stop gate remains DEFERRED"
        ev = tmp_path / "ev"
        ev.mkdir()
        (tmp_path / "parent.py").write_text(PARENT_SRC)
        argv = [PY, str(tmp_path / "parent.py"), str(ev), PLAN, WORKER_SRC]
        info["stage"] = "spawn"
        backend = w.WindowsStopBackend(argv, ev / "marker.txt", ev, synthetic_cleanup=True)
        info["journal_path"] = tmp_path / "stop.jsonl"
        try:
            info["stage"] = "readiness"
            deadline = time.time() + 15
            while not (ev / "ready").exists() and time.time() < deadline:
                time.sleep(0.05)
            assert (ev / "ready").exists(), "synthetic readiness not reached"
            backend.attach_worker(int((ev / "worker.pid").read_text()))
            info["stage"] = "run"
            with r.StopJournal(info["journal_path"], PLAN) as j:
                out = r.run(backend, j, PLAN, PARENT, WORKER, RECEIPTS, time.monotonic_ns, time.sleep)
            rep = r.inspect_bytes(info["journal_path"].read_bytes(), PLAN)
            assert out == "STOPPED_REVIEW_REQUIRED", rep
            assert rep["delivery_recorded"] and backend.process.wait(timeout=5) == 130
            assert backend.worker.wait(5000) and backend.worker.exit_code() == 130
            info["stage"] = "verified"
        finally:
            _cleanup(backend, info)
        assert info["cleanup"]["parent"]["forced"] is False
        assert info["cleanup"]["worker"]["forced"] is False
        assert info["cleanup"]["unattached_children"] == []


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows control path")
def test_native_cleans_unattached_worker_when_readiness_fails(tmp_path):
    from scripts import cep04_windows_stop as w
    with native_case("unattached_worker_cleanup") as info:
        ev = tmp_path / "ev"
        ev.mkdir()
        # Parent starts a worker but never reports readiness; the worker is never attached.
        src = ("import subprocess,sys,time\n"
               "subprocess.Popen([sys.executable,'-c','import time\\nwhile True: time.sleep(0.05)'])\n"
               "time.sleep(60)\n")
        (tmp_path / "p.py").write_text(src)
        backend = w.WindowsStopBackend([PY, str(tmp_path / "p.py")],
                                       ev / "m", ev, synthetic_cleanup=True)
        try:
            time.sleep(2)  # let the unattached child exist
        finally:
            _cleanup(backend, info)
        assert len(info["cleanup"]["unattached_children"]) == 1
        assert info["cleanup"]["unattached_children"][0]["forced"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows control path")
def test_native_rejects_foreign_worker_and_bad_arguments(tmp_path):
    with native_case("rejects_foreign_worker") as info:
        _foreign_worker_case(tmp_path, info)


def _foreign_worker_case(tmp_path, info):
    from scripts import cep04_windows_stop as w
    with pytest.raises(ValueError):
        w.WindowsStopBackend("not a list", tmp_path / "m", tmp_path)
    with pytest.raises(ValueError):
        w.WindowsStopBackend([PY], tmp_path / "m", tmp_path / "missing")
    backend = w.WindowsStopBackend(
        [PY, "-c", "import time; time.sleep(30)"], tmp_path / "m", tmp_path,
        synthetic_cleanup=True)
    try:
        with pytest.raises(ValueError):
            backend.attach_worker(backend.process.pid)       # parent itself
        with pytest.raises((ValueError, OSError)):
            backend.attach_worker(os.getpid())               # not its child
        with pytest.raises(RuntimeError):
            backend.deliver()                                # no worker attached
    finally:
        _cleanup(backend, info)
        backend.process.wait(timeout=10)
    assert info["cleanup"]["parent"]["forced"] is True and info["cleanup"]["worker"] is None


def test_cleanup_failure_is_recorded_without_masking_original_error():
    class Broken:
        closed = False

        def cleanup_synthetic(self):
            raise OSError("worker still alive after cleanup")

        def close(self):
            self.closed = True

    info, backend = {}, Broken()
    with pytest.raises(AssertionError, match="original"):
        try:
            raise AssertionError("original failure")
        finally:
            _cleanup(backend, info)
    assert info["cleanup_error"].startswith("OSError") and backend.closed
    info = {}
    with pytest.raises(OSError):  # no original error: the cleanup failure fails the case
        _cleanup(Broken(), info)
