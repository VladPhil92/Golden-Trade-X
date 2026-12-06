"""Historical model-to-strategy comparison on matched original quote replay."""
from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_model_training_experiment as experiment
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as sel
from scripts.agent_memory import Journal

MODEL = "GTX_MODEL_ECONOMIC_INTEGRATION_V1"
MAX_OUTPUT = 16*1024**2
INPUT_NAMES = ("selection_plan","observations","ticks","policy","provenance")


def choose(primary,payoffs,*,downside_weight=sel.DOWNSIDE_WEIGHT,minimum_utility=0.):
    """Only frozen class probabilities and training payoff table enter the decision."""
    if (not math.isfinite(downside_weight) or not 0<=downside_weight<=2
            or not math.isfinite(minimum_utility) or not 0<=minimum_utility<=1):
        raise ValueError("invalid economic utility parameters")
    if set(primary)!=set(ml.CLASSES) or payoffs["status"]!="FROZEN_PAYOFF_TABLE":
        raise ValueError("invalid economic decision inputs")
    p=ml.normalized([primary[k] for k in ml.CLASSES],len(ml.CLASSES))
    scores={sel.ABSTAIN:0.}
    for arm,table in sorted(payoffs["payoffs"].items()):
        if arm not in sel.STRATEGIES:
            raise ValueError("unknown payoff arm")
        scores[arm]=sum(v*(table[k]["mean_net_r"]-downside_weight*table[k]["mean_downside_r"])
                        for k,v in zip(ml.CLASSES,p,strict=True))
    if not all(math.isfinite(x) for x in scores.values()):
        raise ValueError("nonfinite expected utility")
    selected=min(scores,key=lambda a:(-scores[a],a!=sel.ABSTAIN,a))
    return (selected if scores[selected]>minimum_utility else sel.ABSTAIN),scores


def freeze_decisions(comparison,payoffs):
    candidate=comparison["selection"]["candidate"]
    if candidate not in ml.MODELS:
        raise ValueError("unknown frozen candidate")
    policies={"SELECTED_MODEL":candidate,"LAPLACE_POLICY":"LAPLACE","GTX_CONDITIONAL_POLICY":"GTX_CONDITIONAL"}
    predictions=comparison["final_predictions"]
    witnesses=comparison["final_outcome_witnesses"]
    if (scenario.sha(predictions)!=comparison["final_predictions_sha256"]
            or scenario.sha(witnesses)!=comparison["final_outcome_witnesses_sha256"]):
        raise ValueError("prediction ledger digest mismatch")
    by_id={w["row_id"]:w for w in witnesses}
    if len(by_id)!=len(witnesses) or len(predictions)!=len(by_id):
        raise ValueError("prediction witness identity mismatch")
    decisions={}
    previous=-1
    for row in predictions:
        rid=row["row_id"]
        if rid in decisions or rid not in by_id or row["decision_at_utc"]<=previous:
            raise ValueError("unordered or duplicate final origin")
        previous=row["decision_at_utc"]
        if set(row["probabilities"])!=set(policies.values()):
            raise ValueError("final policy distribution mismatch")
        arms={}
        utilities={}
        for name,model in policies.items():
            arms[name],utilities[name]=choose(row["probabilities"][model]["primary"],payoffs)
        decisions[rid]={"decision_at_utc":previous,"arms":arms,"expected_utility_r":utilities}
    return decisions


