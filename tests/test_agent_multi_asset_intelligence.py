"""Synthetic multi-asset matrix regressions, including original preserved archives."""
import copy
import math

import pytest

from scripts import agent_multi_asset_intelligence as multi
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world
from tests.test_agent_backup_integrity import CONFIG
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_probabilistic_intelligence import SOURCE, pin
from tests.test_agent_semantic_memory import NOW, archive, payload

START=NOW//900*900-900


def point(close,price,delay=10):
    return {"close":price,"close_utc":close,"archived_at_utc":close+delay}


def test_common_adjacent_returns_and_gap():
    a,b,c,d=[START+i*900 for i in range(1,5)]
    result=multi.align({"BTCUSD":{t:point(t,v) for t,v in zip((a,b,c,d),(100,110,120,130),strict=True)},
                        "GOLD":{t:point(t,v) for t,v in zip((a,b,d),(200,210,230),strict=True)}},START,d)
    assert result["scheduled_closes"]==4
    assert result["observed_closes"]=={"BTCUSD":4,"GOLD":3}
    assert result["slot_status_counts"]=={"MISSING_ASSET":1,"SYNCHRONIZED":3}
    assert result["common_adjacent_returns"]==1
    assert result["return_ledger"][0]["log_returns"]["BTCUSD"]==pytest.approx(math.log(1.1))
    assert result["return_ledger_sha256"]==scenario.sha(result["return_ledger"])
    assert not result["sample_floor_passed"]


def test_skew_exclusion_and_no_forward_fill():
    a,b,c=[START+i*900 for i in range(1,4)]
    result=multi.align({"A":{t:point(t,100) for t in (a,b,c)},
                        "B":{a:point(a,100),b:point(b,100,131),c:point(c,100)}},START,c)
    assert result["slot_status_counts"]=={"ARCHIVE_SKEW_EXCEEDED":1,"SYNCHRONIZED":2}
    assert result["common_adjacent_returns"]==0
    assert result["observation_ledger"][1]["available_at_utc"] is None


def renamed(now,symbol):
    obj=payload(now)
    for series in obj["perception"]["series"]:
        series["symbol"]=symbol
    for key in ("clock_check_before","clock_check_after"):
        obj["capture_manifest"][key]["reference"]=symbol
    obj["original_report"]=build_world(obj["perception"],now)
    obj["capture_manifest"]["bundle_sha256"]=obj["original_report"]["input_sha256"]
    return obj


@pytest.fixture
def pilot(tmp_path):
    bundles={}
    assets=[]
    for symbol in ("BTCUSD","GOLD"):
        j=Journal(tmp_path/(symbol+".sqlite"))
        j.initialize(CONFIG,NOW-100)
        for i in range(4):
            if symbol=="GOLD" and i==1:
                continue
            archive(j,f"{symbol}-{i}",renamed(NOW+i*900,symbol))
        source=dict(SOURCE,symbol=symbol)
        folder=tmp_path/symbol
        _,sha=preserve.create(j.path,folder,req(source),NOW+2701)
        assets.append({"source":source,"checkpoint":pin(j),"manifest_sha256":sha})
        bundles[symbol]=folder
    obj={"schema":1,"start_utc":START,"end_utc":START+2700,"as_of_utc":NOW+1800,"assets":assets}
    raw=scenario.encoded(obj)
    return raw,preserve.digest(raw),bundles


def test_preserved_two_asset_alignment(pilot):
    raw,sha,bundles=pilot
    before={s:{p.name:p.read_bytes() for p in folder.iterdir()} for s,folder in bundles.items()}
    result=multi.report(*pilot)
    assert result["status"]=="INSUFFICIENT_COMMON_ASSET_EVIDENCE"
    assert result["matrix"]["observed_closes"]=={"BTCUSD":3,"GOLD":2}
    assert result["matrix"]["common_adjacent_returns"]==0
    assert result["evidence"]["BTCUSD"]["exclusions"]["AFTER_AS_OF"]==1
    assert result["evidence"]["GOLD"]["source"]["symbol"]=="GOLD"
    assert not result["new_order_authorized"]
    assert result["portfolio_weights"] is None
    assert result.pop("report_sha256")==scenario.sha(result)
    assert before=={s:{p.name:p.read_bytes() for p in folder.iterdir()} for s,folder in bundles.items()}


def test_exact_bundle_set_and_source(pilot):
    raw,sha,bundles=pilot
    with pytest.raises(ValueError,match="exact asset bundle set"):
        multi.report(raw,sha,{"BTCUSD":bundles["BTCUSD"]})
    obj=multi.request(raw,sha)
    obj["assets"][1]["source"]["symbol"]="BTCUSD"
    bad=scenario.encoded(obj)
    with pytest.raises(ValueError,match="duplicate asset"):
        multi.request(bad,preserve.digest(bad))
    obj=multi.request(raw,sha)
    obj["assets"][1]["source"]["offset_seconds"]=7200
    bad=scenario.encoded(obj)
    with pytest.raises(ValueError,match="same broker"):
        multi.request(bad,preserve.digest(bad))
    with pytest.raises(ValueError,match="request digest"):
        multi.request(raw,"0"*64)


def test_late_archive_and_duplicate_conflict(monkeypatch):
    base={"server":SOURCE["server"],"symbol":SOURCE["symbol"],"offset":SOURCE["offset_seconds"],
          "archived_at":NOW,"as_of":NOW,"frame":{"last_closed_at":START+900},
          "bars":[{"start":START,"end":START+900,"received_at":NOW,"close":100}],
          "regimes":{},"seq":2,"event_hash":"a"*64}
    later=copy.deepcopy(base)
    later.update(seq=3,event_hash="b"*64,archived_at=NOW+1)
    monkeypatch.setattr(multi,"archived_observations",lambda events:([base,later],[]))
    selected,excluded=multi.extract([],SOURCE,START,START+900,NOW+200)
    assert len(selected)==1 and excluded["DUPLICATE_CLOSE"]==1
    later["bars"][0]["close"]=101
    with pytest.raises(ValueError,match="conflicting duplicate"):
        multi.extract([],SOURCE,START,START+900,NOW+200)
    later["archived_at"]=NOW+121
    _,excluded=multi.extract([],SOURCE,START,START+900,NOW+200)
    assert excluded["LATE_ARCHIVE"]==1


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    raw,sha,bundles=pilot
    path=tmp_path/"request.json"
    path.write_bytes(raw)
    out=tmp_path/"matrix.json"
    args=["multi","--request",str(path),"--expected-request-sha256",sha,"--output",str(out)]
    for s,p in bundles.items():
        args.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",args)
    multi.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        multi.main()
    assert error.value.code==2 and out.read_bytes()==before
