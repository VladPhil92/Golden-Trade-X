"""Historical uncertainty diagnostics over reconstructed frozen 11.5 models."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from pathlib import Path
from statistics import mean

from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_model_training_experiment as experiment
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_PREDICTIVE_UNCERTAINTY_SCREEN_V1"
MAX_OUTPUT = 16*1024**2
POLICY = {"reference_quantile":.9,"quantile_method":"NEAREST_RANK",
          "entropy_max":.8,"normalized_js_max":.15,"minimum_margin":.1,
          "minimum_training_context_count":20,"require_singleton_set_matching_top":True,
          "confidence_curve_thresholds":[0.,.4,.6,.8,.9],
          "coverage_guaranteed":False,"thresholds_calibrated":False}


def entropy(p):
    return -sum(v*math.log(v) for v in p if v>0)/math.log(len(p))


def disagreement(vectors):
    p=[ml.normalized(v,len(vectors[0])) for v in vectors]
    center=[mean(v[i] for v in p) for i in range(len(p[0]))]
    return max(0.,entropy(center)-mean(entropy(v) for v in p))


def head(vectors,chosen,classes,cutoff,support):
    p=ml.normalized(vectors[chosen],len(classes))
    ordered=sorted(range(len(p)),key=lambda i:(-p[i],i))
    top=classes[ordered[0]]
    margin=p[ordered[0]]-p[ordered[1]]
    h=entropy(p)
    js=disagreement(list(vectors.values()))
    members=[k for k,v in zip(classes,p,strict=True) if 1-v<=cutoff]
    flags=[]
    if h>POLICY["entropy_max"]:
        flags.append("HIGH_ENTROPY")
    if js>POLICY["normalized_js_max"]:
        flags.append("MODEL_DISAGREEMENT")
    if margin<POLICY["minimum_margin"]:
        flags.append("LOW_MARGIN")
    if support<POLICY["minimum_training_context_count"]:
        flags.append("SPARSE_TRAINING_CONTEXT")
    if members!=[top]:
        flags.append("PREDICTION_SET_NOT_TOP_SINGLETON")
    return {"probabilities":dict(zip(classes,p,strict=True)),"top":top,"confidence":p[ordered[0]],
            "normalized_entropy":h,"normalized_js":js,"top_margin":margin,
            "prediction_set":members,"review_flags":flags,"accepted_for_diagnostic":not flags}


def quantile(scores):
    if not scores or any(not math.isfinite(s) or not 0<=s<=1 for s in scores):
        raise ValueError("invalid reference nonconformity scores")
    return sorted(scores)[math.ceil(POLICY["reference_quantile"]*len(scores))-1]


def checked(rows,predictions):
    if not rows or len(rows)>ml.MAX_ROWS or len({r["row_id"] for r in rows})!=len(rows):
        raise ValueError("invalid uncertainty origins")
    if set(predictions)!=set(ml.MODELS) or any(len(v)!=len(rows) for v in predictions.values()):
        raise ValueError("uncertainty model or origin count mismatch")
    return {k:[(ml.normalized(p,len(ml.CLASSES)),ml.normalized([1-e,e],2)[1])
               for p,e in values] for k,values in predictions.items()}


def reference(rows,predictions,chosen):
    predictions=checked(rows,predictions)
    if chosen not in predictions:
        raise ValueError("unknown uncertainty candidate")
    primary=[]
    expansion=[]
    for row,(p,e) in zip(rows,predictions[chosen],strict=True):
        if row["label"] not in ml.CLASSES or type(row["volatility_expansion"]) is not bool:
            raise ValueError("invalid reference label")
        primary.append(1-p[ml.CLASSES.index(row["label"])])
        expansion.append(1-(e if row["volatility_expansion"] else 1-e))
    body={"candidate":chosen,"reference_count":len(rows),"primary_cutoff":quantile(primary),
          "expansion_cutoff":quantile(expansion),"reference_rows_sha256":scenario.sha(rows),
          "reference_predictions_sha256":scenario.sha(predictions)}
    body["reference_sha256"]=scenario.sha(body)
    return body


def screen(rows,predictions,frozen,baseline):
    predictions=checked(rows,predictions)
    ledger=[]
    for i,row in enumerate(rows):
        support=baseline["conditional"].get(prob.features(row),{}).get("count",0)
        primary={k:v[i][0] for k,v in predictions.items()}
        binary={k:[1-v[i][1],v[i][1]] for k,v in predictions.items()}
        ledger.append({"row_id":row["row_id"],"decision_at_utc":row["decision_at"],
                       "training_context_count":support,
                       "primary":head(primary,frozen["candidate"],ml.CLASSES,frozen["primary_cutoff"],support),
                       "expansion":head(binary,frozen["candidate"],("NO_EXPANSION","EXPANSION"),frozen["expansion_cutoff"],support)})
    return ledger


def assess(ledger,rows):
    labels={r["row_id"]:r for r in rows}
    if len(labels)!=len(rows) or len({r["row_id"] for r in ledger})!=len(ledger) or set(labels)-{r["row_id"] for r in ledger}:
        raise ValueError("uncertainty outcome identity mismatch")
    result={}
    for name in ("primary","expansion"):
        resolved=[]
        for item in ledger:
            r=labels.get(item["row_id"])
            if r is None:
                continue
            if r["decision_at"]!=item["decision_at_utc"]:
                raise ValueError("uncertainty outcome chronology mismatch")
            y=r["label"] if name=="primary" else ("EXPANSION" if r["volatility_expansion"] else "NO_EXPANSION")
            h=item[name]
            resolved.append((h,y))
        def summarize(items):
            return {"count":len(items),"error_rate":mean(h["top"]!=y for h,y in items) if items else None}
        accepted=[(h,y) for h,y in resolved if h["accepted_for_diagnostic"]]
        result[name]={"eligible_count":len(ledger),"resolved_count":len(resolved),
                      "accepted_eligible_count":sum(r[name]["accepted_for_diagnostic"] for r in ledger),
                      "all_resolved":summarize(resolved),"accepted_resolved":summarize(accepted),
                      "resolved_acceptance_rate":len(accepted)/len(resolved) if resolved else None,
                      "empirical_set_coverage":mean(y in h["prediction_set"] for h,y in resolved) if resolved else None,
                      "mean_set_size":mean(len(r[name]["prediction_set"]) for r in ledger),
                      "confidence_curve":[{"minimum_confidence":t,**summarize([(h,y) for h,y in resolved if h["confidence"]>=t])}
                                          for t in POLICY["confidence_curve_thresholds"]]}
    return result


def causal_rows(part):
    features=part["features"]
    matrix={r["row_id"]:r["values"] for r in part["matrix"]}
    if len(matrix)!=len(part["matrix"]) or len(features)!=len(matrix) or {r["row_id"] for r in features}!=set(matrix):
        raise ValueError("uncertainty matrix identity mismatch")
    return [{"row_id":r["row_id"],"decision_at":r["decision_at_utc"],
             "contract":{"momentum_direction":r["features"]["momentum_direction"],
                         "alignment":r["features"]["timeframe_alignment"]},"x":matrix[r["row_id"]]}
            for r in features]


def analyze(model,diag):
    chosen=model["comparison"]["selection"]["candidate"]
    baseline,fitted=diag["frozen_baseline"],diag["fitted_candidates"]
    ref=diag["reference_rows"]
    ref_predictions=ml.predictions(ref,baseline,fitted)
    frozen=reference(ref,ref_predictions,chosen)
    ref_ledger=screen(ref,ref_predictions,frozen,baseline)
    # Score every causal monitor origin including unresolved labels.
    monitor=causal_rows(diag["features"]["partitions"]["monitor"])
    if {r["row_id"] for r in ref}&{r["row_id"] for r in monitor} or min(r["decision_at"] for r in monitor)<=max(r["decision_at"] for r in ref):
        raise ValueError("uncertainty reference overlap")
    predicted=ml.predictions(monitor,baseline,fitted)
    ledger=screen(monitor,predicted,frozen,baseline)
    retained=model["comparison"]["final_predictions"]
    indexed={r["row_id"]:r for r in ledger}
    for item in retained:
        h=indexed[item["row_id"]]
        p=item["probabilities"][chosen]
        if h["decision_at_utc"]!=item["decision_at_utc"] or any(
                not math.isclose(h["primary"]["probabilities"][k],p["primary"][k],abs_tol=1e-12,rel_tol=1e-10)
                for k in ml.CLASSES) or not math.isclose(h["expansion"]["probabilities"]["EXPANSION"],p["expansion"],abs_tol=1e-12,rel_tol=1e-10):
            raise ValueError("uncertainty candidate prediction binding mismatch")
    if {r["row_id"] for r in retained}!={r["row_id"] for r in diag["monitor_rows"]}:
        raise ValueError("uncertainty retained outcome population mismatch")
    return {"status":"HISTORICAL_UNCERTAINTY_SCREEN","reference":frozen,"monitor_ledger":ledger,
            "monitor_ledger_sha256":scenario.sha(ledger),"reference_diagnostics":assess(ref_ledger,ref),
            "evaluation":assess(ledger,diag["monitor_rows"])}


def report(bundle,expected,raw,expected_request,expected_experiment):
    if not isinstance(expected_experiment,str) or not gateway.HASH.fullmatch(expected_experiment):
        raise ValueError("retained experiment digest required")
    model,diag=experiment.report_with_diagnostics(bundle,expected,raw,expected_request)
    if ready.bind(model)!=expected_experiment:
        raise ValueError("retained experiment digest mismatch")
    body={"status":"BLOCKED_BY_MODEL_EXPERIMENT","reference":None,"reference_diagnostics":None,"monitor_ledger":None,"evaluation":None}
    if diag is not None:
        body=analyze(model,diag)
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,"source":model["source"],
            "checkpoints":model["checkpoints"],"evidence_manifest_sha256":expected,
            "dataset_request_sha256":expected_request,"model_experiment_report_sha256":expected_experiment,
            "model_experiment_status":model["status"],"final_labels_used_for_uncertainty_thresholds":False,
            "prediction_set_coverage_guaranteed":False,"epistemic_uncertainty_identified":False,
            "automatic_abstention_policy_authorized":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Reference quantiles use the same validation window that selected the candidate.",
                           "Empirical prediction sets have no conformal or exchangeability coverage guarantee.",
                           "Normalized entropy and model disagreement are proxies, not identified uncertainty decomposition.",
                           "All observed eligible monitor origins are screened; metrics use resolved origins only.",
                           "Diagnostic abstention is not a validated economic decision or trading authorization."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("uncertainty report exceeds budget")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("bundle","dataset_request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    for name in ("expected_manifest_sha256","expected_request_sha256","expected_experiment_sha256"):
        parser.add_argument("--"+name.replace("_","-"),required=True)
    args=parser.parse_args()
    try:
        if (args.output.suffix.lower()!=".json" or args.output.exists()
                or args.bundle.resolve() in args.output.resolve().parents):
            raise ValueError("new JSON output outside evidence required")
        result=report(args.bundle,args.expected_manifest_sha256,preserve.read(args.dataset_request,16384),
                      args.expected_request_sha256,args.expected_experiment_sha256)
        with args.output.open("xb") as stream:
            stream.write(preserve.encoded(result))
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Uncertainty screen rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
