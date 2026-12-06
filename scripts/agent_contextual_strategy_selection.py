"""Three-window contextual economic research with frozen regime and payoff estimates."""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from scripts import agent_advanced_market_regime as regime
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_model_economic_integration as economics
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as sel
from scripts.agent_memory import Journal

MODEL = "GTX_CONTEXTUAL_STRATEGY_RESEARCH_V1"
MAX_OUTPUT = 16*1024**2
MIN_CONTEXT_CLASS = 10
SHRINKAGE = 20
INPUT_NAMES = economics.INPUT_NAMES
PINS = ("regime_checkpoint","training_checkpoint","evaluation_checkpoint")
CONTEXTS = tuple(a+"/"+b for a in ("ALIGNED_UP","ALIGNED_DOWN","DIVERGENT","MIXED_OR_RANGE")
                 for b in ("LOW","NORMAL_OR_MIXED","HIGH","SHOCK"))
POLICY = {"context_class_minimum":MIN_CONTEXT_CLASS,"context_arm_trade_minimum":sel.MIN_TRADES,
          "context_shrinkage":SHRINKAGE,"downside_weight":sel.DOWNSIDE_WEIGHT,
          "minimum_matched_coverage":sel.MIN_COVERAGE,"embargo_seconds":prob.EMBARGO,
          "missing_or_pending_context":"POOLED_FALLBACK","tie_break":"ABSTAIN_THEN_LEXICAL"}


