"""Bounded offline computational measurements; timings are not trading performance."""
from __future__ import annotations

import argparse
import csv
import gc
import json
import os
import platform
import sqlite3
import tempfile
import time
import tracemalloc
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import median

from scripts import agent_advanced_feature_engineering as eng
from scripts import agent_backup_integrity as backup
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_high_performance_replay as indexed
from scripts import agent_historical_training_dataset as dataset
from scripts import agent_institutional_readiness as ready
from scripts import agent_ml_benchmark as ml
from scripts import agent_scenario_intelligence as scenario
from scripts import strategy_shadow_replay as reference
from scripts.agent_memory import Journal

MODEL = "GTX_COMPUTATIONAL_BENCHMARK_V1"
MAX_REPEATS = 3
MAX_REPLAY_WORK = 60000000
MAX_OUTPUT = 512*1024
REPLAY_NAMES = ("observations","ticks","policy","provenance")


def config(repeats, memory):
    if type(repeats) is not int or not 1<=repeats<=MAX_REPEATS or type(memory) is not bool:
        raise ValueError("invalid benchmark repeat or memory configuration")
    if tracemalloc.is_tracing():
        raise ValueError("existing allocation tracing would contaminate measurements")


def environment():
    packages={}
    for name in ("numpy","scikit-learn","xgboost"):
        try:
            packages[name]=version(name)
        except PackageNotFoundError:
            packages[name]=None
    return {"python":platform.python_version(),"implementation":platform.python_implementation(),
            "system":platform.system(),"machine":platform.machine(),"logical_cpu_count":os.cpu_count(),
            "packages":packages}


def measure(call, trace=False):
    """Measure the call only. Serialization and result verification are outside timers."""
    gc.collect()
    if trace:
        tracemalloc.start(1)
        try:
            result=call()
            _,peak=tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return result,peak
    start=time.perf_counter_ns()
    cpu=time.process_time_ns()
    result=call()
    return result,{"wall_ns":time.perf_counter_ns()-start,"process_cpu_ns":time.process_time_ns()-cpu}


def record(store,name,result,measurement,trace=False):
    fingerprint=scenario.sha(result)
    item=store.setdefault(name,{"result_sha256":fingerprint,"status":result.get("status"),
                                "timed_trials":[],"traced_python_peak_bytes":None})
    if item["result_sha256"]!=fingerprint:
        raise ValueError("nonreproducible workload result: "+name)
    if trace:
        item["traced_python_peak_bytes"]=measurement
    else:
        item["timed_trials"].append(measurement)


def run_stage(store,name,call,trace=False):
    result,measurement=measure(call,trace)
    record(store,name,result,measurement,trace)
    return result


def summarize(store):
    for item in store.values():
        for metric in ("wall_ns","process_cpu_ns"):
            values=[r[metric] for r in item["timed_trials"]]
            if not values or min(values)<0:
                raise ValueError("invalid timing samples")
            item[metric]={"min":min(values),"median":median(values),"max":max(values)}


def replay_benchmark(inputs,repeats,memory):
    config(repeats,memory)
    if len(inputs)!=4:
        raise ValueError("complete original replay group required")
    prepared=indexed.prepare(*inputs)
    observations,ticks,representatives=prepared[2],prepared[4],prepared[6]
    full_bound,unique_bound=prepared[-2:]
    if (repeats+int(memory))*(full_bound+unique_bound)>MAX_REPLAY_WORK:
        raise ValueError("aggregate benchmark replay work budget exceeded")
    workload={"observations":len(observations),"unique_tick_count":sum(map(len,ticks.values())),
              "unique_replay_calls":len(representatives),"reference_visit_upper_bound":full_bound,
              "indexed_visit_upper_bound":unique_bound}
    del prepared,observations,ticks,representatives
    store={}
    pairs={"reference":lambda:reference.build_report(*inputs),
           "indexed":lambda:indexed.report(*inputs)}
    for i in range(repeats+int(memory)):
        trace=i==repeats
        results={}
        for name in (("reference","indexed") if i%2==0 else ("indexed","reference")):
            results[name]=run_stage(store,name,pairs[name],trace)
        if scenario.encoded(results["reference"])!=scenario.encoded(results["indexed"]["reference_report"]):
            raise ValueError("indexed replay differs from reference")
    summarize(store)
    ref=store["reference"]["wall_ns"]["median"]
    fast=store["indexed"]["wall_ns"]["median"]
    return {"scope":"END_TO_END_REPLAY_REPORTS_DIFFERENT_DIAGNOSTIC_OVERHEAD",
            "input_hashes":dict(zip(REPLAY_NAMES,map(reference.digest,inputs),strict=True)),
            "workload":workload,"measurements":store,"reference_equivalence_checked":True,
            "median_wall_speed_ratio_reference_over_indexed":ref/fast if fast else None,
            "source_type":results["reference"]["provenance"]["source_type"]}


