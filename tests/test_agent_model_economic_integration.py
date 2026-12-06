"""Synthetic model economic policy regressions, not market profitability evidence."""
import copy

import pytest

from scripts import agent_model_economic_integration as econ
from scripts import agent_model_training_experiment as exp
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_historical_training_dataset import setup
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_selection import matched_training
from tests.test_agent_strategy_ensemble import dataset


def fixture():
    rows=[]
    predictions=[]
    witnesses=[]
    matched=[]
    for i in range(100):
        t=NOW+30*86400+i*7200
        rid=f"{i+1:064x}"
        label=econ.ml.CLASSES[i%4]
        row={"event_hash":rid,"seq":i+2,"observed_at":t,"decision_at":t,
             "status":"RESOLVED","label":label,"volatility_expansion":bool(i%2),
             "outcome_available_at":t+4500,
             "outcome_evidence":[{"seq":i+103+j,"event_hash":f"{i+103+j:064x}"} for j in range(4)],
             "contract":{"horizon":{"start_utc":t+900,"end_utc":t+4500},
                         "levels":{"anchor_close":100.,"lower":90.,"upper":110.},
                         "momentum_direction":"UP","alignment":"ALIGNED_UP","m15_quality_flags":[]}}
        rows.append(row)
        predictions.append({"row_id":rid,"decision_at_utc":t,"probabilities":{
            "LAPLACE":{"primary":dict.fromkeys(econ.ml.CLASSES,.25),"expansion":.5},
            "GTX_CONDITIONAL":{"primary":dict.fromkeys(econ.ml.CLASSES,.25),"expansion":.5},
            "LOGISTIC":{"primary":{k:.7 if k==label else .1 for k in econ.ml.CLASSES},"expansion":.5}}})
        matched.append({"origin":row,"decision_utc":t+900,"shadow_observed_utc":t+900,
                        "values":{**dict.fromkeys(econ.sel.STRATEGIES,1.),econ.sel.ABSTAIN:0.},
                        "directions":{**dict.fromkeys(econ.sel.STRATEGIES,1),econ.sel.ABSTAIN:0}})
    final_pin={"seq":300,"event_hash":"a"*64}
    data={"rows":rows,"cutoff":rows[-1]["outcome_available_at"]}
    for row in rows:
        f=econ.dataset.feature_row(row)
        witnesses.append({"row_id":f["row_id"],"origin_seq":f["origin_seq"],
                          "horizon_start_utc":f["horizon_start_utc"],"horizon_end_utc":f["horizon_end_utc"],
                          "origin_contract_sha256":f["origin_contract_sha256"],
                          "label":econ.dataset.label_row(row,final_pin,data["cutoff"])})
    comparison={"selection":{"candidate":"LOGISTIC"},"final_predictions":predictions,
                "final_outcome_witnesses":witnesses,"final_predictions_sha256":scenario.sha(predictions),
                "final_outcome_witnesses_sha256":scenario.sha(witnesses)}
    return comparison,data,final_pin,{"rows":matched,"eligible":100,"matched":100,"coverage":1.,"exclusions":{}}


def test_expected_utility_and_cash_ties():
    payoffs=econ.sel.payoff_fit(matched_training())
    p=dict.fromkeys(econ.ml.CLASSES,.25)
    selected,scores=econ.choose(p,payoffs)
    assert selected in econ.sel.STRATEGIES
    assert scores[econ.sel.ABSTAIN]==0
    for table in payoffs["payoffs"].values():
        for item in table.values():
            item["mean_net_r"]=item["mean_downside_r"]=0.
    assert econ.choose(p,payoffs)[0]==econ.sel.ABSTAIN
    with pytest.raises(ValueError,match="distribution"):
        econ.choose(dict.fromkeys(econ.ml.CLASSES,.4),payoffs)


