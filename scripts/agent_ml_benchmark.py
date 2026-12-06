"""Fixed chronological probability benchmarks; no model promotion or economic inference."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import sqlite3
import warnings
from importlib.metadata import version
from pathlib import Path

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal

MODEL = "GTX_ML_BENCHMARK_V1"
SEED = 42
MAX_ROWS = 10000
MAX_COLUMNS = 160
MAX_OUTPUT = 32 * 1024**2
EPSILON = 1e-15
MODELS = ("LAPLACE", "GTX_CONDITIONAL", "LOGISTIC", "RANDOM_FOREST", "GRADIENT_BOOSTING", "XGBOOST")
CLASSES = tuple(scenario.OUTCOMES)


def resolved_rows(part, columns):
    """Join by immutable origin ID; exclude unresolved labels without imputation."""
    if not 1 <= len(columns) <= MAX_COLUMNS or len(set(columns)) != len(columns):
        raise ValueError("invalid frozen matrix columns")
    if part["matrix"] is None:
        raise ValueError("missing frozen matrix")
    for key in ("features","labels","matrix"):
        if len(part[key]) > MAX_ROWS:
            raise ValueError("benchmark row budget exceeded")
    labels = {r["row_id"]:r for r in part["labels"]}
    features = {r["row_id"]:r for r in part["features"]}
    matrix = {r["row_id"]:r["values"] for r in part["matrix"]}
    if (len(labels)!=len(part["labels"]) or len(features)!=len(part["features"])
            or len(matrix)!=len(part["matrix"]) or set(labels)!=set(features) or set(labels)!=set(matrix)):
        raise ValueError("matrix/label/feature identity mismatch")
    result = []
    for feature in part["features"]:
        rid = feature["row_id"]
        label = labels[rid]
        values = matrix[rid]
        if len(values)!=len(columns) or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
            raise ValueError("invalid benchmark matrix value")
        if label["status"] == "UNRESOLVED":
            continue
        if (label["status"]!="RESOLVED" or label["primary_class"] not in CLASSES
                or type(label["volatility_expansion"]) is not bool
                or not feature["decision_at_utc"] < label["label_available_at_utc"] <= part["cutoff_utc"]):
            raise ValueError("invalid benchmark label")
        raw = feature["features"]
        result.append({"row_id":rid,"decision_at":feature["decision_at_utc"],
                       "label":label["primary_class"],"volatility_expansion":label["volatility_expansion"],
                       "contract":{"momentum_direction":raw["momentum_direction"],
                                   "alignment":raw["timeframe_alignment"]},"x":values})
    return result


def settings(name, classes):
    if name == "LOGISTIC":
        return {"C":1.0,"max_iter":2000,"solver":"lbfgs","random_state":SEED}
    if name == "RANDOM_FOREST":
        return {"n_estimators":100,"max_depth":5,"min_samples_leaf":5,
                "random_state":SEED,"n_jobs":1}
    if name == "GRADIENT_BOOSTING":
        return {"n_estimators":100,"learning_rate":.05,"max_depth":2,
                "min_samples_leaf":5,"random_state":SEED}
    if name == "XGBOOST":
        return {"n_estimators":100,"learning_rate":.05,"max_depth":3,
                "min_child_weight":5,"subsample":1.,"colsample_bytree":1.,
                "reg_lambda":1.,"random_state":SEED,"n_jobs":1,"tree_method":"hist",
                "objective":"multi:softprob" if classes>2 else "binary:logistic",
                "eval_metric":"mlogloss" if classes>2 else "logloss"}
    raise ValueError("unknown candidate")


def estimator(name, classes):
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from xgboost import XGBClassifier
    types = {"LOGISTIC":LogisticRegression,"RANDOM_FOREST":RandomForestClassifier,
             "GRADIENT_BOOSTING":GradientBoostingClassifier,"XGBOOST":XGBClassifier}
    return types[name](**settings(name,classes))


def fit_candidates(train):
    """Fit all candidates before scoring; never accept evaluation rows here."""
    from sklearn.exceptions import ConvergenceWarning
    stats = prob.summary(train,prob.MIN_TRAIN,prob.MIN_TRAIN_CLASS)
    if not stats["passes_minimum"]:
        raise ValueError("insufficient candidate training sample")
    baseline = prob.fit(train)
    x = [r["x"] for r in train]
    primary = [CLASSES.index(r["label"]) for r in train]
    binary = [int(r["volatility_expansion"]) for r in train]
    fitted = {}
    with warnings.catch_warnings():
        warnings.simplefilter("error",ConvergenceWarning)
        for name in MODELS[2:]:
            main, expansion = estimator(name,len(CLASSES)), estimator(name,2)
            main.fit(x,primary)
            expansion.fit(x,binary)
            fitted[name] = (main,expansion)
    return baseline,fitted


def normalized(values, classes):
    result = [float(v) for v in values]
    if (len(result)!=classes or any(not math.isfinite(v) or not 0<=v<=1 for v in result)
            or not math.isclose(sum(result),1.,abs_tol=1e-6,rel_tol=0)):
        raise ValueError("invalid predicted distribution")
    total = sum(result)
    return [v/total for v in result]


def predictions(rows, baseline, fitted):
    x = [r["x"] for r in rows]
    results = {}
    for name in MODELS[:2]:
        values = [baseline["conditional"].get(prob.features(r),baseline["baseline"])
                  if name=="GTX_CONDITIONAL" else baseline["baseline"] for r in rows]
        results[name] = [(normalized([p["primary"][k] for k in CLASSES],len(CLASSES)),
                          normalized([1-p["expansion"],p["expansion"]],2)[1]) for p in values]
    for name,(main,expansion) in fitted.items():
        if list(main.classes_)!=list(range(len(CLASSES))) or list(expansion.classes_)!=[0,1]:
            raise ValueError("unexpected estimator class order")
        results[name] = [(normalized(p,len(CLASSES)),normalized(e,2)[1])
                         for p,e in zip(main.predict_proba(x),expansion.predict_proba(x),strict=True)]
    return results


def scores(rows, predicted):
    if not rows or len(rows)!=len(predicted):
        raise ValueError("invalid scoring sample")
    n = len(rows)
    confusion = {k:dict.fromkeys(CLASSES,0) for k in CLASSES}
    bins = [{"count":0,"confidence_sum":0.,"correct":0} for _ in range(5)]
    brier = loss = exp_brier = exp_loss = 0.
    for row,(primary,expansion) in zip(rows,predicted,strict=True):
        y = CLASSES.index(row["label"])
        e = int(row["volatility_expansion"])
        brier += sum((p-int(i==y))**2 for i,p in enumerate(primary))
        loss -= math.log(max(EPSILON,primary[y]))
        exp_brier += (expansion-e)**2
        exp_loss -= math.log(max(EPSILON,expansion if e else 1-expansion))
        top = max(range(len(CLASSES)),key=lambda i:primary[i])
        confidence = primary[top]
        confusion[CLASSES[y]][CLASSES[top]] += 1
        bucket = bins[min(4,int(confidence*5))]
        bucket["count"] += 1
        bucket["confidence_sum"] += confidence
        bucket["correct"] += int(top==y)
    reliability = [{"lower":i/5,"upper":(i+1)/5,"count":b["count"],
                    "mean_confidence":b["confidence_sum"]/b["count"] if b["count"] else None,
                    "accuracy":b["correct"]/b["count"] if b["count"] else None}
                   for i,b in enumerate(bins)]
    recalls = [confusion[k][k]/sum(confusion[k].values()) for k in CLASSES if sum(confusion[k].values())]
    return {"count":n,"multiclass_brier":brier/n,"multiclass_log_loss":loss/n,
            "expansion_brier":exp_brier/n,"expansion_log_loss":exp_loss/n,
            "accuracy":sum(confusion[k][k] for k in CLASSES)/n,
            "balanced_accuracy":sum(recalls)/len(recalls),"confusion":confusion,
            "top_label_reliability":reliability,
            "top_label_ece":sum(b["count"]*abs(b["mean_confidence"]-b["accuracy"])
                                for b in reliability if b["count"])/n}


def benchmark(train, evaluation, monitor=None):
    """Internal chronological benchmark over resolved rows of recomputed matrices."""
    stats = prob.summary(evaluation,prob.MIN_TEST,prob.MIN_TEST_CLASS)
    if not stats["passes_minimum"]:
        raise ValueError("insufficient evaluation sample")
    if set(r["row_id"] for r in train)&set(r["row_id"] for r in evaluation):
        raise ValueError("training and evaluation identity overlap")
    if max(r["decision_at"] for r in train)>=min(r["decision_at"] for r in evaluation):
        raise ValueError("nonchronological benchmark sample")
    if monitor is not None:
        used = {r["row_id"] for r in (*train,*evaluation)}
        if used & {r["row_id"] for r in monitor} or (
                monitor and max(r["decision_at"] for r in evaluation)>=min(r["decision_at"] for r in monitor)):
            raise ValueError("monitor overlaps earlier benchmark sample")
    baseline,fitted = fit_candidates(train)
    result = {}
    for name,rows in (("evaluation",evaluation),("monitor",monitor)):
        if rows is None or not prob.summary(rows,prob.MIN_TEST,prob.MIN_TEST_CLASS)["passes_minimum"]:
            result[name] = None
            continue
        predicted = predictions(rows,baseline,fitted)
        measures = {k:scores(rows,v) for k,v in predicted.items()}
        result[name] = {"sample":prob.summary(rows,prob.MIN_TEST,prob.MIN_TEST_CLASS),
                        "row_ids":[r["row_id"] for r in rows],
                        "metrics":measures,
                        "predictions":{k:[{"row_id":r["row_id"],"primary":dict(zip(CLASSES,p,strict=True)),
                                           "expansion":e} for r,(p,e) in zip(rows,v,strict=True)]
                                       for k,v in predicted.items()},
                        "descriptive_brier_order":sorted(MODELS,key=lambda k:(measures[k]["multiclass_brier"],k)),
                        "descriptive_log_loss_order":sorted(MODELS,key=lambda k:(measures[k]["multiclass_log_loss"],k))}
    return {"training_rows_sha256":scenario.sha(train),"frozen_reference_sha256":scenario.sha(baseline),
            "candidate_parameters":{k:{"primary":settings(k,len(CLASSES)),"expansion":settings(k,2)}
                                    for k in MODELS[2:]},
            "environment":{"python":platform.python_version(),
                           **{p:version(p) for p in ("numpy","scikit-learn","xgboost")}},
            "windows":result}


def build_from_features(data,req):
    """Internal adapter for freshly reconstructed pinned feature matrices."""
    train, evaluation = (data["partitions"][k] for k in ("training","evaluation"))
    monitor = data["partitions"]["monitor"]
    ready = data["preprocessor"] is not None and evaluation["sample"]["passes_minimum"]
    comparison = None
    if ready:
        columns = data["preprocessor"]["columns"]
        comparison = benchmark(resolved_rows(train,columns),resolved_rows(evaluation,columns),
                               None if monitor is None else resolved_rows(monitor,columns))
        comparison["preprocessor_sha256"] = data["preprocessor"]["preprocessor_sha256"]
    return {"schema":1,"model":MODEL,"status":"HISTORICAL_BENCHMARK_SCORED" if ready else "INSUFFICIENT_SAMPLE_EVIDENCE",
            "source":req["source"],"checkpoints":{k:req[k+"_checkpoint"] for k in dataset.PARTITIONS},
            "advanced_feature_body_sha256":scenario.sha(data),
            "samples":{k:None if v is None else v["sample"] for k,v in data["partitions"].items()},
            "comparison":comparison,"model_training_performed":ready,
            "model_artifact_saved":False,"hyperparameter_search_performed":False,
            "evaluation_used_for_fit":False,"monitor_used_for_fit":False,"model_selected":None,
            "calibration_verified":False,"source_authentication_verified":False,
            "prospective_commitment_verified":False,"profitability_verified":False,"official_oos":False,
            "strategy_promotion_authorized":False,"new_order_authorized":False,
            "resource_acquisition_authorized":False,"journal_mutation_authorized":False,
            "limitations":["Fixed candidate families and hyperparameters; no tuning or selection on evaluation.",
                           "Price-path scenario and volatility labels, not net trade returns.",
                           "Local chronological holdout is retrospective, not independent prospective validation.",
                           "Environment metadata and fixed seeds do not guarantee bitwise cross-platform reproducibility.",
                           "Probability reliability is descriptive; no calibration certification."]}


def build(events,req):
    return build_from_features(eng.build(events,req),req)


def report(db,raw):
    req = dataset.request(raw)
    pin = req["monitor_checkpoint"] or req["evaluation_checkpoint"]
    events = Journal(db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
    result = build(events,req)
    result["request_sha256"] = hashlib.sha256(raw).hexdigest()
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("benchmark output budget exceeded")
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
        parser.exit(2,"ML benchmark rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
