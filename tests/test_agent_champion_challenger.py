"""Synthetic paired model review and immutable evidence tests."""
import copy

import pytest

from scripts import agent_champion_challenger as cc
from scripts import agent_intelligence_orchestrator as orch
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_ml_benchmark import sample
from tests.test_agent_model_training_experiment import rows
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload


def test_pair_fixed_by_original_validation_order():
    scores=dict.fromkeys(cc.ml.MODELS,1.)
    selection={"candidate":cc.ml.MODELS[0],"objective_by_model":scores,"selection_sha256":"a"*64}
    pair=cc.select(selection)
    assert (pair["champion"],pair["challenger"])==cc.ml.MODELS[:2]
    assert pair.pop("pair_sha256")==scenario.sha(pair)
    with pytest.raises(ValueError,match="champion selection mismatch"):
        cc.select(dict(selection,candidate=cc.ml.MODELS[1]))


def synthetic_predictions(data):
    return {"LAPLACE":[([.25]*4,.5) for _ in data],
            "LOGISTIC":[([float(k==r["label"]) for k in cc.ml.CLASSES],
                         float(r["volatility_expansion"])) for r in data]}


def test_paired_review_blocks_and_guardrails():
    data=sample(300,NOW,"comparison")
    predictions=synthetic_predictions(data)
    pair={"champion":"LAPLACE","challenger":"LOGISTIC"}
    result=cc.paired_review(data,predictions,pair)
    assert result["status"]=="CHALLENGER_REVIEW_CANDIDATE"
    assert all(result["review_checks"].values())
    assert result["block_diagnostics"]["positive_fraction"]==1
    assert result["paired_ledger_sha256"]==scenario.sha(result["paired_ledger"])
    assert cc.paired_review(data[:100],{k:v[:100] for k,v in predictions.items()},pair)["status"]=="CHALLENGER_REVIEW_CRITERIA_NOT_MET"
    reverse=cc.paired_review(data,predictions,{"champion":"LOGISTIC","challenger":"LAPLACE"})
    assert not reverse["review_checks"]["minimum_joint_gain"]


def test_duplicate_rows_and_invalid_probabilities():
    data=sample(100,NOW,"comparison")
    predictions=synthetic_predictions(data)
    pair={"champion":"LAPLACE","challenger":"LOGISTIC"}
    with pytest.raises(ValueError,match="duplicate"):
        cc.paired_review([data[0],*data[:-1]],predictions,pair)
    predictions["LOGISTIC"][0]=([.4]*4,.5)
    with pytest.raises(ValueError,match="distribution"):
        cc.paired_review(data,predictions,pair)


