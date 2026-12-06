"""Capital sensitivity of frozen scenario policies on matched historical quote replay."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sqlite3
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean, pstdev

from scripts import agent_adversarial_intelligence as adv
from scripts import agent_capital_efficiency as capital
from scripts import agent_financial_reporting as financial
from scripts import agent_portfolio_risk as portfolio
from scripts import agent_scenario_intelligence as scenario
from scripts import agent_strategy_selection as selection
from scripts.agent_memory import Journal, strict_json
from scripts.strategy_shadow_replay import parse_observations, parse_ticks, replay

MODEL = "GTX_FROZEN_POLICY_CAPITAL_VALIDATION_V1"
POLICIES = (*selection.ARMS, "CONDITIONAL_POLICY", "MARGINAL_POLICY")
MAX_WORK = 60000000
MAX_OUTPUT = 16*1024**2
MAX_DAYS = 366
MIN_DAYS = 20


def plan(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 16384:
        raise ValueError("capital plan byte budget exceeded")
    obj = strict_json(raw.decode("utf-8"))
    if (not isinstance(obj, dict) or set(obj) != {"schema","limits","risk_profiles_bps","review_floor_index"}
            or type(obj["schema"]) is not int or obj["schema"] != 1):
        raise ValueError("invalid capital plan")
    limits = portfolio.validate_limits(obj["limits"])
    risks = obj["risk_profiles_bps"]
    if (not isinstance(risks,list) or not 2 <= len(risks) <= 6
            or any(type(v) is not int for v in risks) or sorted(set(risks)) != risks
            or limits["risk_per_position_bps"] not in risks):
        raise ValueError("invalid risk profile grid")
    for risk in risks:
        portfolio.validate_limits(dict(limits,risk_per_position_bps=risk))
    floor = obj["review_floor_index"]
    if type(floor) is not int or not 1 <= floor < 100:
        raise ValueError("invalid diagnostic balance floor")
    return obj


def arm_for(row,name):
    return row["conditional_arm"] if name=="CONDITIONAL_POLICY" else (
        row["marginal_arm"] if name=="MARGINAL_POLICY" else name)


def opportunity_rows(ledger,groups,ticks,policy,offset):
    """Replay each originally matched arm once per stress; retain original identities."""
    times = [t.time_ms for t in ticks]
    variants = {"BASE":(ticks,policy),**adv.stress_paths(ticks,policy)}
    result = {}
    previous = -1
    seen = set()
    for row in ledger:
        t = row["decision_utc"]
        rid = row["origin_event_hash"]
        if type(t) is not int or t<=previous or rid in seen:
            raise ValueError("duplicate or unordered matched opportunity")
        previous = t
        seen.add(rid)
        if set(row["directions"])!=set(selection.ARMS) or set(row["matched_net_r"])!=set(selection.ARMS):
            raise ValueError("incomplete matched opportunity")
        group = groups[t+offset]
        if set(group)!=set(selection.STRATEGIES):
            raise ValueError("incomplete replay group")
        if row["directions"][selection.ABSTAIN]!=0 or row["matched_net_r"][selection.ABSTAIN]!=0:
            raise ValueError("invalid abstention evidence")
        for arm,(obs,outcome) in group.items():
            value,status = selection.opportunity_value(obs,outcome,policy)
            if value is None or value!=row["matched_net_r"][arm] or obs.direction!=row["directions"][arm]:
                raise ValueError("matched replay binding mismatch")
            if status not in ("RESOLVED_TRADE","NO_SIGNAL"):
                raise ValueError("invalid matched status")
    for name,(quotes,p) in variants.items():
        indexed = {}
        quote_times = times if name=="BASE" else [t.time_ms for t in quotes]
        for row in ledger:
            key = row["origin_event_hash"]
            arms = {selection.ABSTAIN:None}
            for arm,(obs,original) in groups[row["decision_utc"]+offset].items():
                if not obs.direction:
                    arms[arm] = None
                elif name=="BASE":
                    arms[arm] = original
                else:
                    arms[arm] = {"identity":list(obs.identity),**asdict(replay(obs,quotes,quote_times,p))}
            indexed[key] = arms
        result[name] = indexed
    return result


def daily_closed(curve, start, end, offset, complete):
    """Unannualized closed-only fixed-initial-index returns, not equity returns."""
    if not complete:
        return None
    first = (start-offset)//86400
    last = (end-offset-1)//86400
    if not 0 <= last-first < MAX_DAYS:
        raise ValueError("capital calendar span exceeded")
    changes = defaultdict(list)
    previous = 100.
    for point in curve:
        day = (point["broker_time_msc"]//1000-offset)//86400
        current = point["closed_balance_index"]
        if not first<=day<=last:
            raise ValueError("closed result outside capital window")
        changes[day].append((current-previous)/100.)
        previous = current
    values = [math.fsum(changes.get(d, ())) for d in range(first,last+1)]
    avg = mean(values)
    std = pstdev(values)
    downside = math.sqrt(mean(min(0.,x)**2 for x in values))
    enough = len(values)>=MIN_DAYS
    return {"utc_calendar_days":len(values),"days_with_closes":len(changes),
            "mean_daily_initial_capital_return":avg,
            "daily_population_std":std,
            "unannualized_sharpe_like_zero_rate":avg/std if enough and std>1e-12 else None,
            "unannualized_sortino_like_zero_target":avg/downside if enough and downside>1e-12 else None,
            "minimum_days_for_ratios":MIN_DAYS,
            "daily_closed_changes_sha256":scenario.sha(values)}


def recovery(curve,start,end):
    peak = 100.
    underwater_since = None
    longest = 0
    for point in curve:
        t = point["broker_time_msc"]
        balance = point["closed_balance_index"]
        if balance>=peak:
            if underwater_since is not None:
                longest = max(longest,t-underwater_since)
            underwater_since = None
            peak = balance
        elif underwater_since is None:
            underwater_since = t
    open_ms = end*1000-underwater_since if underwater_since is not None else 0
    return {"longest_completed_closed_underwater_seconds":longest/1000,
            "terminal_closed_underwater_seconds":open_ms/1000,
            "terminal_underwater":underwater_since is not None,
            "basis":"FIRST_OBSERVED_CLOSED_BALANCE_BELOW_PEAK",
            "window_seconds":end-start}


def case(ledger,indexed,name,policy,limits,floor,offset):
    rows = []
    no_signal = 0
    for row in ledger:
        arm = arm_for(row,name)
        outcome = indexed[row["origin_event_hash"]][arm]
        if outcome is None:
            no_signal += 1
        else:
            rows.append(outcome)
    statuses = Counter(r["status"] for r in rows)
    unavailable = sum(v for k,v in statuses.items() if k not in portfolio.RESOLVED)
    admission = portfolio.simulation(rows,limits)
    closed = financial.summarize_admission(admission,limits)
    exp = capital.exposure(admission,policy)
    curve = closed["closed_balance_curve"]
    # A missing stressed execution is not a zero result or a valid cash path.
    complete = unavailable==0 and admission["unresolved_admitted"]==0
    final = admission["final_reference_balance_index"] if complete else None
    change = final-100 if final is not None else None
    risk_hours = exp["reserved_bps_hours"]/100
    dd = admission["max_closed_drawdown_bps"] if complete else None
    flags = []
    if unavailable:
        flags.append("INCOMPLETE_EXECUTION_EVIDENCE")
    if not admission["admitted"]:
        flags.append("NO_ADMITTED_EXPOSURE")
    if admission["circuit_breaker_latched"]:
        flags.append("CLOSED_DRAWDOWN_BREAKER")
    floor_breach = any(p["closed_balance_index"]<=floor for p in curve)
    if floor_breach:
        flags.append("OBSERVED_CLOSED_BALANCE_FLOOR_BREACH")
    if change is not None and change<0:
        flags.append("NEGATIVE_CLOSED_INDEX_CHANGE")
    return {"policy_name":name,"risk_per_position_bps":limits["risk_per_position_bps"],
            "common_opportunities":len(ledger),"known_no_signal_or_abstention":no_signal,
            "proposed_trade_count":len(rows),"execution_statuses":dict(sorted(statuses.items())),
            "unavailable_execution_count":unavailable,"complete_matched_execution_path":complete,
            "closed_results":{k:v for k,v in closed.items() if k not in ("closed_balance_curve","final_reference_balance_index")},
            "final_reference_balance_index":final,"reference_index_change":change,
            "max_closed_drawdown_bps":dd,
            "index_points_per_reserved_percent_hour":change/risk_hours if change is not None and risk_hours>0 else None,
            "nonannualized_return_to_closed_drawdown":change/(dd/100) if change is not None and dd else None,
            "exposure":exp,"daily_closed_diagnostics":daily_closed(curve,policy.window_start,policy.window_end,offset,complete),
            "recovery":recovery(curve,policy.window_start,policy.window_end) if complete else None,
            "observed_closed_balance_floor_breach":floor_breach if floor_breach or complete else None,
            "review_flags":sorted(flags),"admission_sha256":scenario.sha(admission),
            "actual_margin_verified":False,"risk_of_ruin_estimated":False}


def comparisons(ledger,groups,ticks,policy,offset,config):
    if not ledger:
        raise ValueError("empty matched ledger")
    start = max(policy.window_start,ledger[0]["decision_utc"]+offset)
    end = min(policy.window_end,ledger[-1]["decision_utc"]+offset+scenario.PERIOD*scenario.HORIZON_BARS)
    if not start<end or (end-offset-1)//86400-(start-offset)//86400>=MAX_DAYS:
        raise ValueError("capital calendar span exceeded")
    window = replace(policy,window_start=start,window_end=end)
    variants = opportunity_rows(ledger,groups,ticks,policy,offset)
    profiles = []
    for risk in config["risk_profiles_bps"]:
        limits = dict(config["limits"],risk_per_position_bps=risk)
        scenarios = {}
        for stress,indexed in variants.items():
            cases = {name:case(ledger,indexed,name,window,limits,config["review_floor_index"],offset)
                     for name in POLICIES}
            candidate = cases["CONDITIONAL_POLICY"]["reference_index_change"]
            differences = {name:candidate-row["reference_index_change"]
                           if candidate is not None and row["reference_index_change"] is not None else None
                           for name,row in cases.items() if name!="CONDITIONAL_POLICY"}
            scenarios[stress] = {"policies":cases,"conditional_minus_reference_index_change":differences}
        profiles.append({"risk_per_position_bps":risk,"scenarios":scenarios})
    return {"window_start_broker_epoch":start,"window_end_broker_epoch":end,
            "matched_ledger_sha256":scenario.sha(ledger),"profiles":profiles}


def report(events,plan_raw,obs_raw,tick_raw,policy_raw,provenance_raw,capital_raw):
    config = plan(capital_raw)
    if not isinstance(plan_raw,bytes) or not 0<len(plan_raw)<=16384:
        raise ValueError("selection plan byte budget exceeded")
    source = selection.parse_plan(plan_raw)["source"]
    if any(not isinstance(v,bytes) or not 0<len(v)<=selection.MAX_BYTES
           for v in (obs_raw,tick_raw,policy_raw,provenance_raw)):
        raise ValueError("capital replay byte budget exceeded")
    observations,_ = parse_observations(obs_raw)
    ticks = parse_ticks(tick_raw,source["server"])
    if len(observations)>selection.MAX_OBSERVATIONS or sum(map(len,ticks.values()))>selection.MAX_TICKS:
        raise ValueError("capital replay row budget exceeded")
    if 4*sum(len(ticks.get(o.symbol,())) for o in observations)>MAX_WORK:
        raise ValueError("capital aggregate replay work budget exceeded")
    base,policy,groups = selection.report_with_replay(events,plan_raw,obs_raw,tick_raw,policy_raw,provenance_raw)
    ready = base["status"]=="HISTORICAL_POLICY_COMPARISON"
    result = {"schema":1,"model":MODEL,"status":"DESCRIPTIVE_CAPITAL_SENSITIVITY" if ready else "INSUFFICIENT_ECONOMIC_EVIDENCE",
              "source":source,"selection_report_sha256":base["report_sha256"],"input_hashes":base["input_hashes"],
              "capital_plan_sha256":hashlib.sha256(capital_raw).hexdigest(),"capital_plan":config,
              "training_match":base["training_match"],"holdout_match":base["holdout_match"],
              "synthetic_source":base["synthetic_source"],
              "comparison":comparisons(base["holdout_ledger"],groups,ticks[source["symbol"]],policy,
                                       source["offset_seconds"],config) if ready else None,
              "policy_reselected":False,"optimal_risk_selected":False,"actual_account_equity":None,
              "actual_account_pnl":None,"broker_margin_simulated":False,"risk_of_ruin_estimated":False,
              "mark_to_market_equity_simulated":False,"profitability_verified":False,
              "source_authentication_verified":False,"official_oos":False,"strategy_promotion_authorized":False,
              "new_order_authorized":False,"resource_acquisition_authorized":False,
              "journal_mutation_authorized":False,
              "limitations":["Fixed initial reference index 100; no compounding, lot sizing, leverage or margin simulation.",
                             "Only common-complete baseline opportunities; selection bias and omitted intervals remain.",
                             "Stressed missing executions suppress full-path metrics, not zero-filled.",
                             "Closed balance and daily closed-change ratios are not equity or annualized Sharpe/Sortino/Calmar.",
                             "No intratrade liquidation, market impact, actual P&L or future ruin probability.",
                             "Risk profiles and thresholds are declared experimental assumptions, not optimized recommendations."]}
    result["report_sha256"] = scenario.sha(result)
    if len(scenario.encoded(result))+1>MAX_OUTPUT:
        raise ValueError("capital report exceeds output budget")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ("plan","observations","ticks","policy","provenance","capital_plan")
    for name in ("db",*names,"output"):
        parser.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    args = parser.parse_args()
    try:
        if args.output.suffix.lower()!=".json":
            raise ValueError("new JSON output required")
        with args.plan.open("rb") as stream:
            raw = stream.read(16385)
        if len(raw)>16384:
            raise ValueError("selection plan byte budget exceeded")
        pin = selection.parse_plan(raw)["evaluation_checkpoint"]
        events = Journal(args.db).history((pin["seq"],pin["event_hash"]))[:pin["seq"]]
        result = report(events,raw,*(selection.read(getattr(args,k)) for k in names[1:]))
        with args.output.open("xb") as stream:
            stream.write(scenario.encoded(result)+b"\n")
        print(json.dumps({"status":result["status"],"new_order_authorized":False}))
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,OverflowError,RecursionError) as exc:
        parser.exit(2,"Capital validation rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
