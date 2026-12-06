"""Same-candidate historical drift diagnostics, not an automatic adaptation trigger."""
from __future__ import annotations

import argparse
import bisect
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_evidence_gateway as gateway
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_model_training_experiment as experiment
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_SAME_MODEL_DRIFT_SCREEN_V1"
MAX_OUTPUT = 2*1024**2
TV_ALERT = .20
MISSING_ALERT = .15
LOSS_ALERT = .10
BRIER_ALERT = .05
MIN_NUMERIC = 30
POLICY = {"total_variation_review_threshold":TV_ALERT,"missing_rate_change_threshold":MISSING_ALERT,
          "log_loss_increase_threshold":LOSS_ALERT,"brier_increase_threshold":BRIER_ALERT,
          "minimum_observed_numeric_per_window":MIN_NUMERIC,
          "numeric_reference_quantiles":[.25,.5,.75],"numeric_bin_method":"NEAREST_RANK_DISTINCT",
          "probability_bins":[.2,.4,.6,.8],"thresholds_calibrated":False}


def distribution(values,keys):
    if not values or any(v not in keys for v in values):
        raise ValueError("invalid drift distribution")
    counts=Counter(values)
    return {k:counts[k]/len(values) for k in keys}


def tv(a,b):
    if set(a)!=set(b):
        raise ValueError("drift bin mismatch")
    if any(not math.isfinite(v) or not 0<=v<=1 for v in (*a.values(),*b.values())) or (
            not math.isclose(sum(a.values()),1.,abs_tol=1e-8) or
            not math.isclose(sum(b.values()),1.,abs_tol=1e-8)):
        raise ValueError("invalid drift probabilities")
    return .5*sum(abs(a[k]-b[k]) for k in a)


def histogram(values,edges):
    keys=["bin_"+str(i) for i in range(len(edges)+1)]+["MISSING"]
    return distribution(["MISSING" if v is None else "bin_"+str(bisect.bisect_right(edges,v))
                         for v in values],keys)


def feature_drift(reference,monitor):
    if not reference or not monitor or max(len(reference),len(monitor))>ml.MAX_ROWS:
        raise ValueError("invalid feature drift window size")
    for row in (*reference,*monitor):
        eng.validate(row["features"])
    details={}
    for name in (*eng.NUMERIC,*eng.CATEGORICAL):
        a=[r["features"][name] for r in reference]
        b=[r["features"][name] for r in monitor]
        observed=sorted(v for v in a if v is not None)
        na,nb=len(observed),sum(v is not None for v in b)
        missing_a=1-na/len(a)
        missing_b=1-nb/len(b)
        edges=None
        da=db=None
        flags=[]
        if abs(missing_b-missing_a)>=MISSING_ALERT:
            flags.append("MISSINGNESS_SHIFT")
        if name in eng.NUMERIC:
            if min(na,nb)>=MIN_NUMERIC:
                edges=sorted({observed[math.ceil(na*q)-1] for q in (.25,.5,.75)})
                # For constant references, separate values below/equal/above.
                if observed[0]==observed[-1]:
                    center=observed[0]
                    def constant_hist(values,center=center):
                        return distribution(["MISSING" if v is None else "BELOW" if v<center else
                                             "ABOVE" if v>center else "EQUAL" for v in values],
                                            ["BELOW","EQUAL","ABOVE","MISSING"])
                    da,db=constant_hist(a),constant_hist(b)
                else:
                    da,db=histogram(a,edges),histogram(b,edges)
        else:
            keys=[*eng.CATEGORICAL[name],"MISSING"]
            da,db=(distribution(["MISSING" if v is None else v for v in values],keys) for values in (a,b))
        distance=None if da is None else tv(da,db)
        if distance is not None and distance>=TV_ALERT:
            flags.append("FEATURE_DISTRIBUTION_SHIFT")
        details[name]={"status":"DESCRIPTIVE_COMPARISON" if distance is not None else "INSUFFICIENT_OBSERVED_VALUES",
                       "reference_observed":na,"monitor_observed":nb,"reference_missing_rate":missing_a,
                       "monitor_missing_rate":missing_b,"reference_edges":edges,"reference_distribution":da,
                       "monitor_distribution":db,"total_variation":distance,"review_flags":flags}
    return {"reference_origins":len(reference),"monitor_origins":len(monitor),"features":details,
            "flagged_features":[k for k,v in details.items() if v["review_flags"]],
            "reference_features_sha256":scenario.sha(reference),"monitor_features_sha256":scenario.sha(monitor)}


