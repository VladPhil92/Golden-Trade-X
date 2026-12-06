"""Verified backup regression tests, no actual account or trading."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_session as session
from scripts import agent_risk_reservation as risk
from scripts import agent_execution_state as execution
from scripts.agent_memory import Journal

NOW = 1440010
CONFIG = json.loads((Path(__file__).resolve().parents[1] /
                     "config/research/agent_runtime.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"source.sqlite"
    Journal(p).initialize(CONFIG, NOW)
    return p


def test_roundtrip_preserves_original_and_checkpoint(db, tmp_path):
    before = db.read_bytes()
    cp = Journal(db).history()[-1]
    expected = (cp["seq"], cp["event_hash"])
    bundle, recovered = tmp_path/"backup", tmp_path/"recovered"
    m = backup.create(db, bundle, NOW+1, expected)
    assert backup.verify(bundle, expected) == m
    assert backup.restore(bundle, recovered, expected) == m
    assert Journal(recovered/backup.DB_NAME).history() == Journal(db).history()
    assert db.read_bytes() == before
    assert not m["new_order_authorized"] and not m["automatic_restore_authorized"]


def test_committed_wal_is_included(db, tmp_path):
    with closing(sqlite3.connect(db)) as con:
        assert con.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        con.execute("PRAGMA wal_autocheckpoint=0")
        # Pin a genuine read transaction before the separate writer commits.
        # Merely opening a connection need not keep WAL frames on disk.
        con.execute("BEGIN")
        assert con.execute("SELECT count(*) FROM events").fetchone()[0] == 1
        Journal(db).transact("observation", "CYCLE", NOW+1, {},
                             lambda c, p: session.output("SYNTHETIC_TEST"))
        assert con.execute("SELECT count(*) FROM events").fetchone()[0] == 1
        assert Path(str(db)+"-wal").stat().st_size > 0
        bundle = tmp_path/"backup"
        m = backup.create(db, bundle, NOW+2)
        assert m["event_count"] == 2
        assert backup.verify(bundle) == m
        assert not Path(str(bundle/backup.DB_NAME)+"-wal").exists()


def test_existing_directory_never_replaced(db, tmp_path):
    bundle = tmp_path/"backup"
    m = backup.create(db, bundle, NOW)
    with pytest.raises(FileExistsError):
        backup.create(db, bundle, NOW)
    with pytest.raises(FileExistsError):
        backup.restore(bundle, bundle)
    assert backup.verify(bundle) == m


def test_wrong_checkpoint_rejects_without_publication(db, tmp_path):
    bundle = tmp_path/"backup"
    with pytest.raises(ValueError, match="checkpoint"):
        backup.create(db, bundle, NOW, (1, "bad"))
    assert not bundle.exists()
    backup.create(db, bundle, NOW)
    with pytest.raises(ValueError, match="checkpoint"):
        backup.restore(bundle, tmp_path/"restored", (2, "bad"))
    assert not (tmp_path/"restored").exists()


def test_tampered_manifest_rejected(db, tmp_path):
    bundle = tmp_path/"backup"
    m = backup.create(db, bundle, NOW)
    m["db_sha256"] = "0"*64
    (bundle/backup.MANIFEST).write_text(json.dumps(m))
    with pytest.raises(ValueError, match="manifest"):
        backup.verify(bundle)


def test_valid_different_database_not_accepted(db, tmp_path):
    bundle = tmp_path/"backup"
    backup.create(db, bundle, NOW)
    other = tmp_path/"other.sqlite"
    Journal(other).initialize(CONFIG, NOW+1)
    (bundle/backup.DB_NAME).write_bytes(other.read_bytes())
    with pytest.raises(ValueError, match="manifest"):
        backup.verify(bundle)


def test_missing_trigger_rejected(db, tmp_path):
    with closing(sqlite3.connect(db)) as con:
        con.execute("DROP TRIGGER events_no_update")
    with pytest.raises(ValueError, match="schema"):
        backup.create(db, tmp_path/"backup", NOW)


def test_missing_source_not_created(tmp_path):
    missing = tmp_path/"missing.sqlite"
    with pytest.raises(ValueError, match="exist"):
        backup.create(missing, tmp_path/"backup", NOW)
    assert not missing.exists()


def test_sidecar_bundle_rejected(db, tmp_path):
    bundle = tmp_path/"backup"
    backup.create(db, bundle, NOW)
    Path(str(bundle/backup.DB_NAME)+"-wal").touch()
    with pytest.raises(ValueError, match="sidecars"):
        backup.verify(bundle)


def test_session_domain_validation(tmp_path):
    source = tmp_path/"session.sqlite"
    session.initialize(source, CONFIG, now=NOW-10, start=NOW, slots=1,
                       server="TEST", login=123, offset=0)
    session.step(source, 123, Path("unused"), clock=lambda: NOW+121)
    m = backup.create(source, tmp_path/"session-backup", NOW+122)
    assert m["journal_kind"] == "CAPTURE_SESSION"
    assert m["domain_validation"] == "SEMANTIC_REPLAY"


def test_hash_valid_wrong_session_rejected(tmp_path):
    source = tmp_path/"session.sqlite"
    session.initialize(source, CONFIG, now=NOW-10, start=NOW, slots=1,
                       server="TEST", login=123, offset=0)
    Journal(source).transact("wrong-slot", "CYCLE", NOW, {},
                             lambda c, p: session.output("CAPTURE_SLOT_MISSED"))
    with pytest.raises(ValueError, match="slot sequence"):
        backup.create(source, tmp_path/"bad-backup", NOW)


@pytest.mark.parametrize("kind", ["risk", "execution"])
def test_simulated_ledger_domain_validation(tmp_path, kind):
    source = tmp_path/"simulated.sqlite"
    rc = {"model": risk.VERSION, "scope_id": "backup-test", "limits": {
        "risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
        "max_portfolio_risk_bps": 100, "max_concurrent_positions": 2}}
    if kind == "risk":
        risk.initialize(source, rc, NOW)
    else:
        execution.initialize(source, {"model": execution.VERSION, "risk_config": rc}, NOW)
    m = backup.create(source, tmp_path/"backup", NOW)
    assert m["journal_kind"] == ("SIMULATED_RISK" if kind == "risk" else "SIMULATED_EXECUTION")
    assert m["domain_validation"] == "SEMANTIC_REPLAY"
    assert backup.verify(tmp_path/"backup") == m


def test_incomplete_bundle_not_accepted(tmp_path):
    directory = tmp_path/"incomplete"
    directory.mkdir()
    with pytest.raises(FileNotFoundError):
        backup.verify(directory)


def test_schema_prefix_cannot_hide_extra_table(db, tmp_path):
    with closing(sqlite3.connect(db)) as con:
        con.execute("CREATE TABLE sqliteXunexpected (value TEXT)")
    with pytest.raises(ValueError, match="schema"):
        backup.create(db, tmp_path/"backup", NOW)


def test_external_prefix_allows_later_committed_events(db, tmp_path):
    first = Journal(db).history()[0]
    Journal(db).transact("later", "CYCLE", NOW+1, {},
                         lambda c, p: session.output("SYNTHETIC_TEST"))
    expected = (first["seq"], first["event_hash"])
    m = backup.create(db, tmp_path/"backup", NOW+2, expected)
    assert m["checkpoint"]["seq"] == 2
    assert backup.verify(tmp_path/"backup", expected) == m
