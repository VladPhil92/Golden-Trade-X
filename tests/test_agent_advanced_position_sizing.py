"""Synthetic volume arithmetic and reconstructed allocation evidence regressions."""
import copy

import pytest

from scripts import agent_advanced_position_sizing as sizing
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_dynamic_capital_allocation import arguments, synthetic
from tests.test_agent_multi_asset_intelligence import pilot as pilot


def contract(symbols=("A","B"),digest="a"*64,target=1440000):
    return {"schema":1,"source_type":"SYNTHETIC","allocation_report_sha256":digest,
            "target_start_utc":target,"equity_cents":1000000,"currency":"USD",
            "limits":{"position_risk_bps":100,"symbol_risk_bps":150,"portfolio_risk_bps":150},
            "existing":{s:{"notional_cents":0,"stress_risk_cents":0} for s in symbols},
            "candidates":[{"symbol":s,"entry_ticks":100,"stop_ticks":90,"tick_value_cents_per_unit":10,
                           "min_units":5,"max_units":1000,"step_units":5,"requested_max_units":1000,
                           "base_cost_cents_per_unit":10,"stress_cost_cents_per_unit":20,"stress_gap_ticks":10}
                          for s in reversed(symbols)]}


def decision():
    return {"dynamic":{"assets":{"A":.6,"B":.3},"cash":.1},"status":"DYNAMIC_RISK_WEIGHTS"}


CONSTRAINTS={"minimum_cash_bps":1000,"maximum_asset_bps":6000}


def test_shared_stress_budget_and_grid():
    req=contract()
    result=sizing.size_batch(decision(),req,CONSTRAINTS)
    a,b=result["ledger"]
    assert [a["symbol"],b["symbol"]]==["A","B"]
    assert a["volume_units"]==45 and b["volume_units"]==20
    assert a["stress_loss_per_unit_cents"]==220
    assert a["base_stop_loss_cents"]==4950
    assert b["portfolio_reserved_stress_risk_cents"]==14300
    assert b["binding_limits"]==["portfolio_risk"]
    assert result["minimum_cash_reserve_cents"]==100000
    assert result["ledger_sha256"]==scenario.sha(result["ledger"])
    assert result==sizing.size_batch(decision(),dict(req,candidates=list(reversed(req["candidates"]))),CONSTRAINTS)


def test_sleeve_cash_and_existing_breaches():
    req=contract()
    req["existing"]["A"]["notional_cents"]=599000
    result=sizing.size_batch(decision(),req,CONSTRAINTS)
    assert result["ledger"][0]["volume_units"]==0
    assert result["ledger"][0]["status"]=="BELOW_MINIMUM_VOLUME"
    req["existing"]["A"]["notional_cents"]=600001
    result=sizing.size_batch(decision(),req,CONSTRAINTS)
    assert result["status"]=="BLOCKED_BY_EXISTING_BREACH"
    assert "EXISTING_SLEEVE_EXCEEDED:A" in result["existing_breaches"]
    assert all(r["volume_units"]==0 for r in result["ledger"])
    cash={"dynamic":{"assets":{"A":0.,"B":0.},"cash":1.},"status":"INSUFFICIENT_ROLLING_HISTORY"}
    result=sizing.size_batch(cash,contract(),CONSTRAINTS)
    assert result["gross_cap_cents"]==0
    assert all(r["volume_units"]==0 for r in result["ledger"])


def test_rounding_and_stress_monotonicity():
    req=contract()
    req["equity_cents"]=1000001
    result=sizing.size_batch(decision(),req,CONSTRAINTS)
    assert result["minimum_cash_reserve_cents"]==100001
    assert result["gross_cap_cents"]<=900000
    a=result["ledger"][0]["volume_units"]
    req["candidates"][1]["stress_gap_ticks"]=50
    assert sizing.size_batch(decision(),req,CONSTRAINTS)["ledger"][0]["volume_units"]<a
    d=decision()
    d["dynamic"]["cash"]=.05
    with pytest.raises(ValueError,match="allocation weights"):
        sizing.size_batch(d,req,CONSTRAINTS)


def test_strict_synthetic_contract():
    obj=contract()
    raw=scenario.encoded(obj)
    assert sizing.request(raw,preserve.digest(raw))==obj
    with pytest.raises(ValueError,match="request digest"):
        sizing.request(raw,"0"*64)
    for field,value,match in (("source_type","DEMO","synthetic"),
                               ("equity_cents",True,"integer")):
        bad=dict(obj,**{field:value})
        raw=scenario.encoded(bad)
        with pytest.raises(ValueError,match=match):
            sizing.request(raw,preserve.digest(raw))
    bad=copy.deepcopy(obj)
    bad["candidates"][0]["stop_ticks"]=101
    raw=scenario.encoded(bad)
    with pytest.raises(ValueError,match="long stop"):
        sizing.request(raw,preserve.digest(raw))


def test_scored_allocation_decision_binding(monkeypatch):
    matrix,req=synthetic()
    comp=sizing.alloc.compare(matrix,req)
    assert comp["status"]=="HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON"
    obj={"status":comp["status"],"comparison":comp,"evidence":matrix["evidence"],
         "constraints":req,"matrix_report_sha256":"b"*64,**dict.fromkeys(sizing.ready.DENIED,False)}
    obj["report_sha256"]=scenario.sha(obj)
    monkeypatch.setattr(sizing.alloc,"report",lambda *args:obj)
    d=comp["decisions"][0]
    raw=scenario.encoded(contract(digest=obj["report_sha256"],target=d["start_close_utc"]))
    result=sizing.report(b"",None,{},b"",None,raw,preserve.digest(raw))
    assert result["decision_sha256"]==scenario.sha(d)
    assert not result["position_sizing_authorized"]
    assert result["sizing"]==sizing.size_batch(d,sizing.request(raw,preserve.digest(raw)),req)


def test_preserved_block_and_exclusive_cli(pilot,tmp_path,monkeypatch):
    args=arguments(pilot)
    allocation=sizing.alloc.report(*args)
    obj=contract(tuple(sorted(args[2])),allocation["report_sha256"])
    raw=scenario.encoded(obj)
    result=sizing.report(*args,raw,preserve.digest(raw))
    assert result["status"]=="BLOCKED_BY_ALLOCATION_EVIDENCE"
    assert result["sizing"] is None
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    wrong=scenario.encoded(dict(obj,allocation_report_sha256="0"*64))
    with pytest.raises(ValueError,match="allocation report digest"):
        sizing.report(*args,wrong,preserve.digest(wrong))
    matrix,allocation_path,request_path=(tmp_path/name for name in ("matrix.json","allocation.json","request.json"))
    matrix.write_bytes(args[0])
    allocation_path.write_bytes(args[3])
    request_path.write_bytes(raw)
    out=tmp_path/"sizing.json"
    cli=["sizing","--matrix-request",str(matrix),"--expected-matrix-request-sha256",args[1],
         "--allocation-request",str(allocation_path),"--expected-allocation-request-sha256",args[4],
         "--request",str(request_path),"--expected-request-sha256",preserve.digest(raw),"--output",str(out)]
    for s,p in args[2].items():
        cli.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",cli)
    sizing.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        sizing.main()
    assert error.value.code==2 and out.read_bytes()==before
