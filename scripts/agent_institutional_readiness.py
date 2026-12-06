"""Institutional research readiness assessment; never a deployment or execution gate."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from scripts import agent_capability_registry as registry
from scripts import agent_capital_efficiency_validation as capital
from scripts import agent_empirical_evidence_audit as audit
from scripts import agent_execution_intelligence as execution
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_prospective_demo_validation as forward
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_statistical_robustness as statistics
from scripts import agent_strategy_selection as selection
from scripts import agent_walk_forward as wf
from scripts.agent_memory import Journal

MODEL = "GTX_INSTITUTIONAL_READINESS_V1"
MAX_OUTPUT = 8*1024**2
CAPITAL_NAMES = ("selection_plan","observations","ticks","policy","provenance","capital_plan")
FORWARD_NAMES = ("forward_request","registration","receipts","evaluation_checkpoint")
DENIED = ("new_order_authorized","strategy_promotion_authorized","resource_acquisition_authorized",
          "profitability_verified","official_oos","journal_mutation_authorized",
          "broker_access_authorized","execution_authorized","calibration_verified",
          "source_authentication_verified","prospective_commitment_verified",
          "independent_timestamp_verified","statistical_significance_verified",
          "actual_demo_trades_verified","actual_order_sent")


def bind(report, key="report_sha256"):
    for flag in DENIED:
        if flag in report and report[flag] is not False:
            raise ValueError("unexpected component authority: "+flag)
    for flag in ("new_order_authorized","profitability_verified"):
        if report.get(flag) is not False:
            raise ValueError("missing component authority denial: "+flag)
    body = dict(report)
    expected = body.pop(key)
    if scenario.sha(body)!=expected:
        raise ValueError("component digest mismatch")
    return expected


def panel(scope,status,report_sha256=None,**details):
    return {"scope":scope,"status":status,"report_sha256":report_sha256,"details":details}


def absent(scope):
    return panel(scope,"NOT_PROVIDED")


def inventory():
    root = registry.ROOT
    report = registry.report(root,registry.read_config(root/registry.REGISTRY_PATH),
                             registry.read_config(root/registry.PERMISSIONS_PATH))
    report["report_sha256"] = scenario.sha(report)
    inv = report["inventory"]
    flags = [k for k,v in inv["capabilities"].items() if not v["inventory_ready"]]
    consistent = not inv["uncatalogued_modules"] and not inv["missing_registered_modules"]
    return panel("LOCAL_SOURCE_PACKAGE_METADATA",
                 "METADATA_SCREEN_COMPLETE" if consistent and not flags else "METADATA_REVIEW_REQUIRED",
                 bind(report),registered_modules=inv["registered_module_count"],
                 capability_groups=len(inv["capabilities"]),uncatalogued=inv["uncatalogued_modules"],
                 missing=inv["missing_registered_modules"],capabilities_requiring_review=flags,
                 ci_attested=False,package_compatibility_verified=False)


def bound_prefix(events,pin,source,anchor_source):
    if source!=anchor_source:
        raise ValueError("assessment source mismatch")
    return prob.pinned(events,forward.pin_check(pin))


def predictive(events,raw,source):
    req = wf.request(raw)
    prefix = bound_prefix(events,req["checkpoints"][-1],req["source"],source)
    report = wf.build(prefix,req)
    report["request_sha256"] = hashlib.sha256(raw).hexdigest()
    report["report_sha256"] = scenario.sha(report)
    if len(scenario.encoded(report))+1>wf.MAX_OUTPUT:
        raise ValueError("walk-forward report exceeds budget")
    ref = bind(report)
    stat = statistics.build(report)
    if stat["walk_forward_report_sha256"]!=ref:
        raise ValueError("statistical report binding mismatch")
    pooled = report["pooled_outer"]
    primary = next(w for w in stat["block_diagnostics"] if w["role"]=="PRIMARY")
    return (panel("NESTED_ML_HISTORICAL_OUTER",report["status"],ref,
                  checkpoints=req["checkpoints"],fold_count=len(report["folds"]),
                  scored_fold_count=0 if pooled is None else pooled["scored_fold_count"],
                  pooled_metrics=None if pooled is None else pooled["metrics"]),
            panel("CONDITIONAL_HISTORICAL_BLOCK_DIAGNOSTICS",stat["status"],bind(stat),
                  walk_forward_report_sha256=ref,primary=primary,
                  sensitivity=[w for w in stat["block_diagnostics"] if w["role"]!="PRIMARY"]))


def economics(events,inputs,source):
    raw = inputs[0]
    if not isinstance(raw,bytes) or not 0<len(raw)<=16384:
        raise ValueError("selection plan byte budget exceeded")
    req = selection.parse_plan(raw)
    prefix = bound_prefix(events,req["evaluation_checkpoint"],req["source"],source)
    result = capital.report(prefix,*inputs)
    comparison = result["comparison"]
    cells = []
    if comparison is not None:
        for profile in comparison["profiles"]:
            for stress,cell in sorted(profile["scenarios"].items()):
                candidate = cell["policies"]["CONDITIONAL_POLICY"]
                cells.append({"risk_per_position_bps":profile["risk_per_position_bps"],"stress":stress,
                              "complete_matched_execution_path":candidate["complete_matched_execution_path"],
                              "reference_index_change":candidate["reference_index_change"],
                              "max_closed_drawdown_bps":candidate["max_closed_drawdown_bps"],
                              "review_flags":candidate["review_flags"],
                              "conditional_minus_reference_index_change":cell["conditional_minus_reference_index_change"]})
    return panel("FROZEN_SCENARIO_POLICY_NOMINAL_CAPITAL",result["status"],bind(result),
                 evaluation_checkpoint=req["evaluation_checkpoint"],training_checkpoint=req["training_checkpoint"],
                 synthetic_source=result["synthetic_source"],holdout_match=result["holdout_match"],
                 cells=cells,actual_account_pnl=None,optimal_risk_selected=False)


def prospective(events,inputs,expected,source):
    raw,reg,receipts,pin_raw = inputs
    req = forward.parse(raw,16384)
    pin = forward.pin_check(forward.parse(pin_raw,16384))
    prefix = bound_prefix(events,pin,req["source"],source)
    result = forward.evaluate(prefix,raw,reg,expected,receipts,pin)
    return panel("FROZEN_GTX_9_6_LOCAL_SHADOW_FORECASTS",result["status"],bind(result),
                 evaluation_checkpoint=pin,registration_sha256=expected,
                 declared_source_type=result["declared_source_type"],
                 eligible_origins=result["eligible_origins"],matched_receipts=result["matched_receipts"],
                 resolved_committed=result["resolved_committed"],review_flags=result["review_flags"],
                 conditional=result["conditional"],baseline=result["baseline"],
                 independent_timestamp_verified=False)


def build(db=None,*,audit_raw=None,walk_raw=None,capital_inputs=None,
          forward_inputs=None,registration_sha256=None,execution_raw=None):
    if (db is None)!=(audit_raw is None):
        raise ValueError("journal and audit request must be supplied together")
    if audit_raw is None and any(x is not None for x in (walk_raw,capital_inputs,forward_inputs)):
        raise ValueError("historical inputs require audit anchor")
    if capital_inputs is not None and len(capital_inputs)!=len(CAPITAL_NAMES):
        raise ValueError("complete capital input group required")
    if (forward_inputs is None)!=(registration_sha256 is None) or (
            forward_inputs is not None and len(forward_inputs)!=len(FORWARD_NAMES)):
        raise ValueError("complete forward input group and retained digest required")
    sections = {"technical":inventory(),"data":absent("PINNED_LOCAL_JOURNAL"),
                "predictive":absent("NESTED_ML_HISTORICAL_OUTER"),
                "statistical":absent("CONDITIONAL_HISTORICAL_BLOCK_DIAGNOSTICS"),
                "economic":absent("FROZEN_SCENARIO_POLICY_NOMINAL_CAPITAL"),
                "prospective":absent("FROZEN_GTX_9_6_LOCAL_SHADOW_FORECASTS"),
                "execution":absent("INDEPENDENT_SYNTHETIC_REHEARSAL")}
    anchor = None
    if audit_raw is not None:
        req = audit.request(audit_raw)
        pin = req["checkpoint"]
        events = Journal(db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
        report = audit.audit(events,req)
        report["request_sha256"] = hashlib.sha256(audit_raw).hexdigest()
        report["report_sha256"] = scenario.sha(report)
        if len(scenario.encoded(report))>audit.MAX_OUTPUT:
            raise ValueError("audit report exceeds budget")
        source = req["source"]
        anchor = {"source":source,"checkpoint":pin,"cutoff_utc":report["cutoff_utc"]}
        sections["data"] = panel("PINNED_LOCAL_JOURNAL",report["status"],bind(report),
                                unique_m15_observations=report["unique_m15_decision_observations"],
                                scenario_readiness=report["scenario_readiness"],
                                review_flags=report["review_flags"])
        # No downstream analysis when the anchor identifies contradictory or
        # invalid archived evidence. Do not hide the requested work.
        if report["status"]=="EVIDENCE_REVIEW_REQUIRED":
            for names,provided in ((("predictive","statistical"),walk_raw),
                                   (("economic",),capital_inputs),(("prospective",),forward_inputs)):
                if provided is not None:
                    for name in names:
                        sections[name]["status"] = "BLOCKED_BY_ANCHOR_AUDIT"
        else:
            if walk_raw is not None:
                sections["predictive"],sections["statistical"] = predictive(events,walk_raw,source)
            if capital_inputs is not None:
                sections["economic"] = economics(events,capital_inputs,source)
            if forward_inputs is not None:
                sections["prospective"] = prospective(events,forward_inputs,registration_sha256,source)
    if execution_raw is not None:
        result = execution.report(execution_raw)
        sections["execution"] = panel("INDEPENDENT_SYNTHETIC_REHEARSAL",result["status"],bind(result),
                                     sizing_flags=result["sizing"]["flags"],
                                     drill_names=[r["drill"] for r in result["drills"]],
                                     actual_margin_verified=False,broker_reconciliation_verified=False)
    required = [
        "INDEPENDENT_RELEASE_AND_RUNTIME_ATTESTATION",
        "INDEPENDENT_SOURCE_CLOCK_AND_CAPTURE_COMPLETENESS",
        "PREREGISTERED_PREDICTIVE_PROTOCOL_AND_PROSPECTIVE_EVIDENCE",
        "INDEPENDENT_STATISTICAL_VALIDATION",
        "INDEPENDENT_ECONOMIC_VALIDATION_OF_SAME_DEPLOYMENT_POLICY",
        "OFFICIAL_EA_OUT_OF_SAMPLE_AND_FORWARD_DEMO_GATE",
        "CURRENT_ACCOUNT_MARGIN_RISK_AND_BROKER_RECONCILIATION",
        "EXPLICIT_SEPARATE_OPERATIONAL_AUTHORIZATION",
    ]
    result = {"schema":1,"model":MODEL,"status":"RESEARCH_ONLY_NOT_READY_FOR_EXECUTION",
              "anchor":anchor,"sections":sections,
              "outstanding_independent_requirements":required,
              "same_policy_end_to_end_verified":False,"actual_account_equity":None,
              "actual_account_pnl":None,"model_selected":None,
              **dict.fromkeys(DENIED,False),
              "limitations":["No weighted readiness score or automatic approval.",
                             "Source-matched historical scopes can use different checkpoints and policies.",
                             "Nested ML, frozen scenario economic policy and GTX 9.6 shadow forecasts are not the same model.",
                             "Independent synthetic drills do not establish current broker or account readiness.",
                             "All component evidence is recomputed locally; independent attestations are outside this tool."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("readiness report exceeds output budget")
    return result


def read_group(args,names,limits):
    paths = [getattr(args,k) for k in names]
    if not any(paths):
        return None
    if not all(paths):
        raise ValueError("incomplete input group: "+names[0])
    return tuple(forward.read(p,limit) for p,limit in zip(paths,limits,strict=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("db","audit_request","walk_request","execution_request",*CAPITAL_NAMES,*FORWARD_NAMES):
        parser.add_argument("--"+key.replace("_","-"),type=Path)
    parser.add_argument("--registration-sha256")
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json":
            raise ValueError("new JSON output required")
        cap = read_group(args,CAPITAL_NAMES,(16384,selection.MAX_BYTES,selection.MAX_BYTES,
                                           selection.MAX_BYTES,selection.MAX_BYTES,16384))
        fwd = read_group(args,FORWARD_NAMES,(16384,forward.MAX_REG,forward.MAX_OUTPUT,16384))
        def optional(path):
            return None if path is None else forward.read(path,16384)
        result = build(args.db,audit_raw=optional(args.audit_request),walk_raw=optional(args.walk_request),
                       capital_inputs=cap,forward_inputs=fwd,registration_sha256=args.registration_sha256,
                       execution_raw=optional(args.execution_request))
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError,ImportError,Warning) as exc:
        parser.exit(2,"Institutional assessment rejected: "+str(exc)+"\n")


if __name__=="__main__":
    main()
