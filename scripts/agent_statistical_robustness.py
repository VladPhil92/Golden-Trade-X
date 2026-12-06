"""Paired, fold-stratified calendar-block uncertainty for historical outer predictions."""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
from collections import defaultdict
from pathlib import Path

from scripts import agent_walk_forward as wf
from scripts import agent_ml_benchmark as ml
from scripts import agent_scenario_intelligence as scenario

MODEL = "GTX_PAIRED_STATISTICAL_ROBUSTNESS_V1"
METRICS = ("multiclass_brier", "multiclass_log_loss", "expansion_brier", "expansion_log_loss")
REFERENCES = ("LAPLACE", "GTX_CONDITIONAL")
PAIRS = tuple((ref, metric) for ref in REFERENCES for metric in METRICS)
WIDTHS = (1, 2, 7)
PRIMARY_WIDTH = 2
ALPHA = .05
RESAMPLES = 12000
SEED = 19427
MIN_BLOCKS = 20
MIN_FOLD_BLOCKS = 4
MAX_BLOCKS = 1000
MAX_ROWS = 10000
MAX_OUTPUT = 8 * 1024**2


def losses(row, name):
    p = row["probabilities"][name]
    if set(p["primary"]) != set(ml.CLASSES) or row["label"] not in ml.CLASSES:
        raise ValueError("invalid prediction class schema")
    if type(row["volatility_expansion"]) is not bool:
        raise ValueError("invalid expansion label")
    primary = ml.normalized([p["primary"][k] for k in ml.CLASSES], len(ml.CLASSES))
    expansion = p["expansion"]
    if type(expansion) not in (int, float) or not math.isfinite(expansion) or not 0 <= expansion <= 1:
        raise ValueError("invalid expansion probability")
    y = ml.CLASSES.index(row["label"])
    e = int(row["volatility_expansion"])
    return (sum((v-int(i==y))**2 for i,v in enumerate(primary)),
            -math.log(max(ml.EPSILON,primary[y])),
            (expansion-e)**2,
            -math.log(max(ml.EPSILON,expansion if e else 1-expansion)))


def paired(folds):
    rows = []
    seen = set()
    previous = -1
    for fold in folds:
        if fold["outer_predictions"] is None:
            continue
        for row in fold["outer_predictions"]:
            rid, t = row["row_id"], row["decision_at"]
            if rid in seen or type(t) is not int or t <= previous:
                raise ValueError("duplicate or unordered outer prediction")
            if set(row["probabilities"]) != set(wf.POLICIES):
                raise ValueError("missing paired policy")
            seen.add(rid)
            previous = t
            selected = losses(row,"NESTED_SELECTED")
            refs = {name:losses(row,name) for name in REFERENCES}
            rows.append({"row_id":rid,"decision_at":t,"fold_index":fold["fold_index"],
                         "delta":[refs[ref][METRICS.index(metric)]-selected[METRICS.index(metric)]
                                  for ref,metric in PAIRS]})
            if len(rows)>MAX_ROWS:
                raise ValueError("paired row budget exceeded")
    return rows


def blocks(rows, days):
    if days not in WIDTHS:
        raise ValueError("unsupported calendar block width")
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["fold_index"],row["decision_at"]//(days*86400))].append(row["delta"])
    if len(grouped)>MAX_BLOCKS:
        raise ValueError("calendar block budget exceeded")
    result = defaultdict(list)
    for (fold, slot), values in sorted(grouped.items()):
        result[fold].append({"slot":slot,"count":len(values),
                             "sum":[math.fsum(v[i] for v in values) for i in range(len(PAIRS))]})
    return result


