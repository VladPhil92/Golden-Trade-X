"""Bounded offline memory across retained native profile/calendar groups.

Rebuild from original pinned bytes; no live collection or training.
"""
from __future__ import annotations

import json

from scripts import agent_native_mtf_causal_normalization as norm
from scripts import agent_native_mtf_ledger as ledger
from scripts import agent_report_publication as publication
from scripts import agent_timeframe_registry as tf

MODEL = "GTX_NATIVE_MTF_CAMPAIGN_MEMORY_V1"
MAX_GROUPS = 32
MAX_ARTIFACTS = ledger.MAX_ARTIFACTS
MAX_INPUT_BYTES = ledger.MAX_INPUT_BYTES
MAX_OUTPUT_BYTES = ledger.MAX_OUTPUT_BYTES


def consolidate(groups, as_of_utc):
    """One source, fixed offset and profile geometry; calendar revisions explicit.

    Groups identify retained profile/calendar pairs, not proof of independent
    campaigns or a complete schedule. No earlier snapshot is reconstructed
    from later evidence. All bounds apply across the entire input.
    """
    cutoff = tf.integer(as_of_utc, 1, tf.MAX_TIMESTAMP-1)
    if type(groups) is not list or not 1 <= len(groups) <= MAX_GROUPS:
        raise ValueError("memory group inventory outside budget")
    pairs, sessions = set(), set()
    total_count = total_bytes = 0
    for group in groups:
        tf.exact(group, ("profile_sha256", "calendar_sha256", "artifacts"))
        pair = (tf.pin(group["profile_sha256"]), tf.pin(group["calendar_sha256"]))
        if pair in pairs:
            raise ValueError("duplicate profile/calendar group")
        pairs.add(pair)
        entries = group["artifacts"]
        if type(entries) is not list or not entries:
            raise ValueError("nonempty original artifact inventory required")
        total_count += len(entries)
        if total_count > MAX_ARTIFACTS:
            raise ValueError("memory artifact count exceeded")
        for entry in entries:
            if type(entry) not in (tuple, list) or len(entry) != 2 or type(entry[0]) is not bytes:
                raise ValueError("original artifact bytes required")
            total_bytes += len(entry[0])
            if total_bytes > MAX_INPUT_BYTES:
                raise ValueError("memory input byte budget exceeded")

    geometry = offset = None
    retained, origins = [], {}
    for group in sorted(groups, key=lambda g: (g["profile_sha256"], g["calendar_sha256"])):
        p, c = group["profile_sha256"], group["calendar_sha256"]
        entries = group["artifacts"]
        report = norm.normalize(entries, p, c, cutoff)
        # The normalizer replays every distinct original with these pins.
        envelope = json.loads(entries[0][0])
        profile = json.loads(envelope["profile_utf8"])
        calendar = json.loads(envelope["calendar_utf8"])
        if calendar["declared_at_utc"] > cutoff:
            raise ValueError("calendar declaration after memory cutoff")
        contract = {k: v for k, v in profile.items() if k != "calendar_sha256"}
        if geometry is None:
            geometry, offset = contract, report["server_offset_seconds"]
        elif tf.encoded(geometry) != tf.encoded(contract) or offset != report["server_offset_seconds"]:
            raise ValueError("incompatible source, geometry, cadence or fixed offset")
        sessions.update((s["start_utc"], s["end_utc"]) for s in calendar["sessions"])
        retained.append({
            "profile_sha256": p, "calendar_sha256": c,
            "calendar_declared_at_utc": calendar["declared_at_utc"],
            "coverage_start_utc": calendar["coverage_start_utc"],
            "coverage_end_utc": calendar["coverage_end_utc"],
            "normalization_report_sha256": report["report_sha256"],
            "ledger_report_sha256": report["ledger_report_sha256"],
            "artifact_count": report["artifact_count"],
            "duplicate_artifact_count": report["duplicate_artifact_count"],
            "frame_counts": report["frame_counts"], "artifacts": report["artifacts"],
        })
        for row in report["rows"]:
            key = row["origin_sha256"]
            target = origins.setdefault(key, {
                "origin_sha256": key, "timeframe": row["timeframe"],
                "start_utc": row["start_utc"], "variants": {}})
            if (target["timeframe"], target["start_utc"]) != (row["timeframe"], row["start_utc"]):
                raise ValueError("inconsistent origin identity")
            for variant in row["variants"]:
                payload = variant["payload_sha256"]
                merged = target["variants"].setdefault(payload, {
                    "payload_sha256": payload, "end_utc": variant["end_utc"],
                    "bar": None, "witnesses": []})
                if merged["end_utc"] != variant["end_utc"]:
                    raise ValueError("inconsistent payload boundary")
                if row["status"] == "UNIQUE_PAYLOAD":
                    merged["bar"] = row["bar"]
                merged["witnesses"].extend(
                    dict(w, profile_sha256=p, calendar_sha256=c)
                    for w in variant["witnesses"])

    # Only explicit contradictory intervals fail. An omitted interval is
    # not evidence of closure, and new declarations need not cover old dates.
    previous_end = 0
    for start, end in sorted(sessions):
        if start < previous_end:
            raise ValueError("contradictory declared daily session intervals")
        previous_end = end

    rows = []
    for target in origins.values():
        variants = []
        unique = len(target["variants"]) == 1
        bar = end = available = None
        for item in sorted(target["variants"].values(), key=lambda v: v["payload_sha256"]):
            witnesses = sorted(item["witnesses"], key=lambda w: (
                w["received_at_utc"], w["capture_as_of_utc"], w["artifact_sha256"]))
            earliest = min(w["capture_as_of_utc"] for w in witnesses)
            variants.append({
                "payload_sha256": item["payload_sha256"], "end_utc": item["end_utc"],
                "earliest_claimed_receipt_utc": witnesses[0]["received_at_utc"],
                "earliest_retained_sweep_cutoff_utc": earliest, "witnesses": witnesses})
            if unique:
                bar, end, available = item["bar"], item["end_utc"], earliest
                if bar is None or not target["start_utc"] < end <= available <= cutoff:
                    raise ValueError("invalid memory availability")
        rows.append({
            "origin_sha256": target["origin_sha256"], "timeframe": target["timeframe"],
            "start_utc": target["start_utc"], "end_utc": end, "bar": bar,
            "available_from_retained_sweep_utc": available,
            "status": "UNIQUE_PAYLOAD" if unique else "QUARANTINED_CONFLICT",
            "variants": variants})
    order = {name: i for i, name in enumerate(tf.FRAMES)}
    rows.sort(key=lambda r: (order[r["timeframe"]], r["start_utc"], r["origin_sha256"]))
    counts = {}
    for name in tf.FRAMES:
        selected = [r for r in rows if r["timeframe"] == name]
        counts[name] = {
            "unique_origins": len(selected),
            "conflicted_origins": sum(r["status"] == "QUARANTINED_CONFLICT" for r in selected),
            "witnesses": sum(len(v["witnesses"]) for r in selected for v in r["variants"])}
    result = {
        "schema": 1, "model": MODEL, "as_of_utc": cutoff,
        "source": geometry["source"], "profile_geometry_sha256": tf.digest(tf.encoded(geometry)),
        "server_offset_seconds": offset, "group_count": len(retained),
        "artifact_count": sum(g["artifact_count"] for g in retained),
        "duplicate_artifact_count": sum(g["duplicate_artifact_count"] for g in retained),
        "groups": retained, "frame_counts": counts, "rows": rows,
        "calendar_completeness_verified": False, "campaign_continuity_verified": False,
        "source_authentication_verified": False, "historical_artifact_availability_verified": False,
        "market_completeness_verified": False, "training_authorized": False,
        "acquisition_authorized": False, "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("memory output byte budget exceeded")
    return result


def publish(output, groups, as_of_utc):
    """Publish a new immutable-by-convention report; never replace a path."""
    destination = publication.output_path(output, ())
    report = consolidate(groups, as_of_utc)
    raw = tf.encoded(report)
    publication.publish_bytes(destination, raw, MAX_OUTPUT_BYTES)
    return {"memory_sha256": tf.digest(raw), "memory_bytes": len(raw),
            "report_sha256": report["report_sha256"], "new_order_authorized": False}


CONTEXT_MODEL = "GTX_NATIVE_MTF_CAUSAL_CONTEXT_V1"
MAX_CLOSE_AGE_SECONDS = 31 * 86400


def project_context(groups, as_of_utc, max_close_age_seconds):
    """Project one cutoff-bound context from original pinned observations.

    Explicit, caller-supplied close-age thresholds are research policy, not
    broker-session assertions. Never accept a derived later memory snapshot
    or silently fall back to an older bar after a rejected/conflicting sweep.
    """
    policy = _close_age_policy(max_close_age_seconds)
    return _project_context(consolidate(groups, as_of_utc), policy)


def _close_age_policy(max_close_age_seconds):
    tf.exact(max_close_age_seconds, tf.FRAMES)
    return {name: tf.integer(max_close_age_seconds[name], 1,
                             MAX_CLOSE_AGE_SECONDS) for name in tf.FRAMES}


def _project_context(report, policy):
    """Internal projection of a freshly rebuilt memory, never a public input."""
    as_of_utc = report["as_of_utc"]
    latest_cutoff = max(a["capture_as_of_utc"] for g in report["groups"]
                        for a in g["artifacts"])
    latest = sorted(
        (dict(a, profile_sha256=g["profile_sha256"],
              calendar_sha256=g["calendar_sha256"])
         for g in report["groups"] for a in g["artifacts"]
         if a["capture_as_of_utc"] == latest_cutoff),
        key=lambda a: (a["profile_sha256"], a["calendar_sha256"],
                       a["artifact_sha256"]))
    rows = []
    for name in tf.FRAMES:
        candidates = [r for r in report["rows"] if r["timeframe"] == name]
        newest = max(candidates, key=lambda r: r["start_utc"], default=None)
        issues = []
        for a in latest:
            if name in a["rejected"]:
                issues.append({"artifact_sha256": a["artifact_sha256"],
                               "reason": a["rejected"][name]})
            elif name in a["stale_or_unknown_frames"]:
                issues.append({"artifact_sha256": a["artifact_sha256"],
                               "reason": "SWEEP_STALE_OR_UNKNOWN"})
        item = {
            "timeframe": name, "status": "MISSING", "origin_sha256": None,
            "payload_sha256": None, "start_utc": None, "end_utc": None,
            "available_from_retained_sweep_utc": None, "close_age_seconds": None,
            "bar": None, "latest_sweep_issues": issues,
            "candidate_origin_count": len(candidates),
        }
        if newest is not None:
            item.update(origin_sha256=newest["origin_sha256"],
                        start_utc=newest["start_utc"])
            if newest["status"] == "QUARANTINED_CONFLICT":
                item["status"] = "CONFLICT"
            else:
                variant = newest["variants"][0]
                end = newest["end_utc"]
                available = newest["available_from_retained_sweep_utc"]
                age = as_of_utc - end
                item.update(payload_sha256=variant["payload_sha256"],
                            end_utc=end,
                            available_from_retained_sweep_utc=available,
                            close_age_seconds=age)
                witness_keys = {
                    (w["profile_sha256"], w["calendar_sha256"], w["artifact_sha256"])
                    for w in variant["witnesses"]
                    if w["capture_as_of_utc"] == latest_cutoff and w["fresh"] is True
                }
                latest_keys = {(a["profile_sha256"], a["calendar_sha256"],
                                a["artifact_sha256"]) for a in latest}
                if issues:
                    item["status"] = "LATEST_SWEEP_REJECTED_OR_STALE"
                elif not latest_keys <= witness_keys:
                    item["status"] = "NOT_CONFIRMED_BY_LATEST_SWEEP"
                elif age >= policy[name]:
                    item["status"] = "STALE_BY_CLOSE_AGE"
                else:
                    item.update(status="AVAILABLE", bar=newest["bar"])
        rows.append(item)
    result = {
        "schema": 1, "model": CONTEXT_MODEL, "as_of_utc": as_of_utc,
        "source": report["source"],
        "memory_report_sha256": report["report_sha256"],
        "profile_geometry_sha256": report["profile_geometry_sha256"],
        "latest_retained_sweep_cutoff_utc": latest_cutoff,
        "max_close_age_seconds": policy,
        "freshness_policy_sha256": tf.digest(tf.encoded(policy)),
        "frames": rows,
        "all_frames_available": all(r["status"] == "AVAILABLE" for r in rows),
        "historical_artifact_availability_verified": False,
        "source_authentication_verified": False,
        "market_completeness_verified": False,
        "calendar_completeness_verified": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("context output byte budget exceeded")
    return result


FEATURE_MODEL = "GTX_NATIVE_MTF_FEATURES_V1"
FEATURE_WINDOW = 32
FEATURE_CATEGORIES = ("regime", "breakout", "regime_changed")


def project_features(groups, as_of_utc, max_close_age_seconds):
    """Offline descriptive features from original retained observations.

    Reuse 10.4 arithmetic on a bounded, contiguous native history. No labels,
    model fitting, filling gaps, or promotion. D1 session gaps are not bridged.
    """
    policy = _close_age_policy(max_close_age_seconds)
    return _project_features(consolidate(groups, as_of_utc), policy)


def _project_features(report, policy):
    """Internal feature projection of freshly verified original evidence."""
    import math

    from scripts import agent_advanced_feature_engineering as advanced
    from scripts import agent_dynamic_world as dynamic
    from scripts.agent_perception import Bar, describe, num

    as_of_utc = report["as_of_utc"]
    context = _project_context(report, policy)
    keys = (*advanced.FRAME_NUMERIC, *FEATURE_CATEGORIES)
    result_rows, alignment = [], {}
    for current in context["frames"]:
        name = current["timeframe"]
        item = {
            "timeframe": name, "context_status": current["status"],
            "status": "CONTEXT_UNAVAILABLE", "history_stop": None,
            "history": [], "contiguous_bars": 0,
            "features": dict.fromkeys(keys), "quality": None,
        }
        if current["status"] == "AVAILABLE":
            rows = [r for r in report["rows"] if r["timeframe"] == name]
            tail = []
            stop = "RETAINED_HISTORY_EXHAUSTED"
            for row in reversed(rows):
                if len(tail) == FEATURE_WINDOW:
                    stop = "WINDOW_LIMIT"
                    break
                if row["status"] != "UNIQUE_PAYLOAD":
                    stop = "CONFLICT"
                    break
                if tail and row["end_utc"] != tail[-1]["start_utc"]:
                    stop = "GAP_OR_OVERLAP"
                    break
                if not row["start_utc"] < row["end_utc"] <= row["available_from_retained_sweep_utc"] <= as_of_utc:
                    raise ValueError("invalid retained feature chronology")
                tail.append(row)
            if not tail or tail[0]["origin_sha256"] != current["origin_sha256"]:
                raise ValueError("feature context binding mismatch")
            tail.reverse()
            item.update(history_stop=stop, contiguous_bars=len(tail),
                        history=[{"origin_sha256": r["origin_sha256"],
                                  "payload_sha256": r["variants"][0]["payload_sha256"],
                                  "available_from_retained_sweep_utc": r["available_from_retained_sweep_utc"],
                                  "start_utc": r["start_utc"], "end_utc": r["end_utc"]}
                                 for r in tail])
            try:
                bars = []
                for row in tail:
                    b = row["bar"]
                    # Match the stricter numerical domain of the legacy model.
                    o, h, low, close = (num(b[k]) for k in ("open", "high", "low", "close"))
                    if low < 1e-12 or b["tick_volume"] > 10**15:
                        raise ValueError("native bar outside feature arithmetic domain")
                    bars.append(Bar(row["start_utc"], row["end_utc"],
                                    row["available_from_retained_sweep_utc"],
                                    o, h, low, close, b["tick_volume"]))
                baseline = describe(bars[-31:]) if len(bars) >= 31 else {"regime": None}
                detail, values = advanced.frame_values(bars, baseline, as_of_utc)
                if set(values) != set(keys):
                    raise ValueError("unexpected native feature schema")
                for key in advanced.FRAME_NUMERIC:
                    if values[key] is not None:
                        if type(values[key]) not in (int, float) or not math.isfinite(values[key]):
                            raise ValueError("nonfinite native feature")
                for key, categories in (("regime", advanced.REGIMES),
                                        ("breakout", ("UP", "DOWN", "NONE")),
                                        ("regime_changed", ("YES", "NO"))):
                    if values[key] is not None and values[key] not in categories:
                        raise ValueError("unknown native feature category")
            except (ValueError, OverflowError, ZeroDivisionError):
                item["status"] = "ARITHMETIC_UNAVAILABLE"
            else:
                item.update(features=values, quality=detail["quality"],
                            status="FULL_WINDOW" if len(bars) == FEATURE_WINDOW
                            else "PARTIAL_WINDOW")
        alignment[name] = {"momentum_log_bps": {"10": item["features"]["momentum10_bps"]}}
        result_rows.append(item)
    result = {
        "schema": 1, "model": FEATURE_MODEL, "as_of_utc": as_of_utc,
        "source": report["source"], "memory_report_sha256": report["report_sha256"],
        "context_report_sha256": context["report_sha256"],
        "freshness_policy_sha256": context["freshness_policy_sha256"],
        "window_limit": FEATURE_WINDOW, "numeric_features": list(advanced.FRAME_NUMERIC),
        "categorical_features": list(FEATURE_CATEGORIES), "frames": result_rows,
        "momentum_alignment": dynamic.aligned_momentum(alignment),
        "historical_artifact_availability_verified": False,
        "source_authentication_verified": False, "market_completeness_verified": False,
        "calendar_completeness_verified": False, "labels_available": False,
        "training_authorized": False, "acquisition_authorized": False,
        "new_order_authorized": False, "profitability_verified": False,
    }
    result["report_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("feature output byte budget exceeded")
    return result


ORIGIN_MODEL = "GTX_NATIVE_FROZEN_LABEL_ORIGIN_V1"


def freeze_label_origin(groups, decision_at_utc, max_close_age_seconds,
                        timeframe, profile_sha256, calendar_sha256):
    """Rebuild a research origin from pinned pre-decision artifacts only.

    No outcome inventory is accepted. The selected calendar must occur in
    the verified origin inventory; its declared future sessions are not
    evidence of market activity or independently attested publication.
    """
    from scripts import agent_scenario_intelligence as scenario

    tf.frame(timeframe)
    tf.pin(profile_sha256)
    tf.pin(calendar_sha256)
    policy = _close_age_policy(max_close_age_seconds)
    report = consolidate(groups, decision_at_utc)
    pair = (profile_sha256, calendar_sha256)
    matching = next((g for g in groups
                     if (g["profile_sha256"], g["calendar_sha256"]) == pair), None)
    if matching is None:
        raise ValueError("horizon profile/calendar absent from origin inventory")
    envelope = json.loads(matching["artifacts"][0][0])
    horizon = scenario.plan_native_horizon(
        envelope["profile_utf8"].encode("utf-8"), profile_sha256,
        envelope["calendar_utf8"].encode("utf-8"), calendar_sha256,
        timeframe, decision_at_utc)
    features = _project_features(report, policy)
    selected = next(r for r in features["frames"] if r["timeframe"] == timeframe)
    levels = None
    status = "ORIGIN_AVAILABLE"
    if horizon["status"] != "HORIZON_AVAILABLE":
        status = "HORIZON_UNAVAILABLE"
    elif (selected["status"] not in ("FULL_WINDOW", "PARTIAL_WINDOW")
          or selected["contiguous_bars"] < 21
          or selected["features"]["momentum10_bps"] is None
          or selected["features"]["breakout"] is None):
        status = "INSUFFICIENT_ORIGIN_FEATURES"
    else:
        by_origin = {r["origin_sha256"]: r for r in report["rows"]}
        bars = []
        for witness in selected["history"][-21:]:
            row = by_origin[witness["origin_sha256"]]
            if (row["status"] != "UNIQUE_PAYLOAD"
                    or row["variants"][0]["payload_sha256"] != witness["payload_sha256"]):
                raise ValueError("origin range witness mismatch")
            bars.append(row["bar"])
        close = scenario.number(bars[-1]["close"])
        lower = min(close, min(scenario.number(b["low"]) for b in bars[:-1]))
        upper = max(close, max(scenario.number(b["high"]) for b in bars[:-1]))
        if upper <= lower:
            status = "DEGENERATE_RANGE"
        else:
            levels = {"anchor_close": close, "lower": lower, "upper": upper,
                      "expansion_range": upper-lower}
    result = {
        "schema": 1, "model": ORIGIN_MODEL, "status": status,
        "decision_at_utc": decision_at_utc, "timeframe": timeframe,
        "source": report["source"],
        "profile_geometry_sha256": report["profile_geometry_sha256"],
        "server_offset_seconds": report["server_offset_seconds"],
        "memory_report_sha256": report["report_sha256"],
        "feature_report_sha256": features["report_sha256"],
        "freshness_policy_sha256": features["freshness_policy_sha256"],
        "max_close_age_seconds": policy,
        "horizon": horizon, "levels": levels,
        "selected_feature_status": selected["status"],
        "feature_history": [{"timeframe": r["timeframe"],
                             "history": r["history"]} for r in features["frames"]],
        "origin_groups": [
            {"profile_sha256": g["profile_sha256"],
             "calendar_sha256": g["calendar_sha256"],
             "artifact_sha256": [a["artifact_sha256"] for a in g["artifacts"]]}
            for g in report["groups"]],
        "historical_artifact_availability_verified": False,
        "source_authentication_verified": False,
        "prospective_commitment_verified": False,
        "label_available": False, "training_authorized": False,
        "new_order_authorized": False,
    }
    result["origin_sha256"] = tf.digest(tf.encoded(result))
    if len(tf.encoded(result)) > MAX_OUTPUT_BYTES:
        raise ValueError("origin output byte budget exceeded")
    return result
