"""Scoped adaptive research dossier: retained integrity and cross-module lineage, not acceptance."""
from __future__ import annotations

import argparse
import ast
import json
import sqlite3
import tempfile
from pathlib import Path

from scripts import agent_adaptive_parameter_optimization as opt
from scripts import agent_advanced_market_regime as regime
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_champion_challenger as cc
from scripts import agent_contextual_strategy_selection as ctx
from scripts import agent_controlled_incremental_learning as inc
from scripts import agent_evidence_gateway as gateway
from scripts import agent_experimental_meta_learning as meta
from scripts import agent_explainable_financial_intelligence as explain
from scripts import agent_institutional_readiness as ready
from scripts import agent_institutional_release_audit as release
from scripts import agent_model_training_experiment as exp
from scripts import agent_predictive_model_drift as drift
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_uncertainty_intelligence as unc
from scripts.agent_memory import Journal

MODEL = "GTX_ADAPTIVE_RESEARCH_VALIDATION_V1"
MAX_OUTPUT = 2*1024**2
PHASES = {
    "12.1":("regime",regime), "12.2":("drift",drift), "12.3":("context",ctx),
    "12.4":("optimization",opt), "12.5":("challenger",cc), "12.6":("incremental",inc),
    "12.7":("meta_learning",meta), "12.8":("uncertainty",unc), "12.9":("explanation",explain),
}
MODULES = {"experiment":exp,**{name:module for name,module in PHASES.values()}}
SCORED = {
    "experiment":("HISTORICAL_THREE_WINDOW_EXPERIMENT_SCORED",),
    "regime":("DESCRIPTIVE_REGIME_SCREEN",),
    "drift":("DRIFT_REVIEW_REQUIRED","NO_CONFIGURED_DRIFT_ALERT"),
    "context":("HISTORICAL_CONTEXTUAL_POLICY_COMPARISON",),
    "optimization":("HISTORICAL_PARAMETER_COMPARISON",),
    "challenger":("CHALLENGER_REVIEW_CANDIDATE","CHALLENGER_REVIEW_CRITERIA_NOT_MET"),
    "incremental":("INCREMENTAL_REVIEW_CANDIDATE","INCREMENTAL_REVIEW_CRITERIA_NOT_MET"),
    "meta_learning":("HISTORICAL_META_LEARNING_COMPARISON",),
    "uncertainty":("HISTORICAL_UNCERTAINTY_SCREEN",),
    "explanation":("HISTORICAL_LOCAL_EXPLANATIONS",),
}
BLOCKED = {
    "experiment":("INSUFFICIENT_THREE_WINDOW_EVIDENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "regime":("INSUFFICIENT_REGIME_EVIDENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "drift":("BLOCKED_BY_MODEL_EXPERIMENT",),
    "context":("INSUFFICIENT_CONTEXTUAL_EVIDENCE","INSUFFICIENT_REGIME_REFERENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "optimization":("INSUFFICIENT_OPTIMIZATION_EVIDENCE","INSUFFICIENT_REGIME_REFERENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "challenger":("BLOCKED_BY_ORIGINAL_EXPERIMENT","BLOCKED_BY_LATER_AUDIT","INSUFFICIENT_CHALLENGER_EVIDENCE"),
    "incremental":("INSUFFICIENT_INCREMENTAL_EVIDENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "meta_learning":("INSUFFICIENT_META_LEARNING_EVIDENCE","BLOCKED_BY_ANCHOR_AUDIT"),
    "uncertainty":("BLOCKED_BY_MODEL_EXPERIMENT",),
    "explanation":("BLOCKED_BY_MODEL_EXPERIMENT",),
}
DENIALS = {
    "experiment":("final_window_used_for_fit","final_window_used_for_candidate_selection","validation_used_for_fit"),
    "regime":("automatic_retraining_authorized","regime_predictive_accuracy_verified","regime_probabilities_calibrated"),
    "drift":("automatic_retraining_authorized","automatic_strategy_change_authorized","drift_statistically_confirmed"),
    "context":("evaluation_returns_used_for_fit","automatic_strategy_change_authorized"),
    "optimization":("final_returns_used_for_selection","automatic_parameter_change_authorized"),
    "challenger":("comparison_used_for_pair_selection","comparison_used_for_fit","automatic_model_promotion_authorized",
                  "challenger_promoted","statistical_superiority_verified"),
    "incremental":("retention_used_for_update","evaluation_used_for_update","automatic_model_promotion_authorized",
                   "automatic_retraining_authorized","model_artifact_deployed"),
    "meta_learning":("test_labels_used_for_state","final_test_used_for_method_selection",
                     "automatic_learning_rule_change_authorized","automatic_model_promotion_authorized",
                     "meta_learning_generalization_verified"),
    "uncertainty":("final_labels_used_for_uncertainty_thresholds","prediction_set_coverage_guaranteed",
                   "epistemic_uncertainty_identified","automatic_abstention_policy_authorized"),
    "explanation":("economic_replay_recomputed","causal_feature_influence_verified",
                   "additive_feature_attribution_verified","automatic_decision_authorized"),
}
ML_LINKED = ("drift","uncertainty","explanation")
MAX_INPUT = 128*1024**2


def retained(name,raw,expected):
    module=MODULES[name]
    if (not isinstance(raw,bytes) or len(raw)>module.MAX_OUTPUT or not isinstance(expected,str)
            or not gateway.HASH.fullmatch(expected) or preserve.digest(raw)!=expected):
        raise ValueError("retained adaptive report byte digest mismatch: "+name)
    obj=forward.parse(raw,module.MAX_OUTPUT)
    if (not isinstance(obj,dict) or type(obj.get("schema")) is not int or obj["schema"]!=1
            or obj.get("model")!=module.MODEL or obj.get("status") not in (*SCORED[name],*BLOCKED[name])):
        raise ValueError("unexpected adaptive report contract: "+name)
    ready.bind(obj)
    if scenario.sha(obj["policy"])!=scenario.sha(module.POLICY):
        raise ValueError("adaptive report policy mismatch: "+name)
    if any(obj.get(k) is not False for k in DENIALS[name]):
        raise ValueError("adaptive report denial mismatch: "+name)
    if name in ("context","optimization") and (obj["actual_account_pnl"] is not None or obj["strategy_selected"] is not None):
        raise ValueError("unexpected adaptive economic authority")
    return obj


def technical(root):
    root=Path(root).resolve(strict=True)
    prior=release.technical(root)
    checks={}
    flags=list(prior["review_flags"])
    for phase,stem in {**{k:v[1].__name__.split(".")[-1] for k,v in PHASES.items()},
                       "12.10":"agent_adaptive_intelligence_validation"}.items():
        module="scripts/"+stem+".py"
        test="tests/test_"+stem+".py"
        test_digest=None
        try:
            raw=release.ordinary(root,test,release.MAX_SOURCE)
            ast.parse(raw,filename=test)
            test_digest=preserve.digest(raw)
        except (OSError,ValueError,SyntaxError,RecursionError):
            flags.append("ADAPTIVE_TEST_REVIEW:"+phase)
        present=module in prior["source_fingerprints"]
        if not present:
            flags.append("ADAPTIVE_MODULE_REVIEW:"+phase)
        checks[phase]={"module":module,"registered_source_fingerprint":prior["source_fingerprints"].get(module),
                       "test":test,"test_sha256":test_digest,"test_execution_verified":False}
    return {"phase_inventory":checks,"review_flags":sorted(set(flags)),
            "registered_modules":prior["registered_modules"],"capability_groups":prior["capability_groups"],
            "source_scope_sha256":prior["source_scope_sha256"],"ci_results_authenticated":False,
            "tests_executed_by_audit":False}


def pins(name,obj):
    if name=="regime":
        return [obj[k] for k in ("training_checkpoint","evaluation_checkpoint")]
    if name=="challenger":
        return [obj["comparison_checkpoint"]]
    keys=("training","evaluation","monitor") if name in ("experiment",*ML_LINKED) else MODULES[name].PINS
    if set(obj["checkpoints"])!=set(keys):
        raise ValueError("adaptive checkpoint contract mismatch: "+name)
    return [obj["checkpoints"][k] for k in keys]


def verify_bundle(path,digest,source=None,previous=None):
    manifest=preserve.verify(path,digest)
    anchor=manifest["snapshot"]["checkpoint"]
    bound=(manifest["snapshot"]["db_bytes"],manifest["snapshot"]["db_sha256"])
    if source is not None and source!=manifest["source"]:
        raise ValueError("adaptive bundle source mismatch")
    with tempfile.TemporaryDirectory(prefix="gtx-adaptive-review-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(path)/preserve.DB,private)
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved evidence changed")
        events=Journal(private).history((anchor["seq"],anchor["event_hash"]))
        if len(events)!=anchor["seq"]:
            raise ValueError("adaptive evidence tip mismatch")
        if previous is not None:
            ready.bound_prefix(events,previous,manifest["source"],manifest["source"])
        if backup.digest_file(private)!=bound:
            raise ValueError("private evidence changed")
    return manifest,events


def verify_pins(objects,original,later=None):
    original_digest,manifest,events=original
    for name,obj in objects.items():
        if obj["source"]!=manifest["source"]:
            raise ValueError("adaptive report source mismatch: "+name)
        if name=="challenger":
            if (obj["original_evidence_manifest_sha256"]!=original_digest
                    or obj["original_evidence_checkpoint"]!=manifest["snapshot"]["checkpoint"]):
                raise ValueError("challenger original anchor mismatch")
            if later is None or obj["later_evidence_manifest_sha256"]!=later[0]:
                raise ValueError("challenger later anchor required")
            _,m,ev=later
            p=ready.bound_prefix(ev,obj["comparison_checkpoint"],obj["source"],m["source"])
            if (len(p)<=len(events) or obj["comparison_earliest_utc"]!=events[-1]["event_time"]+cc.prob.EMBARGO
                    or p[-1]["event_time"]<obj["comparison_earliest_utc"]):
                raise ValueError("challenger later chronology mismatch")
            if m["status"]=="PRESERVED_REVIEW_REQUIRED" and obj["status"] in SCORED[name]:
                raise ValueError("scored challenger on review-required evidence")
        else:
            if obj["evidence_manifest_sha256"]!=original_digest:
                raise ValueError("adaptive report anchor mismatch: "+name)
            seqs=[]
            for pin in pins(name,obj):
                p=ready.bound_prefix(events,pin,obj["source"],manifest["source"])
                seqs.append(len(p))
            if any(a>=b for a,b in zip(seqs,seqs[1:])):
                raise ValueError("adaptive report checkpoint order mismatch: "+name)
        if manifest["status"]=="PRESERVED_REVIEW_REQUIRED" and obj["status"] in SCORED[name]:
            raise ValueError("scored adaptive report on review-required evidence")


def lineage(objects):
    links={}
    model=objects.get("experiment")
    for name in (*ML_LINKED,"challenger"):
        obj=objects.get(name)
        if obj is None:
            links[name]="NOT_PROVIDED"
            continue
        if model is None:
            links[name]="ORIGINAL_EXPERIMENT_NOT_PROVIDED"
            continue
        key="original_experiment_report_sha256" if name=="challenger" else "model_experiment_report_sha256"
        if obj[key]!=model["report_sha256"] or obj["dataset_request_sha256"]!=model["dataset_request_sha256"]:
            raise ValueError("adaptive experiment lineage mismatch: "+name)
        if name=="challenger":
            if obj["original_experiment_status"]!=model["status"]:
                raise ValueError("challenger experiment status mismatch")
            if obj["pair"] is not None and obj["pair"]!=cc.select(model["comparison"]["selection"]):
                raise ValueError("challenger frozen pair mismatch")
        else:
            if obj["checkpoints"]!=model["checkpoints"]:
                raise ValueError("adaptive experiment checkpoints mismatch: "+name)
            if name!="explanation" and obj["model_experiment_status"]!=model["status"]:
                raise ValueError("adaptive experiment status mismatch: "+name)
            if obj["status"] in SCORED[name]:
                if model["status"] not in SCORED["experiment"]:
                    raise ValueError("scored dependent on blocked experiment")
                candidate=model["comparison"]["selection"]["candidate"]
                if name=="drift" and obj["candidate"]!=candidate:
                    raise ValueError("drift candidate mismatch")
                if name=="uncertainty" and obj["reference"]["candidate"]!=candidate:
                    raise ValueError("uncertainty candidate mismatch")
        if name=="challenger" and obj["status"] in SCORED[name] and model["status"] not in SCORED["experiment"]:
            raise ValueError("scored challenger on blocked experiment")
        links[name]="RETAINED_EXPERIMENT_LINEAGE_MATCH"
    u,x=objects.get("uncertainty"),objects.get("explanation")
    links["uncertainty_explanation"]="NOT_COMPARABLE"
    if u is not None and u["status"] in SCORED["uncertainty"]:
        if scenario.sha(u["monitor_ledger"])!=u["monitor_ledger_sha256"]:
            raise ValueError("uncertainty ledger digest mismatch")
        rows={r["row_id"]:r for r in u["monitor_ledger"]}
        if len(rows)!=len(u["monitor_ledger"]):
            raise ValueError("duplicate uncertainty origin")
        if x is not None and x["status"] in SCORED["explanation"]:
            if (x["model_experiment_report_sha256"]!=u["model_experiment_report_sha256"]
                    or x["checkpoints"]!=u["checkpoints"] or x["dataset_request_sha256"]!=u["dataset_request_sha256"]
                    or x["uncertainty_ledger_sha256"]!=u["monitor_ledger_sha256"]
                    or scenario.sha(x["explanations"])!=x["explanation_ledger_sha256"]):
                raise ValueError("uncertainty explanation lineage mismatch")
            ids=set()
            for row in x["explanations"]:
                rid=row["row_id"]
                if rid in ids or rid not in rows or row["prediction"]!=rows[rid] or row["decision_at_utc"]!=rows[rid]["decision_at_utc"]:
                    raise ValueError("explanation prediction trace mismatch")
                ids.add(rid)
            if not 1<=len(ids)<=explain.MAX_ORIGINS:
                raise ValueError("invalid explanation trace count")
            links["uncertainty_explanation"]="RETAINED_PREDICTION_TRACES_MATCH"
    references=[]
    for name in ("regime","context","optimization"):
        obj=objects.get(name)
        if obj is not None and obj["frozen_reference" if name=="regime" else "frozen_regime"] is not None:
            pin=obj["training_checkpoint"] if name=="regime" else obj["checkpoints"]["regime_checkpoint"]
            value=obj["frozen_reference" if name=="regime" else "frozen_regime"]
            for other,other_pin,other_value in references:
                if pin==other_pin:
                    if scenario.sha(value)!=scenario.sha(other_value):
                        raise ValueError("same-pin regime reference mismatch")
                    links[other+"_"+name]="RETAINED_REGIME_REFERENCE_MATCH"
            references.append((name,pin,value))
    return links


def report(root,*,bundles=None,reports=None):
    bundles={} if bundles is None else bundles
    reports={} if reports is None else reports
    if set(bundles)-{"original","later"} or set(reports)-set(MODULES) or ("later" in bundles and "original" not in bundles):
        raise ValueError("invalid adaptive validation input groups")
    if reports and "original" not in bundles:
        raise ValueError("original evidence required for retained reports")
    if sum(len(raw) for raw,_ in reports.values())>MAX_INPUT:
        raise ValueError("adaptive report input budget exceeded")
    tech=technical(root)
    objects={name:retained(name,raw,digest) for name,(raw,digest) in reports.items()}
    evidence={}
    if "original" in bundles:
        path,digest=bundles["original"]
        manifest,events=verify_bundle(path,digest)
        later=None
        evidence["original"]={"manifest_sha256":digest,"status":manifest["status"],
                              "source":manifest["source"],"checkpoint":manifest["snapshot"]["checkpoint"]}
        if "later" in bundles:
            p,d=bundles["later"]
            m,ev=verify_bundle(p,d,manifest["source"],manifest["snapshot"]["checkpoint"])
            if len(ev)<=len(events):
                raise ValueError("later evidence must extend original")
            later=(d,m,ev)
            evidence["later"]={"manifest_sha256":d,"status":m["status"],"source":m["source"],
                               "checkpoint":m["snapshot"]["checkpoint"]}
        verify_pins(objects,(digest,manifest,events),later)
    links=lineage(objects)
    sections={}
    for name in MODULES:
        obj=objects.get(name)
        sections[name]={"status":"NOT_PROVIDED" if obj is None else "RETAINED_SCORED_RESEARCH" if obj["status"] in SCORED[name]
                        else "RETAINED_BLOCKED_OR_INSUFFICIENT",
                        "reported_status":None if obj is None else obj["status"],
                        "artifact_sha256":None if obj is None else reports[name][1],
                        "report_sha256":None if obj is None else obj["report_sha256"],
                        "anchor_checked":obj is not None,"experiment_recomputed":False}
    missing=[k for k,v in sections.items() if v["status"]=="NOT_PROVIDED"]
    insufficient=[k for k,v in sections.items() if v["status"]=="RETAINED_BLOCKED_OR_INSUFFICIENT"]
    result={"schema":1,"model":MODEL,"status":"ADAPTIVE_RESEARCH_REVIEW_ONLY",
            "technical":tech,"evidence":evidence,"sections":sections,"lineage":links,
            "missing_reports":missing,"blocked_or_insufficient_reports":insufficient,
            "all_scopes_reported_as_scored":not missing and not insufficient,
            "all_experiments_reproduced":False,"same_policy_end_to_end_verified":False,
            "adaptive_intelligence_validated":False,"automatic_adaptation_authorized":False,
            "production_release_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "outstanding_requirements":["INDEPENDENT_EXACT_RELEASE_CI_AND_RUNTIME_VERIFICATION",
                "SUFFICIENT_AUTHENTICATED_EMPIRICAL_EVIDENCE","INDEPENDENT_EXPERIMENT_REPRODUCTION_AND_STATISTICAL_REVIEW",
                "SAME_DEPLOYMENT_POLICY_ECONOMIC_AND_PROSPECTIVE_VALIDATION","SEPARATE_OPERATIONAL_AUTHORIZATION"],
            "limitations":["Retained byte/body integrity, source and pin validation and selected cross-report joins only.",
                           "Reports are not rerun; reported scores and policy consistency do not verify their scientific validity.",
                           "Statistical count learning and ML experiments are separate scopes, not one deployed adaptive policy.",
                           "All reports except later challenger must use a single original preservation bundle in this dossier.",
                           "No automatic promotion, economic superiority, live readiness or release approval."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("adaptive validation report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=release.registry.ROOT)
    for name in ("original","later",*MODULES):
        parser.add_argument("--"+name.replace("_","-"),type=Path)
        parser.add_argument("--"+name.replace("_","-")+"-sha256")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json" or args.output.exists():
            raise ValueError("new exclusive JSON output required")
        bundles={}
        reports={}
        for name in ("original","later",*MODULES):
            path,digest=getattr(args,name),getattr(args,name+"_sha256")
            if (path is None)!=(digest is None):
                raise ValueError("complete input pair required: "+name)
            if path is None:
                continue
            if name in ("original","later"):
                if path.resolve() in args.output.resolve().parents:
                    raise ValueError("output must be outside preserved evidence")
                bundles[name]=(path,digest)
            else:
                reports[name]=(preserve.read(path,MODULES[name].MAX_OUTPUT),digest)
        result=report(args.root,bundles=bundles,reports=reports)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Adaptive validation rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
