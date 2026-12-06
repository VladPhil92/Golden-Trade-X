"""Bounded historical parameter selection, with a separate untouched scoring window."""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import sqlite3
import tempfile
from pathlib import Path
from statistics import mean

from scripts import agent_advanced_market_regime as regime
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_contextual_strategy_selection as ctx
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_model_economic_integration as econ
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as sel
from scripts.agent_memory import Journal

MODEL = "GTX_ADAPTIVE_PARAMETER_RESEARCH_V1"
PINS = ("regime_checkpoint","training_checkpoint","validation_checkpoint","evaluation_checkpoint")
BASE = (20,.25,0.)
GRID = (BASE, *tuple(p for p in itertools.product((10,20,40),(0.,.25,.5),(0.,.1)) if p!=BASE))
MAX_OUTPUT = 16*1024**2
POLICY = {"grid":[list(p) for p in GRID],"parameter_order":["shrinkage","downside_weight","minimum_utility_r"],
          "selection_objective":"MEAN_NET_R_MINUS_FIXED_0_25_MEAN_DOWNSIDE_R",
          "tie_break":"BASELINE_THEN_FIXED_GRID_ORDER","minimum_coverage":sel.MIN_COVERAGE,
          "embargo_seconds":prob.EMBARGO,"refit_after_selection":False}


