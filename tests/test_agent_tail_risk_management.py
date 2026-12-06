"""Synthetic empirical tail-risk regression and preserved-evidence gates."""
import copy
import math

import pytest

from scripts import agent_tail_risk_management as tail
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_dynamic_capital_allocation import arguments, synthetic
from tests.test_agent_multi_asset_intelligence import pilot as pilot


def test_empirical_tail_fractional_mass_and_floors():
    span=3*86400
    values=list(range(201))
    result=tail.tail(values,95,span)
    assert result["var"]==190
    assert result["expected_shortfall"]==pytest.approx((sum(range(191,201))+.05*190)/10.05)
    assert result["expected_tail_observations"]==10.05
    assert tail.tail(values,99,span)["var"] is None
    assert tail.tail(values[:199],95,span)["expected_shortfall"] is None
    assert tail.tail(values,95,span-1)["var"] is None
    extreme=tail.tail(list(range(1000)),99,span)
    assert extreme["var"]==989 and extreme["expected_shortfall"]==994.5
    assert tail.tail([-1.]*200,95,span)["var"]==-1.
    with pytest.raises(ValueError,match="invalid empirical"):
        tail.tail([math.nan],95,span)


def test_strict_exceedances_and_gap_reset():
    rows=[]
    for i,hit in [(0,True),(1,True),(3,True),(4,None),(5,True),(6,False)]:
        rows.append({"target_start_utc":i*900,"target_end_utc":(i+1)*900,
                     "dynamic":{"loss":.02 if hit else .01,"levels":{"95":{"exceeded":hit}}}})
    result=tail.diagnostics(rows,"dynamic",95)
    assert result["matched_with_forecast"]==5
    assert result["matched_without_forecast"]==1
    assert result["strict_exceedances"]==4
    assert result["longest_consecutive_breach_run"]==2
    assert result["observed_exceedance_fraction"]==.8
    assert not result["coverage_calibrated"]


def small_case():
    matrix,req=synthetic()
    matrix["end_utc"]=matrix["start_utc"]+6*86400
    rows=[r for r in matrix["matrix"]["return_ledger"] if r["end_close_utc"]<=matrix["end_utc"]]
    matrix["matrix"]["return_ledger"]=rows
    matrix["matrix"]["return_ledger_sha256"]=scenario.sha(rows)
    return matrix,req


def allocation(matrix,req):
    return {"constraints":req,"comparison":tail.alloc.compare(matrix,req)}


def test_causal_forecasts_and_matched_outcomes():
    matrix,req=small_case()
    original=allocation(matrix,req)
    result=tail.compare(matrix,original)
    first=result["forecast_ledger"][0]
    assert first["dynamic"]["95"]["var"] is not None
    assert first["dynamic"]["99"]["var"] is None
    assert result["forecast_ledger_sha256"]==scenario.sha(result["forecast_ledger"])
    assert result["scored_ledger_sha256"]==scenario.sha(result["scored_ledger"])
    assert result["status"]=="INSUFFICIENT_TAIL_EVIDENCE"
    changed=copy.deepcopy(matrix)
    for r in changed["matrix"]["return_ledger"]:
        if r["available_at_utc"]>first["decision_cutoff_utc"]:
            r["log_returns"]["A"]*=100
    changed["matrix"]["return_ledger_sha256"]=scenario.sha(changed["matrix"]["return_ledger"])
    after=tail.compare(changed,allocation(changed,req))
    assert first==after["forecast_ledger"][0]
    assert result["forecast_ledger"][-1]!=after["forecast_ledger"][-1]
    assert result["scored_ledger"][0]!=after["scored_ledger"][0]
    with pytest.raises(ValueError,match="history binding"):
        tail.forecasts(changed,original)


def test_frozen_asset_thresholds_and_missing_outcome():
    matrix,req=small_case()
    rows=matrix["matrix"]["return_ledger"]
    start=req["training_cutoff_utc"]+tail.alloc.EMBARGO
    for row in rows:
        if row["start_close_utc"]>=start:
            row["log_returns"]={"A":-.1,"B":-.1}
    matrix["matrix"]["return_ledger"]=[r for r in rows if r["start_close_utc"]!=start]
    matrix["matrix"]["return_ledger_sha256"]=scenario.sha(matrix["matrix"]["return_ledger"])
    original=allocation(matrix,req)
    result=tail.compare(matrix,original)
    assert result["unmatched_outcomes"]==1
    assert result["forecast_ledger"][0]["target_start_utc"]==start
    assert result["scored_ledger"][0]["target_start_utc"]==start+900
    joint=result["asset_coexceedance"]
    assert joint["joint_breach_intervals"]==joint["evaluation_count"]
    assert joint["pair_counts"][0]["joint_fraction"]==1.
    assert joint["reference_thresholds"]["A"]["var"]<.1


def test_retained_blocked_evidence_and_request(pilot):
    args=arguments(pilot)
    original=tail.alloc.report(*args)
    req={"schema":1,"allocation_report_sha256":original["report_sha256"]}
    raw=scenario.encoded(req)
    result=tail.report(*args,raw,preserve.digest(raw))
    assert result["status"]=="BLOCKED_BY_ALLOCATION_EVIDENCE"
    assert result["comparison"] is None
    assert not result["automatic_risk_change_authorized"]
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256")==scenario.sha(result)
    wrong=scenario.encoded(dict(req,allocation_report_sha256="0"*64))
    with pytest.raises(ValueError,match="allocation report digest"):
        tail.report(*args,wrong,preserve.digest(wrong))
    with pytest.raises(ValueError,match="request digest"):
        tail.request(raw,"0"*64)


def test_cli_exclusive(pilot,tmp_path,monkeypatch):
    args=arguments(pilot)
    original=tail.alloc.report(*args)
    raw=scenario.encoded({"schema":1,"allocation_report_sha256":original["report_sha256"]})
    out=tmp_path/"tail.json"
    cli=["tail","--output",str(out)]
    for name,data,digest in (("matrix-request",args[0],args[1]),("allocation-request",args[3],args[4]),
                             ("request",raw,preserve.digest(raw))):
        path=tmp_path/(name+".json")
        path.write_bytes(data)
        cli.extend(["--"+name,str(path),"--expected-"+name+"-sha256",digest])
    for s,p in args[2].items():
        cli.extend(["--asset",s,str(p)])
    monkeypatch.setattr("sys.argv",cli)
    tail.main()
    before=out.read_bytes()
    with pytest.raises(SystemExit) as error:
        tail.main()
    assert error.value.code==2 and out.read_bytes()==before
