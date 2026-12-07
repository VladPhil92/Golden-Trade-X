"""Retained synthetic quote exports and bounded-age liquidity regressions."""
import copy

import pytest

from scripts import agent_liquidity_intelligence as liq
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from scripts.strategy_shadow_replay import Tick
from tests.test_agent_broker_ticks import FakeMT5, START, END, OFFSET, run


def fixture(mode="normal",symbols=("BTCUSD",)):
    artifacts={}
    assets=[]
    for symbol in symbols:
        fake=FakeMT5()
        fake.mode=mode
        raw,replay,manifest=run(fake,symbol=symbol)
        m=scenario.encoded(manifest)
        artifacts[symbol]=(m,raw,replay)
        assets.append({"source":{"server":"TEST-DEMO","symbol":symbol,"offset_seconds":OFFSET},
                       "manifest_sha256":preserve.digest(m)})
    req={"schema":1,"start_utc_candidate":START,"end_utc_candidate":END,"assets":assets,
         "maximum_quote_age_ms":10000,"maximum_spread_bps":20,
         "assumed_slippage_bps_per_side":2,"assumed_commission_bps_roundtrip":1}
    data=scenario.encoded(req)
    return data,preserve.digest(data),artifacts


def test_sparse_retained_two_asset_exports():
    data,sha,artifacts=fixture("duplicate",("BTCUSD","GOLD"))
    result=liq.report(data,sha,artifacts)
    assert result["status"]=="INSUFFICIENT_QUOTE_COVERAGE"
    assert result["common_passing_grid_fraction"]==pytest.approx(4/120)
    for asset in result["assets"].values():
        s=asset["screen"]
        assert s["unique_quote_timestamps"]==4
        assert s["fresh_quote_fraction"]==pytest.approx(4/120)
        assert s["grid_ledger"][0]["status"]=="NO_FRESH_QUOTE"
        assert s["grid_ledger_sha256"]==scenario.sha(s["grid_ledger"])
    assert not result["actual_slippage_verified"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)


def test_diagnostic_artifacts_never_scored():
    for mode in ("conflict","invalid","empty"):
        result=liq.report(*fixture(mode))
        assert result["status"]=="BLOCKED_BY_QUOTE_DIAGNOSTICS"
        assert result["assets"]["BTCUSD"]["screen"] is None
        assert result["common_passing_grid_fraction"] is None


def test_dense_grid_spread_cost_and_no_future_quotes():
    raw,sha,_=fixture()
    req=liq.request(raw,sha)
    ticks=[Tick((START+OFFSET)*1000+i*5000,100.,100.1) for i in range(120)]
    result=liq.screen(ticks,req,OFFSET)
    assert result["status"]=="DESCRIPTIVE_QUOTE_SCREEN"
    assert result["fresh_quote_fraction"]==1.
    assert result["passing_grid_fraction"]==1.
    assert result["spread_bps"]["p95"]==pytest.approx(.1/100.05*10000)
    assert result["declared_cost_proxy_bps"]["p95"]==pytest.approx(.1/100.05*10000+5)
    assert result["maximum_quote_gap_ms"]==5000
    shifted=[Tick(t.time_ms+1,t.bid,t.ask) for t in ticks]
    s=liq.screen(shifted,req,OFFSET)
    assert s["grid_ledger"][0]["status"]=="NO_FRESH_QUOTE"
    assert s["grid_ledger"][1]["quote_age_ms"]==4999
    req["maximum_spread_bps"]=1
    assert liq.screen(ticks,req,OFFSET)["passing_grid_fraction"]==0.


def test_manifest_and_projection_tampering():
    raw,sha,artifacts=fixture()
    req=liq.request(raw,sha)
    m,projection,replay=artifacts["BTCUSD"]
    with pytest.raises(ValueError,match="raw digest"):
        liq.report(raw,sha,{"BTCUSD":(m,projection+b" ",replay)})
    with pytest.raises(ValueError,match="replay projection"):
        liq.report(raw,sha,{"BTCUSD":(m,projection,replay+b" ")})
    obj=liq.forward.parse(m,liq.MAX_MANIFEST)
    obj["chunks"][0]["retained_rows"]+=1
    changed=scenario.encoded(obj)
    req["assets"][0]["manifest_sha256"]=preserve.digest(changed)
    data=scenario.encoded(req)
    with pytest.raises(ValueError,match="chunk mismatch"):
        liq.report(data,preserve.digest(data),{"BTCUSD":(changed,projection,replay)})
    with pytest.raises(ValueError,match="artifact digest"):
        liq.report(raw,sha,{"BTCUSD":(changed,projection,replay)})


def test_strict_request_and_inventory():
    raw,sha,artifacts=fixture()
    req=liq.request(raw,sha)
    with pytest.raises(ValueError,match="inventory"):
        liq.report(raw,sha,{})
    with pytest.raises(ValueError,match="request digest"):
        liq.request(raw,"0"*64)
    for key,value in (("maximum_quote_age_ms",True),("maximum_spread_bps",0),("end_utc_candidate",END+1)):
        data=scenario.encoded(dict(req,**{key:value}))
        with pytest.raises(ValueError):
            liq.request(data,preserve.digest(data))
    other=copy.deepcopy(req["assets"][0])
    other["source"]["symbol"]="GOLD"
    other["source"]["offset_seconds"]=0
    data=scenario.encoded(dict(req,assets=req["assets"]+[other]))
    with pytest.raises(ValueError,match="common broker"):
        liq.request(data,preserve.digest(data))
    assert liq.report(raw,sha,artifacts)["assets"]["BTCUSD"]["capture_status"]=="REPLAY_SCHEMA_COMPATIBLE_UNVERIFIED"


def test_exclusive_export(tmp_path,monkeypatch):
    raw,sha,artifacts=fixture()
    req=tmp_path/"request.json"
    req.write_bytes(raw)
    folder=tmp_path/"capture"
    folder.mkdir()
    for name,data in zip(("tick-manifest.json","raw-quote-projection.csv","ticks.csv"),artifacts["BTCUSD"],strict=True):
        (folder/name).write_bytes(data)
    out=tmp_path/"report.json"
    monkeypatch.setattr("sys.argv",["liquidity","--request",str(req),"--expected-request-sha256",sha,
                                  "--asset","BTCUSD",str(folder),"--output",str(out)])
    liq.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        liq.main()
    assert error.value.code==2 and out.read_bytes()==before
