"""Nested expanding-window research with fold-local preprocessing and fixed search."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sqlite3
import warnings
from importlib.metadata import version
from pathlib import Path

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_capability_contracts as contracts
from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_ml_benchmark as ml
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_cohort as cohort
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_NESTED_WALK_FORWARD_V1"
MAX_PINS = 7
MAX_OUTPUT = 32 * 1024**2
CANDIDATES = {
    "LOGISTIC_C_0_1": ("LOGISTIC", {"C": .1}),
    "LOGISTIC_C_1": ("LOGISTIC", {"C": 1.}),
    "LOGISTIC_C_10": ("LOGISTIC", {"C": 10.}),
    "RF_DEPTH_3": ("RANDOM_FOREST", {"max_depth": 3}),
    "RF_DEPTH_5": ("RANDOM_FOREST", {"max_depth": 5}),
}
POLICIES = ("LAPLACE", "GTX_CONDITIONAL", "NESTED_SELECTED")


def request(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= dataset.MAX_REQUEST:
        raise ValueError("invalid walk-forward request size")
    obj = contracts.parse(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema","source","checkpoints"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid walk-forward request")
    prob.source_contract(obj["source"])
    pins = obj["checkpoints"]
    if not isinstance(pins,list) or not 4 <= len(pins) <= MAX_PINS:
        raise ValueError("four to seven checkpoints required")
    for pin in pins:
        if (not isinstance(pin,dict) or set(pin)!={"seq","event_hash"}
                or type(pin["seq"]) is not int or not 1 <= pin["seq"] <= cohort.MAX_EVENTS
                or not isinstance(pin["event_hash"],str) or not gateway.HASH.fullmatch(pin["event_hash"])):
            raise ValueError("invalid walk-forward checkpoint")
    if any(a["seq"]>=b["seq"] for a,b in zip(pins,pins[1:])):
        raise ValueError("checkpoints must be strictly increasing")
    return obj


def raw_rows(events, data, pin, source, cache):
    part = dataset.partition("training",data,pin,0)
    labels = {r["row_id"]:r for r in part["labels"]}
    rows = []
    for feature in part["features"]:
        rid = feature["row_id"]
        label = labels[rid]
        if rid not in cache:
            cache[rid] = eng.extract(events[feature["origin_seq"]-1],feature,source)
        if label["status"] != "RESOLVED":
            continue
        rows.append({"row_id":rid,"decision_at":feature["decision_at_utc"],
                     "horizon_start":feature["horizon_start_utc"],"horizon_end":feature["horizon_end_utc"],
                     "available_at":label["label_available_at_utc"],
                     "label":label["primary_class"],"volatility_expansion":label["volatility_expansion"],
                     "raw":cache[rid]})
    return rows


def validate_rows(rows,cutoff):
    if len(rows)>ml.MAX_ROWS or len({r["row_id"] for r in rows})!=len(rows):
        raise ValueError("row budget or identity violation")
    if any(not r["decision_at"]<r["horizon_start"]<r["horizon_end"]<=r["available_at"]<=cutoff for r in rows):
        raise ValueError("label unavailable at fit or scoring cutoff")
    if any(a["decision_at"]>=b["decision_at"] or a["horizon_end"]>b["horizon_start"]
           for a,b in zip(rows,rows[1:])):
        raise ValueError("nonchronological or overlapping origins")


def matrix(rows,fitted):
    if not 1<=len(fitted["columns"])<=ml.MAX_COLUMNS:
        raise ValueError("matrix column budget exceeded")
    return [{"row_id":r["row_id"],"decision_at":r["decision_at"],"label":r["label"],
             "volatility_expansion":r["volatility_expansion"],
             "contract":{"momentum_direction":r["raw"]["features"]["momentum_direction"],
                         "alignment":r["raw"]["features"]["timeframe_alignment"]},
             "x":eng.transform(r["raw"]["features"],fitted)} for r in rows]


def prepare_fit(rows):
    fitted = eng.fit([r["raw"] for r in rows])
    train = matrix(rows,fitted)
    baseline = prob.fit(train)
    if baseline["status"]!="FROZEN_RESEARCH_MODEL":
        raise ValueError("insufficient training evidence")
    return fitted,train,baseline


def fit_one(name,train):
    from sklearn.exceptions import ConvergenceWarning
    family,overrides = CANDIDATES[name]
    primary = ml.estimator(family,len(ml.CLASSES)).set_params(**overrides)
    expansion = ml.estimator(family,2).set_params(**overrides)
    x = [r["x"] for r in train]
    with warnings.catch_warnings():
        warnings.simplefilter("error",ConvergenceWarning)
        primary.fit(x,[ml.CLASSES.index(r["label"]) for r in train])
        expansion.fit(x,[int(r["volatility_expansion"]) for r in train])
    return primary,expansion


def objective(scores):
    return scores["multiclass_log_loss"]+scores["expansion_log_loss"]


def fold(inner_train, expanded_train, outer_rows, cutoffs):
    first,second,third = cutoffs
    if second<first+prob.EMBARGO or third<second+prob.EMBARGO:
        raise ValueError("checkpoint does not satisfy embargo")
    for rows,cutoff in zip((inner_train,expanded_train,outer_rows),cutoffs,strict=True):
        validate_rows(rows,cutoff)
    prior = {r["row_id"]:r for r in expanded_train}
    if any(prior.get(r["row_id"])!=r for r in inner_train):
        raise ValueError("expanded training revised an earlier resolved row")
    inner_validation = [r for r in expanded_train if r["decision_at"]>=first+prob.EMBARGO]
    outer = [r for r in outer_rows if r["decision_at"]>=second+prob.EMBARGO]
    if ({r["row_id"] for r in inner_train}&{r["row_id"] for r in inner_validation}
            or set(prior)&{r["row_id"] for r in outer}):
        raise ValueError("fold identity overlap")
    samples = {"inner_training":prob.summary(inner_train,prob.MIN_TRAIN,prob.MIN_TRAIN_CLASS),
               "inner_validation":prob.summary(inner_validation,prob.MIN_TEST,prob.MIN_TEST_CLASS),
               "expanded_training":prob.summary(expanded_train,prob.MIN_TRAIN,prob.MIN_TRAIN_CLASS),
               "outer_test":prob.summary(outer,prob.MIN_TEST,prob.MIN_TEST_CLASS)}
    result = {"cutoffs_utc":list(cutoffs),"samples":samples,"status":"INSUFFICIENT_FOLD_EVIDENCE",
              "inner_search":None,"outer_metrics":None,"outer_predictions":None,
              "selected_inner_candidate":None}
    if not all(v["passes_minimum"] for v in samples.values()):
        return result
    pre,train,base = prepare_fit(inner_train)
    val = matrix(inner_validation,pre)
    inner = {}
    for name in CANDIDATES:
        pred = ml.predictions(val,base,{name:fit_one(name,train)})[name]
        score = ml.scores(val,pred)
        inner[name] = {"metrics":score,"objective":objective(score)}
    chosen = min(CANDIDATES,key=lambda name:(inner[name]["objective"],name))
    # Only the inner winner is refit, before any outer scoring.
    expanded_pre,expanded,expanded_base = prepare_fit(expanded_train)
    trained = fit_one(chosen,expanded)
    test = matrix(outer,expanded_pre)
    predicted = ml.predictions(test,expanded_base,{"NESTED_SELECTED":trained})
    result.update(status="HISTORICAL_OUTER_FOLD_SCORED",
                  inner_search=inner,selected_inner_candidate=chosen,
                  inner_preprocessor_sha256=pre["preprocessor_sha256"],
                  expanded_preprocessor_sha256=expanded_pre["preprocessor_sha256"],
                  inner_training_sha256=scenario.sha(inner_train),
                  expanded_training_sha256=scenario.sha(expanded_train),
                  inner_validation_sha256=scenario.sha(inner_validation),
                  outer_sample_sha256=scenario.sha(outer),
                  outer_metrics={name:ml.scores(test,predicted[name]) for name in POLICIES},
                  outer_predictions=[{"row_id":r["row_id"],"decision_at":r["decision_at"],
                                      "label":r["label"],"volatility_expansion":r["volatility_expansion"],
                                      "probabilities":{name:{"primary":dict(zip(ml.CLASSES,predicted[name][i][0],strict=True)),
                                                             "expansion":predicted[name][i][1]} for name in POLICIES}}
                                     for i,r in enumerate(test)])
    return result


def aggregate(folds):
    rows = [r for f in folds if f["outer_predictions"] is not None for r in f["outer_predictions"]]
    if not rows:
        return None
    if len({r["row_id"] for r in rows})!=len(rows) or any(
            a["decision_at"]>=b["decision_at"] for a,b in zip(rows,rows[1:])):
        raise ValueError("outer folds reuse or reorder scored origins")
    result = {}
    for name in POLICIES:
        predictions = [([r["probabilities"][name]["primary"][k] for k in ml.CLASSES],
                        r["probabilities"][name]["expansion"]) for r in rows]
        result[name] = ml.scores(rows,predictions)
    return {"count":len(rows),"metrics":result,"scored_fold_count":sum(f["outer_predictions"] is not None for f in folds),
            "outer_predictions_sha256":scenario.sha(rows)}


def build(events,req):
    snapshots,cutoffs,cache = [],[],{}
    previous = None
    evidence = []
    for pin in req["checkpoints"]:
        prefix = prob.pinned(events,pin)
        data = dataset.checked_cohort(prefix,req["source"])
        if previous is not None:
            dataset.reconcile(previous,data)
            if data["cutoff"]<cutoffs[-1]+prob.EMBARGO:
                raise ValueError("checkpoint does not satisfy embargo")
        snapshots.append(raw_rows(prefix,data,pin,req["source"],cache))
        cutoffs.append(data["cutoff"])
        evidence.append({"checkpoint":pin,"cohort_sha256":scenario.sha(data),
                         "resolved_rows":len(snapshots[-1]),"unresolved_rows":len(data["rows"])-len(snapshots[-1]),
                         "exclusions":data["exclusions"]})
        previous = data
    folds = []
    for i in range(len(snapshots)-2):
        row = fold(*snapshots[i:i+3],cutoffs[i:i+3])
        row["fold_index"] = i+1
        row["checkpoints"] = req["checkpoints"][i:i+3]
        row["fold_sha256"] = scenario.sha(row)
        folds.append(row)
    pooled = aggregate(folds)
    complete = all(f["status"]=="HISTORICAL_OUTER_FOLD_SCORED" for f in folds)
    return {"schema":1,"model":MODEL,
            "status":"ALL_HISTORICAL_FOLDS_SCORED" if complete else "PARTIAL_HISTORICAL_FOLDS" if pooled else "INSUFFICIENT_FOLD_EVIDENCE",
            "source":req["source"],"evidence":evidence,"folds":folds,"pooled_outer":pooled,
            "policy":{"window":"EXPANDING","embargo_seconds":prob.EMBARGO,
                      "inner_objective":"MULTICLASS_LOG_LOSS_PLUS_BINARY_LOG_LOSS",
                      "candidate_parameters":{k:{"family":v[0],"overrides":v[1],
                          "primary":{**ml.settings(v[0],len(ml.CLASSES)),**v[1]},
                          "expansion":{**ml.settings(v[0],2),**v[1]}} for k,v in CANDIDATES.items()},
                      "tie_break":"LEXICAL_CANDIDATE_ID","outer_origins_scored_once":True},
            "environment":{"python":platform.python_version(),**({p:version(p) for p in
                ("numpy","scikit-learn","xgboost")} if pooled else {})},
            "model_training_performed":pooled is not None,"model_selected":None,"model_artifact_saved":False,
            "outer_used_for_same_fold_selection":False,"calibration_verified":False,
            "source_authentication_verified":False,"prospective_commitment_verified":False,
            "profitability_verified":False,"official_oos":False,"strategy_promotion_authorized":False,
            "new_order_authorized":False,"resource_acquisition_authorized":False,"journal_mutation_authorized":False,
            "limitations":["Later folds may learn from earlier outer windows once labels are available.",
                           "Each outer window is scored once; no tuning on its own outer labels.",
                           "Fold readiness depends on resolved sample diversity; partial pooled scores can be selective.",
                           "Historical price-path labels only; no independent forward test or economic advantage.",
                           "Fixed search and score weights are experimental; no deployment model selection."]}


def report(db,raw):
    req = request(raw)
    pin = req["checkpoints"][-1]
    events = Journal(db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
    result = build(events,req)
    result["request_sha256"] = hashlib.sha256(raw).hexdigest()
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("walk-forward output budget exceeded")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("db","request","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json":
            raise ValueError("new JSON output required")
        with args.request.open("rb") as stream:
            result = report(args.db,stream.read(dataset.MAX_REQUEST+1))
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Walk-forward research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