def request(raw):
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source",*PINS}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid contextual request")
    prob.source_contract(obj["source"])
    pins=[forward.pin_check(obj[k]) for k in PINS]
    if any(a["seq"]>=b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("contextual checkpoints must increase")
    return obj


def contexts(ledger):
    result={}
    for row in ledger:
        pin=row["origin_checkpoint"]
        rid=pin["event_hash"]
        if rid in result:
            raise ValueError("duplicate regime origin")
        value=row["confirmed_context"]
        if value is not None and value not in CONTEXTS:
            raise ValueError("unknown regime context")
        result[rid]={"checkpoint":pin,"decision_at_utc":row["decision_at_utc"],
                     "context":None if row["transition_pending"] else value}
    return result


def context_at(origin,index):
    item=index.get(origin["event_hash"])
    if item is None:
        return None
    if item["checkpoint"]!={"seq":origin["seq"],"event_hash":origin["event_hash"]} or (
            item["decision_at_utc"]!=origin["decision_at"]):
        raise ValueError("regime and scenario origin mismatch")
    return item["context"]


def fit_payoffs(training,index,*,shrinkage=SHRINKAGE):
    if type(shrinkage) is not int or not 1<=shrinkage<=100:
        raise ValueError("invalid contextual shrinkage")
    pooled=sel.payoff_fit(training)
    result={"status":pooled["status"],"pooled":pooled,"contexts":{},
            "context_counts":{},"training_context_sha256":scenario.sha(index)}
    if pooled["status"]!="FROZEN_PAYOFF_TABLE":
        return result
    buckets=defaultdict(list)
    for row in training["rows"]:
        buckets[context_at(row["origin"],index)].append(row)
    result["context_counts"]={k or "UNKNOWN":len(v) for k,v in buckets.items()}
    for context,rows in sorted((k,v) for k,v in buckets.items() if k is not None):
        counts=Counter(r["label"] for r in rows)
        trades={a:sum(r["statuses"][a]=="RESOLVED_TRADE" for r in rows) for a in pooled["payoffs"]}
        table={}
        if all(counts[k]>=MIN_CONTEXT_CLASS for k in scenario.OUTCOMES):
            for arm,prior in pooled["payoffs"].items():
                if trades[arm]<sel.MIN_TRADES:
                    continue
                table[arm]={}
                for label in scenario.OUTCOMES:
                    values=[r["values"][arm] for r in rows if r["label"]==label]
                    n=len(values)
                    table[arm][label]={"count":n,
                        "mean_net_r":(sum(values)+shrinkage*prior[label]["mean_net_r"])/(n+shrinkage),
                        "mean_downside_r":(sum(max(0.,-v) for v in values)+
                                          shrinkage*prior[label]["mean_downside_r"])/(n+shrinkage)}
        result["contexts"][context]={"class_counts":{k:counts[k] for k in scenario.OUTCOMES},
                                    "resolved_trades":trades,"payoffs":table}
    return result


def decide(origin,index,fitted,payoffs):
    context=context_at(origin,index)
    prior=fitted["conditional"].get(prob.features(origin),fitted["baseline"])["primary"]
    global_table=payoffs["pooled"]
    local=payoffs["contexts"].get(context,{}).get("payoffs",{})
    # All eligible arms remain available; sparse local estimates fall back individually.
    contextual={**global_table,"payoffs":{**global_table["payoffs"],**local}}
    pooled,pooled_scores=economics.choose(prior,global_table)
    chosen,scores=economics.choose(prior,contextual)
    return {"context":context,"contextual_arms":sorted(local),"primary_probabilities":prior,
            "contextual_arm":chosen,"pooled_arm":pooled,
            "contextual_utility_r":scores,"pooled_utility_r":pooled_scores}


def compare(train_data,test_data,train_index,test_index,groups,policy,offset,train_start,test_start):
    if test_start<=train_data["cutoff"] or train_start>train_data["cutoff"]:
        raise ValueError("invalid contextual window boundaries")
    train_origins=[r for r in prob.resolved(train_data) if r["decision_at"]>=train_start]
    fitted=prob.fit(train_origins)
    training=sel.match(train_data,groups,policy,offset,earliest=train_start)
    payoffs=fit_payoffs(training,train_index)
    result={"status":"INSUFFICIENT_CONTEXTUAL_EVIDENCE","frozen_probability":fitted,
            "frozen_payoffs":payoffs,"training_match":{k:v for k,v in training.items() if k!="rows"},
            "decisions":None,"holdout_match":None,"metrics":None,"matched_ledger":None}
    if fitted["status"]!="FROZEN_RESEARCH_MODEL" or payoffs["status"]!="FROZEN_PAYOFF_TABLE":
        return result
    eligible=[r for r in test_data["rows"] if r["decision_at"]>=test_start]
    decisions={}
    used={r["event_hash"] for r in train_origins}
    for origin in eligible:
        rid=origin["event_hash"]
        if rid in used or rid in decisions:
            raise ValueError("contextual origin reuse")
        decisions[rid]={"decision_at_utc":origin["decision_at"],**decide(origin,test_index,fitted,payoffs)}
    frozen_sha=scenario.sha(decisions)
    final=sel.match(test_data,groups,policy,offset,earliest=test_start)
    stats=prob.summary([r["origin"] for r in final["rows"]],prob.MIN_TEST,prob.MIN_TEST_CLASS)
    result.update(decisions=decisions,decisions_sha256=frozen_sha,
                  holdout_match={**{k:v for k,v in final.items() if k!="rows"},"sample":stats},
                  contextual_estimate_origins=sum(bool(r["contextual_arms"]) for r in decisions.values()))
    if (not stats["passes_minimum"] or final["coverage"]<sel.MIN_COVERAGE
            or not any(payoffs["contexts"][k]["payoffs"] for k in payoffs["contexts"])):
        return result
    paths={a:[] for a in (*sel.ARMS,"CONTEXTUAL_POLICY","POOLED_POLICY")}
    ledger=[]
    for row in final["rows"]:
        rid=row["origin"]["event_hash"]
        d=decisions[rid]
        values=row["values"]
        if set(values)!=set(sel.ARMS) or any(not math.isfinite(v) for v in values.values()):
            raise ValueError("invalid matched returns")
        for arm in sel.ARMS:
            paths[arm].append(values[arm])
        paths["CONTEXTUAL_POLICY"].append(values[d["contextual_arm"]])
        paths["POOLED_POLICY"].append(values[d["pooled_arm"]])
        ledger.append({"row_id":rid,"context":d["context"],"contextual_arm":d["contextual_arm"],
                       "pooled_arm":d["pooled_arm"],"matched_net_r":values})
    if not any(decisions[row["row_id"]]["contextual_arms"] for row in ledger):
        return result
    metrics={k:sel.path_metrics(v) for k,v in paths.items()}
    result.update(status="HISTORICAL_CONTEXTUAL_POLICY_COMPARISON",metrics=metrics,matched_ledger=ledger,
                  matched_ledger_sha256=scenario.sha(ledger),
                  contextual_minus_pooled_mean_r=metrics["CONTEXTUAL_POLICY"]["mean_net_r"]-
                                                metrics["POOLED_POLICY"]["mean_net_r"])
    return result


def report(bundle,expected,raw,expected_request,replay_inputs):
    if not isinstance(expected_request,str) or not gateway.HASH.fullmatch(expected_request) or preserve.digest(raw)!=expected_request:
        raise ValueError("retained contextual request digest mismatch")
    req=request(raw)
    if len(replay_inputs)!=5 or any(not isinstance(x,bytes) or not 0<len(x)<=limit
            for x,limit in zip(replay_inputs,(16384,*([sel.MAX_BYTES]*4)),strict=True)):
        raise ValueError("complete bounded replay inputs required")
    plan=sel.parse_plan(replay_inputs[0])
    if any(plan[k]!=req[k] for k in ("source","training_checkpoint","evaluation_checkpoint")):
        raise ValueError("contextual replay plan mismatch")
    manifest=preserve.verify(bundle,expected)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    with tempfile.TemporaryDirectory(prefix="gtx-contextual-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("snapshot tip mismatch")
        source=req["source"]
        first,train,test=(ready.bound_prefix(events,req[k],source,manifest["source"]) for k in PINS)
        train_start=first[-1]["event_time"]+prob.EMBARGO
        test_start=train[-1]["event_time"]+prob.EMBARGO
        if train[-1]["event_time"]<train_start or test[-1]["event_time"]<test_start:
            raise ValueError("contextual windows violate embargo")
        body={"status":"BLOCKED_BY_ANCHOR_AUDIT","frozen_regime":None,"comparison":None,
              "replay_contract_validated":False}
        if manifest["status"]!="PRESERVED_REVIEW_REQUIRED":
            reference,_=regime.extract(first,source)
            tr,_=regime.extract(train,source)
            ev,_=regime.extract(test,source)
            if [r for r in tr if r["origin_checkpoint"]["seq"]<=len(first)]!=reference or (
                    [r for r in ev if r["origin_checkpoint"]["seq"]<=len(train)]!=tr):
                raise ValueError("regime history changed across prefixes")
            frozen=regime.fit(reference)
            body.update(status="INSUFFICIENT_REGIME_REFERENCE",frozen_regime=frozen)
            if frozen["status"]=="FROZEN_REGIME_LEVELS":
                def subset(rows,start,seq):
                    return [r for r in rows if r["origin_checkpoint"]["seq"]>seq and
                            min(r["decision_at_utc"],r["m15_close_utc"])>=start]
                train_regime=regime.screen(subset(tr,train_start,len(first)),frozen)
                test_regime=regime.screen(subset(ev,test_start,len(train)),frozen)
                first_data=dataset.checked_cohort(first,source)
                train_data=dataset.checked_cohort(train,source)
                test_data=dataset.checked_cohort(test,source)
                dataset.reconcile(first_data,train_data)
                dataset.reconcile(train_data,test_data)
                policy,groups,provenance=sel.replay_inputs(*replay_inputs[1:],plan)
                comparison=compare(train_data,test_data,contexts(train_regime["ledger"]),
                                   contexts(test_regime["ledger"]),groups,policy,source["offset_seconds"],
                                   train_start,test_start)
                body.update(status=comparison["status"],comparison=comparison,replay_contract_validated=True,
                            replay_provenance=provenance,synthetic_source=provenance["source_type"]=="synthetic",
                            training_regime_ledger_sha256=train_regime["ledger_sha256"],
                            evaluation_regime_ledger_sha256=test_regime["ledger_sha256"])
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"source":source,
            "checkpoints":{k:req[k] for k in PINS},"evidence_manifest_sha256":expected,
            "request_sha256":expected_request,"input_hashes":dict(zip(INPUT_NAMES,map(preserve.digest,replay_inputs),strict=True)),
            "training_eligible_from_utc":train_start,"evaluation_eligible_from_utc":test_start,
            "evaluation_returns_used_for_fit":False,"automatic_strategy_change_authorized":False,
            "actual_account_pnl":None,"strategy_selected":None,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Three historical windows; regime reference precedes payoff and probability fitting.",
                           "Uses GTX 9.6 probabilities, not the 11.5 ML candidate.",
                           "Sparse, unknown or pending regimes use pooled arm estimates; no fabricated contexts.",
                           "Context shrinkage and sample floors are experimental, not optimized or significance-tested.",
                           "Common-complete replay may be biased; cumulative R is not account equity or live trading."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("contextual report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","request","output",*INPUT_NAMES):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_request_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside evidence required")
        inputs=tuple(preserve.read(getattr(args,k),16384 if k=="selection_plan" else sel.MAX_BYTES) for k in INPUT_NAMES)
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.request,16384),
                      args.expected_request_sha256,inputs)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,csv.Error) as exc:
        parser.exit(2,"Contextual strategy research rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