def adjacent_correlation(groups, index):
    x,y = [],[]
    for group in groups.values():
        for a,b in zip(group,group[1:]):
            if b["slot"]==a["slot"]+1:
                x.append(a["sum"][index]/a["count"])
                y.append(b["sum"][index]/b["count"])
    if len(x)<3:
        return {"adjacent_pairs":len(x),"pearson":None}
    mx,my = math.fsum(x)/len(x),math.fsum(y)/len(y)
    dx,dy = [v-mx for v in x],[v-my for v in y]
    denom = math.sqrt(math.fsum(v*v for v in dx)*math.fsum(v*v for v in dy))
    return {"adjacent_pairs":len(x),"pearson":max(-1.,min(1.,math.fsum(a*b for a,b in zip(dx,dy))/denom)) if denom else None}


def holm(pvalues):
    """Missing tests remain in the family, conservatively treated as p=1."""
    order = sorted(range(len(pvalues)),key=lambda i:(1. if pvalues[i] is None else pvalues[i],i))
    out = [None]*len(pvalues)
    running = 0.
    for rank,i in enumerate(order):
        p = pvalues[i]
        running = max(running,min(1.,(len(order)-rank)*(1. if p is None else p)))
        if p is not None:
            out[i] = running
    return out


def bootstrap(groups):
    """Paired resampling of whole occupied UTC blocks within each fold."""
    import numpy as np
    rng = np.random.default_rng(SEED)
    totals = np.zeros((RESAMPLES,len(PAIRS)),dtype=float)
    counts = np.zeros(RESAMPLES,dtype=float)
    for group in groups.values():
        sums = np.asarray([b["sum"] for b in group],dtype=float)
        sizes = np.asarray([b["count"] for b in group],dtype=float)
        for start in range(0,RESAMPLES,128):
            end = min(RESAMPLES,start+128)
            indices = rng.integers(0,len(group),size=(end-start,len(group)))
            totals[start:end] += sums[indices].sum(axis=1)
            counts[start:end] += sizes[indices].sum(axis=1)
    return totals/counts[:,None]


def diagnose(rows, days, complete):
    groups = blocks(rows,days)
    flat = [b for group in groups.values() for b in group]
    n = len(rows)
    counts = {str(k):len(v) for k,v in groups.items()}
    ready = bool(complete and len(groups)>=2 and len(flat)>=MIN_BLOCKS
                 and all(v>=MIN_FOLD_BLOCKS for v in counts.values()))
    samples = bootstrap(groups) if ready else None
    tests = []
    for i,(ref,metric) in enumerate(PAIRS):
        total = math.fsum(b["sum"][i] for b in flat)
        observed = total/n if n else None
        fold_means = {str(k):math.fsum(b["sum"][i] for b in g)/sum(b["count"] for b in g)
                      for k,g in groups.items()}
        leave = [(total-b["sum"][i])/(n-b["count"]) for b in flat if n>b["count"]]
        entry = {"reference":ref,"metric":metric,"mean_loss_reduction":observed,
                 "fold_means":fold_means,"positive_folds":sum(v>0 for v in fold_means.values()),
                 "leave_one_block_out_range":[min(leave),max(leave)] if leave else None,
                 "adjacent_block_dependence":adjacent_correlation(groups,i),
                 "interval_95_descriptive":None,"familywise_interval_95_approx":None,
                 "p_two_sided_centered_bootstrap_approx":None,"holm_adjusted_p_approx":None,
                 "status":"INSUFFICIENT_BLOCK_EVIDENCE"}
        if samples is not None:
            values = sorted(float(v) for v in samples[:,i])
            if values[-1]-values[0]<=1e-12:
                entry["status"] = "DEGENERATE_RESAMPLING"
            else:
                def interval(tail):
                    lo = math.floor(RESAMPLES*tail)
                    return [values[lo],values[RESAMPLES-1-lo]]
                entry["status"] = "EXPLORATORY_BLOCK_UNCERTAINTY"
                entry["interval_95_descriptive"] = interval(ALPHA/2)
                if days==PRIMARY_WIDTH:
                    entry["familywise_interval_95_approx"] = interval(ALPHA/(2*len(PAIRS)))
                    entry["p_two_sided_centered_bootstrap_approx"] = (
                        1+sum(abs(v-observed)>=abs(observed) for v in values))/(RESAMPLES+1)
        tests.append(entry)
    if days==PRIMARY_WIDTH:
        for item,p in zip(tests,holm([t["p_two_sided_centered_bootstrap_approx"] for t in tests]),strict=True):
            item["holm_adjusted_p_approx"] = p
    return {"block_days":days,"role":"PRIMARY" if days==PRIMARY_WIDTH else "SENSITIVITY_ONLY",
            "observations":n,"occupied_blocks":len(flat),"blocks_per_fold":counts,
            "largest_block_fraction":max((b["count"]/n for b in flat),default=None),
            "bootstrap_performed":ready,"tests":tests}


