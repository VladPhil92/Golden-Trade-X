"""Bounded local predictive sensitivity and exact retained utility explanations."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path
from statistics import mean

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_model_economic_integration as econ
from scripts import agent_model_training_experiment as experiment
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as sel
from scripts import agent_uncertainty_intelligence as unc

MODEL = "GTX_LOCAL_FINANCIAL_EXPLANATION_V1"
MAX_OUTPUT = 8*1024**2
MAX_ORIGINS = 8
FIELDS = (*eng.NUMERIC,*eng.CATEGORICAL)
POLICY = {"maximum_origins":MAX_ORIGINS,"reference_donors":"FIRST_MIDDLE_LAST_RESOLVED_TRAINING",
          "perturbation":"ONE_RAW_FIELD_SUBSTITUTION_THEN_FROZEN_TRANSFORM",
          "sensitivity":"MEAN_ABSOLUTE_PROBABILITY_CHANGE","economic_downside_weight":sel.DOWNSIDE_WEIGHT}


def request(raw,expected):
    if not isinstance(raw,bytes) or preserve.digest(raw)!=expected:
        raise ValueError("retained explanation request digest mismatch")
    obj=forward.parse(raw,16384)
    if (not isinstance(obj,dict) or set(obj)!={"schema","experiment_report_sha256","row_ids","economic_report_sha256"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid explanation request")
    for key in ("experiment_report_sha256","economic_report_sha256"):
        value=obj[key]
        if key=="economic_report_sha256" and value is None:
            continue
        if not isinstance(value,str) or not gateway.HASH.fullmatch(value):
            raise ValueError("invalid retained report digest")
    ids=obj["row_ids"]
    if (not isinstance(ids,list) or not 1<=len(ids)<=MAX_ORIGINS
            or any(not isinstance(v,str) or not gateway.HASH.fullmatch(v) for v in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError("invalid explanation origin list")
    return obj


def donors(part):
    resolved={r["row_id"] for r in part["labels"] if r["status"]=="RESOLVED"}
    rows=[r for r in part["features"] if r["row_id"] in resolved]
    if len(rows)!=len(resolved) or len(rows)<3:
        raise ValueError("invalid explanation reference population")
    return [rows[i] for i in (0,len(rows)//2,len(rows)-1)]


def causal(row,preprocessor):
    raw=row["features"]
    return {"row_id":row["row_id"],"decision_at":row["decision_at_utc"],
            "contract":{"momentum_direction":raw["momentum_direction"],
                        "alignment":raw["timeframe_alignment"]},"x":eng.transform(raw,preprocessor)}


def sensitivity(row,reference,preprocessor,chosen,baseline,fitted,original):
    base=causal(row,preprocessor)
    batch=[base]
    for name in FIELDS:
        for donor in reference:
            raw={**row["features"],name:donor["features"][name]}
            batch.append(causal({**row,"features":raw},preprocessor))
    predictions=ml.predictions(batch,baseline,{chosen:fitted[chosen]} if chosen in fitted else {})[chosen]
    p,e=predictions[0]
    primary=original["primary"]["probabilities"]
    expansion=original["expansion"]["probabilities"]["EXPANSION"]
    if (any(not math.isclose(v,primary[k],rel_tol=1e-10,abs_tol=1e-12) for k,v in zip(ml.CLASSES,p,strict=True))
            or not math.isclose(e,expansion,rel_tol=1e-10,abs_tol=1e-12)):
        raise ValueError("explanation baseline prediction mismatch")
    top=ml.CLASSES.index(original["primary"]["top"])
    details=[]
    for i,name in enumerate(FIELDS):
        changes=[]
        for j,donor in enumerate(reference):
            q,f=predictions[1+i*len(reference)+j]
            changes.append({"donor_row_id":donor["row_id"],"replacement":donor["features"][name],
                            "primary_delta":{k:b-a for k,a,b in zip(ml.CLASSES,p,q,strict=True)},
                            "expansion_delta":f-e})
        details.append({"feature":name,"observed_value":row["features"][name],"substitutions":changes,
                        "mean_absolute_top_probability_change":mean(abs(c["primary_delta"][ml.CLASSES[top]]) for c in changes),
                        "mean_absolute_expansion_probability_change":mean(abs(c["expansion_delta"]) for c in changes)})
    return {"row_id":row["row_id"],"decision_at_utc":row["decision_at_utc"],"prediction":original,
            "feature_sensitivity":details,
            "top_primary_features":[x["feature"] for x in sorted(details,key=lambda d:(-d["mean_absolute_top_probability_change"],d["feature"]))[:5]],
            "top_expansion_features":[x["feature"] for x in sorted(details,key=lambda d:(-d["mean_absolute_expansion_probability_change"],d["feature"]))[:5]]}


def utility(primary,payoffs):
    selected,scores=econ.choose(primary,payoffs)
    p=ml.normalized([primary[k] for k in ml.CLASSES],len(ml.CLASSES))
    arms={sel.ABSTAIN:{"expected_net_r":0.,"expected_downside_r":0.,"utility_r":0.,"class_terms":[]}}
    for arm,table in sorted(payoffs["payoffs"].items()):
        terms=[]
        for label,v in zip(ml.CLASSES,p,strict=True):
            net=v*table[label]["mean_net_r"]
            downside=v*table[label]["mean_downside_r"]
            terms.append({"class":label,"probability":v,"weighted_net_r":net,"weighted_downside_r":downside,
                          "utility_contribution_r":net-sel.DOWNSIDE_WEIGHT*downside})
        total=sum(t["utility_contribution_r"] for t in terms)
        if not math.isclose(total,scores[arm],rel_tol=1e-10,abs_tol=1e-12):
            raise ValueError("utility decomposition mismatch")
        arms[arm]={"expected_net_r":sum(t["weighted_net_r"] for t in terms),
                   "expected_downside_r":sum(t["weighted_downside_r"] for t in terms),
                   "utility_r":scores[arm],"class_terms":terms}
    return {"selected_arm":selected,"arms":arms,
            "reason":"POSITIVE_MAXIMUM_UTILITY" if selected!=sel.ABSTAIN else "NO_POSITIVE_ELIGIBLE_UTILITY",
            "utility_gap_to_next_arm_r":scores[selected]-max((v for k,v in scores.items() if k!=selected),default=scores[selected])}


def economic_binding(raw,expected,model):
    if raw is None:
        if expected is not None:
            raise ValueError("retained economic report required")
        return None
    if expected is None or preserve.digest(raw)!=expected:
        raise ValueError("retained economic report byte digest mismatch")
    obj=forward.parse(raw,econ.MAX_OUTPUT)
    if (not isinstance(obj,dict) or obj.get("schema")!=1 or obj.get("model")!=econ.MODEL
            or obj.get("model_experiment_report_sha256")!=model["report_sha256"]
            or obj.get("model_experiment_status")!=model["status"]
            or any(obj.get(k)!=model[k] for k in ("source","checkpoints","evidence_manifest_sha256","dataset_request_sha256"))):
        raise ValueError("economic report lineage mismatch")
    ready.bind(obj)
    comparison=obj["comparison"]
    if comparison is None or comparison["frozen_decisions"] is None:
        return None
    frozen=econ.freeze_decisions(model["comparison"],comparison["frozen_payoffs"])
    if frozen!=comparison["frozen_decisions"] or scenario.sha(frozen)!=comparison["frozen_decisions_sha256"]:
        raise ValueError("economic decision reconstruction mismatch")
    return comparison["frozen_payoffs"],frozen


def report(bundle,expected,raw,expected_request,explanation_raw,expected_explanation,economic_raw=None):
    req=request(explanation_raw,expected_explanation)
    model,diag=experiment.report_with_diagnostics(bundle,expected,raw,expected_request)
    if ready.bind(model)!=req["experiment_report_sha256"]:
        raise ValueError("retained model experiment digest mismatch")
    economic=economic_binding(economic_raw,req["economic_report_sha256"],model)
    body={"status":"BLOCKED_BY_MODEL_EXPERIMENT","explanations":None,"reference_donor_ids":None}
    if diag is not None:
        uncertainty=unc.analyze(model,diag)
        ledger={r["row_id"]:r for r in uncertainty["monitor_ledger"]}
        features=diag["features"]
        monitor={r["row_id"]:r for r in features["partitions"]["monitor"]["features"]}
        matrix={r["row_id"]:r["values"] for r in features["partitions"]["monitor"]["matrix"]}
        if set(req["row_ids"])-set(monitor):
            raise ValueError("requested explanation origin not in monitor")
        reference=donors(features["partitions"]["training"])
        chosen=model["comparison"]["selection"]["candidate"]
        results=[]
        for rid in req["row_ids"]:
            row=monitor[rid]
            if causal(row,features["preprocessor"])["x"]!=matrix[rid]:
                raise ValueError("frozen matrix reconstruction mismatch")
            entry=sensitivity(row,reference,features["preprocessor"],chosen,diag["frozen_baseline"],
                              diag["fitted_candidates"],ledger[rid])
            entry["economic_explanation"]=None
            if economic is not None and rid in economic[1]:
                explanation=utility(ledger[rid]["primary"]["probabilities"],economic[0])
                decision=economic[1][rid]
                if (explanation["selected_arm"]!=decision["arms"]["SELECTED_MODEL"] or
                        any(not math.isclose(v["utility_r"],decision["expected_utility_r"]["SELECTED_MODEL"][k],
                                             rel_tol=1e-10,abs_tol=1e-12) for k,v in explanation["arms"].items())):
                    raise ValueError("economic explanation decision mismatch")
                entry["economic_explanation"]=explanation
            results.append(entry)
        body={"status":"HISTORICAL_LOCAL_EXPLANATIONS","explanations":results,
              "reference_donor_ids":[r["row_id"] for r in reference],
              "uncertainty_ledger_sha256":uncertainty["monitor_ledger_sha256"],
              "explanation_ledger_sha256":scenario.sha(results)}
    result={"schema":1,"model":MODEL,**body,"source":model["source"],"checkpoints":model["checkpoints"],
            "evidence_manifest_sha256":expected,"dataset_request_sha256":expected_request,
            "explanation_request_sha256":expected_explanation,"model_experiment_report_sha256":model["report_sha256"],
            "economic_report_byte_sha256":req["economic_report_sha256"],"economic_replay_recomputed":False,
            "policy":POLICY,"causal_feature_influence_verified":False,"additive_feature_attribution_verified":False,
            "automatic_decision_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Single-feature hybrid inputs may not correspond to feasible market observations.",
                           "Sensitivity is local to three deterministic training donors, not SHAP, causal effects or global importance.",
                           "Uncertainty diagnostics are reconstructed; economic inputs are retained report integrity and decision replay only.",
                           "No economic explanation for origins without an original resolved decision; no realized returns used in decomposition.",
                           "Historical research only, not independent validation or execution permission."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("explanation report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","dataset_request","explanation_request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    parser.add_argument("--economic-report",type=Path)
    for name in ("expected_manifest_sha256","expected_request_sha256","expected_explanation_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.dataset_request,16384),
                      args.expected_request_sha256,preserve.read(args.explanation_request,16384),
                      args.expected_explanation_sha256,
                      preserve.read(args.economic_report,econ.MAX_OUTPUT) if args.economic_report else None)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Financial explanation rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
