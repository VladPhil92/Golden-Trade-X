"""Synthetic local sensitivity and utility trace regressions."""
import copy

import pytest

from scripts import agent_explainable_financial_intelligence as explain
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_model_training_experiment import evidence as evidence
from tests.test_agent_model_economic_integration import fixture
from tests.test_agent_strategy_selection import matched_training


def training():
    rows=[]
    for i in range(40):
        raw={**dict.fromkeys(explain.eng.NUMERIC,float(i)),
             **{k:v[i%len(v)] for k,v in explain.eng.CATEGORICAL.items()}}
        rows.append({"row_id":f"{i+1:064x}","decision_at_utc":i*7200,"features":raw})
    return {"features":rows,"labels":[{"row_id":r["row_id"],"status":"RESOLVED"} for r in rows]}


def test_donors_and_grouped_raw_sensitivity():
    part=training()
    donors=explain.donors(part)
    assert donors==[part["features"][i] for i in (0,20,39)]
    prep=explain.eng.fit(part["features"])
    row=part["features"][1]
    before=copy.deepcopy(row)
    base={"primary":dict.fromkeys(explain.ml.CLASSES,.25),"expansion":.5}
    conditional={"DOWN:ALIGNED_DOWN":{"primary":dict(zip(explain.ml.CLASSES,[.7,.1,.1,.1],strict=True)),
                                      "expansion":.8}}
    baseline={"baseline":base,"conditional":conditional}
    candidate="GTX_CONDITIONAL"
    prediction={"primary":{"probabilities":conditional["DOWN:ALIGNED_DOWN"]["primary"],"top":explain.ml.CLASSES[0]},
                "expansion":{"probabilities":{"EXPANSION":.8}}}
    result=explain.sensitivity(row,donors,prep,candidate,baseline,{},prediction)
    assert len(result["feature_sensitivity"])==56
    detail={v["feature"]:v for v in result["feature_sensitivity"]}
    assert detail["momentum_direction"]["mean_absolute_top_probability_change"]>0
    assert detail["timeframe_alignment"]["mean_absolute_expansion_probability_change"]>0
    assert all(detail[k]["mean_absolute_top_probability_change"]==0 for k in explain.eng.NUMERIC)
    assert row==before
    bad=copy.deepcopy(prediction)
    bad["expansion"]["probabilities"]["EXPANSION"]=.2
    with pytest.raises(ValueError,match="baseline prediction mismatch"):
        explain.sensitivity(row,donors,prep,candidate,baseline,{},bad)


def test_utility_decomposition_and_abstention():
    table=explain.sel.payoff_fit(matched_training())
    primary=dict.fromkeys(explain.ml.CLASSES,.25)
    result=explain.utility(primary,table)
    selected,scores=explain.econ.choose(primary,table)
    assert result["selected_arm"]==selected
    for k,v in result["arms"].items():
        assert v["utility_r"]==pytest.approx(scores[k])
        assert sum(t["utility_contribution_r"] for t in v["class_terms"])==pytest.approx(scores[k])
    for arm in table["payoffs"].values():
        for v in arm.values():
            v["mean_net_r"]=v["mean_downside_r"]=0.
    result=explain.utility(primary,table)
    assert result["selected_arm"]==explain.sel.ABSTAIN
    assert result["reason"]=="NO_POSITIVE_ELIGIBLE_UTILITY"


def test_economic_report_decisions_reconstructed():
    comparison,*_=fixture()
    model={"report_sha256":"a"*64,"status":"HISTORICAL_THREE_WINDOW_EXPERIMENT_SCORED",
           "source":{},"checkpoints":{},"evidence_manifest_sha256":"b"*64,"dataset_request_sha256":"c"*64,
           "comparison":comparison}
    payoffs=explain.sel.payoff_fit(matched_training())
    frozen=explain.econ.freeze_decisions(comparison,payoffs)
    obj={"schema":1,"model":explain.econ.MODEL,"model_experiment_report_sha256":model["report_sha256"],
         "model_experiment_status":model["status"],**{k:model[k] for k in ("source","checkpoints","evidence_manifest_sha256","dataset_request_sha256")},
         "comparison":{"frozen_payoffs":payoffs,"frozen_decisions":frozen,"frozen_decisions_sha256":scenario.sha(frozen)},
         "new_order_authorized":False,"profitability_verified":False}
    def pack(obj):
        obj.pop("report_sha256",None)
        obj["report_sha256"]=scenario.sha(obj)
        raw=preserve.encoded(obj)
        return raw,preserve.digest(raw)
    raw,digest=pack(obj)
    assert explain.economic_binding(raw,digest,model)==(payoffs,frozen)
    with pytest.raises(ValueError,match="byte digest"):
        explain.economic_binding(raw+b" ",digest,model)
    obj["comparison"]["frozen_decisions"][next(iter(frozen))]["arms"]["SELECTED_MODEL"]="OTHER"
    with pytest.raises(ValueError,match="decision reconstruction"):
        explain.economic_binding(*pack(obj),model)


def test_request_bounds_and_duplicate_origins():
    obj={"schema":1,"experiment_report_sha256":"a"*64,"row_ids":["b"*64],"economic_report_sha256":None}
    raw=scenario.encoded(obj)
    assert explain.request(raw,preserve.digest(raw))==obj
    obj["row_ids"]*=2
    raw=scenario.encoded(obj)
    with pytest.raises(ValueError,match="origin list"):
        explain.request(raw,preserve.digest(raw))


def arguments(evidence):
    folder,sha,request=evidence
    raw=scenario.encoded(request)
    req_sha=preserve.digest(raw)
    model=explain.experiment.report(folder,sha,raw,req_sha)
    exp=scenario.encoded({"schema":1,"experiment_report_sha256":model["report_sha256"],
                          "row_ids":["a"*64],"economic_report_sha256":None})
    return folder,sha,raw,req_sha,exp,preserve.digest(exp)


def test_preserved_insufficient_and_digest_binding(evidence):
    args=arguments(evidence)
    before={p.name:p.read_bytes() for p in args[0].iterdir()}
    result=explain.report(*args)
    assert result["status"]=="BLOCKED_BY_MODEL_EXPERIMENT"
    assert result["explanations"] is None
    assert not result["new_order_authorized"]
    assert not result["causal_feature_influence_verified"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={p.name:p.read_bytes() for p in args[0].iterdir()}
    with pytest.raises(ValueError,match="explanation request digest"):
        explain.report(*args[:-1],"0"*64)


def test_cli_exclusive(evidence,tmp_path,monkeypatch):
    folder,sha,raw,req_sha,exp,exp_sha=arguments(evidence)
    a,b=tmp_path/"dataset.json",tmp_path/"explanation.json"
    a.write_bytes(raw)
    b.write_bytes(exp)
    out=tmp_path/"review.json"
    monkeypatch.setattr("sys.argv",["explain","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--dataset-request",str(a),"--expected-request-sha256",req_sha,
                        "--explanation-request",str(b),"--expected-explanation-sha256",exp_sha,
                        "--output",str(out)])
    explain.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        explain.main()
    assert error.value.code==2 and out.read_bytes()==before