def compare(comparison,training,final_data,groups,policy,source,final_pin,earliest):
    payoffs=sel.payoff_fit(training)
    result={"status":"INSUFFICIENT_MATCHED_ECONOMIC_EVIDENCE",
            "training_match":{k:v for k,v in training.items() if k!="rows"},
            "frozen_payoffs":payoffs,"final_match":None,"decision_ledger":None,"metrics":None,
            "frozen_decisions":None,
            "selected_minus_reference_mean_r":None}
    if payoffs["status"]!="FROZEN_PAYOFF_TABLE":
        return result
    decisions=freeze_decisions(comparison,payoffs)
    # Freeze every predictive decision before consulting the matched final returns.
    frozen_sha=scenario.sha(decisions)
    final=sel.match(final_data,groups,policy,source["offset_seconds"],earliest=earliest)
    eligible=[r for r in final_data["rows"] if r["decision_at"]>=earliest and r["status"]=="RESOLVED"]
    if set(decisions)!={r["event_hash"] for r in eligible}:
        raise ValueError("final prediction coverage differs from original resolved cohort")
    witnesses={w["row_id"]:w for w in comparison["final_outcome_witnesses"]}
    for row in eligible:
        rid=row["event_hash"]
        f=dataset.feature_row(row)
        label=dataset.label_row(row,final_pin,final_data["cutoff"])
        expected={"row_id":rid,"origin_seq":f["origin_seq"],"horizon_start_utc":f["horizon_start_utc"],
                  "horizon_end_utc":f["horizon_end_utc"],"origin_contract_sha256":f["origin_contract_sha256"],
                  "label":label}
        if witnesses[rid]!=expected or decisions[rid]["decision_at_utc"]!=f["decision_at_utc"]:
            raise ValueError("final forecast origin or outcome witness mismatch")
    matched=final["rows"]
    stats=prob.summary([r["origin"] for r in matched],prob.MIN_TEST,prob.MIN_TEST_CLASS)
    result.update(final_match={**{k:v for k,v in final.items() if k!="rows"},"sample":stats},
                  frozen_decisions_sha256=frozen_sha,frozen_decisions=decisions)
    if not stats["passes_minimum"] or final["coverage"]<sel.MIN_COVERAGE:
        return result
    paths={a:[] for a in (*sel.ARMS,"SELECTED_MODEL","LAPLACE_POLICY","GTX_CONDITIONAL_POLICY")}
    ledger=[]
    for row in matched:
        rid=row["origin"]["event_hash"]
        decision=decisions[rid]
        values=row["values"]
        for arm in sel.ARMS:
            paths[arm].append(values[arm])
        for name,arm in decision["arms"].items():
            paths[name].append(values[arm])
        ledger.append({"row_id":rid,"forecast_at_utc":decision["decision_at_utc"],
                       "shadow_decision_utc":row["decision_utc"],"shadow_observed_utc":row["shadow_observed_utc"],
                       "selected_arms":decision["arms"],"expected_utility_r":decision["expected_utility_r"],
                       "matched_net_r":values,"directions":row["directions"]})
    metrics={k:sel.path_metrics(v) for k,v in paths.items()}
    result.update(status="HISTORICAL_MODEL_POLICY_COMPARISON",decision_ledger=ledger,
                  decision_ledger_sha256=scenario.sha(ledger),metrics=metrics,
                  selected_minus_reference_mean_r={k:metrics["SELECTED_MODEL"]["mean_net_r"]-
                      metrics[k]["mean_net_r"] for k in paths if k!="SELECTED_MODEL"})
    return result


