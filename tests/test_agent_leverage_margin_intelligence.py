"""Synthetic collateral arithmetic and retained sizing lineage regressions."""
import copy

import pytest

from scripts import agent_leverage_margin_intelligence as margin
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_advanced_position_sizing import contract, decision, CONSTRAINTS
from tests.test_agent_dynamic_capital_allocation import arguments
from tests.test_agent_multi_asset_intelligence import pilot as pilot


def assumptions(symbols=("A","B"),digest="a"*64):
    return {"schema":1,"source_type":"SYNTHETIC","sizing_report_sha256":digest,
            "margin_rates_bps":dict.fromkeys(symbols,2000),"minimum_free_margin_bps":1000,
            "minimum_margin_level_bps":15000,"maximum_gross_leverage_bps":10000,
            "stress_cost_bps":100}


def test_exact_scenario_arithmetic():
    req=assumptions()
    result=margin.screen({"A":100000,"B":50000},1000000,req)
    base,moderate,severe,extreme=result["scenarios"]
    assert base["used_margin_cents"]==30000
    assert moderate["used_margin_cents"]==45000
    assert extreme["used_margin_cents"]==90000
    assert extreme["mark_loss_cents"]==45000
    assert extreme["additional_stress_cost_cents"]==1500
    assert extreme["stressed_equity_cents"]==953500
    assert extreme["free_margin_cents"]==863500
    assert extreme["margin_level_bps"]==953500*10000//90000
    assert extreme["gross_leverage_bps"]==margin.ceildiv(150000*10000,953500)
    assert result["all_scenarios_pass"]
    assert result["scenario_ledger_sha256"]==scenario.sha(result["scenarios"])
    assert severe["free_margin_cents"]<moderate["free_margin_cents"]


def test_rounding_empty_exposure_and_negative_equity():
    req=assumptions()
    result=margin.screen({"A":1,"B":1},1000001,req)
    assert result["scenarios"][0]["used_margin_cents"]==2
    assert result["scenarios"][0]["minimum_free_margin_cents"]==100001
    zero=margin.screen({"A":0,"B":0},1000000,req)
    assert zero["all_scenarios_pass"]
    assert all(r["margin_level_bps"] is None and r["gross_leverage_bps"]==0 for r in zero["scenarios"])
    bad=margin.screen({"A":4000000,"B":0},1000000,req)
    assert not bad["all_scenarios_pass"]
    assert "NONPOSITIVE_STRESSED_EQUITY" in bad["scenarios"][-1]["flags"]
    assert bad["scenarios"][-1]["gross_leverage_bps"] is None


def test_existing_and_proposed_gates():
    size_req=contract()
    sized=margin.sizing.size_batch(decision(),size_req,CONSTRAINTS)
    req=assumptions()
    accepted=margin.assess(sized,size_req,req)
    assert accepted["batch_passes_synthetic_screen"]
    assert accepted["incremental_notional_cents"]==65000
    req["minimum_free_margin_bps"]=9000
    req["margin_rates_bps"]=dict.fromkeys(("A","B"),10000)
    result=margin.assess(sized,size_req,req)
    assert result["status"]=="BLOCKED_BY_PROPOSED_MARGIN_STRESS"
    assert result["existing"]["all_scenarios_pass"]
    assert result["proposed"]["scenarios"][0]["flags"]==[]
    assert not result["proposed"]["all_scenarios_pass"]
    size_req["existing"]["A"]["notional_cents"]=200000
    sized=margin.sizing.size_batch(decision(),size_req,CONSTRAINTS)
    assert margin.assess(sized,size_req,req)["status"]=="BLOCKED_BY_EXISTING_MARGIN_STRESS"
    size_req["existing"]["A"]["notional_cents"]=600001
    sized=margin.sizing.size_batch(decision(),size_req,CONSTRAINTS)
    assert margin.assess(sized,size_req,req)["status"]=="BLOCKED_BY_SIZING_RISK"


def test_zero_size_and_tampered_sizing_ledger():
    size_req=contract()
    cash={"dynamic":{"assets":{"A":0.,"B":0.},"cash":1.},"status":"INSUFFICIENT_ROLLING_HISTORY"}
    sized=margin.sizing.size_batch(cash,size_req,CONSTRAINTS)
    req=assumptions()
    assert margin.assess(sized,size_req,req)["status"]=="NO_NEW_SYNTHETIC_EXPOSURE"
    wrong=copy.deepcopy(sized)
    wrong["ledger"][0]["notional_cents"]=1
    with pytest.raises(ValueError,match="ledger digest"):
        margin.assess(wrong,size_req,req)
    wrong["ledger_sha256"]=scenario.sha(wrong["ledger"])
    with pytest.raises(ValueError,match="ending exposure"):
        margin.assess(wrong,size_req,req)


def test_strict_request():
    req=assumptions()
    raw=scenario.encoded(req)
    assert margin.request(raw,preserve.digest(raw))==req
    with pytest.raises(ValueError,match="request digest"):
        margin.request(raw,"0"*64)
    for key,value in (("source_type","DEMO"),("minimum_margin_level_bps",9999),
                      ("margin_rates_bps",{"A":0,"B":100}),("stress_cost_bps",True)):
        raw=scenario.encoded(dict(req,**{key:value}))
        with pytest.raises(ValueError):
            margin.request(raw,preserve.digest(raw))


def test_preserved_block_and_exclusive_cli(pilot,tmp_path,monkeypatch):
    args=arguments(pilot)
    allocation=margin.sizing.alloc.report(*args)
    symbols=tuple(sorted(args[2]))
    size_raw=scenario.encoded(contract(symbols,allocation["report_sha256"]))
    size_sha=preserve.digest(size_raw)
    original=margin.sizing.report(*args,size_raw,size_sha)
    req=assumptions(symbols,original["report_sha256"])
    raw=scenario.encoded(req)
    result=margin.report(*args,size_raw,size_sha,raw,preserve.digest(raw))
    assert result["status"]=="BLOCKED_BY_SIZING_EVIDENCE"
    assert result["comparison"] is None
    assert not result["new_order_authorized"]
    assert not result["leverage_change_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    wrong=scenario.encoded(dict(req,sizing_report_sha256="0"*64))
    with pytest.raises(ValueError,match="sizing report digest"):
        margin.report(*args,size_raw,size_sha,wrong,preserve.digest(wrong))
    out=tmp_path/"margin.json"
    cli=["margin","--output",str(out)]
    for name,data,digest in (("matrix-request",args[0],args[1]),("allocation-request",args[3],args[4]),
                             ("sizing-request",size_raw,size_sha),("request",raw,preserve.digest(raw))):
        path=tmp_path/(name+".json")
        path.write_bytes(data)
        cli.extend(["--"+name,str(path),"--expected-"+name+"-sha256",digest])
    for s,p in args[2].items():
        cli.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",cli)
    margin.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        margin.main()
    assert error.value.code==2 and out.read_bytes()==before
