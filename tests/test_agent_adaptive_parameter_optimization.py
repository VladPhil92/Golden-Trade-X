"""Synthetic optimization regressions; no live market performance claims."""
import copy

import pytest

from scripts import agent_adaptive_parameter_optimization as opt
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_contextual_strategy_selection import context, sample
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_strategy_ensemble import dataset


def windows():
    training,index=sample()
    training.update(eligible=200,matched=200,exclusions={})
    cohorts=[{"rows":[r["origin"] for r in training["rows"]],
              "cutoff":training["rows"][-1]["origin"]["decision_at"]+4500}]
    matches=[training]
    indexes=[index]
    starts=[NOW]
    for j in range(2):
        start=cohorts[-1]["cutoff"]+opt.prob.EMBARGO
        rows=copy.deepcopy(training["rows"][:100])
        indexes.append({})
        for i,row in enumerate(rows):
            origin=row["origin"]
            seq=201+j*100+i
            origin.update(seq=seq,event_hash=f"{seq:064x}",decision_at=start+i*7200)
            indexes[-1][origin["event_hash"]]=context(origin,opt.ctx.CONTEXTS[0])
        cohorts.append({"rows":[r["origin"] for r in rows],"cutoff":rows[-1]["origin"]["decision_at"]+4500})
        matches.append({"rows":rows,"eligible":100,"matched":100,"coverage":1.,"exclusions":{}})
        starts.append(start)
    return cohorts,indexes,matches,starts


def test_grid_and_default_parameters():
    assert len(opt.GRID)==len(set(opt.GRID))==18
    assert opt.GRID[0]==opt.BASE
    training,index=sample()
    frozen=opt.ctx.fit_payoffs(training,index)
    fit=opt.prob.fit([r["origin"] for r in training["rows"]])
    origin=training["rows"][0]["origin"]
    result=opt.decisions([origin],index,fit,{20:frozen},opt.BASE)[origin["event_hash"]]
    original=opt.ctx.decide(origin,index,fit,frozen)
    assert result["arm"]==original["contextual_arm"]
    assert result["utility_r"]==original["contextual_utility_r"]
    assert opt.ctx.fit_payoffs(training,index,shrinkage=20)==frozen
    with pytest.raises(ValueError,match="shrinkage"):
        opt.ctx.fit_payoffs(training,index,shrinkage=0)


def test_final_return_isolation(monkeypatch):
    cohorts,indexes,matches,starts=windows()
    monkeypatch.setattr(opt.sel,"match",lambda d,*a,**k:matches[next(i for i,c in enumerate(cohorts) if d is c)])
    args=(cohorts,indexes,{},None,0,starts)
    first=opt.optimize(*args)
    assert first["status"]=="HISTORICAL_PARAMETER_COMPARISON"
    assert len(first["validation_grid"])==18
    assert first["selection"]["validation_objective_r"]>=first["selection"]["baseline_validation_objective_r"]
    for row in matches[-1]["rows"]:
        for arm in opt.sel.STRATEGIES:
            row["values"][arm]=-4.
    second=opt.optimize(*args)
    assert second["selection"]==first["selection"]
    assert second["final_decisions_sha256"]==first["final_decisions_sha256"]
    assert second["final_metrics"]!=first["final_metrics"]
    matches[-1]["coverage"]=.79
    assert opt.optimize(*args)["final_metrics"] is None


def test_validation_gate_and_ties(monkeypatch):
    cohorts,indexes,matches,starts=windows()
    calls=[]
    def match(data,*args,**kwargs):
        i=next(i for i,c in enumerate(cohorts) if c is data)
        calls.append(i)
        return matches[i]
    monkeypatch.setattr(opt.sel,"match",match)
    matches[1]["coverage"]=.79
    result=opt.optimize(cohorts,indexes,{},None,0,starts)
    assert result["selection"] is None and calls==[0,1]
    matches[1]["coverage"]=1.
    for row in matches[1]["rows"]:
        row["values"]=dict.fromkeys(opt.sel.ARMS,0.)
    result=opt.optimize(cohorts,indexes,{},None,0,starts)
    assert result["selection"]["parameters"]==list(opt.BASE)


@pytest.fixture
def pilot(tmp_path):
    j=Journal(tmp_path/"journal.sqlite")
    j.initialize(CONFIG,NOW-100)
    pins=[]
    for i in range(4):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+8*86400)
    obj={"schema":1,"source":SOURCE,**dict(zip(opt.PINS,pins,strict=True))}
    raw=scenario.encoded(obj)
    plan=scenario.encoded({"schema":1,"source":SOURCE,"clock_id":"TEST",
                           "training_checkpoint":pins[1],"evaluation_checkpoint":pins[3]})
    return folder,sha,raw,(plan,*dataset()[:4])


def test_insufficient_reference_blocks_replay(pilot,monkeypatch):
    folder,sha,raw,inputs=pilot
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    def forbidden(*args,**kwargs):
        raise AssertionError("unexpected replay")
    monkeypatch.setattr(opt.sel,"replay_inputs",forbidden)
    result=opt.report(folder,sha,raw,preserve.digest(raw),inputs)
    assert result["status"]=="INSUFFICIENT_REGIME_REFERENCE"
    assert not result["replay_contract_validated"]
    assert not result["automatic_parameter_change_authorized"]
    assert not result["new_order_authorized"]
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    assert result.pop("report_sha256")==scenario.sha(result)


def test_request_and_plan_binding(pilot):
    folder,sha,raw,inputs=pilot
    with pytest.raises(ValueError,match="request digest"):
        opt.report(folder,sha,raw,"0"*64,inputs)
    plan=opt.sel.parse_plan(inputs[0])
    plan["source"]=dict(SOURCE,server="OTHER")
    with pytest.raises(ValueError,match="plan mismatch"):
        opt.report(folder,sha,raw,preserve.digest(raw),(scenario.encoded(plan),*inputs[1:]))
    obj=opt.request(raw)
    obj["validation_checkpoint"]=obj["training_checkpoint"]
    with pytest.raises(ValueError,match="must increase"):
        opt.request(scenario.encoded(obj))


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    folder,sha,raw,inputs=pilot
    args=[]
    for name,value in (("request",raw),*zip(opt.ctx.INPUT_NAMES,inputs,strict=True)):
        path=tmp_path/name
        path.write_bytes(value)
        args.extend(["--"+name.replace("_","-"),str(path)])
    out=tmp_path/"optimization.json"
    monkeypatch.setattr("sys.argv",["opt",*args,"--bundle",str(folder),
                        "--expected-manifest-sha256",sha,"--expected-request-sha256",preserve.digest(raw),
                        "--output",str(out)])
    opt.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        opt.main()
    assert error.value.code==2 and out.read_bytes()==before
