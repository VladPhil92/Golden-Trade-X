"""Pinned dataset regressions using synthetic journal evidence."""
import copy

import pytest

from scripts import agent_historical_training_dataset as ds
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def setup(j):
    archive(j, "a", payload(NOW))
    train = pin(j)
    archive(j, "b", payload(NOW+4500))
    archive(j, "c", payload(NOW+86400+9000))
    archive(j, "d", payload(NOW+86400+13500))
    return {"schema":1,"source":SOURCE,"training_checkpoint":train,
            "evaluation_checkpoint":pin(j),"monitor_checkpoint":None}


def run(j, req):
    return ds.report(j.path, scenario.encoded(req))


def test_training_unresolved_frozen_and_separate_labels(journal):
    req = setup(journal)
    result = run(journal, req)
    tr = result["partitions"]["training"]
    ev = result["partitions"]["evaluation"]
    assert tr["unresolved"] == 1
    assert tr["labels"][0]["primary_class"] is None
    assert tr["labels"][0]["outcome_evidence"] == []
    assert ev["sample"]["count"] == 1
    assert ev["labels"][0]["status"] == "RESOLVED"
    assert set(tr["features"][0]["features"]) == set(ds.FEATURES)
    assert "primary_class" not in tr["features"][0]
    assert "outcome_evidence" not in ev["features"][0]
    assert not set(r["row_id"] for r in tr["features"]) & set(r["row_id"] for r in ev["features"])
    assert ev["features"][0]["decision_at_utc"] >= tr["cutoff_utc"]+86400
    assert result["status"] == "INSUFFICIENT_SAMPLE_EVIDENCE"
    assert not result["training_performed"]
    assert not result["new_order_authorized"]


def test_pinned_reproduction_and_monitor_isolation(journal):
    req = setup(journal)
    first = run(journal, req)
    archive(journal, "e", payload(NOW+3*86400+18000))
    archive(journal, "f", payload(NOW+3*86400+22500))
    assert run(journal, req) == first
    extended = dict(req, monitor_checkpoint=pin(journal))
    result = run(journal, extended)
    assert result["partitions"]["training"] == first["partitions"]["training"]
    assert result["partitions"]["evaluation"] == first["partitions"]["evaluation"]
    assert result["partitions"]["monitor"]["sample"]["count"] == 1
    assert not result["monitor_floor_met"]
    assert not result["prospective_commitment_verified"]


def test_resolved_label_witnesses_and_digests(journal):
    archive(journal, "a", payload(NOW))
    archive(journal, "b", payload(NOW+4500))
    train = pin(journal)
    archive(journal, "c", payload(NOW+86400+9000))
    req = {"schema":1,"source":SOURCE,"training_checkpoint":train,
           "evaluation_checkpoint":pin(journal),"monitor_checkpoint":None}
    result = run(journal, req)
    part = result["partitions"]["training"]
    feature, label = part["features"][0],part["labels"][0]
    assert feature["row_id"] == label["row_id"]
    assert feature["horizon_end_utc"] <= label["label_available_at_utc"] <= part["cutoff_utc"]
    assert all(feature["origin_seq"] < e["seq"] <= train["seq"] for e in label["outcome_evidence"])
    assert part["features_sha256"] == scenario.sha(part["features"])
    assert part["labels_sha256"] == scenario.sha(part["labels"])
    digest = result.pop("dataset_sha256")
    assert digest == scenario.sha(result)


def test_short_embargo_rejected(journal):
    archive(journal,"a",payload(NOW))
    train = pin(journal)
    archive(journal,"b",payload(NOW+4500))
    req = {"schema":1,"source":SOURCE,"training_checkpoint":train,
           "evaluation_checkpoint":pin(journal),"monitor_checkpoint":None}
    with pytest.raises(ValueError,match="embargo"):
        run(journal,req)


def test_later_conflict_rejected(journal):
    archive(journal,"a",payload(NOW))
    train = pin(journal)
    bad = payload(NOW+900)
    bad["perception"]["series"][0]["bars"][-2]["tick_volume"] += 1
    bad["original_report"] = build_world(bad["perception"],NOW+900)
    bad["capture_manifest"]["bundle_sha256"] = bad["original_report"]["input_sha256"]
    archive(journal,"bad",bad)
    archive(journal,"c",payload(NOW+86400+9000))
    req = {"schema":1,"source":SOURCE,"training_checkpoint":train,
           "evaluation_checkpoint":pin(journal),"monitor_checkpoint":None}
    with pytest.raises(ValueError,match="conflicting closed bars"):
        run(journal,req)


def test_bad_pins_and_extra_fields(journal):
    req = setup(journal)
    with pytest.raises(ValueError,match="strictly increasing"):
        run(journal,dict(req,evaluation_checkpoint=req["training_checkpoint"]))
    with pytest.raises(ValueError,match="invalid dataset request"):
        run(journal,dict(req,feature_override=["label"]))
    bad = copy.deepcopy(req)
    bad["training_checkpoint"]["event_hash"] = "0"*64
    with pytest.raises(ValueError,match="checkpoint hash mismatch"):
        run(journal,bad)


def test_create_verify_tamper_and_read_only(journal,tmp_path,monkeypatch):
    req = setup(journal)
    before = journal.history()
    request = tmp_path/"request.json"
    request.write_bytes(scenario.encoded(req))
    out = tmp_path/"dataset.json"
    args = ["dataset","--db",str(journal.path),"--request",str(request),"--output",str(out)]
    monkeypatch.setattr("sys.argv",args+["create"])
    ds.main()
    original = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        ds.main()
    assert err.value.code == 2
    assert out.read_bytes() == original
    monkeypatch.setattr("sys.argv",args+["verify"])
    ds.main()
    out.write_bytes(original+b" ")
    with pytest.raises(SystemExit) as err:
        ds.main()
    assert err.value.code == 2
    assert journal.history() == before
