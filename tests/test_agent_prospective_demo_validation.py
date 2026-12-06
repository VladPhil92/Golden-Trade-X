"""Forward shadow protocol regressions; synthetic fixtures only."""
import copy

import pytest

from scripts import agent_prospective_demo_validation as forward
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_probabilistic_intelligence import SOURCE, pin, synthetic_rows
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path/"memory.sqlite")
    j.initialize({"agent_id":"test"},NOW-100)
    archive(j,"training",payload(NOW))
    return j


def request(j):
    return {"schema":1,"source":SOURCE,"declared_source_type":"SYNTHETIC",
            "training_checkpoint":pin(j),"registration_checkpoint":pin(j),
            "window_start_utc":NOW+86400,"window_end_utc":NOW+30*86400}


def test_real_insufficient_registration_read_only(journal):
    raw = scenario.encoded(request(journal))
    before = journal.history()
    reg = forward.registration(before,raw)
    assert reg["status"]=="INSUFFICIENT_TRAINING_EVIDENCE"
    assert not reg["prospective_commitment_verified"]
    archive(journal,"later",payload(NOW+86400+900))
    assert forward.registration(journal.history(),raw)==reg
    saved = forward.encoded(reg)
    result = forward.evaluate(journal.history(),raw,saved,forward.digest(saved),b"[]",pin(journal))
    assert result["status"]=="INCOMPLETE_FORWARD_EVIDENCE"
    assert result["conditional"] is None
    assert result["eligible_origins"]==1
    assert "MISSING_PREDICTION_RECEIPTS" in result["review_flags"]
    assert not result["new_order_authorized"]


def test_pre_horizon_commit_and_later_reconciliation(journal,monkeypatch):
    # Isolate the commitment adapter with a genuinely fitted synthetic model.
    original = prob.freeze
    def frozen(events,checkpoint,source):
        model = original(events,checkpoint,source)
        model["fit"] = prob.fit(synthetic_rows(200))
        model.pop("model_sha256")
        model["model_sha256"] = scenario.sha(model)
        return model
    monkeypatch.setattr(prob,"freeze",frozen)
    raw = scenario.encoded(request(journal))
    reg = forward.registration(journal.history(),raw)
    assert reg["status"]=="LOCAL_PROTOCOL_FROZEN"
    saved = forward.encoded(reg)
    sha = forward.digest(saved)
    t = NOW+86400+900
    archive(journal,"origin",payload(t))
    origin = pin(journal)
    artifact = forward.commit(journal.history(),raw,saved,sha,origin)
    assert artifact["origin_checkpoint"]==origin
    assert "primary_class" not in artifact and "outcome_evidence" not in artifact
    receipt = {"origin_checkpoint":origin,"prediction_sha256":forward.digest(forward.encoded(artifact))}
    archive(journal,"later",payload(t+4500))
    assert forward.commit(journal.history(),raw,saved,sha,origin)==artifact
    result = forward.evaluate(journal.history(),raw,saved,sha,scenario.encoded([receipt]),pin(journal))
    assert result["matched_receipts"]==1
    assert result["resolved_committed"]==1
    assert result["ledger"][0]["outcome_status"]=="RESOLVED"
    assert result["conditional"] is None
    assert not result["independent_timestamp_verified"]
    bad = dict(receipt,prediction_sha256="0"*64)
    with pytest.raises(ValueError,match="prediction commitment mismatch"):
        forward.evaluate(journal.history(),raw,saved,sha,scenario.encoded([bad]),pin(journal))


def test_registration_window_and_digest_rejected(journal):
    req = request(journal)
    with pytest.raises(ValueError,match="future window"):
        forward.registration(journal.history(),scenario.encoded(dict(req,window_start_utc=NOW)))
    raw = scenario.encoded(req)
    saved = forward.encoded(forward.registration(journal.history(),raw))
    with pytest.raises(ValueError,match="digest mismatch"):
        forward.check_registration(journal.history(),raw,saved,"0"*64)
    with pytest.raises(ValueError,match="does not reproduce"):
        forward.check_registration(journal.history(),raw+b" ",saved,forward.digest(saved))


def ready_fixture(journal):
    req = request(journal)
    rows = []
    for i,row in enumerate(synthetic_rows(100)):
        t = req["window_start_utc"]+i*7200
        row = copy.deepcopy(row)
        row.update(seq=i+3,event_hash=f"{i+3:064x}",decision_at=t,status="RESOLVED",
                   outcome_available_at=t+4500,outcome_evidence=[])
        row["contract"]["horizon"]={"start_utc":t+900,"end_utc":t+4500}
        rows.append(row)
    reg = {"request":req,"status":"LOCAL_PROTOCOL_FROZEN",
           "frozen_model":{"fit":prob.fit(synthetic_rows(200)),"model_sha256":"a"*64}}
    data = {"rows":rows,"cutoff":req["window_end_utc"]}
    sha = "b"*64
    retained = {}
    for row in rows:
        artifact = forward.prediction(row,reg,sha)
        retained[row["seq"]] = {"origin_checkpoint":artifact["origin_checkpoint"],
                                "prediction_sha256":forward.digest(forward.encoded(artifact))}
    return data,reg,sha,retained


def test_complete_scoring_and_missing_receipt_suppression(journal):
    data,reg,sha,retained = ready_fixture(journal)
    result = forward.reconcile(data,reg,sha,retained)
    assert result["status"]=="LOCAL_COMMITMENTS_RECONCILED_AND_SCORED"
    assert result["conditional"]["count"]==100
    assert result["baseline"]["count"]==100
    # All origins remain in denominator, not just committed successes.
    retained.pop(min(retained))
    result = forward.reconcile(data,reg,sha,retained)
    assert result["eligible_origins"]==100 and result["matched_receipts"]==99
    assert result["conditional"] is None


def test_future_label_independent_prediction_and_unexpected_receipt(journal):
    data,reg,sha,retained = ready_fixture(journal)
    first = data["rows"][0]
    before = forward.prediction(first,reg,sha)
    first["label"] = scenario.OUTCOMES[1]
    first["volatility_expansion"] = not first["volatility_expansion"]
    assert forward.prediction(first,reg,sha)==before
    retained[9999] = retained[min(retained)]
    with pytest.raises(ValueError,match="unexpected receipt"):
        forward.reconcile(data,reg,sha,retained)


def test_receipt_order_and_exclusive_cli(journal,tmp_path,monkeypatch):
    p = pin(journal)
    item = {"origin_checkpoint":p,"prediction_sha256":"a"*64}
    with pytest.raises(ValueError,match="unordered"):
        forward.receipts(scenario.encoded([item,item]))
    raw = tmp_path/"request.json"
    raw.write_bytes(scenario.encoded(request(journal)))
    out = tmp_path/"registered.json"
    monkeypatch.setattr("sys.argv",["forward","register","--db",str(journal.path),
                                    "--request",str(raw),"--output",str(out)])
    forward.main()
    before = out.read_bytes()
    with pytest.raises(SystemExit) as err:
        forward.main()
    assert err.value.code==2 and out.read_bytes()==before
