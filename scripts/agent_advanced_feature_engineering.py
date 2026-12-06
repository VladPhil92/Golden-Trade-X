"""Causal multitimeframe features and a training-only frozen preprocessing contract."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
from pathlib import Path
from statistics import median, pstdev

from scripts import agent_dynamic_world as dynamic
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_perception import TIMEFRAMES, build_world, parse_series, describe
from scripts.agent_memory import Journal

MODEL = "GTX_ADVANCED_FEATURES_V1"
MAX_OUTPUT = 64 * 1024**2
FRAMES = ("M15", "H1", "H4")
BASE_NUMERIC = dataset.FEATURES[2:]
FRAME_NUMERIC = ("momentum5_bps", "momentum10_bps", "momentum20_bps",
                 "acceleration_bps", "efficiency20", "signed_streak",
                 "recent_std10_bps", "prior_std10_bps", "volatility_ratio",
                 "distance_to_high_bps", "distance_from_low_bps",
                 "atr_bps", "trend_atr", "relative_tick_volume")
NUMERIC = (*BASE_NUMERIC, *(tf+"_"+k for tf in FRAMES for k in FRAME_NUMERIC))
REGIMES = ("TREND_UP", "TREND_DOWN", "RANGE_OR_TRANSITION", "VOLATILITY_SPIKE")
CATEGORICAL = {"momentum_direction": ("UP","DOWN","FLAT"),
               "timeframe_alignment": ("ALIGNED_UP","ALIGNED_DOWN","DIVERGENT","MIXED_OR_FLAT","INCOMPLETE"),
               **{tf+"_regime": REGIMES for tf in FRAMES},
               **{tf+"_breakout": ("UP","DOWN","NONE") for tf in FRAMES},
               **{tf+"_regime_changed": ("YES","NO") for tf in FRAMES}}
MIN_OBSERVED = 30
SCALE_FLOOR = 1e-12


def frame_values(bars, baseline, now):
    f = dynamic.frame_features(bars, baseline, now)
    structure = f["structure"] or {}
    tail = f["quality"]["contiguous_tail_bars"]
    # Legacy indicators can bridge gaps. Recompute only on contiguous bars.
    contiguous = describe(bars[-31:]) if tail >= 31 else {}
    changed = f["regime_changed"]
    values = {**{"momentum"+str(n)+"_bps": f["momentum_log_bps"][str(n)] for n in (5,10,20)},
              "acceleration_bps": f["acceleration_bps_per_bar"],
              "efficiency20": f["directional_efficiency20"],
              "signed_streak": f["signed_close_streak"],
              "recent_std10_bps": f["recent_std10_bps"],
              "prior_std10_bps": f["previous_std10_bps"],
              "volatility_ratio": f["volatility_ratio_10_10"],
              "distance_to_high_bps": structure.get("distance_to_high_bps"),
              "distance_from_low_bps": structure.get("distance_from_low_bps"),
              "atr_bps": contiguous.get("atr_bps"), "trend_atr": contiguous.get("trend_atr"),
              "relative_tick_volume": contiguous.get("relative_tick_volume"),
              "regime": f["contiguous_regime"], "breakout": structure.get("closed_breakout"),
              "regime_changed": None if changed is None else "YES" if changed else "NO"}
    return f, values


def extract(event, feature, source):
    now = feature["decision_at_utc"]
    if (event["seq"] != feature["origin_seq"] or event["event_hash"] != feature["row_id"]
            or event["event_time"] != now):
        raise ValueError("feature origin binding mismatch")
    bundle = event["input"]["perception"]
    manifest = event["input"]["capture_manifest"]
    if (manifest["server"],manifest["server_offset_seconds"]) != (source["server"],source["offset_seconds"]):
        raise ValueError("feature source binding mismatch")
    world = build_world(bundle, now)
    if world["status"] != "DESCRIPTIVE_ONLY" or world["rejected"]:
        raise ValueError("origin world unavailable")
    baseline = next(s["frames"] for s in world["symbols"] if s["symbol"] == source["symbol"])
    frames, quality = {}, {}
    values = dict(feature["features"])
    for series in bundle["series"]:
        if series["symbol"] != source["symbol"]:
            continue
        _, tf, _, bars = parse_series(series, now, bundle["schema"] == 2)
        frame, fields = frame_values(bars, baseline[tf], now)
        frames[tf] = frame
        quality[tf] = frame["quality"]
        values.update({tf+"_"+k:v for k,v in fields.items()})
    if set(frames) != set(TIMEFRAMES):
        raise ValueError("incomplete origin timeframes")
    contract = scenario.build_symbol({"symbol":source["symbol"],"frames":frames,
                                      "alignment":dynamic.aligned_momentum(frames)},now)
    if scenario.sha(contract) != feature["origin_contract_sha256"]:
        raise ValueError("origin scenario reproduction mismatch")
    validate(values)
    return {"row_id":feature["row_id"],"origin_seq":feature["origin_seq"],
            "decision_at_utc":now,"features":values,"quality_by_timeframe":quality,
            "origin_contract_sha256":feature["origin_contract_sha256"],
            "origin_bundle_sha256":scenario.sha(bundle)}


def validate(values):
    if set(values) != set(NUMERIC)|set(CATEGORICAL):
        raise ValueError("invalid advanced feature schema")
    for k in NUMERIC:
        v = values[k]
        if v is not None and (type(v) not in (int,float) or not math.isfinite(v)):
            raise ValueError("nonfinite numerical feature")
    for k, categories in CATEGORICAL.items():
        if values[k] is not None and values[k] not in categories:
            raise ValueError("unknown categorical feature")


def fit(rows):
    """Internal helper; caller supplies resolved training origins only."""
    for row in rows:
        validate(row["features"])
    numeric = {}
    for k in NUMERIC:
        observed = [r["features"][k] for r in rows if r["features"][k] is not None]
        if len(observed) < MIN_OBSERVED:
            numeric[k] = {"count":len(observed),"status":"EXCLUDED_LOW_COVERAGE","median":None,"scale":None}
            continue
        center, scale = median(observed), pstdev(observed)
        if not math.isfinite(center) or not math.isfinite(scale):
            raise ValueError("nonfinite fitted preprocessing")
        numeric[k] = {"count":len(observed),"status":"ACTIVE" if scale>SCALE_FLOOR else "EXCLUDED_CONSTANT",
                      "median":center,"scale":scale}
    columns = [name for k,v in numeric.items() if v["status"]=="ACTIVE" for name in (k,k+"__missing")]
    columns.extend(k+"__"+v for k,c in CATEGORICAL.items() for v in (*c,"MISSING"))
    result = {"fit_scope":"RESOLVED_TRAINING_ONLY","training_rows":len(rows),
              "training_features_sha256":scenario.sha(rows),"numeric":numeric,
              "categorical_schema":{k:list(v) for k,v in CATEGORICAL.items()},
              "columns":columns,"minimum_observed":MIN_OBSERVED,"scale_floor":SCALE_FLOOR}
    result["preprocessor_sha256"] = scenario.sha(result)
    return result


def transform(values, fitted):
    validate(values)
    output = []
    for k in NUMERIC:
        spec = fitted["numeric"][k]
        if spec["status"] != "ACTIVE":
            continue
        v = values[k]
        output.extend([0. if v is None else (v-spec["median"])/spec["scale"], int(v is None)])
    for k,c in CATEGORICAL.items():
        output.extend(int(values[k] == v) for v in c)
        output.append(int(values[k] is None))
    if len(output) != len(fitted["columns"]) or not all(math.isfinite(v) for v in output):
        raise ValueError("invalid transformed feature vector")
    return output


def missing_counts(rows):
    return {k:sum(r["features"][k] is None for r in rows) for k in (*NUMERIC,*CATEGORICAL)}


def build_from_dataset(events, req, original):
    """Internal adapter for an already reconstructed, pinned base dataset."""
    parts = {}
    for name in dataset.PARTITIONS:
        part = original["partitions"][name]
        if part is None:
            parts[name] = None
            continue
        features = [extract(events[f["origin_seq"]-1],f,req["source"]) for f in part["features"]]
        parts[name] = {"checkpoint":part["checkpoint"],"cutoff_utc":part["cutoff_utc"],
                       "base_partition_sha256":part["partition_sha256"],
                       "features":features,"labels":part["labels"],"sample":part["sample"],
                       "raw_features_sha256":scenario.sha(features),
                       "labels_sha256":part["labels_sha256"],"missing_counts":missing_counts(features),
                       "matrix":None}
    train = parts["training"]
    fitted = None
    if train["sample"]["passes_minimum"]:
        resolved = {r["row_id"] for r in train["labels"] if r["status"] == "RESOLVED"}
        fitted = fit([r for r in train["features"] if r["row_id"] in resolved])
        for part in parts.values():
            if part is not None:
                part["matrix"] = [{"row_id":r["row_id"],"values":transform(r["features"],fitted)}
                                  for r in part["features"]]
                part["matrix_sha256"] = scenario.sha(part["matrix"])
    for part in parts.values():
        if part is not None:
            part["partition_sha256"] = scenario.sha(part)
    result = {"schema":1,"model":MODEL,
              "status":"FROZEN_PREPROCESSOR_AVAILABLE" if fitted is not None else "INSUFFICIENT_TRAINING_EVIDENCE",
              "base_dataset_body_sha256":scenario.sha(original),"source":req["source"],
              "numeric_features":list(NUMERIC),"categorical_features":{k:list(v) for k,v in CATEGORICAL.items()},
              "partitions":parts,"preprocessor":fitted,
              "base_sample_status":original["status"],"monitor_floor_met":original["monitor_floor_met"],
              "model_training_performed":False,"economic_labels_available":False,
              "cross_symbol_features_available":False,"source_authentication_verified":False,
              "prospective_commitment_verified":False,"calibration_verified":False,
              "profitability_verified":False,"official_oos":False,"strategy_promotion_authorized":False,
              "new_order_authorized":False,"resource_acquisition_authorized":False,
              "journal_mutation_authorized":False,
              "limitations":["Single source/symbol; no cross-instrument features or liquidity attestation.",
                             "Missingness is explicit; numerical exclusion and scaling use resolved training only.",
                             "Categorical vocabulary fixed in code; no evaluation-based selection or fitting.",
                             "Historical floor screening is not predictive or economic validation."]}
    return result


def build(events, req):
    return build_from_dataset(events, req, dataset.build(events, req))


def report(db, raw):
    req = dataset.request(raw)
    pin = req["monitor_checkpoint"] or req["evaluation_checkpoint"]
    events = Journal(db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
    result = build(events,req)
    result["request_sha256"] = hashlib.sha256(raw).hexdigest()
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1 > MAX_OUTPUT:
        raise ValueError("advanced feature output budget exceeded")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("db","request","output"):
        parser.add_argument("--"+k,type=Path,required=True)
    parser.add_argument("action",choices=("create","verify"))
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("feature JSON path required")
        with args.request.open("rb") as stream:
            result = report(args.db,stream.read(dataset.MAX_REQUEST+1))
        expected = scenario.encoded(result)+b"\n"
        if args.action == "create":
            with args.output.open("xb") as stream:
                stream.write(expected)
        else:
            with args.output.open("rb") as stream:
                if stream.read(MAX_OUTPUT+1) != expected:
                    raise ValueError("feature artifact differs from pinned evidence")
        print(json.dumps({"status":result["status"],"action":args.action,"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Advanced feature research rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
