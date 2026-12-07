"""Historical empirical tail-loss diagnostics on reconstructed allocation decisions."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_dynamic_capital_allocation as alloc
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_multi_asset_intelligence as multi
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_EMPIRICAL_PORTFOLIO_TAIL_RISK_V1"
MAX_OUTPUT = 16*1024**2
LEVELS = (95,99)
MIN_TAIL = 10
POLICY = {"confidence_percent":list(LEVELS),"minimum_expected_tail_observations":MIN_TAIL,
          "minimum_reference_span_seconds":alloc.MIN_SPAN,"lookback_seconds":alloc.LOOKBACK,
          "loss_definition":"NEGATIVE_WEIGHTED_SIMPLE_PRICE_RETURN",
          "var_method":"NEAREST_RANK","es_method":"WORST_FRACTIONAL_EMPIRICAL_TAIL_MASS",
          "exceedance":"STRICT_LOSS_GREATER_THAN_VAR","cash_return":0,
          "asset_coexceedance_level_percent":95,"automatic_risk_change":False}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained tail risk request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","allocation_report_sha256"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid tail risk request")
    digest=obj["allocation_report_sha256"]
    if not isinstance(digest,str) or not gateway.HASH.fullmatch(digest):
        raise ValueError("invalid retained allocation digest")
    return obj


def tail(losses,level,span):
    if level not in LEVELS or any(not math.isfinite(v) for v in losses):
        raise ValueError("invalid empirical loss sample")
    n=len(losses)
    mass=n*(100-level)
    out={"count":n,"expected_tail_observations":mass/100,"var":None,"expected_shortfall":None,
         "status":"INSUFFICIENT_TAIL_EVIDENCE"}
    if mass<100*MIN_TAIL or span<alloc.MIN_SPAN:
        return out
    ordered=sorted(losses)
    rank=(level*n+99)//100
    full,remainder=divmod(mass,100)
    total=math.fsum(ordered[-full:])
    if remainder:
        total+=ordered[-full-1]*remainder/100
    out.update(status="EMPIRICAL_TAIL_ESTIMATE",var=ordered[rank-1],expected_shortfall=total/(mass/100))
    return out


def span_of(rows):
    return rows[-1]["end_close_utc"]-rows[0]["start_close_utc"] if rows else 0


def loss(weights,returns):
    w=weights["assets"]
    if (set(w)!=set(returns) or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1
            for v in (*w.values(),weights["cash"]))
            or not math.isclose(math.fsum(w.values())+weights["cash"],1.,rel_tol=0,abs_tol=1e-12)):
        raise ValueError("invalid retained allocation weights")
    return -math.fsum(w[s]*returns[s] for s in sorted(w))


def simple_rows(rows):
    return {r["start_close_utc"]:{s:math.expm1(v) for s,v in r["log_returns"].items()} for r in rows}


def forecasts(matrix,allocation):
    rows=matrix["matrix"]["return_ledger"]
    comp=allocation["comparison"]
    if (scenario.sha(rows)!=matrix["matrix"]["return_ledger_sha256"]
            or scenario.sha(comp["decisions"])!=comp["decisions_sha256"]
            or scenario.sha(comp["matched_ledger"])!=comp["matched_ledger_sha256"]):
        raise ValueError("tail risk input ledger digest mismatch")
    values=simple_rows(rows)
    ledger=[]
    # Freeze forecast for EVERY scheduled decision, regardless of later outcome.
    for d in comp["decisions"]:
        cutoff=d["decision_cutoff_utc"]
        history=alloc.history_at(rows,cutoff)
        if len(history)!=d["history_count"] or scenario.sha(history)!=d["history_sha256"]:
            raise ValueError("tail risk history binding mismatch")
        span=span_of(history)
        entry={"target_start_utc":d["start_close_utc"],"target_end_utc":d["end_close_utc"],
               "decision_cutoff_utc":cutoff,"decision_sha256":scenario.sha(d),
               "history_sha256":d["history_sha256"],"history_count":len(history),"history_span_seconds":span}
        for name in ("dynamic","baseline"):
            losses=[loss(d[name],values[r["start_close_utc"]]) for r in history]
            entry[name]={str(level):tail(losses,level,span) for level in LEVELS}
        ledger.append(entry)
    return ledger


def score(ledger,allocation):
    comp=allocation["comparison"]
    matched={r["start_close_utc"]:r for r in comp["matched_ledger"]}
    decisions={r["start_close_utc"]:r for r in comp["decisions"]}
    if len(matched)!=len(comp["matched_ledger"]) or len(decisions)!=len(comp["decisions"]):
        raise ValueError("duplicate tail evaluation origin")
    if set(matched)-set(decisions):
        raise ValueError("unmatched tail evaluation origin")
    scored=[]
    for f in ledger:
        t=f["target_start_utc"]
        outcome=matched.get(t)
        if outcome is None:
            continue
        d=decisions[t]
        if (f["decision_sha256"]!=scenario.sha(d) or outcome["end_close_utc"]!=f["target_end_utc"]
                or outcome["outcome_available_at_utc"]<f["target_end_utc"]):
            raise ValueError("tail outcome chronology mismatch")
        entry={"target_start_utc":t,"target_end_utc":f["target_end_utc"],
               "outcome_available_at_utc":outcome["outcome_available_at_utc"]}
        for name in ("dynamic","baseline"):
            realized=loss(d[name],outcome["simple_asset_returns"])
            if not math.isclose(realized,-outcome["price_return_proxies"][name],rel_tol=1e-12,abs_tol=1e-15):
                raise ValueError("tail realized price proxy mismatch")
            entry[name]={"loss":realized,"levels":{}}
            for level in LEVELS:
                key=str(level)
                v=f[name][key]["var"]
                entry[name]["levels"][key]={"var":v,"expected_shortfall":f[name][key]["expected_shortfall"],
                                             "exceeded":None if v is None else realized>v}
        scored.append(entry)
    return scored


def diagnostics(scored,name,level):
    key=str(level)
    eligible=[r for r in scored if r[name]["levels"][key]["exceeded"] is not None]
    breaches=[r for r in eligible if r[name]["levels"][key]["exceeded"]]
    run=longest=0
    previous=None
    for r in eligible:
        if r[name]["levels"][key]["exceeded"]:
            run=run+1 if previous==r["target_start_utc"] else 1
            longest=max(longest,run)
        else:
            run=0
        previous=r["target_end_utc"]
    n=len(eligible)
    return {"matched_with_forecast":n,"matched_without_forecast":len(scored)-n,
            "strict_exceedances":len(breaches),"expected_exceedances":n*(100-level)/100,
            "observed_exceedance_fraction":len(breaches)/n if n else None,
            "longest_consecutive_breach_run":longest,
            "mean_loss_on_strict_exceedance":math.fsum(r[name]["loss"] for r in breaches)/len(breaches) if breaches else None,
            "coverage_calibrated":False}


def coexceedance(matrix,allocation):
    rows=matrix["matrix"]["return_ledger"]
    split=allocation["constraints"]["training_cutoff_utc"]
    symbols=tuple(sorted(matrix["evidence"]))
    reference=alloc.history_at(rows,split)
    evaluation=[r for r in rows if r["start_close_utc"]>=split+alloc.EMBARGO]
    reference_span=span_of(reference)
    values=simple_rows(rows)
    thresholds={s:tail([-values[r["start_close_utc"]][s] for r in reference],95,reference_span)
                for s in symbols}
    out={"reference_count":len(reference),"reference_sha256":scenario.sha(reference),
         "reference_thresholds":thresholds,"evaluation_count":len(evaluation),"evaluation_sha256":scenario.sha(evaluation),
         "joint_breach_intervals":None,"pair_counts":None}
    if any(v["var"] is None for v in thresholds.values()) or not evaluation:
        return out
    counts={s:0 for s in symbols}
    pairs={(s,t):0 for i,s in enumerate(symbols) for t in symbols[i+1:]}
    joint=0
    for row in evaluation:
        hits={s for s in symbols if -values[row["start_close_utc"]][s]>thresholds[s]["var"]}
        joint+=len(hits)>=2
        for s in hits:
            counts[s]+=1
        for s,t in pairs:
            pairs[s,t]+=s in hits and t in hits
    out.update(joint_breach_intervals=joint,asset_breach_counts=counts,
               pair_counts=[{"left":s,"right":t,"joint_count":n,"joint_fraction":n/len(evaluation)}
                            for (s,t),n in pairs.items()])
    return out


def compare(matrix,allocation):
    ledger=forecasts(matrix,allocation)
    forecast_digest=scenario.sha(ledger)
    scored=score(ledger,allocation)
    metrics={name:{str(level):diagnostics(scored,name,level) for level in LEVELS}
             for name in ("dynamic","baseline")}
    evaluation_span=scored[-1]["target_end_utc"]-scored[0]["target_start_utc"] if scored else 0
    descriptive={name:{str(level):tail([r[name]["loss"] for r in scored],level,evaluation_span)
                       for level in LEVELS} for name in ("dynamic","baseline")}
    # At least ten expected 95% exceedances for both policies and a seven-day
    # evaluation span. This is an evidence floor, not a significance test.
    enough=(evaluation_span>=7*86400 and all(metrics[n]["95"]["expected_exceedances"]>=MIN_TAIL
                                              for n in ("dynamic","baseline")))
    return {"status":"HISTORICAL_TAIL_RISK_REVIEW" if enough else "INSUFFICIENT_TAIL_EVIDENCE",
            "scheduled_decisions":len(ledger),"matched_outcomes":len(scored),
            "unmatched_outcomes":len(ledger)-len(scored),"matched_span_seconds":evaluation_span,
            "forecast_ledger":ledger,"forecast_ledger_sha256":forecast_digest,
            "scored_ledger":scored,"scored_ledger_sha256":scenario.sha(scored),
            "coverage_diagnostics":metrics,"descriptive_evaluation_loss_tails":descriptive,
            "asset_coexceedance":coexceedance(matrix,allocation)}


def report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest,raw,expected):
    req=request(raw,expected)
    matrix=multi.report(matrix_raw,matrix_digest,bundles)
    allocation=alloc.report(matrix_raw,matrix_digest,bundles,allocation_raw,allocation_digest)
    if ready.bind(allocation)!=req["allocation_report_sha256"]:
        raise ValueError("retained allocation report digest mismatch")
    if ready.bind(matrix)!=allocation["matrix_report_sha256"]:
        raise ValueError("reconstructed matrix lineage mismatch")
    body={"status":"BLOCKED_BY_ALLOCATION_EVIDENCE","comparison":None}
    if allocation["status"]=="HISTORICAL_DYNAMIC_ALLOCATION_COMPARISON":
        comparison=compare(matrix,allocation)
        body.update(status=comparison["status"],comparison=comparison)
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"request_sha256":expected,
            "matrix_request_sha256":matrix_digest,"matrix_report_sha256":matrix["report_sha256"],
            "allocation_request_sha256":allocation_digest,"allocation_report_sha256":allocation["report_sha256"],
            "allocation_status":allocation["status"],"evidence":matrix["evidence"],
            "actual_portfolio_tail_risk_verified":False,"var_coverage_calibrated":False,
            "tail_dependence_model_verified":False,"automatic_risk_change_authorized":False,
            "capital_allocation_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["M15 common-case price-return loss proxies, not account losses or executable prices.",
                           "Rolling forecasts reweight historical returns at each frozen decision's weights.",
                           "Seven-day histories cannot satisfy the 99% minimum tail mass; unavailable estimates remain null.",
                           "Strict exceedances are descriptive; ties, serial dependence and missingness affect coverage.",
                           "Joint asset exceedances are counts against frozen reference thresholds, not asymptotic tail dependence.",
                           "No costs, FX, funding, liquidation, confidence guarantees, risk limit changes or orders."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("tail risk report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("matrix_request","allocation_request","request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_matrix_request_sha256","expected_allocation_request_sha256","expected_request_sha256"):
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
        result=report(preserve.read(args.matrix_request,16384),args.expected_matrix_request_sha256,bundles,
                      preserve.read(args.allocation_request,16384),args.expected_allocation_request_sha256,
                      preserve.read(args.request,16384),args.expected_request_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Tail risk research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
