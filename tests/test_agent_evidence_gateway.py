"""Pinned evidence gateway regressions; all market fixtures are synthetic."""
import copy
import hashlib
import json

import pytest

from scripts import agent_evidence_gateway as gateway
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from scripts.agent_runtime import stop
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def req(j, *, seq=2, decision=NOW, checkpoint=None, **overrides):
    last = j.history()[-1] if checkpoint is None else checkpoint
    obj = {"schema": 1, "checkpoint": {"seq": last["seq"], "event_hash": last["event_hash"]},
           "observation_seq": seq, "decision_at_utc": decision,
           "server": "TEST-DEMO", "offset_seconds": 0, "symbols": ["BTCUSD"]}
    obj.update(overrides)
    return json.dumps(obj, sort_keys=True).encode()


def test_exact_pinned_evidence_and_read_only(journal):
    archive(journal, "a", payload(NOW))
    before = journal.history()
    raw = req(journal)
    result = gateway.build(journal.path, raw)
    assert result == gateway.build(journal.path, raw)
    assert journal.history() == before
    assert result["world_model"] == payload(NOW)["original_report"]
    assert result["request_sha256"] == hashlib.sha256(raw).hexdigest()
    digest = result.pop("evidence_sha256")
    assert digest == hashlib.sha256(json.dumps(result, sort_keys=True,
                  separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    assert result["decision_time_contract_verified"]
    assert not result["source_authentication_verified"]
    assert not result["module_execution_authorized"]
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]
    assert "outcomes" not in result


def test_later_prefix_does_not_change_prior_decision(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    before = gateway.build(journal.path, raw)
    archive(journal, "later", payload(NOW+1800))
    stop(journal, "stop", NOW+1801)
    assert gateway.build(journal.path, raw) == before
    assert not before["live_state_verified"]


def test_future_checkpoint_and_late_archive_rejected(journal):
    archive(journal, "a", payload(NOW), archived_at=NOW+5)
    with pytest.raises(ValueError, match="checkpoint was not archived"):
        gateway.build(journal.path, req(journal))


@pytest.mark.parametrize("override,match", [
    ({"server": "OTHER"}, "source or clock mismatch"),
    ({"offset_seconds": 900}, "source or clock mismatch"),
    ({"symbols": ["GOLD"]}, "symbol set mismatch"),
    ({"decision_at_utc": NOW+121}, "freshness ceiling"),
    ({"checkpoint": {"seq": 2, "event_hash": "a"*64}}, "checkpoint mismatch"),
    ({"observation_seq": 3}, "pinned prefix"),
])
def test_invalid_source_time_and_checkpoint(journal, override, match):
    archive(journal, "a", payload(NOW))
    with pytest.raises(ValueError, match=match):
        gateway.build(journal.path, req(journal, **override))


def test_protective_lifecycle_not_a_research_plan(journal):
    archive(journal, "a", payload(NOW))
    stop(journal, "stop", NOW+1)
    with pytest.raises(ValueError, match="not RESEARCH"):
        gateway.build(journal.path, req(journal, decision=NOW+1))


def test_repeated_bars_receipt_time_not_a_conflict(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+1))
    result = gateway.build(journal.path, req(journal, seq=3, decision=NOW+1))
    assert result["overlapping_bar_comparisons"] == 96
    assert not result["same_source_conflict_found"]


def test_conflicting_closed_bar_rejected(journal):
    archive(journal, "a", payload(NOW))
    data = copy.deepcopy(payload(NOW+1))
    bar = data["perception"]["series"][0]["bars"][-1]
    bar["tick_volume"] += 1
    data["original_report"] = build_world(data["perception"], NOW+1)
    data["capture_manifest"]["bundle_sha256"] = data["original_report"]["input_sha256"]
    archive(journal, "b", data)
    with pytest.raises(ValueError, match="conflicting closed bars"):
        gateway.build(journal.path, req(journal, seq=3, decision=NOW+1))


def test_same_server_corrupt_archive_not_silently_excluded(journal):
    data = copy.deepcopy(payload(NOW))
    data["capture_manifest"]["clock_check_after"]["corrected_tick_age_seconds"] = 999
    archive(journal, "bad", data)
    archive(journal, "b", payload(NOW+1))
    with pytest.raises(ValueError, match="invalid same-server archive"):
        gateway.build(journal.path, req(journal, seq=3, decision=NOW+1))


def test_other_server_isolated(journal):
    archive(journal, "a", payload(NOW, server="OTHER"))
    archive(journal, "b", payload(NOW+1))
    result = gateway.build(journal.path, req(journal, seq=3, decision=NOW+1))
    assert result["overlapping_bar_comparisons"] == 0


def test_context_must_still_be_valid_at_decision(journal):
    data = payload(NOW)
    data["perception"]["context"] = [{"event_id": "news", "kind": "NEWS_EVENT",
        "source": "TEST", "symbol": "BTCUSD", "published_at": NOW-1, "received_at": NOW,
        "event_at": NOW-1, "expires_at": NOW+1, "value": None, "unit": "none"}]
    data["original_report"] = build_world(data["perception"], NOW)
    data["capture_manifest"]["bundle_sha256"] = data["original_report"]["input_sha256"]
    archive(journal, "a", data)
    with pytest.raises(ValueError, match="incomplete or stale"):
        gateway.build(journal.path, req(journal, decision=NOW+1))


def test_request_schema_and_duplicate_fields(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    with pytest.raises(ValueError):
        gateway.request(raw.replace(b'"schema": 1', b'"schema": 1, "schema": 1'))
    with pytest.raises(ValueError):
        gateway.request(req(journal, symbols=["BTCUSD", "BTCUSD"]))
    with pytest.raises(ValueError):
        gateway.request(req(journal, offset_seconds=True))


def test_cli_never_overwrites_output(journal, tmp_path, monkeypatch):
    archive(journal, "a", payload(NOW))
    request = tmp_path / "request.json"
    request.write_bytes(req(journal))
    output = tmp_path / "report.json"
    monkeypatch.setattr("sys.argv", ["gateway", "--db", str(journal.path),
                        "--request", str(request), "--output", str(output)])
    gateway.main()
    before = output.read_bytes()
    with pytest.raises(SystemExit) as exc:
        gateway.main()
    assert exc.value.code == 2
    assert output.read_bytes() == before
