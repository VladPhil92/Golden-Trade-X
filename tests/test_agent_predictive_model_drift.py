"""Historical drift tests, using synthetic windows and preserved evidence."""
import copy

import pytest

from scripts import agent_predictive_model_drift as drift
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_model_training_experiment import evidence, rows  # noqa: F401


def raw_rows(n):
    return [{"row_id":str(i),"features":{**dict.fromkeys(drift.eng.NUMERIC,1.),
             **{k:v[0] for k,v in drift.eng.CATEGORICAL.items()}}} for i in range(n)]


def test_feature_constant_shift_and_missingness():
    a=raw_rows(100)
    b=copy.deepcopy(a)
    name=drift.eng.NUMERIC[0]
    for row in b:
        row["features"][name]=2.
    for row in b[:20]:
        row["features"][name]=None
    result=drift.feature_drift(a,b)
    assert len(result["features"])==56
    detail=result["features"][name]
    assert detail["total_variation"]==pytest.approx(1.)
    assert detail["monitor_missing_rate"]==pytest.approx(.2)
    assert set(detail["review_flags"])=={"MISSINGNESS_SHIFT","FEATURE_DISTRIBUTION_SHIFT"}
    assert result["flagged_features"]==[name]


def test_frozen_reference_bins_and_insufficient_values():
    a=raw_rows(100)
    b=copy.deepcopy(a)
    name=drift.eng.NUMERIC[0]
    for i,row in enumerate(a):
        row["features"][name]=float(i)
    for i,row in enumerate(b):
        row["features"][name]=float(i+1000)
    detail=drift.feature_drift(a,b)["features"][name]
    assert detail["reference_edges"]==[24.,49.,74.]
    assert detail["total_variation"]==pytest.approx(.74)
    for row in b[:80]:
        row["features"][name]=None
    detail=drift.feature_drift(a,b)["features"][name]
    assert detail["total_variation"] is None
    assert detail["review_flags"]==["MISSINGNESS_SHIFT"]


def test_prediction_drift_and_outcome_loss_separated():
    _,a,b=rows()
    perfect=[([float(k==r["label"]) for k in drift.ml.CLASSES],float(r["volatility_expansion"])) for r in a]
    before=copy.deepcopy(perfect)
    result=drift.prediction_drift(a,b,perfect,perfect)
    assert not result["review_flags"]
    assert all(v==0 for v in result["metric_deltas"].values())
    for row in b:
        row["label"]=drift.ml.CLASSES[(drift.ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]
    result=drift.prediction_drift(a,b,perfect,perfect)
    assert result["distribution_distances"]["mean_primary_probability"]==0
    assert result["metric_deltas"]["multiclass_brier"]==2
    assert "LOSS_INCREASE:expansion_log_loss" in result["review_flags"]
    assert perfect==before


def test_same_fit_adapter_matches_original_report():
    train,reference,monitor=rows()
    body,diag=drift.experiment.compare_with_diagnostics(train,reference,monitor)
    assert body==drift.experiment.compare(train,reference,monitor)
    result=drift.prediction_drift(reference,monitor,diag["reference_predictions"],diag["monitor_predictions"])
    chosen=body["selection"]["candidate"]
    assert result["reference"]["metrics"]["multiclass_log_loss"]==pytest.approx(
        body["selection"]["validation_metrics"][chosen]["multiclass_log_loss"])
    assert result["monitor"]["metrics"]["expansion_log_loss"]==pytest.approx(
        body["final_metrics"][chosen]["expansion_log_loss"])


def test_preserved_insufficient_experiment_and_retained_digest(evidence):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=drift.experiment.report(folder,sha,raw,request_sha)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=drift.report(folder,sha,raw,request_sha,model["report_sha256"])
    assert result["status"]=="BLOCKED_BY_MODEL_EXPERIMENT"
    assert result["feature_drift"] is None and result["prediction_drift"] is None
    assert not result["automatic_retraining_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="experiment digest mismatch"):
        drift.report(folder,sha,raw,request_sha,"0"*64)


def test_cli_exclusive(evidence,tmp_path,monkeypatch):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=drift.experiment.report(folder,sha,raw,request_sha)
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"drift.json"
    monkeypatch.setattr("sys.argv",["drift","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--dataset-request",str(path),"--expected-request-sha256",request_sha,
                        "--expected-experiment-sha256",model["report_sha256"],"--output",str(out)])
    drift.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        drift.main()
    assert error.value.code==2 and out.read_bytes()==before
