"""Capture preservation regression tests; all archives are synthetic."""
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_capture_session as session
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    return j


def req(source=None,previous=None,schedule=None):
    return preserve.encoded({"schema":1,"source":source,"previous_checkpoint":previous,
                             "legacy_schedule":schedule})


def test_complete_handoff_and_continuity(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    prior = pin(journal)
    archive(journal,"b",payload(NOW+1800))
    before = journal.path.read_bytes()
    bundle = tmp_path/"bundle"
    result,sha = preserve.create(journal.path,bundle,req(previous=prior),NOW+1801)
    assert result["source"]==SOURCE
    assert result["source_resolution"]=="UNIQUE_VALID_ARCHIVED_SOURCE"
    assert result["continuity"]["status"]=="VERIFIED_PREFIX_EXTENSION"
    assert result["continuity"]["new_events_since_prior"]==1
    assert result["continuity"]["new_archived_events_since_prior"]==1
    assert result["summary"]["unique_decisions"]==2
    assert "UNOBSERVED_M15_DECISION_INTERVALS" in result["summary"]["review_flags"]
    assert set(p.name for p in bundle.iterdir())==set(preserve.FILES)
    assert preserve.verify(bundle,sha)==result
    assert journal.path.read_bytes()==before
    assert not result["automatic_resume_authorized"]
    archive(journal,"c",payload(NOW+2700))
    assert preserve.verify(bundle,sha)==result
    assert Journal(bundle/preserve.DB).history()[-1]["seq"]==3
    with pytest.raises(FileExistsError):
        preserve.create(journal.path,bundle,req(),NOW+2701)


def test_committed_wal_snapshot(journal,tmp_path):
    with closing(sqlite3.connect(journal.path)) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA wal_autocheckpoint=0")
        con.execute("BEGIN")
        assert con.execute("SELECT count(*) FROM events").fetchone()[0]==1
        archive(journal,"a",payload(NOW))
        assert Path(str(journal.path)+"-wal").stat().st_size>0
        bundle = tmp_path/"wal-bundle"
        result,sha = preserve.create(journal.path,bundle,req(),NOW+1)
        assert result["summary"]["journal_events"]==2
        assert preserve.verify(bundle,sha)==result
        assert con.execute("SELECT count(*) FROM events").fetchone()[0]==1


def test_wrong_checkpoint_no_publication(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    bundle = tmp_path/"bad"
    with pytest.raises(ValueError,match="checkpoint"):
        preserve.create(journal.path,bundle,req(previous={"seq":2,"event_hash":"0"*64}),NOW+1)
    assert not bundle.exists()


def test_ambiguous_source_requires_explicit_choice(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    archive(journal,"b",payload(NOW+900,server="OTHER"))
    with pytest.raises(ValueError,match="exactly one"):
        preserve.create(journal.path,tmp_path/"ambiguous",req(),NOW+901)
    result,_ = preserve.create(journal.path,tmp_path/"selected",req(SOURCE),NOW+901)
    assert result["summary"]["selected_archives"]==1
    with pytest.raises(ValueError,match="not present"):
        preserve.create(journal.path,tmp_path/"absent",req(dict(SOURCE,server="NONE")),NOW+901)


def test_conflicting_bars_preserved_for_review(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    bad = payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"]+=1
    bad["original_report"] = build_world(bad["perception"],NOW+900)
    bad["capture_manifest"]["bundle_sha256"] = bad["original_report"]["input_sha256"]
    archive(journal,"b",bad)
    bundle = tmp_path/"review"
    result,sha = preserve.create(journal.path,bundle,req(),NOW+901)
    assert result["status"]=="PRESERVED_REVIEW_REQUIRED"
    assert "CONFLICTING_CLOSED_BAR_VALUES" in result["summary"]["review_flags"]
    assert preserve.verify(bundle,sha)==result


def test_durable_session_source_and_missed_slot(tmp_path):
    path = tmp_path/"session.sqlite"
    session.initialize(path,CONFIG,now=NOW-10,start=NOW,slots=2,server="TEST",login=123,offset=0)
    session.step(path,123,Path("unused"),clock=lambda:NOW+121)
    result,sha = preserve.create(path,tmp_path/"session",req(),NOW+122)
    assert result["source_resolution"]=="DURABLE_SESSION_CONFIG"
    assert result["summary"]["schedule_mode"]=="DURABLE_SESSION"
    assert result["summary"]["unique_decisions"]==0
    assert preserve.verify(tmp_path/"session",sha)==result


def test_tampering_and_incomplete_bundle(journal,tmp_path):
    archive(journal,"a",payload(NOW))
    bundle = tmp_path/"bundle"
    _,sha = preserve.create(journal.path,bundle,req(),NOW+1)
    with pytest.raises(ValueError,match="manifest digest"):
        preserve.verify(bundle,"0"*64)
    file = bundle/preserve.AUDIT
    file.write_bytes(file.read_bytes()+b" ")
    with pytest.raises(ValueError,match="does not reproduce"):
        preserve.verify(bundle,sha)
    file.unlink()
    with pytest.raises(ValueError,match="incomplete"):
        preserve.verify(bundle,sha)


def test_cli_create_verify_and_legacy_schedule(journal,tmp_path,monkeypatch):
    archive(journal,"a",payload(NOW))
    raw = tmp_path/"request.json"
    raw.write_bytes(req(SOURCE,schedule={"start_at_utc":NOW,"slots":96}))
    bundle = tmp_path/"bundle"
    monkeypatch.setattr("sys.argv",["preserve","create","--source",str(journal.path),
                                   "--request",str(raw),"--destination",str(bundle)])
    preserve.main()
    sha = preserve.digest((bundle/preserve.MANIFEST).read_bytes())
    monkeypatch.setattr("sys.argv",["preserve","verify","--bundle",str(bundle),
                                   "--expected-manifest-sha256",sha])
    preserve.main()
    result = preserve.verify(bundle,sha)
    assert result["summary"]["schedule_mode"]=="OPERATOR_DECLARED_LEGACY_ASSOCIATION"
    assert not result["capture_completeness_verified"]
