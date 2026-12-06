"""Uncertainty diagnostics with synthetic model outputs and reconstructed fits."""
import copy

import pytest

from scripts import agent_uncertainty_intelligence as unc
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_model_training_experiment import evidence as evidence, rows


def test_entropy_disagreement_and_sparse_support():
    uniform=dict.fromkeys(unc.ml.MODELS,[.25]*4)
    h=unc.head(uniform,"LAPLACE",unc.ml.CLASSES,.8,100)
    assert h["normalized_entropy"]==pytest.approx(1.)
    assert h["normalized_js"]==pytest.approx(0.)
    assert not h["accepted_for_diagnostic"]
    confident=dict.fromkeys(unc.ml.MODELS,[.97,.01,.01,.01])
    h=unc.head(confident,"LAPLACE",unc.ml.CLASSES,.1,20)
    assert h["accepted_for_diagnostic"]
    assert h["prediction_set"]==[unc.ml.CLASSES[0]]
    assert "SPARSE_TRAINING_CONTEXT" in unc.head(confident,"LAPLACE",unc.ml.CLASSES,.1,19)["review_flags"]
    conflicting={k:([1.,0.,0.,0.] if i<3 else [0.,1.,0.,0.]) for i,k in enumerate(unc.ml.MODELS)}
    h=unc.head(conflicting,"LAPLACE",unc.ml.CLASSES,.1,100)
    assert h["normalized_js"]==pytest.approx(.5)
    assert "MODEL_DISAGREEMENT" in h["review_flags"]


def test_reference_quantiles_and_invalid_distribution():
    assert unc.quantile([i/10 for i in range(1,11)])==.9
    with pytest.raises(ValueError):
        unc.quantile([])
    with pytest.raises(ValueError,match="distribution"):
        unc.disagreement([[.9,.9],[.5,.5]])


def test_unresolved_origins_and_empty_selective_sample():
    _,reference,monitor=rows()
    p={k:[([.25]*4,.5)]*len(reference) for k in unc.ml.MODELS}
    frozen=unc.reference(reference,p,"LAPLACE")
    baseline={"conditional":{}}
    ledger=unc.screen(monitor,p,frozen,baseline)
    result=unc.assess(ledger,monitor[:50])
    for name in ("primary","expansion"):
        assert result[name]["eligible_count"]==100
        assert result[name]["resolved_count"]==50
        assert result[name]["accepted_resolved"]["error_rate"] is None
        assert result[name]["empirical_set_coverage"]==1.
    assert result["primary"]["mean_set_size"]==4.
    assert result["expansion"]["mean_set_size"]==2.


def test_actual_fit_and_monitor_label_isolation():
    train,reference,monitor=rows()
    model,diag=unc.experiment.compare_with_diagnostics(train,reference,monitor)
    extra=copy.deepcopy(monitor[-1])
    extra.update(row_id="unresolved",decision_at=extra["decision_at"]+7200)
    causal=[*monitor,extra]
    part={"features":[{"row_id":r["row_id"],"decision_at_utc":r["decision_at"],
                       "features":{"momentum_direction":r["contract"]["momentum_direction"],
                                   "timeframe_alignment":r["contract"]["alignment"]}} for r in causal],
          "matrix":[{"row_id":r["row_id"],"values":r["x"]} for r in causal]}
    diag.update(reference_rows=reference,monitor_rows=monitor,features={"partitions":{"monitor":part}})
    a=unc.analyze({"comparison":model},diag)
    assert len(a["monitor_ledger"])==101
    for row in monitor:
        row["label"]=unc.ml.CLASSES[(unc.ml.CLASSES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]
    b=unc.analyze({"comparison":model},diag)
    assert a["reference"]==b["reference"]
    assert a["monitor_ledger_sha256"]==b["monitor_ledger_sha256"]
    assert a["evaluation"]!=b["evaluation"]


def test_preserved_insufficient_and_digest_binding(evidence):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=unc.experiment.report(folder,sha,raw,request_sha)
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=unc.report(folder,sha,raw,request_sha,model["report_sha256"])
    assert result["status"]=="BLOCKED_BY_MODEL_EXPERIMENT"
    assert result["monitor_ledger"] is None
    assert not result["prediction_set_coverage_guaranteed"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="experiment digest mismatch"):
        unc.report(folder,sha,raw,request_sha,"0"*64)


def test_cli_exclusive(evidence,tmp_path,monkeypatch):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=unc.experiment.report(folder,sha,raw,request_sha)
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"uncertainty.json"
    monkeypatch.setattr("sys.argv",["unc","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--dataset-request",str(path),"--expected-request-sha256",request_sha,
                        "--expected-experiment-sha256",model["report_sha256"],"--output",str(out)])
    unc.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        unc.main()
    assert error.value.code==2 and out.read_bytes()==before
