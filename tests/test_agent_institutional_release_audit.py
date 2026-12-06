"""Research release audit tests, with synthetic evidence and retained report fixtures."""
import copy

import pytest

from scripts import agent_institutional_release_audit as release
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_unified_empirical_pipeline as pipeline
from scripts import agent_model_training_experiment as experiment
from scripts import agent_model_economic_integration as economics
from scripts import agent_institutional_readiness as ready
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def evidence(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    pins=[]
    for i in range(3):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+5*86400)
    return folder,sha,dict(zip(("training","evaluation","monitor"),pins,strict=True))


def packed(obj):
    obj=dict(obj)
    obj.pop("report_sha256",None)
    obj["report_sha256"]=scenario.sha(obj)
    raw=preserve.encoded(obj)
    return raw,preserve.digest(raw)


def test_catalog_and_no_evidence_never_authorizes():
    result=release.report(release.registry.ROOT)
    tech=result["technical"]
    assert len(tech["phase_inventory"])==10
    assert all(v["registered"] and v["test_file_present"] for v in tech["phase_inventory"].values())
    assert not tech["dependency_lock_errors"]
    assert not any(f.startswith(("SOURCE_UNAVAILABLE","SOURCE_SYNTAX_REVIEW")) for f in tech["review_flags"])
    assert all(v["status"]=="NOT_PROVIDED" for v in result["sections"].values())
    assert not result["production_release_authorized"]
    assert not tech["tests_executed_by_audit"]
    assert not tech["ci_results_authenticated"]
    assert result.pop("report_sha256")==scenario.sha(result)


def test_verified_evidence_and_pipeline(evidence,tmp_path):
    folder,sha,_=evidence
    out=tmp_path/"research"
    _,digest=pipeline.create(folder,sha,out)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=release.report(release.registry.ROOT,bundles={"evidence":(folder,sha),"pipeline":(out,digest)})
    assert result["sections"]["evidence"]["status"]=="VERIFIED_PRESERVATION_RECONSTRUCTED"
    assert result["sections"]["pipeline"]["anchor_checked"]
    assert result["sections"]["pipeline"]["status"]=="VERIFIED_RETAINED_BUNDLE_BYTES"
    assert not result["same_policy_end_to_end_verified"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    audit=out/pipeline.AUDIT
    audit.write_bytes(audit.read_bytes()+b" ")
    with pytest.raises(ValueError,match="artifact digest mismatch"):
        release.report(release.registry.ROOT,bundles={"pipeline":(out,digest)})


def model_reports(evidence):
    _,sha,pins=evidence
    common={"schema":1,"evidence_manifest_sha256":sha,"source":SOURCE,"checkpoints":pins,
            "dataset_request_sha256":"a"*64,**dict.fromkeys(ready.DENIED,False)}
    model=packed(dict(common,model=experiment.MODEL,status="INSUFFICIENT_THREE_WINDOW_EVIDENCE"))
    body=preserve.forward.parse(model[0],experiment.MAX_OUTPUT)
    econ=packed(dict(common,model=economics.MODEL,status="BLOCKED_BY_MODEL_EXPERIMENT",
                    model_experiment_status=body["status"],model_experiment_report_sha256=body["report_sha256"]))
    return {"model_experiment":model,"model_economics":econ}


def test_retained_reports_match_lineage_not_empirical_validation(evidence):
    folder,sha,_=evidence
    reports=model_reports(evidence)
    result=release.report(release.registry.ROOT,bundles={"evidence":(folder,sha)},reports=reports)
    assert result["model_economics_lineage"]=="RETAINED_REPORT_LINEAGE_MATCH"
    assert result["sections"]["model_economics"]["anchor_checked"]
    assert not result["sections"]["model_economics"]["experiment_recomputed"]
    assert not result["profitability_verified"]
    result=release.report(release.registry.ROOT,reports={"model_economics":reports["model_economics"]})
    assert result["model_economics_lineage"]=="MODEL_REPORT_NOT_PROVIDED"
    assert not result["sections"]["model_economics"]["anchor_checked"]


def test_report_digest_authority_and_lineage_rejected(evidence):
    reports=model_reports(evidence)
    raw,expected=reports["model_experiment"]
    with pytest.raises(ValueError,match="byte digest"):
        release.retained(raw+b" ",expected,"model_experiment")
    obj=preserve.forward.parse(raw,experiment.MAX_OUTPUT)
    obj["new_order_authorized"]=True
    with pytest.raises(ValueError,match="unexpected component authority"):
        release.retained(*packed(obj),"model_experiment")
    econ=preserve.forward.parse(reports["model_economics"][0],economics.MAX_OUTPUT)
    econ["model_experiment_report_sha256"]="0"*64
    reports["model_economics"]=packed(econ)
    with pytest.raises(ValueError,match="lineage mismatch"):
        release.report(release.registry.ROOT,reports=reports)


def test_anchor_mismatch_rejected(evidence):
    folder,sha,_=evidence
    reports=model_reports(evidence)
    obj=preserve.forward.parse(reports["model_experiment"][0],experiment.MAX_OUTPUT)
    wrong=copy.deepcopy(obj)
    wrong["evidence_manifest_sha256"]="0"*64
    with pytest.raises(ValueError,match="anchor mismatch"):
        release.report(release.registry.ROOT,bundles={"evidence":(folder,sha)},
                       reports={"model_experiment":packed(wrong)})
    wrong=copy.deepcopy(obj)
    wrong["checkpoints"]["monitor"]["event_hash"]="0"*64
    with pytest.raises(ValueError):
        release.report(release.registry.ROOT,bundles={"evidence":(folder,sha)},
                       reports={"model_experiment":packed(wrong)})


def test_cli_exclusive_and_paired_inputs(tmp_path,monkeypatch):
    out=tmp_path/"release.json"
    monkeypatch.setattr("sys.argv",["audit","--output",str(out),"--evidence",str(tmp_path)])
    with pytest.raises(SystemExit) as error:
        release.main()
    assert error.value.code==2 and not out.exists()
    monkeypatch.setattr("sys.argv",["audit","--output",str(out)])
    release.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        release.main()
    assert error.value.code==2 and out.read_bytes()==before
