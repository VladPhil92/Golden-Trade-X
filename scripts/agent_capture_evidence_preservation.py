"""Preserve a verified capture snapshot and reproducible empirical handoff.

No automatic repair, continuation, source mutation or broker access.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
import time
from pathlib import Path

from scripts import agent_backup_integrity as backup
from scripts import agent_empirical_evidence_audit as audit
from scripts import agent_evidence_gateway as gateway
from scripts import agent_capture_session as session
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts.agent_memory import Journal
from scripts.agent_semantic_memory import archived_observations

MODEL = "GTX_CAPTURE_EVIDENCE_HANDOFF_V1"
DB = "journal.sqlite"
REQUEST = "preservation-request.json"
AUDIT_REQUEST = "audit-request.json"
AUDIT = "empirical-audit.json"
MANIFEST = "manifest.json"
FILES = (DB, REQUEST, AUDIT_REQUEST, AUDIT, MANIFEST)
MAX_REQUEST = 16384
MAX_MANIFEST = 32768


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return scenario.encoded(obj)+b"\n"


def read(path,limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit+1)
    if not 0<len(raw)<=limit:
        raise ValueError("artifact outside byte limit: "+Path(path).name)
    return raw


def request(raw):
    obj = forward.parse(raw,MAX_REQUEST)
    if (not isinstance(obj,dict) or set(obj)!={"schema","source","previous_checkpoint","legacy_schedule"}
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("invalid preservation request")
    if obj["source"] is not None:
        prob.source_contract(obj["source"])
    if obj["previous_checkpoint"] is not None:
        forward.pin_check(obj["previous_checkpoint"])
    # Reuse the audit schedule contract even when source auto-discovery is requested.
    audit.request(encoded({"schema":1,"source":obj["source"] or
                           {"server":"PLACEHOLDER","symbol":"BTCUSD","offset_seconds":0},
                           "checkpoint":{"seq":1,"event_hash":"0"*64},
                           "legacy_schedule":obj["legacy_schedule"]}))
    return obj


def source_for(events, declared, kind):
    if kind=="CAPTURE_SESSION":
        cfg,_,_ = session.validate_history(events)
        found = {"server":cfg["server"],"symbol":cfg["symbol"],"offset_seconds":cfg["offset"]}
        if declared is not None and declared!=found:
            raise ValueError("declared source differs from durable session")
        return found,"DURABLE_SESSION_CONFIG"
    rows,rejected = archived_observations(events)
    if rejected:
        raise ValueError("invalid archive evidence")
    sources = {(r["server"],r["symbol"],r["offset"]) for r in rows}
    if declared is not None:
        key = (declared["server"],declared["symbol"],declared["offset_seconds"])
        if sources and key not in sources:
            raise ValueError("declared source not present in archive")
        return declared,"OPERATOR_DECLARED"
    if len(sources)!=1:
        raise ValueError("automatic source discovery requires exactly one archived source; declare exact source")
    server,symbol,offset = next(iter(sources))
    return {"server":server,"symbol":symbol,"offset_seconds":offset},"UNIQUE_VALID_ARCHIVED_SOURCE"


def continuity(events, previous):
    latest = events[-1]
    if previous is None:
        return {"status":"NO_PRIOR_CHECKPOINT_PROVIDED","previous_checkpoint":None,
                "new_events_since_prior":None,"new_archived_events_since_prior":None}
    backup.checkpoint_check(events,(previous["seq"],previous["event_hash"]))
    suffix = events[previous["seq"]:]
    return {"status":"SAME_CHECKPOINT" if not suffix else "VERIFIED_PREFIX_EXTENSION",
            "previous_checkpoint":previous,"new_events_since_prior":latest["seq"]-previous["seq"],
            "new_archived_events_since_prior":sum(e["kind"]=="CYCLE" and
                e["output"].get("reason")=="MARKET_OBSERVATION_ARCHIVED" for e in suffix)}


def derive(private,raw,created):
    obj = request(raw)
    if type(created) is not int or created<=0:
        raise ValueError("invalid creation time")
    prev = obj["previous_checkpoint"]
    expected = None if prev is None else (prev["seq"],prev["event_hash"])
    info = backup.inspect_snapshot(private,expected)
    if info["journal_kind"] not in ("CAPTURE_SESSION","RESEARCH"):
        raise ValueError("capture/research journal required")
    if info["event_count"]>10000:
        raise ValueError("capture event budget exceeded")
    events = Journal(private).history()
    if len(events)!=info["event_count"] or events[-1]["event_hash"]!=info["checkpoint"]["event_hash"]:
        raise ValueError("snapshot checkpoint mismatch")
    source,mode = source_for(events,obj["source"],info["journal_kind"])
    audit_raw = encoded({"schema":1,"source":source,"checkpoint":info["checkpoint"],
                         "legacy_schedule":obj["legacy_schedule"]})
    report = audit.audit(events,audit.request(audit_raw))
    report["request_sha256"] = digest(audit_raw)
    report["report_sha256"] = scenario.sha(report)
    report_raw = encoded(report)
    if len(report_raw)>audit.MAX_OUTPUT:
        raise ValueError("audit artifact exceeds byte budget")
    if backup.digest_file(private)!=(info["db_bytes"],info["db_sha256"]):
        raise ValueError("snapshot changed during audit")
    manifest = {"schema":1,"model":MODEL,"created_at_utc_local_clock":created,
                "status":"PRESERVED_REVIEW_REQUIRED" if report["status"]=="EVIDENCE_REVIEW_REQUIRED"
                         else "PRESERVED_AUDIT_SCREEN_ONLY",
                "snapshot":info,"source":source,"source_resolution":mode,
                "continuity":continuity(events,prev),
                "artifacts":{DB:{"bytes":info["db_bytes"],"sha256":info["db_sha256"]},
                             REQUEST:{"bytes":len(raw),"sha256":digest(raw)},
                             AUDIT_REQUEST:{"bytes":len(audit_raw),"sha256":digest(audit_raw)},
                             AUDIT:{"bytes":len(report_raw),"sha256":digest(report_raw)}},
                "summary":{"cutoff_utc":report["cutoff_utc"],
                           "journal_events":report["journal_event_count"],
                           "selected_archives":report["selected_archive_events"],
                           "unique_decisions":report["unique_m15_decision_observations"],
                           "review_flags":report["review_flags"],
                           "scenario_readiness":report["scenario_readiness"],
                           "schedule_mode":report["schedule"]["mode"]},
                "source_authentication_verified":False,"independent_timestamp_verified":False,
                "capture_completeness_verified":False,"profitability_verified":False,
                "automatic_resume_authorized":False,"automatic_restore_authorized":False,
                "journal_mutation_authorized":False,"new_order_authorized":False,
                "resource_acquisition_authorized":False,
                "limitations":["Local snapshot and prefix consistency only; no external source or clock attestation.",
                               "No inferred missed attempts, backfill, journal merging or automatic repair.",
                               "An audit screen is not sample sufficiency, trading readiness or proof of capture completion."]}
    manifest_raw = encoded(manifest)
    if len(manifest_raw)>MAX_MANIFEST:
        raise ValueError("manifest exceeds byte budget")
    return manifest,{REQUEST:raw,AUDIT_REQUEST:audit_raw,AUDIT:report_raw,MANIFEST:manifest_raw}


def publish(private,directory,artifacts):
    directory = Path(directory)
    directory.mkdir(mode=0o700,exist_ok=False)
    backup.copy_bounded(private,directory/DB)
    if backup.digest_file(directory/DB)!=backup.digest_file(private):
        raise ValueError("published database digest mismatch")
    # The manifest is the last publication marker; never replace paths.
    for name in (REQUEST,AUDIT_REQUEST,AUDIT,MANIFEST):
        with (directory/name).open("xb") as stream:
            stream.write(artifacts[name])
            stream.flush()
            os.fsync(stream.fileno())
    return digest(artifacts[MANIFEST])


def create(source,directory,raw,created):
    request(raw)
    if Path(directory).exists():
        raise FileExistsError("destination already exists")
    with tempfile.TemporaryDirectory(prefix="gtx-preserve-") as folder:
        private = Path(folder)/DB
        backup.snapshot(source,private)
        manifest,artifacts = derive(private,raw,created)
        return manifest,publish(private,directory,artifacts)


def verify(directory,expected):
    directory = Path(directory)
    if not isinstance(expected,str) or not gateway.HASH.fullmatch(expected):
        raise ValueError("externally retained manifest SHA-256 required")
    if directory.is_symlink() or not directory.is_dir() or {p.name for p in directory.iterdir()}!=set(FILES):
        raise ValueError("unexpected or incomplete preservation bundle")
    if any((directory/name).is_symlink() or not (directory/name).is_file() for name in FILES):
        raise ValueError("bundle requires ordinary files")
    declared = read(directory/MANIFEST,MAX_MANIFEST)
    if digest(declared)!=expected:
        raise ValueError("manifest digest mismatch")
    metadata = forward.parse(declared,MAX_MANIFEST)
    raw = read(directory/REQUEST,MAX_REQUEST)
    with tempfile.TemporaryDirectory(prefix="gtx-preserve-verify-") as folder:
        private = Path(folder)/DB
        backup.copy_bounded(directory/DB,private)
        manifest,artifacts = derive(private,raw,metadata["created_at_utc_local_clock"])
        for name,expected_raw in artifacts.items():
            limit = audit.MAX_OUTPUT if name==AUDIT else MAX_MANIFEST if name==MANIFEST else MAX_REQUEST
            if read(directory/name,limit)!=expected_raw:
                raise ValueError("artifact does not reproduce: "+name)
        if backup.digest_file(directory/DB)!=backup.digest_file(private):
            raise ValueError("bundle database changed during verification")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    p = sub.add_parser("create")
    for key in ("source","request","destination"):
        p.add_argument("--"+key,type=Path,required=True)
    p = sub.add_parser("verify")
    p.add_argument("--bundle",type=Path,required=True)
    p.add_argument("--expected-manifest-sha256",required=True)
    args = parser.parse_args()
    try:
        if args.action=="create":
            result,sha = create(args.source,args.destination,read(args.request,MAX_REQUEST),int(time.time()))
        else:
            sha = args.expected_manifest_sha256
            result = verify(args.bundle,sha)
        print(json.dumps({"status":result["status"],"manifest_sha256":sha,
                          "checkpoint":result["snapshot"]["checkpoint"],"summary":result["summary"],
                          "new_order_authorized":False},allow_nan=False))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Evidence preservation rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
