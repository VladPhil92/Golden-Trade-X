"""Acquisition integration tests; synthetic clock and no broker."""
import pytest

from scripts import agent_acquisition_runtime as runtime
from scripts import agent_capture_orchestrator as d1
from scripts import agent_capture_session as r1
from scripts import agent_capture_evidence_preservation as preserve
from tests.test_agent_capture_orchestrator import START, CONFIG, overlapping_sessions
from scripts.agent_memory import Journal


@pytest.fixture
def campaign(tmp_path):
    path = tmp_path/"campaign"
    sha = d1.initialize(path, CONFIG, start=START, days=2, server="TEST",
                        login=123, offset=0, now=START-60)
    return path, sha


def opened(campaign):
    folder, _ = campaign
    path = d1.journal_path(folder, 1)
    r1.initialize(path, CONFIG, now=START-30, start=START, slots=96,
                  server="TEST", login=123, offset=0)
    return path


def blocked(campaign):
    path = opened(campaign)
    r1.step(path, 123, "fake", clock=lambda: START,
            collect=lambda *a: ("CONNECTOR_REJECTED", None))
    return path


def test_nonterminal_and_lock_rejected(campaign, tmp_path):
    folder, sha = campaign
    opened(campaign)
    with pytest.raises(ValueError, match="not terminal"):
        runtime.build(folder, sha, tmp_path/"catalog", START)
    assert not (folder/"operator.lock").exists()
    (folder/"operator.lock").write_text("held")
    with pytest.raises(FileExistsError):
        runtime.build(folder, sha, tmp_path/"catalog", START)
    assert (folder/"operator.lock").read_text() == "held"


def test_blocked_session_preserved_and_reverified(campaign, tmp_path):
    folder, sha = campaign
    path = blocked(campaign)
    before = r1.status(path)
    out = tmp_path/"catalog"
    report, digest = runtime.build(folder, sha, out, START)
    assert report["summary"]["state"] == "BLOCKED"
    assert report["summary"]["counts"]["blocked"] == 1
    assert report["summary"]["unconsumed_slots"] == 191
    assert report["sessions"][0]["checkpoint"] == before["checkpoint"]
    assert runtime.verify(out, digest) == report
    assert r1.status(path) == before
    assert not report["journal_chains_merged"]
    assert not report["new_order_authorized"]


def test_plan_and_catalog_tamper(campaign, tmp_path):
    folder, sha = campaign
    blocked(campaign)
    out = tmp_path/"catalog"
    with pytest.raises(ValueError, match="digest"):
        runtime.build(folder, "0"*64, out, START)
    _, digest = runtime.build(folder, sha, out, START)
    (out/"catalog.json").write_bytes((out/"catalog.json").read_bytes()+b" ")
    with pytest.raises(ValueError, match="digest"):
        runtime.verify(out, digest)


def test_bundle_manifest_tamper_and_extra_inventory(campaign, tmp_path):
    folder, sha = campaign
    blocked(campaign)
    out = tmp_path/"catalog"
    _, digest = runtime.build(folder, sha, out, START)
    extra = out/"unexpected"
    extra.touch()
    with pytest.raises(ValueError, match="inventory"):
        runtime.verify(out, digest)
    extra.unlink()
    manifest = out/"session-01"/preserve.MANIFEST
    manifest.write_bytes(manifest.read_bytes()+b" ")
    with pytest.raises(ValueError, match="digest"):
        runtime.verify(out, digest)


def test_no_overwrite_or_nested_catalog(campaign, tmp_path):
    folder, sha = campaign
    blocked(campaign)
    with pytest.raises(ValueError, match="outside"):
        runtime.build(folder, sha, folder/"catalog", START)
    out = tmp_path/"existing"
    out.mkdir()
    with pytest.raises(FileExistsError):
        runtime.build(folder, sha, out, START)
    assert not list(out.iterdir())


def test_summary_keeps_missing_slots_explicit(campaign):
    folder, sha = campaign
    plan = d1.load(folder, sha)
    rows = [{"state": "COMPLETE", "counts": {"recorded": 80, "missed": 12,
                                              "ipc_exhausted": 4, "blocked": 0}}]
    result = runtime.summary(plan, rows, START+d1.DAY)
    assert result["state"] == "MISSED_SESSION_START_REVIEW_REQUIRED"
    assert result["consumed_slots"] == 96 and result["unconsumed_slots"] == 96
    assert result["counts"]["recorded"] == 80


def test_catalog_verification_rejects_overlapping_sessions(campaign, tmp_path):
    folder, sha = campaign
    now = overlapping_sessions(folder)
    plan = d1.load(folder, sha)
    out = tmp_path/"invalid-catalog"
    out.mkdir()
    (out/runtime.PLAN).write_bytes((folder/runtime.PLAN).read_bytes())
    request = preserve.encoded({"schema": 1, "source": None,
                                "previous_checkpoint": None, "legacy_schedule": None})
    rows = []
    for day in (1, 2):
        path = d1.journal_path(folder, day)
        name = f"session-{day:02d}"
        manifest, digest = preserve.create(path, out/name, request, now)
        row = runtime.row_for(Journal(path).history(), plan, day, now)
        rows.append({**row, "folder": name, "manifest_sha256": digest,
                     "preservation_status": manifest["status"]})
    raw = preserve.encoded(runtime.document(plan, sha, rows, now))
    (out/runtime.CATALOG).write_bytes(raw)
    with pytest.raises(ValueError, match="before predecessor closed"):
        runtime.verify(out, preserve.digest(raw))


def test_catalog_creation_time_must_bind_bundle(campaign, tmp_path):
    folder, sha = campaign
    blocked(campaign)
    out = tmp_path/"catalog"
    report, _ = runtime.build(folder, sha, out, START)
    report["created_at_utc_local_clock"] += 1
    raw = preserve.encoded(report)
    (out/runtime.CATALOG).write_bytes(raw)
    with pytest.raises(ValueError, match="bundle creation time"):
        runtime.verify(out, preserve.digest(raw))
