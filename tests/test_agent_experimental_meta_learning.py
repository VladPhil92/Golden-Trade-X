"""Synthetic episodic learning-rule research regressions."""
import copy

import pytest

from scripts import agent_experimental_meta_learning as meta
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin, synthetic_rows
from tests.test_agent_semantic_memory import NOW, archive, payload


def windows():
    result=[]
    start=NOW
    seq=0
    for n in (200,100,100,100,100,100,100):
        rows=synthetic_rows(n)
        for i,row in enumerate(rows):
            seq+=1
            row.update(event_hash=f"{seq:064x}",decision_at=start+i*7200,status="RESOLVED")
        result.append(rows)
        start=rows[-1]["decision_at"]+meta.prob.EMBARGO
    return result


def shift(rows):
    for row in rows:
        row["label"]=scenario.OUTCOMES[(scenario.OUTCOMES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]


def test_candidate_models_and_state_immutability():
    train,update,*_=windows()
    state=meta.inc.accumulate(None,train)
    before=copy.deepcopy(state)
    cumulative,models=meta.candidates(state,update)
    assert state==before
    assert cumulative["global"]["count"]==300
    assert set(models)==set(meta.METHODS)
    assert models["CUMULATIVE"]==meta.inc.distribution(cumulative)
    assert models["FROZEN_HISTORY"]==meta.inc.distribution(state)
    for model in models.values():
        assert sum(model["baseline"]["primary"].values())==pytest.approx(1.)
        for p in model["conditional"].values():
            assert sum(p["primary"].values())==pytest.approx(1.)
    # Context known only in one model falls back to the other's marginal prior.
    a=copy.deepcopy(models["FROZEN_HISTORY"])
    b=copy.deepcopy(models["RECENT_ONLY"])
    key=next(iter(b["conditional"]))
    del a["conditional"][key]
    p=meta.blend(a,b)["conditional"][key]
    assert p["expansion"]==pytest.approx((a["baseline"]["expansion"]+b["conditional"][key]["expansion"])/2)


def test_final_test_isolated_from_method_selection_and_predictions():
    data=windows()
    first=meta.learn(data)
    assert first["status"]=="HISTORICAL_META_LEARNING_COMPARISON"
    assert len(first["meta_episodes"])==2
    selection=first["selection"]
    assert selection["method"]==min(meta.METHODS,key=lambda k:(selection["objectives"][k],meta.METHODS.index(k)))
    shift(data[-1])
    second=meta.learn(data)
    assert first["selection"]==second["selection"]
    assert first["final"]["model_sha256"]==second["final"]["model_sha256"]
    assert first["final"]["predictions_sha256"]==second["final"]["predictions_sha256"]
    assert first["final"]["metrics"]!=second["final"]["metrics"]


def test_meta_test_labels_never_update_shared_history():
    data=windows()
    first=meta.learn(data)
    shift(data[2])
    shift(data[4])
    second=meta.learn(data)
    for a,b in zip(first["meta_episodes"],second["meta_episodes"],strict=True):
        for key in ("prior_state_sha256","updated_state_sha256","model_sha256","predictions_sha256"):
            assert a[key]==b[key]
    assert first["final"]["updated_state_sha256"]==second["final"]["updated_state_sha256"]
    assert first["meta_episodes"][0]["metrics"]!=second["meta_episodes"][0]["metrics"]


def test_sample_and_chronology_gates():
    data=windows()
    data[4]=data[4][:10]
    assert meta.learn(data)["selection"] is None
    data=windows()
    data[-1]=data[-1][:10]
    result=meta.learn(data)
    assert result["selection"] is not None and result["final"] is None
    data=windows()
    data[-1][0]["event_hash"]=data[0][0]["event_hash"]
    with pytest.raises(ValueError,match="origin reuse"):
        meta.learn(data)


@pytest.fixture
def pilot(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    pins=[]
    for i in range(7):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+15*86400)
    raw=scenario.encoded({"schema":1,"source":SOURCE,**dict(zip(meta.PINS,pins,strict=True))})
    return folder,sha,raw


def test_preserved_insufficient_and_request_binding(pilot):
    folder,sha,raw=pilot
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=meta.report(folder,sha,raw,preserve.digest(raw))
    assert result["status"]=="INSUFFICIENT_META_LEARNING_EVIDENCE"
    assert len(result["partitions"])==7
    assert result["comparison"]["selection"] is None
    assert not result["automatic_learning_rule_change_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="request digest"):
        meta.report(folder,sha,raw,"0"*64)
    obj=meta.request(raw)
    obj[meta.PINS[-1]]=obj[meta.PINS[-2]]
    with pytest.raises(ValueError,match="must increase"):
        meta.request(scenario.encoded(obj))


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    folder,sha,raw=pilot
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"meta.json"
    monkeypatch.setattr("sys.argv",["meta","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--request",str(path),"--expected-request-sha256",preserve.digest(raw),"--output",str(out)])
    meta.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        meta.main()
    assert error.value.code==2 and out.read_bytes()==before