def research_benchmark(bundle,expected,raw,repeats,memory):
    config(repeats,memory)
    req=dataset.request(raw)
    store={}
    anchor=run_stage(store,"preservation_verify",lambda:preserve.verify(bundle,expected))
    source=anchor["source"]
    pin=anchor["snapshot"]["checkpoint"]
    with tempfile.TemporaryDirectory(prefix="gtx-perf-") as folder:
        private=Path(folder)/preserve.DB
        backup.copy_bounded(Path(bundle)/preserve.DB,private)
        bound=(anchor["snapshot"]["db_bytes"],anchor["snapshot"]["db_sha256"])
        if backup.digest_file(private)!=bound:
            raise ValueError("preserved database changed")
        events=Journal(private).history((pin["seq"],pin["event_hash"]))
        if len(events)!=pin["seq"]:
            raise ValueError("snapshot does not end at benchmark anchor")
        for name in dataset.PARTITIONS:
            if req[name+"_checkpoint"] is not None:
                ready.bound_prefix(events,req[name+"_checkpoint"],req["source"],source)
        prefix=ready.bound_prefix(events,req["monitor_checkpoint"] or req["evaluation_checkpoint"],
                                  req["source"],source)
        workload={"anchor_checkpoint":pin,"dataset_prefix_events":len(prefix),"source":source}
        if anchor["status"]=="PRESERVED_REVIEW_REQUIRED":
            for i in range(1,repeats+int(memory)):
                run_stage(store,"preservation_verify",lambda:preserve.verify(bundle,expected),i==repeats)
            summarize(store)
            return {"scope":"PRESERVED_JOURNAL_RESEARCH","status":"BLOCKED_BY_ANCHOR_AUDIT",
                    "evidence_manifest_sha256":expected,"dataset_request_sha256":preserve.digest(raw),
                    "workload":workload,"measurements":store,"model_training_performed":False}
        for i in range(repeats+int(memory)):
            trace=i==repeats
            if i:
                run_stage(store,"preservation_verify",lambda:preserve.verify(bundle,expected),trace)
            base=run_stage(store,"dataset",lambda:dataset.build(prefix,req),trace)
            features=run_stage(store,"features",lambda:eng.build_from_dataset(prefix,req,base),trace)
            benchmark=run_stage(store,"ml_benchmark",lambda:ml.build_from_features(features,req),trace)
            if (features["base_dataset_body_sha256"]!=scenario.sha(base)
                    or benchmark["advanced_feature_body_sha256"]!=scenario.sha(features)):
                raise ValueError("research stage binding mismatch")
            workload["partition_rows"]={k:None if v is None else len(v["features"])
                                        for k,v in features["partitions"].items()}
            workload["matrix_columns"]=None if features["preprocessor"] is None else len(features["preprocessor"]["columns"])
            if backup.digest_file(private)!=bound:
                raise ValueError("private research database changed")
            base=features=None
        trained=benchmark["model_training_performed"]
    summarize(store)
    return {"scope":"PRESERVED_JOURNAL_RESEARCH","status":benchmark["status"],
            "evidence_manifest_sha256":expected,"dataset_request_sha256":preserve.digest(raw),
            "workload":workload,"measurements":store,"model_training_performed":trained}


def report(*,replay_inputs=None,bundle=None,expected=None,dataset_raw=None,repeats=1,memory=False):
    config(repeats,memory)
    supplied=(bundle is not None,expected is not None,dataset_raw is not None)
    if any(supplied) and not all(supplied):
        raise ValueError("complete preservation and dataset input group required")
    if replay_inputs is None and not all(supplied):
        raise ValueError("at least one explicit benchmark workload required")
    result={"schema":1,"model":MODEL,"status":"OFFLINE_COMPUTATIONAL_MEASUREMENTS",
            "environment":environment(),"policy":{"repeats":repeats,"trace_python_allocations":memory,
                "gc_before_each_call":True,"replay_order":"ALTERNATING","warmup_performed":False},
            "replay":None if replay_inputs is None else replay_benchmark(replay_inputs,repeats,memory),
            "research":research_benchmark(bundle,expected,dataset_raw,repeats,memory) if all(supplied) else None,
            "new_order_authorized":False,"resource_acquisition_authorized":False,
            "journal_mutation_authorized":False,"profitability_verified":False,"official_oos":False,
            "strategy_promotion_authorized":False,"hard_runtime_limit_enforced":False,
            "native_memory_measured":False,"whole_process_rss_measured":False,
            "limitations":["Wall and process CPU time are measured on this host, including scheduler and cache effects.",
                           "Optional separate tracemalloc pass measures Python-traced allocations only, not total RAM or native allocations.",
                           "No warmup, isolated worker or hardware normalization; repeated trials are descriptive.",
                           "Replay comparison includes distinct report diagnostics, not only the trade simulation loop.",
                           "Research stages exclude shared setup and serialization; insufficient evidence is not a model-fit benchmark.",
                           "No scalability extrapolation, hard timeout, economic advantage or operational readiness claim."]}
    result["report_sha256"]=scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("computational benchmark output exceeds limit")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in (*REPLAY_NAMES,"bundle","dataset_request","output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=name=="output")
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--repeats",type=int,default=1)
    parser.add_argument("--trace-python-memory",action="store_true")
    args=parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json" or args.output.exists():
            raise ValueError("new JSON output required")
        if args.bundle is not None and args.bundle.resolve() in args.output.resolve().parents:
            raise ValueError("output must be outside preserved evidence")
        paths=[getattr(args,k) for k in REPLAY_NAMES]
        if any(paths) and not all(paths):
            raise ValueError("complete original replay group required")
        inputs=tuple(preserve.read(p,indexed.MAX_BYTES) for p in paths) if all(paths) else None
        raw=None if args.dataset_request is None else preserve.read(args.dataset_request,16384)
        result=report(replay_inputs=inputs,bundle=args.bundle,expected=args.expected_manifest_sha256,
                      dataset_raw=raw,repeats=args.repeats,memory=args.trace_python_memory)
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"report_sha256":result["report_sha256"],
                          "new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,
            ImportError,Warning,csv.Error) as exc:
        parser.exit(2,"Computational benchmark rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
