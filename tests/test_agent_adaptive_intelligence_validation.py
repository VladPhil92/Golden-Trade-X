"""Adaptive dossier tests: real preserved synthetic evidence and retained report fixtures."""
import copy

import pytest

from scripts import agent_adaptive_intelligence_validation as audit
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_model_training_experiment import evidence as evidence


def packed(obj):
    obj=dict(obj)
    obj.pop("report_sha256",None)
    obj["report_sha256"]=scenario.sha(obj)
    raw=preserve.encoded(obj)
    return raw,preserve.digest(raw)


@pytest.fixture
def pilot(evidence):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=audit.exp.report(folder,sha,raw,request_sha)
    reports={"experiment":packed(model)}
    for name,module in (("drift",audit.drift),("uncertainty",audit.unc)):
        reports[name]=packed(module.report(folder,sha,raw,request_sha,model["report_sha256"]))
    return folder,sha,reports


def test_local_inventory_without_evidence():
    result=audit.report(audit.release.registry.ROOT)
    assert len(result["technical"]["phase_inventory"])==10
    assert all(v["registered_source_fingerprint"] and v["test_sha256"] for v in result["technical"]["phase_inventory"].values())
    assert len(result["missing_reports"])==10
    assert not result["all_scopes_reported_as_scored"]
    assert not result["adaptive_intelligence_validated"]
    assert not result["technical"]["tests_executed_by_audit"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)


def test_actual_blocked_reports_and_original_anchor(pilot):
    folder,sha,reports=pilot
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=audit.report(audit.release.registry.ROOT,bundles={"original":(folder,sha)},reports=reports)
    assert set(result["blocked_or_insufficient_reports"])==set(reports)
    assert result["sections"]["uncertainty"]["anchor_checked"]
    assert result["lineage"]["drift"]=="RETAINED_EXPERIMENT_LINEAGE_MATCH"
    assert not result["sections"]["drift"]["experiment_recomputed"]
    assert not result["all_experiments_reproduced"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="original evidence required"):
        audit.report(audit.release.registry.ROOT,reports=reports)


def test_retained_digest_denials_and_policy(pilot):
    _,_,reports=pilot
    raw,sha=reports["drift"]
    with pytest.raises(ValueError,match="byte digest"):
        audit.retained("drift",raw+b" ",sha)
    obj=audit.forward.parse(raw,audit.drift.MAX_OUTPUT)
    wrong=copy.deepcopy(obj)
    wrong["automatic_retraining_authorized"]=True
    with pytest.raises(ValueError,match="denial mismatch"):
        audit.retained("drift",*packed(wrong))
    wrong=copy.deepcopy(obj)
    wrong["policy"]["thresholds_calibrated"]=True
    with pytest.raises(ValueError,match="policy mismatch"):
        audit.retained("drift",*packed(wrong))


def test_anchor_and_model_link_reject_mismatches(pilot):
    folder,sha,reports=pilot
    obj=audit.retained("drift",*reports["drift"])
    wrong=copy.deepcopy(obj)
    wrong["evidence_manifest_sha256"]="0"*64
    with pytest.raises(ValueError,match="anchor mismatch"):
        audit.report(audit.release.registry.ROOT,bundles={"original":(folder,sha)},reports={"drift":packed(wrong)})
    wrong=copy.deepcopy(obj)
    wrong["model_experiment_report_sha256"]="0"*64
    with pytest.raises(ValueError,match="experiment lineage mismatch"):
        audit.report(audit.release.registry.ROOT,bundles={"original":(folder,sha)},
                     reports={**reports,"drift":packed(wrong)})


def test_cross_report_prediction_trace_and_regime_binding():
    row={"row_id":"a"*64,"decision_at_utc":100,"primary":{"top":"UP_BREAKOUT"}}
    ledger=[row]
    shared={"model_experiment_report_sha256":"b"*64,"dataset_request_sha256":"c"*64,"checkpoints":{}}
    u={**shared,"status":audit.SCORED["uncertainty"][0],"monitor_ledger":ledger,
       "monitor_ledger_sha256":scenario.sha(ledger)}
    rows=[{"row_id":row["row_id"],"decision_at_utc":100,"prediction":copy.deepcopy(row)}]
    x={**shared,"status":audit.SCORED["explanation"][0],"uncertainty_ledger_sha256":scenario.sha(ledger),
       "explanations":rows,"explanation_ledger_sha256":scenario.sha(rows)}
    objects={"uncertainty":u,"explanation":x}
    assert audit.lineage(objects)["uncertainty_explanation"]=="RETAINED_PREDICTION_TRACES_MATCH"
    rows[0]["prediction"]["primary"]["top"]="DOWN_BREAKOUT"
    x["explanation_ledger_sha256"]=scenario.sha(rows)
    with pytest.raises(ValueError,match="prediction trace mismatch"):
        audit.lineage(objects)
    pin={"seq":1,"event_hash":"d"*64}
    references={"regime":{"training_checkpoint":pin,"frozen_reference":{"fit":1}},
                "context":{"checkpoints":{"regime_checkpoint":pin},"frozen_regime":{"fit":1}}}
    assert audit.lineage(references)["regime_context"]=="RETAINED_REGIME_REFERENCE_MATCH"
    references["context"]["frozen_regime"]["fit"]=2
    with pytest.raises(ValueError,match="same-pin regime"):
        audit.lineage(references)


def test_cli_exclusive_and_complete_pairs(tmp_path,monkeypatch):
    out=tmp_path/"audit.json"
    monkeypatch.setattr("sys.argv",["audit","--output",str(out),"--original",str(tmp_path)])
    with pytest.raises(SystemExit) as error:
        audit.main()
    assert error.value.code==2 and not out.exists()
    monkeypatch.setattr("sys.argv",["audit","--output",str(out)])
    audit.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        audit.main()
    assert error.value.code==2 and out.read_bytes()==before
