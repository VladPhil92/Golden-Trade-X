"""QRL extraction tests using existing deterministic semantic fixtures."""
import json

import pytest

from scripts import agent_evidence_extraction as qrl
from scripts.agent_memory import Journal
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def db(tmp_path):
    j = Journal(tmp_path/"research.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def rows(raw):
    return [json.loads(line) for line in raw.splitlines()]


def test_separate_features_and_labels_with_causal_witness(db):
    for i in range(3):
        archive(db, str(i), payload(NOW+900*i))
    m, data = qrl.extract(db.path)
    f, labels = rows(data["features.jsonl"]), rows(data["labels.jsonl"])
    assert len(f) == len(labels) == 3
    assert f[0]["row_id"] == labels[0]["row_id"]
    assert set(qrl.LABELS).isdisjoint(f[0])
    assert labels[0]["status"] == "RESOLVED" and labels[0]["directional_hit"] is True
    assert labels[0]["outcome_event_hash"] == db.history()[-1]["event_hash"]
    assert labels[1]["status"] == "PENDING" and labels[1]["observed_direction"] is None
    assert f[0]["frames"]["H4"]["last_closed_at"] <= f[0]["as_of"]
    assert m["eligible_directional_labels"] == 1 and not m["training_authorized"]
    assert not m["profitability_verified"]


def test_prefix_reproduction_ignores_later_outcome(db, tmp_path):
    archive(db, "a", payload(NOW))
    before = db.history()
    cp = (before[-1]["seq"], before[-1]["event_hash"])
    folder = tmp_path/"dataset"
    m = qrl.create(db.path, folder, cp)
    archive(db, "b", payload(NOW+1800))
    assert qrl.verify(db.path, folder, cp) == m
    assert m["label_status_counts"] == {"PENDING": 1}
    assert qrl.extract(db.path)[0]["eligible_directional_labels"] == 1
    assert qrl.extract(db.path, cp)[0] == m


def test_later_conflict_not_mistaken_for_resolved_label(db):
    archive(db, "a", payload(NOW))
    archive(db, "b", payload(NOW+1800))
    archive(db, "c", payload(NOW+2700, change_target=True))
    m, data = qrl.extract(db.path)
    labels = rows(data["labels.jsonl"])[0]
    assert labels["status"] == "CONFLICTING_OUTCOME" and not labels["eligible_directional_label"]
    assert m["eligible_directional_labels"] == 0


def test_duplicates_rejected_archives_and_sources(db):
    archive(db, "a", payload(NOW))
    archive(db, "duplicate", payload(NOW+1))
    bad = payload(NOW+2)
    bad["capture_manifest"]["bundle_sha256"] = "0"*64
    archive(db, "bad", bad)
    archive(db, "other", payload(NOW+1800, server="OTHER"))
    m, data = qrl.extract(db.path)
    assert m["duplicate_opportunities"] == m["rejected_archives"] == 1
    assert m["unique_opportunities"] == 2 and m["eligible_directional_labels"] == 0
    assert {r["kind"] for r in rows(data["exclusions.jsonl"])} == {
        "DUPLICATE_OPPORTUNITY", "REJECTED_ARCHIVE"}


def test_late_archive_kept_but_not_eligible(db):
    archive(db, "late", payload(NOW), archived_at=NOW+1800)
    _, data = qrl.extract(db.path)
    assert not rows(data["features.jsonl"])[0]["prospectively_archived"]
    assert rows(data["labels.jsonl"])[0]["status"] == "ARCHIVED_TOO_LATE"


def test_no_overwrite_and_tampering(db, tmp_path):
    archive(db, "a", payload(NOW))
    before = db.history()
    folder = tmp_path/"dataset"
    m = qrl.create(db.path, folder)
    with pytest.raises(FileExistsError):
        qrl.create(db.path, folder)
    assert qrl.verify(db.path, folder) == m
    p = folder/"labels.jsonl"
    p.write_bytes(p.read_bytes()+b" ")
    with pytest.raises(ValueError, match="reproduction mismatch"):
        qrl.verify(db.path, folder)
    assert db.history() == before


def test_empty_dataset_not_zero_accuracy(db, tmp_path):
    folder = tmp_path/"empty"
    m = qrl.create(db.path, folder)
    assert m["unique_opportunities"] == 0
    assert m["label_status_counts"] == {}
    assert m["session_contract"] == "LEGACY_SCHEDULE_UNKNOWN"
    assert (folder/"features.jsonl").read_bytes() == b""
    assert qrl.verify(db.path, folder) == m


def test_wrong_checkpoint_and_row_budget(db, monkeypatch):
    archive(db, "a", payload(NOW))
    with pytest.raises(ValueError, match="checkpoint"):
        qrl.extract(db.path, (2, "0"*64))
    monkeypatch.setattr(qrl, "MAX_ROWS", 0)
    with pytest.raises(ValueError, match="row limit"):
        qrl.extract(db.path)