def prediction_drift(reference,monitor,ref_predictions,mon_predictions):
    if not reference or not monitor or len(reference)!=len(ref_predictions) or len(monitor)!=len(mon_predictions):
        raise ValueError("prediction drift identity mismatch")
    def summarize(rows,predictions):
        checked=[(ml.normalized(p,len(ml.CLASSES)),ml.normalized([1-e,e],2)[1]) for p,e in predictions]
        primary={k:sum(p[i] for p,_ in checked)/len(rows) for i,k in enumerate(ml.CLASSES)}
        expansion=sum(e for _,e in checked)/len(rows)
        return {"mean_primary_probability":primary,"mean_expansion_probability":expansion,
                "confidence_histogram":histogram([max(p) for p,_ in checked],POLICY["probability_bins"]),
                "expansion_probability_histogram":histogram([e for _,e in checked],POLICY["probability_bins"]),
                "observed_primary_distribution":distribution([r["label"] for r in rows],ml.CLASSES),
                "observed_expansion_rate":sum(r["volatility_expansion"] for r in rows)/len(rows),
                "metrics":ml.scores(rows,checked)}
    a,b=summarize(reference,ref_predictions),summarize(monitor,mon_predictions)
    changes={k:tv(a[k],b[k]) for k in ("mean_primary_probability","confidence_histogram",
                                       "expansion_probability_histogram","observed_primary_distribution")}
    for k in ("mean_expansion_probability","observed_expansion_rate"):
        changes[k]=abs(b[k]-a[k])
    deltas={k:b["metrics"][k]-a["metrics"][k] for k in ("multiclass_brier","multiclass_log_loss",
                                                        "expansion_brier","expansion_log_loss","top_label_ece")}
    flags=["DISTRIBUTION_SHIFT:"+k for k,v in changes.items() if v>=TV_ALERT]
    flags.extend("LOSS_INCREASE:"+k for k,v in deltas.items()
                 if ("log_loss" in k and v>=LOSS_ALERT) or ("brier" in k and v>=BRIER_ALERT))
    return {"reference":a,"monitor":b,"distribution_distances":changes,"metric_deltas":deltas,
            "review_flags":sorted(flags),"reference_prediction_sha256":scenario.sha(ref_predictions),
            "monitor_prediction_sha256":scenario.sha(mon_predictions)}


def report(bundle,expected,raw,expected_request,expected_experiment):
    if not isinstance(expected_experiment,str) or not gateway.HASH.fullmatch(expected_experiment):
        raise ValueError("retained experiment digest required")
    model,diag=experiment.report_with_diagnostics(bundle,expected,raw,expected_request)
    if ready.bind(model)!=expected_experiment:
        raise ValueError("retained experiment digest mismatch")
    body={"status":"BLOCKED_BY_MODEL_EXPERIMENT","candidate":None,"feature_drift":None,
          "prediction_drift":None,"resolution_coverage":None,"review_flags":[]}
    if model["status"]=="HISTORICAL_THREE_WINDOW_EXPERIMENT_SCORED":
        candidate=model["comparison"]["selection"]["candidate"]
        parts=diag["features"]["partitions"]
        a,b=parts["evaluation"]["features"],parts["monitor"]["features"]
        features=feature_drift(a,b)
        prediction=prediction_drift(diag["reference_rows"],diag["monitor_rows"],
                                    diag["reference_predictions"],diag["monitor_predictions"])
        # Check same-fit scoring parity with the retained model report.
        for name,record in (("reference",model["comparison"]["selection"]["validation_metrics"][candidate]),
                            ("monitor",model["comparison"]["final_metrics"][candidate])):
            if any(not math.isclose(prediction[name]["metrics"][k],record[k],rel_tol=1e-10,abs_tol=1e-12)
                   for k in prediction["metric_deltas"]):
                raise ValueError("same-candidate metric binding mismatch")
        coverage={"reference":len(diag["reference_rows"])/len(a),"monitor":len(diag["monitor_rows"])/len(b)}
        flags=list(prediction["review_flags"])
        if features["flagged_features"]:
            flags.append("FEATURES_REQUIRE_REVIEW")
        if abs(coverage["reference"]-coverage["monitor"])>=MISSING_ALERT:
            flags.append("RESOLVED_COVERAGE_SHIFT")
        body={"status":"DRIFT_REVIEW_REQUIRED" if flags else "NO_CONFIGURED_DRIFT_ALERT",
              "candidate":candidate,"feature_drift":features,"prediction_drift":prediction,
              "resolution_coverage":coverage,"review_flags":sorted(flags)}
    result={"schema":1,"model":MODEL,**body,"policy":POLICY,
            "evidence_manifest_sha256":expected,"dataset_request_sha256":expected_request,
            "model_experiment_report_sha256":expected_experiment,"model_experiment_status":model["status"],
            "source":model["source"],"checkpoints":model["checkpoints"],
            "automatic_retraining_authorized":False,"automatic_strategy_change_authorized":False,
            "drift_statistically_confirmed":False,**dict.fromkeys(ready.DENIED,False),
            "limitations":["Retrospective validation-to-final comparison of the same candidate and frozen training fit.",
                           "Feature drift uses all eligible origins; prediction and outcome drift use resolved origins only.",
                           "Validation selected the candidate; performance degradation can reflect selection optimism.",
                           "Fixed descriptive thresholds and bins are not calibrated significance tests; no multiplicity correction.",
                           "No alert is not evidence of stability; no causal attribution, automatic adaptation or trading."]}
    result["report_sha256"]=scenario.sha(result)
    if len(preserve.encoded(result))>MAX_OUTPUT:
        raise ValueError("drift report exceeds budget")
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
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Predictive drift screen rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