def test_actual_fits_reused_and_future_labels_isolated():
    train,validation,final=rows()
    original,diag=cc.experiment.compare_with_diagnostics(train,validation,final)
    pair=cc.select(original["selection"])
    later=sample(100,final[-1]["decision_at"]+cc.prob.EMBARGO,"later")
    names=(pair["champion"],pair["challenger"])
    fitted={n:diag["fitted_candidates"][n] for n in names if n in diag["fitted_candidates"]}
    predictions=cc.ml.predictions(later,diag["frozen_baseline"],fitted)
    before=copy.deepcopy(predictions)
    for row in later:
        row["label"]=cc.ml.CLASSES[(cc.ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]
    assert cc.ml.predictions(later,diag["frozen_baseline"],fitted)==before
    assert cc.select(original["selection"])==pair


@pytest.fixture
def pilot(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    request=setup(j)
    archive(j,"e",payload(NOW+3*86400+18000))
    archive(j,"f",payload(NOW+3*86400+22500))
    request["monitor_checkpoint"]=pin(j)
    original=tmp_path/"original"
    _,original_sha=preserve.create(j.path,original,req(SOURCE),NOW+4*86400)
    dataset_raw=scenario.encoded(request)
    dataset_sha=preserve.digest(dataset_raw)
    model=cc.experiment.report(original,original_sha,dataset_raw,dataset_sha)
    archive(j,"g",payload(NOW+6*86400))
    later=tmp_path/"later"
    _,later_sha=preserve.create(j.path,later,req(SOURCE),NOW+7*86400)
    raw=scenario.encoded({"schema":1,"experiment_report_sha256":model["report_sha256"],
                          "comparison_checkpoint":pin(j)})
    return original,original_sha,later,later_sha,dataset_raw,dataset_sha,raw,preserve.digest(raw)


def test_preserved_insufficient_original_blocks(pilot):
    before=[{p.name:p.read_bytes() for p in folder.iterdir()} for folder in (pilot[0],pilot[2])]
    result=cc.report(*pilot)
    assert result["status"]=="BLOCKED_BY_ORIGINAL_EXPERIMENT"
    assert result["comparison"] is None and result["pair"] is None
    assert not result["automatic_model_promotion_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before==[{p.name:p.read_bytes() for p in folder.iterdir()} for folder in (pilot[0],pilot[2])]
    with pytest.raises(ValueError,match="comparison request digest"):
        cc.report(*pilot[:-1],"0"*64)
    wrong=cc.contract(pilot[-2],pilot[-1])
    wrong["experiment_report_sha256"]="0"*64
    raw=scenario.encoded(wrong)
    with pytest.raises(ValueError,match="retained experiment digest"):
        cc.report(*pilot[:-2],raw,preserve.digest(raw))


def test_comparison_must_extend_and_cli_exclusive(pilot,tmp_path,monkeypatch):
    wrong=cc.contract(pilot[-2],pilot[-1])
    wrong["comparison_checkpoint"]=cc.dataset.request(pilot[4])["monitor_checkpoint"]
    raw=scenario.encoded(wrong)
    with pytest.raises(ValueError,match="must follow"):
        cc.report(*pilot[:-2],raw,preserve.digest(raw))
    a,b=tmp_path/"dataset.json",tmp_path/"comparison.json"
    a.write_bytes(pilot[4])
    b.write_bytes(pilot[6])
    out=tmp_path/"review.json"
    monkeypatch.setattr("sys.argv",["cc","--original-bundle",str(pilot[0]),"--original-sha256",pilot[1],
                        "--later-bundle",str(pilot[2]),"--later-sha256",pilot[3],
                        "--dataset-request",str(a),"--dataset-request-sha256",pilot[5],
                        "--comparison-request",str(b),"--comparison-request-sha256",pilot[7],
                        "--output",str(out)])
    cc.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        cc.main()
    assert error.value.code==2 and out.read_bytes()==before


def test_orchestrator_challenger_blocked_and_preserves_originals(pilot):
    before = [{p.name: p.read_bytes() for p in folder.iterdir()} for folder in (pilot[0], pilot[2])]
    original = cc.report(*pilot)
    result = orch.review_champion_challenger(*pilot)
    assert result["component_status"] == "BLOCKED_BY_ORIGINAL_EXPERIMENT"
    assert result["component_report_sha256"] == original["report_sha256"]
    assert result["review_disposition"] == "RETAIN_INSUFFICIENT_ORIGINAL_EVIDENCE"
    assert result["comparison_summary"] is None
    assert all(result[k] is False for k in orch.AUTHORITY)
    assert result["automatic_model_promotion_authorized"] is False
    assert not result["full_paired_ledger_embedded"]
    assert before == [{p.name: p.read_bytes() for p in folder.iterdir()} for folder in (pilot[0], pilot[2])]
    assert result.pop("challenger_review_sha256") == scenario.sha(result)


@pytest.mark.parametrize("change", [{"comparison_used_for_fit": True},
    {"challenger_promoted": True}, {"source": {}}, {"comparison_checkpoint": {}},
    {"status": "PROMOTE"}, {"new_order_authorized": True}])
def test_orchestrator_challenger_rejects_rebound_reports(pilot, monkeypatch, change):
    report = cc.report(*pilot)
    report.update(change)
    report.pop("report_sha256")
    report["report_sha256"] = scenario.sha(report)
    monkeypatch.setattr(cc, "report", lambda *a: report)
    with pytest.raises(ValueError):
        orch.review_champion_challenger(*pilot)


@pytest.mark.parametrize("status", ["CHALLENGER_REVIEW_CANDIDATE", "CHALLENGER_REVIEW_CRITERIA_NOT_MET"])
def test_orchestrator_challenger_summary_uses_existing_pair_and_ledger(pilot, monkeypatch, status):
    # Synthetic control-flow report, not evidence of a successful model.
    report = cc.report(*pilot)
    data = sample(300, NOW, "comparison")
    predictions = synthetic_predictions(data)
    pair = {"champion": "LAPLACE", "challenger": "LOGISTIC"}
    if status == "CHALLENGER_REVIEW_CRITERIA_NOT_MET":
        pair = {"champion": "LOGISTIC", "challenger": "LAPLACE"}
    comparison = cc.paired_review(data, predictions, pair)
    assert comparison["status"] == status
    report.update(status=status, pair=pair, comparison=comparison, sample=comparison["sample"])
    report.pop("report_sha256")
    report["report_sha256"] = scenario.sha(report)
    monkeypatch.setattr(cc, "report", lambda *a: report)
    result = orch.review_champion_challenger(*pilot)
    assert result["component_status"] == status
    assert result["comparison_summary"]["paired_rows"] == 300
    assert result["comparison_summary"]["paired_ledger_sha256"] == comparison["paired_ledger_sha256"]
    assert "paired_ledger" not in result["comparison_summary"]
    assert not result["challenger_promoted"]


def test_orchestrator_challenger_bad_pin_before_adapter(pilot, monkeypatch):
    monkeypatch.setattr(cc, "report", lambda *a: pytest.fail("bad pin dispatched"))
    with pytest.raises(ValueError, match="request mismatch"):
        orch.review_champion_challenger(*pilot[:-1], "0"*64)


def test_orchestrator_challenger_cli_exclusive(pilot, tmp_path, monkeypatch):
    dataset, comparison = tmp_path/"dataset.json", tmp_path/"comparison.json"
    dataset.write_bytes(pilot[4])
    comparison.write_bytes(pilot[6])
    out = tmp_path/"orchestrated-review.json"
    args = ["orchestrator", "--original-bundle", str(pilot[0]), "--original-sha256", pilot[1],
            "--later-bundle", str(pilot[2]), "--later-sha256", pilot[3],
            "--request", str(dataset), "--expected-request-sha256", pilot[5],
            "--comparison-request", str(comparison), "--comparison-request-sha256", pilot[7]]
    monkeypatch.setattr("sys.argv", args+["--output", str(out)])
    orch.main()
    before = out.read_bytes()
    assert b"OFFLINE_PAIRED_MODEL_REVIEW_ONLY" in before
    with pytest.raises(SystemExit) as error:
        orch.main()
    assert error.value.code == 2 and out.read_bytes() == before
    inside = pilot[2]/"review.json"
    monkeypatch.setattr("sys.argv", args+["--output", str(inside)])
    with pytest.raises(SystemExit) as error:
        orch.main()
    assert error.value.code == 2 and not inside.exists()