def test_final_returns_do_not_change_frozen_choices(monkeypatch):
    comparison,data,pin_,matched=fixture()
    monkeypatch.setattr(econ.sel,"match",lambda *a,**k:matched)
    result=econ.compare(comparison,matched_training(),data,{},None,SOURCE,pin_,0)
    assert result["status"]=="HISTORICAL_MODEL_POLICY_COMPARISON"
    assert len(result["decision_ledger"])==100
    assert result["metrics"][econ.sel.ABSTAIN]["sum_net_r"]==0
    for row in matched["rows"]:
        for arm in econ.sel.STRATEGIES:
            row["values"][arm]=-2.
    changed=econ.compare(comparison,matched_training(),data,{},None,SOURCE,pin_,0)
    assert changed["frozen_decisions_sha256"]==result["frozen_decisions_sha256"]
    assert changed["metrics"]!=result["metrics"]
    assert [r["selected_arms"] for r in changed["decision_ledger"]]==[r["selected_arms"] for r in result["decision_ledger"]]


def test_missing_match_and_witness_binding(monkeypatch):
    comparison,data,pin_,matched=fixture()
    matched["rows"]=matched["rows"][:79]
    matched.update(matched=79,coverage=.79)
    monkeypatch.setattr(econ.sel,"match",lambda *a,**k:matched)
    result=econ.compare(comparison,matched_training(),data,{},None,SOURCE,pin_,0)
    assert result["metrics"] is None
    assert result["final_match"]["matched"]==79
    bad=copy.deepcopy(comparison)
    bad["final_outcome_witnesses"][0]["origin_seq"]+=1
    bad["final_outcome_witnesses_sha256"]=scenario.sha(bad["final_outcome_witnesses"])
    with pytest.raises(ValueError,match="witness mismatch"):
        econ.compare(bad,matched_training(),data,{},None,SOURCE,pin_,0)
    bad=copy.deepcopy(comparison)
    bad["final_predictions"][0]["probabilities"]["LOGISTIC"]["expansion"]=.8
    with pytest.raises(ValueError,match="ledger digest"):
        econ.freeze_decisions(bad,econ.sel.payoff_fit(matched_training()))


def test_insufficient_training_does_not_read_final(monkeypatch):
    train=matched_training()
    train["coverage"]=.5
    def forbidden(*args,**kwargs):
        raise AssertionError("unexpected final replay")
    monkeypatch.setattr(econ.sel,"match",forbidden)
    result=econ.compare({},train,{},None,None,SOURCE,None,0)
    assert result["metrics"] is None
    assert result["final_match"] is None


def test_preserved_experiment_digest_and_plan(tmp_path,monkeypatch):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    request=setup(j)
    archive(j,"e",payload(NOW+3*86400+18000))
    archive(j,"f",payload(NOW+3*86400+22500))
    request["monitor_checkpoint"]=pin(j)
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+4*86400)
    raw=scenario.encoded(request)
    request_sha=preserve.digest(raw)
    model=exp.report(folder,sha,raw,request_sha)
    plan={"schema":1,"source":SOURCE,"clock_id":"TEST","training_checkpoint":request["training_checkpoint"],
          "evaluation_checkpoint":request["monitor_checkpoint"]}
    inputs=(scenario.encoded(plan),*dataset()[:4])
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    def forbidden(*args,**kwargs):
        raise AssertionError("unexpected replay")
    monkeypatch.setattr(econ.sel,"replay_inputs",forbidden)
    result=econ.report(folder,sha,raw,request_sha,model["report_sha256"],inputs)
    assert result["status"]=="BLOCKED_BY_MODEL_EXPERIMENT"
    assert result["comparison"] is None
    assert not result["new_order_authorized"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="retained model experiment digest mismatch"):
        econ.report(folder,sha,raw,request_sha,"0"*64,inputs)
    bad=dict(plan,evaluation_checkpoint=request["evaluation_checkpoint"])
    with pytest.raises(ValueError,match="economic plan must match"):
        econ.report(folder,sha,raw,request_sha,model["report_sha256"],(scenario.encoded(bad),*inputs[1:]))
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"economics.json"
    args=[]
    for name,value in zip(econ.INPUT_NAMES,inputs,strict=True):
        target=tmp_path/name
        target.write_bytes(value)
        args.extend(["--"+name.replace("_","-"),str(target)])
    monkeypatch.setattr("sys.argv",["economics","--bundle",str(folder),"--expected-manifest-sha256",sha,
                         "--dataset-request",str(path),"--expected-request-sha256",request_sha,
                         "--expected-experiment-sha256",model["report_sha256"],"--output",str(out),*args])
    econ.main()
    saved=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        econ.main()
    assert error.value.code==2 and out.read_bytes()==saved
