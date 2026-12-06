"""Synthetic contextual strategy research regressions."""
import copy

import pytest

from scripts import agent_contextual_strategy_selection as ctx
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_selection import matched_training
from tests.test_agent_strategy_ensemble import dataset


def context(origin,value):
    return {"checkpoint":{"seq":origin["seq"],"event_hash":origin["event_hash"]},
            "decision_at_utc":origin["decision_at"],"context":value}


def sample():
    training=matched_training()
    index={}
    for i,row in enumerate(training["rows"]):
        origin=row["origin"]
        origin.update(seq=i+1,event_hash=f"{i+1:064x}",status="RESOLVED")
        row["values"][ctx.sel.ABSTAIN]=0.
        index[origin["event_hash"]]=context(origin,ctx.CONTEXTS[0] if i<100 else ctx.CONTEXTS[1])
    return training,index


def test_shrinkage_and_sparse_fallback():
    training,index=sample()
    fitted=ctx.fit_payoffs(training,index)
    arm=ctx.sel.STRATEGIES[0]
    label=scenario.OUTCOMES[0]
    assert fitted["contexts"][ctx.CONTEXTS[0]]["payoffs"][arm][label]["count"]==25
    for i,row in enumerate(training["rows"][:100]):
        row["values"][arm]=float(i%4)+4.
    fitted=ctx.fit_payoffs(training,index)
    prior=fitted["pooled"]["payoffs"][arm][label]["mean_net_r"]
    assert fitted["contexts"][ctx.CONTEXTS[0]]["payoffs"][arm][label]["mean_net_r"]==pytest.approx((25*4+20*prior)/45)
    model=ctx.prob.fit([r["origin"] for r in training["rows"]])
    origin=training["rows"][0]["origin"]
    assert ctx.decide(origin,{},model,fitted)["contextual_arm"]==ctx.decide(origin,{},model,fitted)["pooled_arm"]
    sparse={origin["event_hash"]:context(origin,ctx.CONTEXTS[0])}
    frozen=ctx.fit_payoffs(training,sparse)
    assert frozen["contexts"][ctx.CONTEXTS[0]]["payoffs"]=={}


def test_pending_context_and_identity():
    origin={"seq":3,"event_hash":"a"*64,"decision_at":NOW}
    row={"origin_checkpoint":{"seq":3,"event_hash":"a"*64},"decision_at_utc":NOW,
         "confirmed_context":ctx.CONTEXTS[0],"transition_pending":True}
    index=ctx.contexts([row])
    assert ctx.context_at(origin,index) is None
    row["transition_pending"]=False
    index=ctx.contexts([row])
    assert ctx.context_at(origin,index)==ctx.CONTEXTS[0]
    with pytest.raises(ValueError,match="origin mismatch"):
        ctx.context_at(dict(origin,decision_at=NOW+1),index)
    with pytest.raises(ValueError,match="duplicate"):
        ctx.contexts([row,row])


def test_evaluation_returns_cannot_change_choices(monkeypatch):
    training,train_index=sample()
    training.update(eligible=200,matched=200,exclusions={})
    train_rows=[r["origin"] for r in training["rows"]]
    cutoff=train_rows[-1]["decision_at"]+4500
    start=cutoff+ctx.prob.EMBARGO
    holdout=copy.deepcopy(training["rows"][:100])
    test_index={}
    for i,row in enumerate(holdout):
        origin=row["origin"]
        origin.update(seq=201+i,event_hash=f"{201+i:064x}",decision_at=start+i*7200)
        test_index[origin["event_hash"]]=context(origin,ctx.CONTEXTS[0])
    test_rows=[r["origin"] for r in holdout]
    final={"rows":holdout,"eligible":100,"matched":100,"coverage":1.,"exclusions":{}}
    train_data={"rows":train_rows,"cutoff":cutoff}
    test_data={"rows":test_rows,"cutoff":test_rows[-1]["decision_at"]+4500}
    monkeypatch.setattr(ctx.sel,"match",lambda data,*args,**kwargs:training if data is train_data else final)
    args=(train_data,test_data,train_index,test_index,{},None,0,NOW,start)
    a=ctx.compare(*args)
    assert a["status"]=="HISTORICAL_CONTEXTUAL_POLICY_COMPARISON"
    assert a["metrics"][ctx.sel.ABSTAIN]["sum_net_r"]==0
    for row in holdout:
        for arm in ctx.sel.STRATEGIES:
            row["values"][arm]=-3.
    b=ctx.compare(*args)
    assert a["decisions_sha256"]==b["decisions_sha256"]
    assert a["frozen_payoffs"]==b["frozen_payoffs"]
    assert a["metrics"]!=b["metrics"]
    final["coverage"]=.79
    assert ctx.compare(*args)["metrics"] is None


@pytest.fixture
def pilot(tmp_path):
    j=Journal(tmp_path/"journal.sqlite")
    j.initialize(CONFIG,NOW-100)
    archive(j,"a",payload(NOW))
    a=pin(j)
    archive(j,"b",payload(NOW+2*86400))
    b=pin(j)
    archive(j,"c",payload(NOW+4*86400))
    c=pin(j)
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+5*86400)
    raw=scenario.encoded({"schema":1,"source":SOURCE,"regime_checkpoint":a,
                          "training_checkpoint":b,"evaluation_checkpoint":c})
    plan=scenario.encoded({"schema":1,"source":SOURCE,"clock_id":"TEST",
                           "training_checkpoint":b,"evaluation_checkpoint":c})
    return folder,sha,raw,(plan,*dataset()[:4])


def test_insufficient_regime_reference_blocks_replay(pilot,monkeypatch):
    folder,sha,raw,inputs=pilot
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    def forbidden(*args,**kwargs):
        raise AssertionError("unexpected replay")
    monkeypatch.setattr(ctx.sel,"replay_inputs",forbidden)
    result=ctx.report(folder,sha,raw,preserve.digest(raw),inputs)
    assert result["status"]=="INSUFFICIENT_REGIME_REFERENCE"
    assert result["comparison"] is None
    assert not result["replay_contract_validated"]
    assert not result["new_order_authorized"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    assert result.pop("report_sha256")==scenario.sha(result)


def test_request_and_replay_plan_binding(pilot):
    folder,sha,raw,inputs=pilot
    with pytest.raises(ValueError,match="request digest"):
        ctx.report(folder,sha,raw,"0"*64,inputs)
    plan=ctx.sel.parse_plan(inputs[0])
    plan["source"]=dict(SOURCE,server="OTHER")
    with pytest.raises(ValueError,match="plan mismatch"):
        ctx.report(folder,sha,raw,preserve.digest(raw),(scenario.encoded(plan),*inputs[1:]))
    obj=ctx.request(raw)
    obj["regime_checkpoint"]=obj["training_checkpoint"]
    with pytest.raises(ValueError,match="must increase"):
        ctx.request(scenario.encoded(obj))


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    folder,sha,raw,inputs=pilot
    args=[]
    for name,value in (("request",raw),*zip(ctx.INPUT_NAMES,inputs,strict=True)):
        path=tmp_path/name
        path.write_bytes(value)
        args.extend(["--"+name.replace("_","-"),str(path)])
    out=tmp_path/"context.json"
    monkeypatch.setattr("sys.argv",["context",*args,"--bundle",str(folder),
                        "--expected-manifest-sha256",sha,"--expected-request-sha256",preserve.digest(raw),
                        "--output",str(out)])
    ctx.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        ctx.main()
    assert error.value.code==2 and out.read_bytes()==before