def report(bundle,expected,raw,expected_request,expected_experiment,replay_inputs):
    if not isinstance(expected_experiment,str) or not gateway.HASH.fullmatch(expected_experiment):
        raise ValueError("retained model experiment report digest required")
    if len(replay_inputs)!=5 or any(not isinstance(x,bytes) or not 0<len(x)<=limit
            for x,limit in zip(replay_inputs,(16384,*([sel.MAX_BYTES]*4)),strict=True)):
        raise ValueError("complete bounded original replay inputs required")
    req=dataset.request(raw)
    plan=sel.parse_plan(replay_inputs[0])
    if (req["monitor_checkpoint"] is None or plan["source"]!=req["source"]
            or plan["training_checkpoint"]!=req["training_checkpoint"]
            or plan["evaluation_checkpoint"]!=req["monitor_checkpoint"]):
        raise ValueError("economic plan must match training and final experiment checkpoints")
    model=experiment.report(bundle,expected,raw,expected_request)
    if ready.bind(model)!=expected_experiment:
        raise ValueError("retained model experiment digest mismatch")
    manifest=preserve.verify(bundle,expected)
    pin=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    body={"status":"BLOCKED_BY_MODEL_EXPERIMENT","comparison":None,"replay_contract_validated":False}
    if model["status"]=="HISTORICAL_THREE_WINDOW_EXPERIMENT_SCORED":
        with tempfile.TemporaryDirectory(prefix="gtx-model-economics-") as folder:
            private=Path(folder)/preserve.DB
            backup.copy_bounded(Path(bundle)/preserve.DB,private)
            if backup.digest_file(private)!=bound:
                raise ValueError("verified evidence database changed")
            events=Journal(private).history((pin["seq"],pin["event_hash"]))
            if len(events)!=pin["seq"]:
                raise ValueError("snapshot does not end at anchor")
            source=req["source"]
            cohorts={}
            for name in dataset.PARTITIONS:
                prefix=ready.bound_prefix(events,req[name+"_checkpoint"],source,manifest["source"])
                cohorts[name]=dataset.checked_cohort(prefix,source)
            policy,groups,provenance=sel.replay_inputs(*replay_inputs[1:],plan)
            training=sel.match(cohorts["training"],groups,policy,source["offset_seconds"])
            result=compare(model["comparison"],training,cohorts["monitor"],groups,policy,source,
                           req["monitor_checkpoint"],cohorts["evaluation"]["cutoff"]+prob.EMBARGO)
            body={"status":result["status"],"comparison":result,"replay_provenance":provenance,
                  "synthetic_source":provenance["source_type"]=="synthetic","replay_contract_validated":True}
            if backup.digest_file(private)!=bound:
                raise ValueError("private evidence changed")
    result={"schema":1,"model":MODEL,**body,
            "model_experiment_report_sha256":expected_experiment,"model_experiment_status":model["status"],
            "evidence_manifest_sha256":expected,"dataset_request_sha256":expected_request,
            "source":req["source"],"checkpoints":model["checkpoints"],
            "input_hashes":dict(zip(INPUT_NAMES,map(preserve.digest,replay_inputs),strict=True)),
            "policy":{"downside_weight":sel.DOWNSIDE_WEIGHT,"minimum_matched_coverage":sel.MIN_COVERAGE,
                      "minimum_training_trades_per_arm":sel.MIN_TRADES,"tie_break":"ABSTAIN_THEN_LEXICAL",
                      "probabilities_used":"PRIMARY_SCENARIO_ONLY"},
            "final_returns_used_for_selection":False,"validation_returns_used_for_payoff_fit":False,
            "final_returns_used_for_payoff_fit":False,"actual_account_pnl":None,
            "same_policy_prospective_verified":False,"strategy_selected":None,
            **dict.fromkeys(ready.DENIED,False),
            "limitations":["Retrospective common-complete matching can induce selection bias.",
                           "Class-conditional training payoff estimates assume transportability.",
                           "Expansion probabilities do not enter this utility; selection uses the 11.5 joint loss.",
                           "Cumulative net R is not portfolio equity; no simultaneous capital allocation.",
                           "Original replay costs are modeled; no actual fills, independent attestation or live orders."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("model economic report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","dataset_request","output",*INPUT_NAMES):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_request_sha256","expected_experiment_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside preserved evidence required")
        inputs=tuple(preserve.read(getattr(args,k),16384 if k=="selection_plan" else sel.MAX_BYTES)
                     for k in INPUT_NAMES)
        result=report(args.bundle,args.expected_manifest_sha256,
                      preserve.read(args.dataset_request,dataset.MAX_REQUEST),args.expected_request_sha256,
                      args.expected_experiment_sha256,inputs)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning,csv.Error) as exc:
        parser.exit(2,"Model economic comparison rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
