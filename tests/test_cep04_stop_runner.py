"""Synthetic runner/journal checks everywhere; native process cases only on Windows."""
import hashlib
import subprocess
import sys
import time

import pytest

from scripts import cep04_stop_runner as r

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
        j.record("begin", {})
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


def test_journal_poisoned_after_failed_write(tmp_path):
    with r.StopJournal(tmp_path / "p.jsonl", PLAN) as j:
        j.stream.close()
        with pytest.raises(ValueError):
            j.record("begin", {})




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


# ---- native Windows: synthetic processes only, never MT5 ----
PARENT_SRC = r'''
import signal, subprocess, sys, time, pathlib
d = pathlib.Path(sys.argv[1]); plan = sys.argv[2]
worker = subprocess.Popen([sys.executable, "-c", WORKER])
(d / "worker.pid").write_text(str(worker.pid))
def stop(*_):
    worker.wait(timeout=3)
    sys.exit(130)
signal.signal(signal.SIGBREAK, stop)
(d / "marker.txt").write_text(plan)
(d / "ready").write_text("1")
while True:
    time.sleep(0.05)
'''.replace("WORKER", repr(
    "import signal,sys,time\nsignal.signal(signal.SIGBREAK, lambda *a: sys.exit(130))\n"
    "while True: time.sleep(0.05)"))


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows control path")
def test_native_ctrl_break_stops_synthetic_group(tmp_path):
    from scripts import cep04_windows_stop as w
    ev = tmp_path / "ev"
    ev.mkdir()
    (tmp_path / "parent.py").write_text(PARENT_SRC)
    proc = subprocess.Popen(
        [sys.executable, str(tmp_path / "parent.py"), str(ev), PLAN],
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        deadline = time.time() + 10
        while not (ev / "ready").exists() and time.time() < deadline:
            time.sleep(0.05)
        assert (ev / "ready").exists()
        backend = w.WindowsStopBackend(proc.pid, int((ev / "worker.pid").read_text()),
                                       ev / "marker.txt", ev)
        clock = time.monotonic_ns
        with r.StopJournal(tmp_path / "stop.jsonl", PLAN) as j:
            out = r.run(backend, j, PLAN, PARENT, WORKER, RECEIPTS, clock, time.sleep)
        backend.close()
        rep = r.inspect_bytes((tmp_path / "stop.jsonl").read_bytes(), PLAN)
        assert out == "STOPPED_REVIEW_REQUIRED", rep
        assert rep["delivery_recorded"] and proc.wait(timeout=5) == 130
    finally:
        if proc.poll() is None:
            proc.kill()  # test-owned synthetic process only