def request(raw):
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source",*PINS}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid optimization request")
    prob.source_contract(obj["source"])
    pins=[forward.pin_check(obj[k]) for k in PINS]
    if any(a["seq"]>=b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("optimization checkpoints must increase")
    return obj


def decisions(rows,index,probability,tables,params):
    shrink,weight,margin=params
    table=tables[shrink]
    result={}
    for origin in rows:
        rid=origin["event_hash"]
        if rid in result:
            raise ValueError("duplicate optimization origin")
        context=ctx.context_at(origin,index)
        local=table["contexts"].get(context,{}).get("payoffs",{})
        pooled=table["pooled"]
        predictive=probability["conditional"].get(prob.features(origin),probability["baseline"])["primary"]
        chosen,scores=econ.choose(predictive,{**pooled,"payoffs":{**pooled["payoffs"],**local}},
                                  downside_weight=weight,minimum_utility=margin)
        result[rid]={"decision_at_utc":origin["decision_at"],"context":context,
                     "contextual_arms":sorted(local),"arm":chosen,"utility_r":scores}
    return result


def evaluate(matched,choices):
    values=[]
    local=0
    for row in matched["rows"]:
        d=choices[row["origin"]["event_hash"]]
        returns=row["values"]
        if (set(returns)!=set(sel.ARMS) or any(not math.isfinite(v) for v in returns.values())
                or returns[sel.ABSTAIN]!=0):
            raise ValueError("invalid matched opportunity returns")
        values.append(returns[d["arm"]])
        local+=bool(d["contextual_arms"])
    metrics=sel.path_metrics(values)
    objective=mean(v-.25*max(0.,-v) for v in values) if values else None
    return {"metrics":metrics,"fixed_objective_r":objective,"contextual_matched_origins":local,
            "decision_sha256":scenario.sha(choices)}


def sufficient(matched):
    stats=prob.summary([r["origin"] for r in matched["rows"]],prob.MIN_TEST,prob.MIN_TEST_CLASS)
    return stats["passes_minimum"] and matched["coverage"]>=sel.MIN_COVERAGE,stats


def optimize(cohorts,indexes,groups,policy,offset,starts):
    train,validation,final=cohorts
    train_start,val_start,final_start=starts
    if not (train_start<=train["cutoff"]<val_start<=validation["cutoff"]<final_start<=final["cutoff"]):
        raise ValueError("invalid optimization window boundaries")
    rows=[[r for r in data["rows"] if r["decision_at"]>=start] for data,start in zip(cohorts,starts,strict=True)]
    seen=set()
    for window in rows:
        ids={r["event_hash"] for r in window}
        if len(ids)!=len(window) or ids&seen:
            raise ValueError("optimization origin reuse")
        seen.update(ids)
    fit=prob.fit([r for r in rows[0] if r["status"]=="RESOLVED"])
    training=sel.match(train,groups,policy,offset,earliest=train_start)
    tables={s:ctx.fit_payoffs(training,indexes[0],shrinkage=s) for s in (10,20,40)}
    result={"status":"INSUFFICIENT_OPTIMIZATION_EVIDENCE","frozen_probability":fit,
            "training_match":{k:v for k,v in training.items() if k!="rows"},
            "frozen_payoffs":{str(k):v for k,v in tables.items()},
            "validation_match":None,"validation_grid":None,"selection":None,
            "final_match":None,"final_decisions":None,"final_metrics":None}
    if (fit["status"]!="FROZEN_RESEARCH_MODEL" or tables[20]["status"]!="FROZEN_PAYOFF_TABLE"
            or not any(v["payoffs"] for v in tables[20]["contexts"].values())):
        return result
    # Compute all candidate decisions using only causal origins and frozen training estimates.
    candidates=[decisions(rows[1],indexes[1],fit,tables,p) for p in GRID]
    matched=sel.match(validation,groups,policy,offset,earliest=val_start)
    ok,stats=sufficient(matched)
    result["validation_match"]={**{k:v for k,v in matched.items() if k!="rows"},"sample":stats}
    if not ok:
        return result
    scores=[evaluate(matched,d) for d in candidates]
    result["validation_grid"]=[{"parameters":list(p),**s} for p,s in zip(GRID,scores,strict=True)]
    if not scores[0]["contextual_matched_origins"]:
        return result
    winner=max(range(len(GRID)),key=lambda i:(scores[i]["fixed_objective_r"],-i))
    selected=GRID[winner]
    selection={"parameters":list(selected),"grid_index":winner,"validation_grid_sha256":scenario.sha(result["validation_grid"]),
               "validation_objective_r":scores[winner]["fixed_objective_r"],
               "baseline_validation_objective_r":scores[0]["fixed_objective_r"]}
    selection["selection_sha256"]=scenario.sha(selection)
    result["selection"]=selection
    # No final outcomes enter parameter ranking, and no refit is permitted.
    frozen={"SELECTED":decisions(rows[2],indexes[2],fit,tables,selected),
            "FIXED_12_3":decisions(rows[2],indexes[2],fit,tables,BASE)}
    result["final_decisions"]=frozen
    result["final_decisions_sha256"]=scenario.sha(frozen)
    holdout=sel.match(final,groups,policy,offset,earliest=final_start)
    ok,stats=sufficient(holdout)
    result["final_match"]={**{k:v for k,v in holdout.items() if k!="rows"},"sample":stats}
    if not ok:
        return result
    metrics={name:evaluate(holdout,d) for name,d in frozen.items()}
    if not metrics["FIXED_12_3"]["contextual_matched_origins"]:
        return result
    result.update(status="HISTORICAL_PARAMETER_COMPARISON",final_metrics=metrics,
                  selected_minus_fixed_mean_r=metrics["SELECTED"]["metrics"]["mean_net_r"]-
                                             metrics["FIXED_12_3"]["metrics"]["mean_net_r"],
                  final_matched_ledger=[{"row_id":r["origin"]["event_hash"],"matched_net_r":r["values"],
                         "selected_arm":frozen["SELECTED"][r["origin"]["event_hash"]]["arm"],
                         "fixed_arm":frozen["FIXED_12_3"][r["origin"]["event_hash"]]["arm"]} for r in holdout["rows"]])
    return result


def report(bundle,expected,raw,expected_request,replay_inputs):
    if preserve.digest(raw)!=expected_request:
        raise ValueError("retained optimization request digest mismatch")
    req=request(raw)
    if len(replay_inputs)!=5 or any(not isinstance(x,bytes) or not 0<len(x)<=limit
            for x,limit in zip(replay_inputs,(16384,*([sel.MAX_BYTES]*4)),strict=True)):
        raise ValueError("complete bounded replay inputs required")
    plan=sel.parse_plan(replay_inputs[0])
    if any(plan[k]!=req[k] for k in ("source","training_checkpoint","evaluation_checkpoint")):
        raise ValueError("optimization replay plan mismatch")
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    with tempfile.TemporaryDirectory(prefix="gtx-parameter-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot tip mismatch")
        source=req["source"]
        prefixes=[ready.bound_prefix(events,req[k],source,manifest["source"]) for k in PINS]
        starts=[p[-1]["event_time"]+prob.EMBARGO for p in prefixes[:-1]]
        if any(p[-1]["event_time"]<start for p,start in zip(prefixes[1:],starts,strict=True)):
            raise ValueError("optimization windows violate embargo")
        body={"status":"BLOCKED_BY_ANCHOR_AUDIT","frozen_regime":None,"comparison":None,
              "replay_contract_validated":False}
        if manifest["status"]!="PRESERVED_REVIEW_REQUIRED":
            reference,_=regime.extract(prefixes[0],source)
            frozen=regime.fit(reference)
            body.update(status="INSUFFICIENT_REGIME_REFERENCE",frozen_regime=frozen)
            if frozen["status"]=="FROZEN_REGIME_LEVELS":
                indexes=[]
                cohorts=[]
                previous_rows=reference
                previous_cohort=dataset.checked_cohort(prefixes[0],source)
                for prev,prefix,start in zip(prefixes[:-1],prefixes[1:],starts,strict=True):
                    current,_=regime.extract(prefix,source)
                    if [r for r in current if r["origin_checkpoint"]["seq"]<=len(prev)]!=previous_rows:
                        raise ValueError("regime history changed")
                    eligible=[r for r in current if r["origin_checkpoint"]["seq"]>len(prev)
                              and min(r["decision_at_utc"],r["m15_close_utc"])>=start]
                    indexes.append(ctx.contexts(regime.screen(eligible,frozen)["ledger"]))
                    cohort=dataset.checked_cohort(prefix,source)
                    dataset.reconcile(previous_cohort,cohort)
                    cohorts.append(cohort)
                    previous_rows,previous_cohort=current,cohort
                policy,groups,provenance=sel.replay_inputs(*replay_inputs[1:],plan)
                comparison=optimize(cohorts,indexes,groups,policy,source["offset_seconds"],starts)
                body.update(status=comparison["status"],comparison=comparison,replay_contract_validated=True,
                            replay_provenance=provenance,synthetic_source=provenance["source_type"]=="synthetic")
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"source":source,
            "checkpoints":{k:req[k] for k in PINS},"window_starts_utc":starts,
            "evidence_manifest_sha256":expected,"request_sha256":expected_request,
            "input_hashes":dict(zip(ctx.INPUT_NAMES,map(preserve.digest,replay_inputs),strict=True)),
            "final_returns_used_for_selection":False,"automatic_parameter_change_authorized":False,
            "strategy_selected":None,"actual_account_pnl":None,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Historical fixed grid, not continuous or online optimization.",
                           "Validation ranking is subject to multiple testing and selection optimism.",
                           "Final test is retrospective; retention does not establish independent preregistration.",
                           "Uses 9.6 probabilities and 12.3 context estimates, not the ML candidate.",
                           "Common matched replay and cumulative R do not establish portfolio profitability or live readiness."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("optimization report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","request","output",*ctx.INPUT_NAMES):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside evidence required")
        inputs=tuple(preserve.read(getattr(args,k),16384 if k=="selection_plan" else sel.MAX_BYTES)
                     for k in ctx.INPUT_NAMES)
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.request,16384),
                      args.expected_request_sha256,inputs)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,csv.Error) as exc:
        parser.exit(2,"Parameter research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
