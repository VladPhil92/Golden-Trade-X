"""Falsifiable, unweighted market scenario contracts for historical research."""
from __future__ import annotations

import hashlib
import json
import math

from scripts import agent_dynamic_world as dynamic
from scripts import agent_evidence_gateway as gateway
from scripts.agent_perception import parse_bar, timestamp

MODEL = "GTX_SCENARIO_INTELLIGENCE_V1"
PERIOD = 900
HORIZON_BARS = 4
OUTCOMES = ("UP_BREAKOUT", "DOWN_BREAKOUT", "FAILED_BREAKOUT", "INSIDE_RANGE")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def sha(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1e15:
        raise ValueError("invalid scenario price")
    return float(value)


def condition(name, value, expected):
    return {"feature": name, "observed": value, "expected": expected,
            "status": "UNKNOWN" if value is None else "SUPPORTS" if value == expected else "CONTRADICTS"}


def scenario(name, description, confirmation, invalidation, conditions):
    return {"id": name, "description": description, "confirmation": confirmation,
            "invalidation": invalidation, "conditions": conditions,
            "probability": None, "status": "UNWEIGHTED_RESEARCH_HYPOTHESIS"}


def build_symbol(row, now):
    """Internal deterministic adapter; no data from the future is used."""
    frame = row["frames"]["M15"]
    structure = frame["structure"]
    momentum = frame["momentum_log_bps"]["10"]
    alignment = row["alignment"]["status"]
    momentum_sign = None if momentum is None else dynamic.direction(momentum)
    start = (now // PERIOD + 1) * PERIOD
    horizon = {"start_utc": start, "end_utc": start + HORIZON_BARS * PERIOD,
               "bar_seconds": PERIOD, "bar_count": HORIZON_BARS}
    common = {"symbol": row["symbol"], "horizon": horizon,
              "alignment": alignment, "momentum_direction": momentum_sign,
              "m15_quality_flags": frame["quality"]["flags"]}
    if structure is None or momentum_sign is None:
        return dict(common, status="INSUFFICIENT_CONTIGUOUS_EVIDENCE",
                    levels=None, primary_scenarios=[], orthogonal_scenarios=[])
    close = number(frame["latest_close"])
    prior_high, prior_low = number(structure["prior_high"]), number(structure["prior_low"])
    if prior_high < prior_low:
        raise ValueError("invalid historical range")
    lower, upper = min(prior_low, close), max(prior_high, close)
    if upper <= lower:
        return dict(common, status="DEGENERATE_RANGE",
                    levels=None, primary_scenarios=[], orthogonal_scenarios=[])
    width = upper - lower
    levels = {"anchor_close": close, "lower": lower, "upper": upper,
              "expansion_range": width}
    regime = frame["contiguous_regime"]
    breakout = structure["closed_breakout"]
    if alignment == "INCOMPLETE":
        alignment = None
    ratio = frame["volatility_ratio_10_10"]
    expanding = None if ratio is None else ratio >= 1.5
    directional = []
    for name, sign, other, terminal, aligned in (
            ("UP_BREAKOUT", "UP", "DOWN", "final_close > upper", "ALIGNED_UP"),
            ("DOWN_BREAKOUT", "DOWN", "UP", "final_close < lower", "ALIGNED_DOWN")):
        # Continuation/reversal are descriptions relative to observed 10-bar
        # momentum, not extra mutually exclusive labels or probabilities.
        relation = "CONTINUATION" if momentum_sign == sign else "REVERSAL" if momentum_sign == other else "UNDEFINED"
        entry = scenario(name, relation, terminal, "not (" + terminal + ")",
                         [condition("m15_momentum_direction", momentum_sign, sign),
                          condition("timeframe_alignment", alignment, aligned),
                          condition("historical_closed_breakout", breakout, sign)])
        directional.append(entry)
    primary = directional + [
        scenario("FAILED_BREAKOUT", "Range re-entry after a future close outside either boundary",
                 "lower <= final_close <= upper and any_future_close_outside",
                 "final_close outside or no future close outside",
                 [condition("historical_closed_breakout", breakout, "NONE"),
                  condition("timeframe_alignment", alignment, "DIVERGENT")]),
        scenario("INSIDE_RANGE", "All future closes inside the frozen range",
                 "all_future_closes_inside_inclusive", "any_future_close_outside",
                 [condition("contiguous_regime", regime, "RANGE_OR_TRANSITION"),
                  condition("historical_closed_breakout", breakout, "NONE")]),
    ]
    orthogonal = [
        scenario("VOLATILITY_EXPANSION", "Future OHLC range meets frozen historical width",
                 "max_future_high - min_future_low >= expansion_range",
                 "max_future_high - min_future_low < expansion_range",
                 [condition("contiguous_regime", regime, "VOLATILITY_SPIKE"),
                  condition("recent_volatility_ratio_ge_1_5", expanding, True)])
    ]
    return dict(common, status="SCENARIO_CONTRACT_AVAILABLE", levels=levels,
                primary_scenarios=primary, orthogonal_scenarios=orthogonal)


def from_dynamic_state(evidence, state):
    """Internal call site: state must be freshly computed by the orchestrator."""
    gateway.require_no_authority(evidence)
    gateway.require_no_authority(state)
    if (state["model"] != dynamic.MODEL or state["status"] != "DESCRIPTIVE_ONLY"
            or state["evidence_sha256"] != evidence["evidence_sha256"]
            or state["checkpoint"] != evidence["checkpoint"]
            or state["bundle_sha256"] != evidence["bundle_sha256"]
            or state["decision_at_utc"] != evidence["decision_at_utc"]
            or state["probabilities"] is not None
            or state["calibration_verified"] is not False):
        raise ValueError("scenario state evidence mismatch")
    now = timestamp(evidence["decision_at_utc"])
    symbols = [build_symbol(row, now) for row in state["symbols"]]
    if [row["symbol"] for row in symbols] != evidence["source"]["symbols"]:
        raise ValueError("scenario symbol mismatch")
    result = {"schema": 1, "model": MODEL, "status": "UNWEIGHTED_SCENARIOS_ONLY",
              "checkpoint": evidence["checkpoint"], "decision_at_utc": now,
              "evidence_sha256": evidence["evidence_sha256"], "dynamic_state_sha256": sha(state),
              "source": evidence["source"], "symbols": symbols,
              "primary_outcomes": list(OUTCOMES), "probabilities": None,
              "calibration_verified": False, "profitability_verified": False,
              "new_order_authorized": False, "resource_acquisition_authorized": False,
              "strategy_selected": None,
              "limitations": ["Four exclusive close-path outcomes; volatility expansion is an overlapping tag.",
                              "Conditions are qualitative observations, not a fitted score or probability.",
                              "No future outcomes, executable quotes, returns or orders in this stage."]}
    result["scenario_sha256"] = sha(result)
    return result


def classify_complete_path(contract, raw_bars, outcome_as_of):
    """Pure label rule for a separately validated future path, not a source verifier.

    Not called by the research orchestrator. A future evidence adapter must
    independently verify source, checkpoint, availability and conflicting bars.
    """
    if contract["status"] != "SCENARIO_CONTRACT_AVAILABLE":
        raise ValueError("scenario contract unavailable")
    horizon = contract["horizon"]
    start = timestamp(horizon["start_utc"])
    end = timestamp(horizon["end_utc"])
    now = timestamp(outcome_as_of)
    if (horizon["bar_seconds"] != PERIOD or horizon["bar_count"] != HORIZON_BARS
            or start % PERIOD or end != start + HORIZON_BARS * PERIOD or now < end
            or not isinstance(raw_bars, list) or len(raw_bars) != HORIZON_BARS):
        raise ValueError("complete exact future horizon required")
    levels = contract["levels"]
    lower, upper = number(levels["lower"]), number(levels["upper"])
    expansion = number(levels["expansion_range"])
    if not lower < upper or expansion != upper - lower:
        raise ValueError("invalid frozen levels")
    bars = [parse_bar(row, PERIOD, now) for row in raw_bars]
    if any(b.start != start + i * PERIOD for i, b in enumerate(bars)):
        raise ValueError("noncontiguous or wrong future horizon")
    final = bars[-1].close
    outside = any(b.close < lower or b.close > upper for b in bars)
    label = ("UP_BREAKOUT" if final > upper else "DOWN_BREAKOUT" if final < lower
             else "FAILED_BREAKOUT" if outside else "INSIDE_RANGE")
    expanded = max(b.high for b in bars) - min(b.low for b in bars) >= expansion
    return {"primary_outcome": label, "volatility_expansion": expanded,
            "source_provenance_verified": False, "economic_outcome_verified": False}


NATIVE_HORIZON_MODEL = "GTX_NATIVE_LABEL_HORIZON_V1"


def plan_native_horizon(profile_raw, profile_sha256, calendar_raw,
                        calendar_sha256, timeframe, decision_at_utc):
    """Freeze expected intervals from pinned declarations, not future bars.

    Independent offline research geometry. No feature/label consumer, no
    authentication of when original bytes were actually archived.
    """
    from scripts import agent_daily_session_calendar as daily
    from scripts import agent_timeframe_registry as tf

    decision = tf.integer(decision_at_utc, 1, tf.MAX_TIMESTAMP-1)
    spec = tf.frame(timeframe)
    profile = tf.parse_profile(profile_raw, profile_sha256)
    if profile["profile"] != "SEVEN_FRAME_RESEARCH":
        raise ValueError("native seven-frame profile required")
    if profile["calendar_sha256"] != tf.pin(calendar_sha256):
        raise ValueError("calendar pin mismatch")
    calendar = daily.parse_calendar(calendar_raw, profile_raw, profile_sha256)
    if calendar["declared_at_utc"] > decision:
        raise ValueError("calendar declared after decision")
    frame = next(row for row in profile["frames"] if row["timeframe"] == timeframe)
    count = frame["initial_horizon_bars"]
    phase = frame["phase_seconds"]
    intervals = []
    status = "HORIZON_AVAILABLE"
    if not calendar["coverage_start_utc"] <= decision < calendar["coverage_end_utc"]:
        status = "DECISION_OUTSIDE_DECLARED_COVERAGE"
    elif timeframe == "D1":
        # Use only complete future sessions declared at the origin.
        # Never turn gaps into candles or assume a fixed daily duration.
        intervals = [dict(s) for s in calendar["sessions"]
                     if s["start_utc"] > decision][:count]
        if len(intervals) != count:
            status = "INSUFFICIENT_DECLARED_SESSIONS"
    else:
        seconds = spec.nominal_seconds
        start = ((decision-phase)//seconds+1)*seconds+phase
        end = start + count*seconds
        if end > calendar["coverage_end_utc"] or end >= tf.MAX_TIMESTAMP:
            status = "HORIZON_OUTSIDE_DECLARED_COVERAGE"
        else:
            intervals = [{"start_utc": start+i*seconds,
                          "end_utc": start+(i+1)*seconds} for i in range(count)]
    if status != "HORIZON_AVAILABLE":
        intervals = []
    result = {
        "schema": 1, "model": NATIVE_HORIZON_MODEL, "status": status,
        "source": profile["source"], "profile_sha256": profile_sha256,
        "calendar_sha256": calendar_sha256,
        "calendar_declared_at_utc": calendar["declared_at_utc"],
        "decision_at_utc": decision, "timeframe": timeframe,
        "boundary_kind": spec.boundary_kind, "phase_seconds": phase,
        "required_bar_count": count, "intervals": intervals,
        "horizon_start_utc": intervals[0]["start_utc"] if intervals else None,
        "horizon_end_utc": intervals[-1]["end_utc"] if intervals else None,
        "calendar_authentication_verified": False,
        "calendar_completeness_verified": False,
        "historical_artifact_availability_verified": False,
        "market_coverage_verified": False, "label_available": False,
        "training_authorized": False, "new_order_authorized": False,
    }
    result["horizon_sha256"] = tf.digest(tf.encoded(result))
    return result
