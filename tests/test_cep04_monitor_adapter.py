"""Synthetic-clock and temporary-file tests; never sample the real host."""
import pytest

from scripts import agent_system_health as health
from scripts import cep04_resource_journal as storage
from scripts.cep04_monitor_adapter import ResourceReviewRequired, collect_candidate

PIN = "a" * 64
GIB = 2**30


def host(cpu=20, ram=3 * GIB, disk=10 * GIB):
    return {
        "platform": "synthetic",
        "cpu_used_percent": cpu,
        "memory": None if ram is None else health.capacity(8 * GIB, ram),
        "journal_volume": health.capacity(20 * GIB, disk),
    }


def fixture(tmp_path, hosts):
    now = [0]
    inputs = iter(hosts)
    acknowledgements = []
    path = tmp_path / "journal.jsonl"

    def read(_):
        now[0] += 250_000_000
        return next(inputs)

    def sleep(seconds):
        now[0] += round(seconds * 10**9)

    def acknowledge(seq, checksum, ok):
        report = storage.inspect_bytes(path.read_bytes(), PIN)
        assert report["sample_count"] == seq
        assert report["last_record_sha256"] == checksum
        acknowledgements.append((seq, ok))

    options = dict(samples=3, read_host=read,
                   wall_ns=lambda: 1_800_000_000 * 10**9 + now[0],
                   monotonic_ns=lambda: now[0], sleep=sleep, acknowledge=acknowledge)
    return path, options, acknowledgements


def run(tmp_path, path, options):
    return collect_candidate(tmp_path / "unused.sqlite", path, PIN, **options)


def test_complete_trace_matches_journal(tmp_path):
    path, options, acks = fixture(tmp_path, [host()] * 3)
    result = run(tmp_path, path, options)
    journal = storage.inspect_bytes(path.read_bytes(), PIN)
    assert journal["status"] == "SEALED_REVIEW_REQUIRED"
    assert journal["last_record_sha256"] == result["journal_seal_sha256"]
    assert acks == [(1, True), (2, True), (3, True)]
    assert result["trace"]["interval_seconds"] == 5
    assert not result["acquisition_authorized"]


def test_interrupt_during_sleep_preserves_prefix(tmp_path):
    path, options, acks = fixture(tmp_path, [host()] * 3)

    def interrupt(_):
        raise KeyboardInterrupt

    options["sleep"] = interrupt
    with pytest.raises(KeyboardInterrupt):
        run(tmp_path, path, options)
    assert acks == [(1, True)]
    result = storage.inspect_bytes(path.read_bytes(), PIN)
    assert result["sample_count"] == 1
    assert result["status"] == "INCOMPLETE_REVIEW_REQUIRED"


@pytest.mark.parametrize("bad", [
    host(cpu=91), host(ram=GIB), host(disk=4 * GIB),
    host(cpu=None), host(ram=None),
])
def test_alert_is_retained_before_failure(tmp_path, bad):
    path, options, acks = fixture(tmp_path, [host(), bad, host()])
    with pytest.raises(ResourceReviewRequired):
        run(tmp_path, path, options)
    assert acks == [(1, True), (2, False)]
    result = storage.inspect_bytes(path.read_bytes(), PIN)
    assert result["sample_count"] == 2
    assert result["status"] == "INCOMPLETE_REVIEW_REQUIRED"


def test_write_failure_never_acknowledged(tmp_path, monkeypatch):
    path, options, acks = fixture(tmp_path, [host()] * 3)
    original = storage.os.fsync
    calls = [0]

    def sync(fd):
        calls[0] += 1
        if calls[0] == 2:
            raise OSError("injected fsync failure")
        original(fd)

    monkeypatch.setattr(storage.os, "fsync", sync)
    with pytest.raises(OSError):
        run(tmp_path, path, options)
    assert acks == []
    assert storage.inspect_bytes(path.read_bytes(), PIN)["status"] == "INCOMPLETE_REVIEW_REQUIRED"


def test_ack_failure_leaves_no_seal(tmp_path):
    path, options, _ = fixture(tmp_path, [host()] * 3)

    def fail(*_):
        raise RuntimeError("ack failed")

    options["acknowledge"] = fail
    with pytest.raises(RuntimeError):
        run(tmp_path, path, options)
    assert storage.inspect_bytes(path.read_bytes(), PIN)["sample_count"] == 1


def test_final_validation_failure_leaves_no_seal(tmp_path, monkeypatch):
    path, options, acks = fixture(tmp_path, [host()] * 3)

    def fail(*_):
        raise ValueError("invalid canonical report")

    monkeypatch.setattr(health, "verify_resource_trace", fail)
    with pytest.raises(ValueError):
        run(tmp_path, path, options)
    assert len(acks) == 3
    assert storage.inspect_bytes(path.read_bytes(), PIN)["status"] == "INCOMPLETE_REVIEW_REQUIRED"


def test_existing_destination_not_reused(tmp_path):
    path, options, _ = fixture(tmp_path, [host()] * 3)
    path.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        run(tmp_path, path, options)
    assert path.read_bytes() == b"original"
