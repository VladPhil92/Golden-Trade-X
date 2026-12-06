"""Synthetic additive learning and retention regressions."""
import copy

import pytest

from scripts import agent_controlled_incremental_learning as inc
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
    for n in (200,100,100,100):
        rows=synthetic_rows(n)
        for i,row in enumerate(rows):
            seq+=1
            row.update(event_hash=f"{seq:064x}",decision_at=start+i*7200,status="RESOLVED")
        result.append(rows)
        start=rows[-1]["decision_at"]+inc.prob.EMBARGO
    return result


def test_exact_additive_fit_and_immutability():
    train,_,update,_=windows()
    old=inc.accumulate(None,train)
    before=copy.deepcopy(old)
    new=inc.accumulate(old,update)
    expected=inc.prob.fit(train+update)
    assert inc.distribution(new)=={k:expected[k] for k in ("baseline","conditional")}
    assert new["global"]["count"]==300
    assert old==before and old["global"]["count"]==200
    assert inc.accumulate(inc.accumulate(old,update[:50]),update[50:])==new
    with pytest.raises(ValueError,match="duplicate or unordered"):
        inc.accumulate(new,update)


def test_holdout_labels_do_not_change_model_versions():
    data=windows()
    a=inc.learn(data)
    assert a["evaluation"] is not None
    assert a["retention"]["frozen_metrics"]["count"]==100
    for rows in (data[1],data[3]):
        for row in rows:
            row["label"]=scenario.OUTCOMES[(scenario.OUTCOMES.index(row["label"])+1)%4]
            row["volatility_expansion"]=not row["volatility_expansion"]
    b=inc.learn(data)
    for key in ("frozen_state_sha256","updated_state_sha256","updated_probability_sha256"):
        assert a[key]==b[key]
    assert a["evaluation"]["paired_ledger"]!=b["evaluation"]["paired_ledger"]


def test_sample_gates_and_origin_reuse():
    data=windows()
    data[2]=data[2][:20]
    assert inc.learn(data)["updated_state"] is None
    data=windows()
    data[3]=data[3][:20]
    result=inc.learn(data)
    assert result["evaluation"] is None and result["review_checks"] is None
    data=windows()
    data[3][0]["event_hash"]=data[0][0]["event_hash"]
    with pytest.raises(ValueError,match="reuse"):
        inc.learn(data)


def test_retention_gate_on_adverse_update():
    data=windows()
    # Shift the context-to-label relationship in the update batch.
    for row in data[2]:
        row["label"]=scenario.OUTCOMES[(scenario.OUTCOMES.index(row["label"])+1)%4]
        row["volatility_expansion"]=not row["volatility_expansion"]
    result=inc.learn(data)
    assert result["status"]=="INCREMENTAL_REVIEW_CRITERIA_NOT_MET"
    assert not all(result["review_checks"].values())


@pytest.fixture
def pilot(tmp_path):
    j=Journal(tmp_path/"source.sqlite")
    j.initialize(CONFIG,NOW-100)
    pins=[]
    for i in range(4):
        archive(j,f"archive-{i}",payload(NOW+i*2*86400))
        pins.append(pin(j))
    folder=tmp_path/"evidence"
    _,sha=preserve.create(j.path,folder,req(SOURCE),NOW+8*86400)
    raw=scenario.encoded({"schema":1,"source":SOURCE,**dict(zip(inc.PINS,pins,strict=True))})
    return folder,sha,raw


def test_preserved_insufficient_and_request_binding(pilot):
    folder,sha,raw=pilot
    before={p.name:p.read_bytes() for p in folder.iterdir()}
    result=inc.report(folder,sha,raw,preserve.digest(raw))
    assert result["status"]=="INSUFFICIENT_INCREMENTAL_EVIDENCE"
    assert result["comparison"]["updated_state"] is None
    assert not result["new_order_authorized"]
    assert not result["automatic_model_promotion_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError,match="request digest"):
        inc.report(folder,sha,raw,"0"*64)
    obj=inc.request(raw)
    obj["update_checkpoint"]=obj["retention_checkpoint"]
    with pytest.raises(ValueError,match="must increase"):
        inc.request(scenario.encoded(obj))


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    folder,sha,raw=pilot
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"incremental.json"
    monkeypatch.setattr("sys.argv",["inc","--bundle",str(folder),"--expected-manifest-sha256",sha,
                        "--request",str(path),"--expected-request-sha256",preserve.digest(raw),"--output",str(out)])
    inc.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        inc.main()
    assert error.value.code==2 and out.read_bytes()==before
