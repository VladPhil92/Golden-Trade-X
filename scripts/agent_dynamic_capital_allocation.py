"""Causal rolling risk-weight research on a reconstructed multi-asset price matrix."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path
from statistics import mean, pstdev

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_multi_asset_intelligence as multi
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_DYNAMIC_CAPITAL_ALLOCATION_RESEARCH_V1"
MAX_OUTPUT = 16*1024**2
LOOKBACK = 7*86400
MIN_ROWS = 100
MIN_SPAN = 3*86400
EMBARGO = 86400
VOL_FLOOR = 1e-6
POLICY = {"lookback_seconds":LOOKBACK,"minimum_history_returns":MIN_ROWS,
          "minimum_history_span_seconds":MIN_SPAN,"decision_lag_seconds":multi.PERIOD,
          "initial_embargo_seconds":EMBARGO,"volatility_floor":VOL_FLOOR,
          "weighting":"CAPPED_INVERSE_POPULATION_VOLATILITY",
          "baseline":"CAPPED_EQUAL_WEIGHT","insufficient_history":"ALL_CASH",
          "minimum_evaluation_common_returns":100,"minimum_evaluation_span_seconds":7*86400}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained allocation request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","matrix_report_sha256","training_cutoff_utc",
            "minimum_cash_bps","maximum_asset_bps"} or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid allocation request")
    if not isinstance(obj["matrix_report_sha256"],str) or not gateway.HASH.fullmatch(obj["matrix_report_sha256"]):
        raise ValueError("invalid retained matrix report digest")
    t=obj["training_cutoff_utc"]
    if type(t) is not int or not 0<t<=4102444800 or t%multi.PERIOD:
        raise ValueError("invalid allocation cutoff")
    cash,cap=obj["minimum_cash_bps"],obj["maximum_asset_bps"]
    if (type(cash) is not int or not 0<=cash<=10000
            or type(cap) is not int or not 1<=cap<=10000):
        raise ValueError("invalid allocation constraints")
    return obj


def weights(scores,cash_bps,cap_bps):
    """Capped proportional weights. Unallocatable budget remains cash."""
    if not scores or any(not math.isfinite(v) or v<=0 for v in scores.values()):
        raise ValueError("invalid allocation scores")
    cap=cap_bps/10000
    budget=min(1-cash_bps/10000,len(scores)*cap)
    remaining=budget
    free=sorted(scores)
    result=dict.fromkeys(free,0.)
    while free and remaining>0:
        total=math.fsum(scores[s] for s in free)
        capped=[s for s in free if remaining*scores[s]/total>cap]
        if not capped:
            for s in free:
                result[s]=remaining*scores[s]/total
            break
        for s in capped:
            result[s]=cap
        remaining=max(0.,remaining-len(capped)*cap)
        free=[s for s in free if s not in capped]
    cash=1-math.fsum(result.values())
    if cash<cash_bps/10000-1e-12 or any(v<0 or v>cap+1e-12 for v in result.values()):
        raise ValueError("allocation constraint violated")
    return {"assets":result,"cash":max(0.,cash)}


def history_at(rows,cutoff):
    return [r for r in rows if r["start_close_utc"]>=cutoff-LOOKBACK
            and r["end_close_utc"]<=cutoff and r["available_at_utc"]<=cutoff]


def allocate(symbols,history,req):
    span=history[-1]["end_close_utc"]-history[0]["start_close_utc"] if history else 0
    base=weights(dict.fromkeys(symbols,1.),req["minimum_cash_bps"],req["maximum_asset_bps"])
    result={"baseline":base,"history_count":len(history),"history_span_seconds":span,
            "history_sha256":scenario.sha(history),"volatility":None,
            "dynamic":{"assets":dict.fromkeys(symbols,0.),"cash":1.},"status":"INSUFFICIENT_ROLLING_HISTORY"}
    if len(history)<MIN_ROWS or span<MIN_SPAN:
        return result
    vol={s:pstdev(r["log_returns"][s] for r in history) for s in symbols}
    result["volatility"]=vol
    if any(not math.isfinite(v) or v<VOL_FLOOR for v in vol.values()):
        result["status"]="DEGENERATE_VOLATILITY"
        return result
    result.update(status="DYNAMIC_RISK_WEIGHTS",
                  dynamic=weights({s:1/v for s,v in vol.items()},req["minimum_cash_bps"],req["maximum_asset_bps"]))
    return result


def compare(matrix,req):
    start,end=matrix["start_utc"],matrix["end_utc"]
    split=req["training_cutoff_utc"]
    if not start<split<end or split+EMBARGO+multi.PERIOD>end:
        raise ValueError("allocation split outside matrix or embargo")
    symbols=tuple(sorted(matrix["evidence"]))
    rows=matrix["matrix"]["return_ledger"]
    if (scenario.sha(rows)!=matrix["matrix"]["return_ledger_sha256"] or len(rows)>multi.MAX_SLOTS):
        raise ValueError("matrix return ledger digest or size mismatch")
    previous=start
    for row in rows:
        a,b,t=(row[k] for k in ("start_close_utc","end_close_utc","available_at_utc"))
        if (any(type(v) is not int for v in (a,b,t)) or a<previous or a%multi.PERIOD
                or b-a!=multi.PERIOD or b>end or not b<=t<=matrix["as_of_utc"]
                or set(row["log_returns"])!=set(symbols)
                or any(not math.isfinite(v) or abs(v)>100 for v in row["log_returns"].values())):
            raise ValueError("invalid matrix return chronology or values")
        previous=b
    initial=history_at(rows,split)
    first=split+EMBARGO
    decision_rows=[]
    # Schedule every target before checking whether its outcome exists.
    for a in range(first,end,multi.PERIOD):
        cutoff=a-multi.PERIOD
        entry=allocate(symbols,history_at(rows,cutoff),req)
        decision_rows.append({"start_close_utc":a,"end_close_utc":a+multi.PERIOD,
                              "decision_cutoff_utc":cutoff,**entry})
    decision_sha=scenario.sha(decision_rows)
    indexed={r["start_close_utc"]:r for r in rows}
    scored=[]
    for d in decision_rows:
        r=indexed.get(d["start_close_utc"])
        if r is None:
            continue
        simple={s:math.expm1(v) for s,v in r["log_returns"].items()}
        values={name:math.fsum(d[name]["assets"][s]*simple[s] for s in symbols)
                for name in ("dynamic","baseline")}
        scored.append({"start_close_utc":r["start_close_utc"],"end_close_utc":r["end_close_utc"],
                       "outcome_available_at_utc":r["available_at_utc"],"simple_asset_returns":simple,
                       "price_return_proxies":values})
    span=scored[-1]["end_close_utc"]-scored[0]["start_close_utc"] if scored else 0
    initial_span=initial[-1]["end_close_utc"]-initial[0]["start_close_utc"] if initial else 0
    active=sum(d["status"]=="DYNAMIC_RISK_WEIGHTS" for d in decision_rows)
    scored_active=sum(d["status"]=="DYNAMIC_RISK_WEIGHTS" and d["start_close_utc"] in indexed for d in decision_rows)
    ok=(len(initial)>=MIN_ROWS and initial_span>=MIN_SPAN and len(scored)>=POLICY["minimum_evaluation_common_returns"]
        and span>=POLICY["minimum_evaluation_span_seconds"] and scored_active>0)
    metrics=None
    if ok:
        metrics={name:{"mean_price_return_proxy":mean(r["price_return_proxies"][name] for r in scored),
                       "std_price_return_proxy":pstdev(r["price_return_proxies"][name] for r in scored),
                       "worst_price_return_proxy":min(r["price_return_proxies"][name] for r in scored)}
                 for name in ("dynamic","baseline")}
    return {"status":"HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON" if ok else "INSUFFICIENT_ALLOCATION_EVIDENCE",
            "initial_history_count":len(initial),"initial_history_span_seconds":initial_span,
            "scheduled_decisions":len(decision_rows),"matched_outcomes":len(scored),
            "unmatched_outcomes":len(decision_rows)-len(scored),"matched_span_seconds":span,
            "dynamic_weight_decisions":active,"matched_dynamic_weight_decisions":scored_active,
            "matched_fraction":len(scored)/len(decision_rows),"decisions":decision_rows,
            "decisions_sha256":decision_sha,"matched_ledger":scored,"matched_ledger_sha256":scenario.sha(scored),
            "metrics":metrics}


def report(matrix_raw,matrix_digest,bundles,raw,expected):
    req=request(raw,expected)
    matrix=multi.report(matrix_raw,matrix_digest,bundles)
    if ready.bind(matrix)!=req["matrix_report_sha256"]:
        raise ValueError("retained matrix report digest mismatch")
    comparison=None
    status="BLOCKED_BY_MULTI_ASSET_MATRIX"
    if matrix["status"]=="HISTORICAL_MULTI_ASSET_MATRIX":
        comparison=compare(matrix,req)
        status=comparison["status"]
    result={"schema":1,"model":MODEL,"status":status,"policy":POLICY,"request_sha256":expected,
            "matrix_request_sha256":matrix_digest,"matrix_report_sha256":matrix["report_sha256"],
            "matrix_status":matrix["status"],"evidence":matrix["evidence"],"constraints":req,
            "comparison":comparison,"actual_portfolio_pnl":None,"capital_allocation_authorized":False,
            "automatic_rebalancing_authorized":False,"execution_costs_modeled":False,
            "currency_conversion_verified":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Reconstructs retained same-broker observation matrix; no new market data.",
                           "Rolling history may include earlier evaluation outcomes only after recorded availability.",
                           "Weights are nonnegative price exposure proxies, not broker positions or executable allocations.",
                           "Matched-only simple price return proxies assume zero cash return; no FX, fees, slippage or funding.",
                           "No compounding, turnover-based execution, leverage, optimization of thresholds or live authority.",
                           "Missing outcomes are unscored; sample and volatility floors are experimental."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("allocation report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("matrix_request","request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_matrix_request_sha256","expected_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    parser.add_argument("--asset",nargs=2,action="append",required=True,metavar=("SYMBOL","BUNDLE"))
    args=parser.parse_args()
    try:
        bundles={s:Path(p) for s,p in args.asset}
        if len(bundles)!=len(args.asset):
            raise ValueError("duplicate asset input")
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or any(p.resolve() in args.output.resolve().parents for p in bundles.values())):
            raise ValueError("new JSON outside preserved evidence required")
        result=report(preserve.read(args.matrix_request,16384),args.expected_matrix_request_sha256,
                      bundles,preserve.read(args.request,16384),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Allocation research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