def build(upstream):
    """Internal adapter: upstream must be freshly recomputed, not imported."""
    for k in ("new_order_authorized","strategy_promotion_authorized","profitability_verified",
              "official_oos","outer_used_for_same_fold_selection"):
        if upstream[k] is not False:
            raise ValueError("unexpected upstream authority")
    rows = paired(upstream["folds"])
    pooled = upstream["pooled_outer"]
    if (pooled is None and rows) or (pooled is not None and pooled["count"]!=len(rows)):
        raise ValueError("pooled evidence count mismatch")
    complete = upstream["status"]=="ALL_HISTORICAL_FOLDS_SCORED" and all(
        f["outer_predictions"] is not None for f in upstream["folds"])
    widths = [diagnose(rows,d,complete) for d in WIDTHS]
    primary = next(w for w in widths if w["block_days"]==PRIMARY_WIDTH)
    result = {"schema":1,"model":MODEL,
              "status":"EXPLORATORY_PRIMARY_BLOCK_ANALYSIS" if primary["bootstrap_performed"] else "INSUFFICIENT_PRIMARY_BLOCK_EVIDENCE",
              "walk_forward_report_sha256":upstream["report_sha256"],
              "outer_paired_rows_sha256":scenario.sha(rows),"source":upstream["source"],
              "walk_forward_status":upstream["status"],"all_outer_folds_scored":complete,
              "block_diagnostics":widths,"policy":{"primary_block_days":PRIMARY_WIDTH,"sensitivity_days":[1,7],
                 "resamples":RESAMPLES,"seed":SEED,"alpha":ALPHA,"primary_family_size":len(PAIRS),
                 "minimum_occupied_blocks":MIN_BLOCKS,"minimum_blocks_per_fold":MIN_FOLD_BLOCKS,
                 "weighting":"OBSERVATION_WEIGHTED_FOLD_STRATIFIED_OCCUPIED_CALENDAR_BLOCKS",
                 "positive_delta":"LOWER_LOSS_THAN_REFERENCE"},
              "statistical_significance_verified":False,"independent_prospective_test_verified":False,
              "calibration_verified":False,"profitability_verified":False,"official_oos":False,
              "model_selected":None,"strategy_promotion_authorized":False,"new_order_authorized":False,
              "resource_acquisition_authorized":False,"journal_mutation_authorized":False,
              "limitations":["Conditional retrospective bootstrap of fixed predictions, not refitting uncertainty.",
                             "Blocks preserve within-block pairing but may remain dependent across blocks or folds.",
                             "Centered bootstrap p-values and adjusted intervals are approximate diagnostics, not calibrated guarantees.",
                             "Sensitivity widths are descriptive only; Holm family covers eight primary tests, not prior experiments.",
                             "Partial folds suppress inference; unresolved origins and selection of historical windows can bias results.",
                             "Prediction loss differences do not measure trading returns or capital risk."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("statistical report exceeds output budget")
    return result


def report(db,raw):
    return build(wf.report(db,raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("db","request","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json":
            raise ValueError("new JSON output required")
        with args.request.open("rb") as stream:
            result = report(args.db,stream.read(wf.dataset.MAX_REQUEST+1))
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Statistical research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
