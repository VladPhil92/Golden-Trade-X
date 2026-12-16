"""Isolated file fixtures for incremental resource evidence."""
import pytest

from scripts.cep04_resource_journal import ResourceJournal, digest, inspect_bytes

PIN = "a" * 64


def sample(i):
    return {"utc_ns": i, "cpu_percent": 12.5,
            "memory_bytes": 3 * 1024**3, "disk_bytes": 10 * 1024**3}


def test_complete(tmp_path):
    path = tmp_path / "journal"
    with ResourceJournal(path, PIN, 2) as journal:
        journal.append(sample(1))
        journal.append(sample(2))
        journal.seal()
    raw = path.read_bytes()
    report = inspect_bytes(raw, PIN, expected_transport_sha256=digest(raw))
    assert report["status"] == "SEALED_REVIEW_REQUIRED"
    assert report["sample_count"] == 2
    assert not report["acquisition_authorized"]


def test_interrupted_prefix(tmp_path):
    path = tmp_path / "journal"
    with pytest.raises(KeyboardInterrupt):
        with ResourceJournal(path, PIN, 3) as journal:
            journal.append(sample(1))
            raise KeyboardInterrupt
    raw = path.read_bytes()
    report = inspect_bytes(raw + b'{"kind":', PIN)
    assert report["sample_count"] == 1
    assert report["uncommitted_tail_bytes"] == 8
    assert report["status"] == "INCOMPLETE_REVIEW_REQUIRED"
    assert path.read_bytes() == raw


def test_no_overwrite(tmp_path):
    path = tmp_path / "journal"
    with ResourceJournal(path, PIN, 1):
        pass
    raw = path.read_bytes()
    with pytest.raises(FileExistsError):
        ResourceJournal(path, PIN, 1)
    assert path.read_bytes() == raw


def test_no_early_seal_or_regression(tmp_path):
    with ResourceJournal(tmp_path / "journal", PIN, 2) as journal:
        journal.append(sample(2))
        with pytest.raises(ValueError):
            journal.seal()
        with pytest.raises(ValueError):
            journal.append(sample(1))


def test_missing_metrics_are_preserved(tmp_path):
    path = tmp_path / "journal"
    with ResourceJournal(path, PIN, 1) as journal:
        journal.append(dict(sample(1), cpu_percent=None))
        journal.seal()
    assert inspect_bytes(path.read_bytes(), PIN)["samples"][0]["cpu_percent"] is None


@pytest.mark.parametrize("change", [
    {"cpu_percent": 101}, {"cpu_percent": float("nan")},
    {"memory_bytes": -1}, {"disk_bytes": True}, {"utc_ns": 0},
])
def test_bad_samples(tmp_path, change):
    with ResourceJournal(tmp_path / "journal", PIN, 1) as journal:
        with pytest.raises(ValueError):
            journal.append(dict(sample(1), **change))
        assert journal.count == 0


def test_tamper_and_pins(tmp_path):
    path = tmp_path / "journal"
    with ResourceJournal(path, PIN, 1) as journal:
        journal.append(sample(1))
        journal.seal()
    raw = path.read_bytes()
    for altered in (raw.replace(b"12.5", b"13.5"), raw + b"x"):
        with pytest.raises(ValueError):
            inspect_bytes(altered, PIN)
    with pytest.raises(ValueError):
        inspect_bytes(raw, "b" * 64)
    with pytest.raises(ValueError):
        inspect_bytes(raw, PIN, expected_transport_sha256="b" * 64)


def test_sync_failure_poisoned(tmp_path, monkeypatch):
    import scripts.cep04_resource_journal as module

    path = tmp_path / "journal"
    with ResourceJournal(path, PIN, 2) as journal:
        def fail(_fd):
            raise OSError("synthetic sync failure")

        monkeypatch.setattr(module.os, "fsync", fail)
        with pytest.raises(OSError):
            journal.append(sample(1))
        assert journal.count == 0
        with pytest.raises(ValueError):
            journal.append(sample(2))
    # Bytes might survive a failed fsync; inspection is not durability attestation.
    assert inspect_bytes(path.read_bytes(), PIN)["status"] == "INCOMPLETE_REVIEW_REQUIRED"
