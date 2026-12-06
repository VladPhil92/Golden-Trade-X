"""Bounded retrospective quote coverage catalog and segmented replay exports.

Never creates journal observations, historical receipt timestamps or orders.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import tempfile
from pathlib import Path

from scripts import agent_evidence_gateway as gateway
from scripts import agent_historical_market as hist
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_broker_ticks import csv_bytes
from scripts.agent_memory import strict_json
from scripts.strategy_shadow_replay import TICK_HEADER, parse_ticks

MODEL = "GTX_HISTORICAL_EXPANSION_V1"
MAX_BUNDLES = 96
MAX_ROWS = 500000
MAX_INPUT_BYTES = 128*1024**2
MAX_OUTPUT_BYTES = 64*1024**2
MAX_PLAN = 32768
MAX_REPORT = 2*1024**2
MAX_SEGMENT_ROWS = 250000
MANIFEST = "expansion-manifest.json"
PLAN = "expansion-plan.json"


def read(path,limit):
    raw = hist.read(path,limit)
    if not raw:
        raise ValueError("empty input artifact")
    return raw


def request(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_PLAN:
        raise ValueError("invalid expansion plan size")
    obj = strict_json(raw.decode("utf-8"))
    if (not isinstance(obj,dict) or set(obj)!={"schema","source","terminal_build",
            "start_utc_candidate","end_utc_candidate","max_gap_ms","bundle_manifest_sha256"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid expansion plan")
    source = obj["source"]
    if not isinstance(source,dict) or set(source)!={"server","symbol","offset_seconds"}:
        raise ValueError("invalid expansion source")
    if any(not isinstance(source[k],str) or not source[k].strip() or len(source[k])>128
           for k in ("server","symbol")):
        raise ValueError("invalid expansion source identity")
    offset=hist.int_field(source["offset_seconds"],-50400,50400)
    if offset%900:
        raise ValueError("unsupported offset")
    hist.int_field(obj["terminal_build"],1)
    start=hist.int_field(obj["start_utc_candidate"],1)
    end=hist.int_field(obj["end_utc_candidate"],1)
    if not 0<end-start<=90*86400 or start+offset<=0:
        raise ValueError("invalid study window")
    hist.int_field(obj["max_gap_ms"],1,3600000)
    pins=obj["bundle_manifest_sha256"]
    if (not isinstance(pins,list) or not 1<=len(pins)<=MAX_BUNDLES or
            any(not isinstance(p,str) or not gateway.HASH.fullmatch(p) for p in pins)
            or len(set(pins))!=len(pins)):
        raise ValueError("invalid retained bundle manifest digests")
    return obj


def private_audit(directory,remaining):
    """Validate a private copy of each exact exporter artifact, not mutable paths."""
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("ordinary historical bundle directory required")
    names={p.name for p in directory.iterdir()}
    required={"tick-manifest.json","raw-quote-projection.csv"}
    if not required<=names<=required|{"ticks.csv"}:
        raise ValueError("unexpected or missing historical bundle files")
    total=0
    with tempfile.TemporaryDirectory(prefix="gtx-historical-") as folder:
        private=Path(folder)
        for name in sorted(names):
            path=directory/name
            if path.is_symlink() or not path.is_file():
                raise ValueError("ordinary historical bundle file required")
            limit=hist.MAX_MANIFEST if name=="tick-manifest.json" else hist.MAX_BYTES
            raw=read(path,min(limit,remaining-total))
            total+=len(raw)
            if total>remaining:
                raise ValueError("aggregate historical input byte budget exceeded")
            (private/name).write_bytes(raw)
        part=hist.audit_bundle(private)
    return part,total


def build(directories,raw):
    plan=request(raw)
    if len(directories)!=len(plan["bundle_manifest_sha256"]):
        raise ValueError("bundle count does not match retained digests")
    source=plan["source"]
    start,end=plan["start_utc_candidate"],plan["end_utc_candidate"]
    threshold=plan["max_gap_ms"]
    parts=[]
    total_bytes=total_rows=0
    seen=set()
    for directory in directories:
        part,size=private_audit(directory,MAX_INPUT_BYTES-total_bytes)
        summary,rows,_=part
        total_bytes+=size
        total_rows+=len(rows)
        if total_rows>MAX_ROWS:
            raise ValueError("aggregate historical row budget exceeded")
        sha=summary["manifest_sha256"]
        if sha in seen or sha not in plan["bundle_manifest_sha256"]:
            raise ValueError("unexpected or duplicate retained bundle digest")
        seen.add(sha)
        if (summary["server"],summary["symbol"],summary["offset"],summary["terminal_build"])!=(
                source["server"],source["symbol"],source["offset_seconds"],plan["terminal_build"]):
            raise ValueError("mixed source, offset or terminal build")
        if not start<=summary["start_utc_candidate"]<summary["end_utc_candidate"]<=end:
            raise ValueError("bundle outside study window")
        parts.append(part)
    parts.sort(key=lambda p:p[0]["start_utc_candidate"])
    gaps=[]
    blocked=[]
    segments=[]
    current=[]
    cursor=start
    cross_gaps=[]
    summaries=[]
    def flush():
        if current:
            segments.append(list(current))
            current.clear()
    for summary,rows,_ in parts:
        a,b=summary["start_utc_candidate"],summary["end_utc_candidate"]
        if a<cursor:
            raise ValueError("overlapping historical windows; reconcile externally")
        if a>cursor:
            gaps.append({"start_utc_candidate":cursor,"end_utc_candidate":a,"seconds":a-cursor})
            flush()
        cursor=b
        flags=list(summary["issues"])
        if any(summary[k] is not None and summary[k]>threshold for k in (
                "start_gap_ms","end_gap_ms","max_internal_gap_ms")):
            flags.append("QUOTE_GAP_ABOVE_REVIEW_THRESHOLD")
        record={**summary,"review_flags":sorted(set(flags))}
        summaries.append(record)
        if flags:
            flush()
            blocked.append({"start_utc_candidate":a,"end_utc_candidate":b,"seconds":b-a,
                            "manifest_sha256":summary["manifest_sha256"],"review_flags":record["review_flags"]})
            continue
        if current:
            previous=current[-1][0]
            gap=summary["first_raw_time_msc"]-previous["last_raw_time_msc"]
            if gap>threshold:
                cross_gaps.append({"previous_manifest_sha256":previous["manifest_sha256"],
                                   "next_manifest_sha256":summary["manifest_sha256"],"gap_ms":gap})
                flush()
            elif sum(len(p[1]) for p in current)+len(rows)>MAX_SEGMENT_ROWS:
                flush()
        current.append((summary,rows))
    flush()
    if cursor<end:
        gaps.append({"start_utc_candidate":cursor,"end_utc_candidate":end,"seconds":end-cursor})
    artifacts={PLAN:raw}
    exported=[]
    for i,group in enumerate(segments,1):
        filename=f"segment-{i:03d}.csv"
        data=csv_bytes(TICK_HEADER,(r for _,rows in group for r in rows))
        if len(data)>hist.MAX_BYTES:
            raise ValueError("segment byte budget exceeded")
        ticks=parse_ticks(data,source["server"])
        if set(ticks)!={source["symbol"]} or len(ticks[source["symbol"]])>MAX_SEGMENT_ROWS:
            raise ValueError("segment replay schema or row budget exceeded")
        first,last=group[0][0],group[-1][0]
        exported.append({"file":filename,"start_utc_candidate":first["start_utc_candidate"],
                         "end_utc_candidate":last["end_utc_candidate"],
                         "requested_seconds":last["end_utc_candidate"]-first["start_utc_candidate"],
                         "unique_ticks":len(ticks[source["symbol"]]),
                         "first_raw_time_msc":first["first_raw_time_msc"],
                         "last_raw_time_msc":last["last_raw_time_msc"],
                         "bundle_manifest_sha256":[p[0]["manifest_sha256"] for p in group],
                         "sha256":hist.sha(data)})
        artifacts[filename]=data
    missing=sum(g["seconds"] for g in gaps)
    reviewed=sum(g["seconds"] for g in blocked)
    candidate=sum(g["requested_seconds"] for g in exported)
    if missing+reviewed+candidate!=end-start:
        raise ValueError("study coverage accounting mismatch")
    result={"schema":1,"model":MODEL,
            "status":"RETROSPECTIVE_SEGMENTS_AVAILABLE" if exported else "NO_CANDIDATE_SEGMENTS",
            "source":source,"terminal_build":plan["terminal_build"],
            "study_window":{"start_utc_candidate":start,"end_utc_candidate":end},
            "max_gap_ms":threshold,"bundles":summaries,"uncovered_windows":gaps,
            "review_required_windows":blocked,"cross_bundle_gap_breaks":cross_gaps,
            "segments":exported,
            "coverage":{"study_seconds":end-start,"uncovered_seconds":missing,
                        "review_required_seconds":reviewed,"candidate_requested_seconds":candidate,
                        "candidate_requested_fraction":candidate/(end-start),
                        "raw_rows":total_rows,"unique_exported_ticks":sum(s["unique_ticks"] for s in exported)},
            "artifacts":{k:{"bytes":len(v),"sha256":hist.sha(v)} for k,v in artifacts.items()},
            "historical_receipt_times_verified":False,"historical_offsets_verified":False,
            "tick_completeness_verified":False,"source_authentication_verified":False,
            "prospective_commitment_verified":False,"journal_mutation_authorized":False,
            "profitability_verified":False,"official_oos":False,"new_order_authorized":False,
            "resource_acquisition_authorized":False,
            "limitations":["Only original MT5 DEMO tick-export contract is accepted; no new acquisition.",
                           "Requested-window coverage is not actual tick completeness.",
                           "Each segment is retrospective candidate replay only; never bridge segment boundaries.",
                           "No invented historical receipt times, observations, replay provenance or training labels.",
                           "Local manifest digests do not authenticate source or timestamps."]}
    artifacts[MANIFEST]=scenario.encoded(result)+b"\n"
    if len(artifacts[MANIFEST])>MAX_REPORT or sum(map(len,artifacts.values()))>MAX_OUTPUT_BYTES:
        raise ValueError("expansion output budget exceeded")
    return result,artifacts


def create(directories,raw,destination):
    destination=Path(destination)
    if destination.exists():
        raise FileExistsError("destination already exists")
    resolved=destination.resolve()
    if any(Path(p).resolve() in (resolved,*resolved.parents) for p in directories):
        raise ValueError("destination must be outside original evidence")
    result,artifacts=build(directories,raw)
    destination.mkdir(mode=0o700,exist_ok=False)
    for name,data in artifacts.items():
        with (destination/name).open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    return result,hist.sha(artifacts[MANIFEST])


def verify(directory,expected):
    """Check output bytes against independently retained manifest; not source attestation."""
    directory=Path(directory)
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid expansion directory")
    path=directory/MANIFEST
    if path.is_symlink() or not path.is_file():
        raise ValueError("missing expansion manifest")
    raw=read(path,MAX_REPORT)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected) or hist.sha(raw)!=expected:
        raise ValueError("expansion manifest digest mismatch")
    obj=strict_json(raw.decode("utf-8"))
    if obj["model"]!=MODEL or type(obj["schema"]) is not int or obj["schema"]!=1:
        raise ValueError("invalid expansion manifest")
    names={PLAN}|{f"segment-{i:03d}.csv" for i in range(1,len(obj["segments"])+1)}
    if len(obj["segments"])>MAX_BUNDLES or set(obj["artifacts"])!=names or (
            {p.name for p in directory.iterdir()}!=names|{MANIFEST}):
        raise ValueError("unexpected or incomplete expansion artifacts")
    total=len(raw)
    for name,spec in obj["artifacts"].items():
        path=directory/name
        if path.is_symlink() or not path.is_file():
            raise ValueError("ordinary expansion artifact required")
        data=read(path,MAX_PLAN if name==PLAN else hist.MAX_BYTES)
        total+=len(data)
        if total>MAX_OUTPUT_BYTES or spec!={"bytes":len(data),"sha256":hist.sha(data)}:
            raise ValueError("expansion artifact digest mismatch: "+name)
    return obj


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    p=sub.add_parser("create")
    p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--bundle",type=Path,action="append",required=True)
    p.add_argument("--destination",type=Path,required=True)
    p=sub.add_parser("verify")
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--expected-manifest-sha256",required=True)
    args=parser.parse_args()
    try:
        if args.action=="create":
            result,sha=create(args.bundle,read(args.plan,MAX_PLAN),args.destination)
        else:
            sha=args.expected_manifest_sha256
            result=verify(args.directory,sha)
        print(json.dumps({"status":result["status"],"manifest_sha256":sha,
                          "coverage":result["coverage"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,OverflowError,RecursionError,csv.Error) as exc:
        parser.exit(2,"Historical expansion rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
