"""Original synthetic evidence groups, not actual capture campaigns."""
import copy
import json
from pathlib import Path

import pytest

from scripts import agent_daily_session_calendar as cal
from scripts import agent_native_mtf_campaign_memory as memory
from scripts import agent_timeframe_registry as tf
from tests.test_agent_native_mtf_evidence import synthetic, pack


def group(e):
    raw, sha, p, c = pack(e)
    return {"profile_sha256": p, "calendar_sha256": c, "artifacts": [(raw, sha)]}


def renew(e, change=None):
    """A new explicit calendar with identical observed geometry by default."""
    e = copy.deepcopy(e)
    p, c = json.loads(e["profile_utf8"]), json.loads(e["calendar_utf8"])
    c["coverage_end_utc"] += 86400
    if change == "geometry":
        p["observation_interval_seconds"] = 1 if p["observation_interval_seconds"] != 1 else 2
    elif change == "overlap":
        c["sessions"][1]["end_utc"] -= 3600
    elif change == "source":
        p["source"]["account_binding_sha256"] = "d"*64
        c["source"] = p["source"]
    cr = tf.encoded(c)
    p["calendar_sha256"] = tf.digest(cr)
    pr = tf.encoded(p)
    e.update(profile_utf8=pr.decode(), calendar_utf8=cr.decode(),
             profile_sha256=tf.digest(pr), calendar_sha256=tf.digest(cr))
    r = e["capture"]
    r.update(profile_sha256=e["profile_sha256"], calendar_sha256=e["calendar_sha256"],
             source=p["source"])
    for item in r["frames"]:
        o = item["observation"]
        o["source"] = p["source"]
        if o["timeframe"] == "D1":
            o["calendar_sha256"] = e["calendar_sha256"]
            item["boundary"] = cal.verify_daily_boundary(cr, pr, e["profile_sha256"], o)
        else:
            item["boundary"] = tf.validate_closed_boundary(pr, e["profile_sha256"], o)
    return e


def test_renewed_calendar_deduplicates_origins_and_preserves_lineage():
    e = synthetic()
    cutoff = e["capture"]["as_of_utc"]
    a, b = group(e), group(renew(e))
    result = memory.consolidate([a, b], cutoff)
    assert result["group_count"] == result["artifact_count"] == 2
    assert len(result["rows"]) == 7
    for row in result["rows"]:
        assert row["status"] == "UNIQUE_PAYLOAD"
        assert row["available_from_retained_sweep_utc"] == cutoff
        assert len(row["variants"][0]["witnesses"]) == 2
        assert {w["calendar_sha256"] for w in row["variants"][0]["witnesses"]} == {
            a["calendar_sha256"], b["calendar_sha256"]}
        assert row["bar"]["close"] == 101.
    assert result == memory.consolidate([b, a], cutoff)
    for flag in ("campaign_continuity_verified", "calendar_completeness_verified",
                 "training_authorized", "new_order_authorized"):
        assert result[flag] is False


def test_conflicting_value_across_calendars_is_quarantined():
    e = synthetic()
    later = renew(e)
    later["capture"]["frames"][0]["bar"]["close"] = 100.5
    report = memory.consolidate([group(e), group(later)], e["capture"]["as_of_utc"])
    row = report["rows"][0]
    assert row["status"] == "QUARANTINED_CONFLICT"
    assert row["bar"] is row["end_utc"] is row["available_from_retained_sweep_utc"] is None
    assert len(row["variants"]) == 2
    assert report["frame_counts"]["M1"]["conflicted_origins"] == 1


def test_partial_group_preserved_and_duplicate_artifact_counted():
    e = synthetic()
    later = renew(e)
    r = later["capture"]
    r["frames"].pop(0)
    r["rejected"]["M1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
    r["status"] = "PARTIAL_OR_STALE_PILOT"
    a, b = group(e), group(later)
    b["artifacts"] *= 2
    report = memory.consolidate([a, b], e["capture"]["as_of_utc"])
    assert report["duplicate_artifact_count"] == 1
    assert report["frame_counts"]["M1"]["witnesses"] == 1
    assert any(x["rejected"] == r["rejected"]
               for g in report["groups"] for x in g["artifacts"])


@pytest.mark.parametrize("change", ["geometry", "source", "overlap"])
def test_incompatible_contracts_rejected(change):
    e = synthetic()
    with pytest.raises(ValueError, match="incompatible source|contradictory declared"):
        memory.consolidate([group(e), group(renew(e, change))], e["capture"]["as_of_utc"])


def test_duplicate_groups_and_future_artifacts_rejected():
    e = synthetic()
    a = group(e)
    cutoff = e["capture"]["as_of_utc"]
    with pytest.raises(ValueError, match="duplicate profile"):
        memory.consolidate([a, a], cutoff)
    with pytest.raises(ValueError, match="after ledger cutoff"):
        memory.consolidate([a], cutoff-1)


@pytest.mark.parametrize("limit,match", [
    ("MAX_GROUPS", "group inventory"), ("MAX_ARTIFACTS", "artifact count"),
    ("MAX_INPUT_BYTES", "input byte"), ("MAX_OUTPUT_BYTES", "output byte")])
def test_global_budgets(monkeypatch, limit, match):
    e = synthetic()
    monkeypatch.setattr(memory, limit, 1)
    with pytest.raises(ValueError, match=match):
        memory.consolidate([group(e), group(renew(e))], e["capture"]["as_of_utc"])


def test_exclusive_publication(tmp_path):
    e = synthetic()
    groups = [group(e), group(renew(e))]
    cutoff = e["capture"]["as_of_utc"]
    out = tmp_path/"memory.json"
    receipt = memory.publish(out, groups, cutoff)
    data = out.read_bytes()
    assert receipt["memory_sha256"] == tf.digest(data)
    assert json.loads(data) == memory.consolidate(groups, cutoff)
    with pytest.raises(FileExistsError):
        memory.publish(out, groups, cutoff)
    assert out.read_bytes() == data


def test_capability_stays_operator_only():
    from scripts import agent_capability_contracts as contracts

    config = Path(memory.__file__).resolve().parents[1]/"config"/"intelligence"
    caps = contracts.registry((config/"capabilities.json").read_bytes())
    allowed = contracts.permissions((config/"permissions.json").read_bytes(), caps)
    assert [k for k, v in caps.items() if "scripts/agent_native_mtf_campaign_memory.py"
            in v["modules"]] == ["causal_data_intelligence"]
    assert caps["causal_data_intelligence"]["mode"] == "operator_only"
    assert "causal_data_intelligence" not in allowed


def context_policy():
    return {name: spec.nominal_seconds for name, spec in tf.FRAMES.items()}


def test_context_seven_frames_rebuilds_originals_and_is_deterministic():
    e = synthetic()
    groups = [group(e), group(renew(e))]
    cutoff = e["capture"]["as_of_utc"]
    policy = context_policy()
    result = memory.project_context(groups, cutoff, policy)
    assert result["all_frames_available"] is True
    assert [row["timeframe"] for row in result["frames"]] == list(tf.FRAMES)
    assert all(row["bar"]["close"] == 101. for row in result["frames"])
    assert all(row["available_from_retained_sweep_utc"] == cutoff
               for row in result["frames"])
    assert result["memory_report_sha256"] == memory.consolidate(groups, cutoff)["report_sha256"]
    assert result == memory.project_context(list(reversed(groups)), cutoff, policy)
    for flag in ("historical_artifact_availability_verified",
                 "source_authentication_verified", "market_completeness_verified",
                 "calendar_completeness_verified", "training_authorized",
                 "acquisition_authorized", "new_order_authorized"):
        assert result[flag] is False


def test_context_conflict_never_exposes_bar():
    e = synthetic()
    changed = renew(e)
    changed["capture"]["frames"][0]["bar"]["close"] = 100.5
    result = memory.project_context([group(e), group(changed)],
                                    e["capture"]["as_of_utc"], context_policy())
    first = result["frames"][0]
    assert first["status"] == "CONFLICT"
    assert first["bar"] is first["payload_sha256"] is None
    assert not result["all_frames_available"]


def test_context_partial_latest_sweep_does_not_fall_back():
    e = synthetic()
    changed = renew(e)
    r = changed["capture"]
    r["frames"].pop(0)
    r["rejected"]["M1"] = "NATIVE_CLOSED_BAR_UNAVAILABLE"
    r["status"] = "PARTIAL_OR_STALE_PILOT"
    cutoff = e["capture"]["as_of_utc"]
    result = memory.project_context([group(e), group(changed)], cutoff, context_policy())
    first = result["frames"][0]
    assert first["status"] == "LATEST_SWEEP_REJECTED_OR_STALE"
    assert first["bar"] is None
    assert first["latest_sweep_issues"][0]["reason"] == "NATIVE_CLOSED_BAR_UNAVAILABLE"
    absent = memory.project_context([group(changed)], cutoff, context_policy())
    assert absent["frames"][0]["status"] == "MISSING"
    assert absent["frames"][0]["bar"] is None
    assert absent["frames"][0]["latest_sweep_issues"]


def test_context_freshness_recomputed_at_requested_cutoff():
    e = synthetic()
    cutoff = e["capture"]["as_of_utc"]
    groups = [group(e)]
    result = memory.project_context(groups, cutoff + 60, context_policy())
    assert result["frames"][0]["status"] == "STALE_BY_CLOSE_AGE"
    assert result["frames"][0]["close_age_seconds"] >= 60
    assert result["frames"][0]["bar"] is None
    assert result["frames"][1]["status"] == "AVAILABLE"
    assert result["latest_retained_sweep_cutoff_utc"] == cutoff


def test_context_daily_threshold_explicit_and_policy_bound():
    e = synthetic()
    cutoff = e["capture"]["as_of_utc"]
    policy = context_policy()
    groups = [group(e)]
    a = memory.project_context(groups, cutoff, policy)
    policy["D1"] = 1
    b = memory.project_context(groups, cutoff, policy)
    assert a["frames"][-1]["status"] == "AVAILABLE"
    assert b["frames"][-1]["status"] == "STALE_BY_CLOSE_AGE"
    assert b["frames"][-1]["bar"] is None
    assert a["freshness_policy_sha256"] != b["freshness_policy_sha256"]
    assert a["report_sha256"] != b["report_sha256"]


@pytest.mark.parametrize("change", ["missing", "extra", "zero", "bool", "over_budget"])
def test_context_rejects_invalid_policy(change):
    e = synthetic()
    p = context_policy()
    if change == "missing":
        del p["D1"]
    elif change == "extra":
        p["W1"] = 1
    else:
        p["M1"] = {"zero": 0, "bool": True,
                   "over_budget": memory.MAX_CLOSE_AGE_SECONDS + 1}[change]
    with pytest.raises(ValueError):
        memory.project_context([group(e)], e["capture"]["as_of_utc"], p)


def test_context_rejects_later_artifacts_and_tampered_pins():
    e = synthetic()
    cutoff = e["capture"]["as_of_utc"]
    g = group(e)
    with pytest.raises(ValueError, match="after ledger cutoff"):
        memory.project_context([g], cutoff - 1, context_policy())
    raw, sha = g["artifacts"][0]
    g["artifacts"] = [(raw + b" ", sha)]
    with pytest.raises(ValueError, match="artifact digest mismatch"):
        memory.project_context([g], cutoff, context_policy())


def native_minute_history(count=32, skip=(), flat=False):
    """Independent synthetic original sweeps, only M1 retained."""
    e = synthetic()
    initial = e["capture"]["as_of_utc"]
    artifacts = []
    for i in range(count):
        if i in skip:
            continue
        current = copy.deepcopy(e)
        r = current["capture"]
        now = initial + i * 60
        r["as_of_utc"] = now
        for key in ("clock_check_before", "clock_check_after"):
            r[key].update(raw_tick_time=now, host_utc=now,
                          corrected_tick_utc=now, corrected_tick_age_seconds=0)
        item = r["frames"][0]
        r["frames"] = [item]
        r["rejected"] = {name: "NATIVE_CLOSED_BAR_UNAVAILABLE"
                         for name in tf.FRAMES if name != "M1"}
        r["status"] = "PARTIAL_OR_STALE_PILOT"
        o = item["observation"]
        end = now // 60 * 60
        o.update(start_utc=end-60, end_utc=end, received_at_utc=now, as_of_utc=now)
        close = 100. if flat else 100. + i
        item["bar"].update(raw_start=end-60, open=close, close=close,
                           high=close if flat else close+1,
                           low=close if flat else close-1)
        item["boundary"] = tf.validate_closed_boundary(
            current["profile_utf8"].encode(), current["profile_sha256"], o)
        raw, sha, p, c = pack(current)
        artifacts.append((raw, sha))
    return [{"profile_sha256": p, "calendar_sha256": c, "artifacts": artifacts}], initial+(count-1)*60


def test_native_features_reuse_legacy_arithmetic_with_original_lineage():
    import math

    groups, cutoff = native_minute_history()
    report = memory.project_features(groups, cutoff, context_policy())
    first = report["frames"][0]
    assert first["status"] == "FULL_WINDOW"
    assert first["contiguous_bars"] == len(first["history"]) == 32
    assert first["features"]["momentum5_bps"] == pytest.approx(math.log(131/126)*10000)
    assert first["features"]["atr_bps"] > 0
    assert first["features"]["regime"] == "TREND_UP"
    assert first["features"]["signed_streak"] == 31
    assert report["momentum_alignment"]["status"] == "INCOMPLETE"
    assert all(row["status"] == "CONTEXT_UNAVAILABLE" for row in report["frames"][1:])
    assert report["context_report_sha256"] == memory.project_context(groups, cutoff, context_policy())["report_sha256"]
    for witness in first["history"]:
        assert witness["end_utc"] <= witness["available_from_retained_sweep_utc"] <= cutoff
    assert report["new_order_authorized"] is report["training_authorized"] is False
    reverse = [dict(groups[0], artifacts=list(reversed(groups[0]["artifacts"])))]
    assert report == memory.project_features(reverse, cutoff, context_policy())


def test_native_features_all_seven_frames_preserve_missing_history():
    e = synthetic()
    report = memory.project_features([group(e)], e["capture"]["as_of_utc"], context_policy())
    assert [r["timeframe"] for r in report["frames"]] == list(tf.FRAMES)
    for row in report["frames"]:
        assert row["status"] == "PARTIAL_WINDOW"
        assert row["contiguous_bars"] == 1
        assert all(v is None for v in row["features"].values())


def test_native_features_do_not_bridge_a_gap():
    groups, cutoff = native_minute_history(skip=(25,))
    first = memory.project_features(groups, cutoff, context_policy())["frames"][0]
    assert first["status"] == "PARTIAL_WINDOW"
    assert first["history_stop"] == "GAP_OR_OVERLAP"
    assert first["contiguous_bars"] == 6
    assert first["features"]["momentum5_bps"] is not None
    assert first["features"]["momentum10_bps"] is None


def test_native_features_do_not_bridge_a_conflict():
    groups, cutoff = native_minute_history()
    original = json.loads(groups[0]["artifacts"][25][0])
    original["capture"]["frames"][0]["bar"]["close"] += .5
    raw, sha, _, _ = pack(original)
    groups[0]["artifacts"].append((raw, sha))
    first = memory.project_features(groups, cutoff, context_policy())["frames"][0]
    assert first["history_stop"] == "CONFLICT"
    assert first["contiguous_bars"] == 6
    assert first["features"]["momentum10_bps"] is None


def test_native_features_flat_arithmetic_fails_closed():
    groups, cutoff = native_minute_history(flat=True)
    first = memory.project_features(groups, cutoff, context_policy())["frames"][0]
    assert first["status"] == "ARITHMETIC_UNAVAILABLE"
    assert all(v is None for v in first["features"].values())


def test_native_features_reject_future_and_respect_staleness():
    groups, cutoff = native_minute_history(count=6)
    with pytest.raises(ValueError, match="after ledger cutoff"):
        memory.project_features(groups, cutoff-1, context_policy())
    first = memory.project_features(groups, cutoff+60, context_policy())["frames"][0]
    assert first["context_status"] == "STALE_BY_CLOSE_AGE"
    assert first["status"] == "CONTEXT_UNAVAILABLE"
    assert first["history"] == []
    assert all(v is None for v in first["features"].values())


def freeze_test_origin(groups, cutoff, timeframe="M1"):
    g = groups[0]
    return memory.freeze_label_origin(groups, cutoff, context_policy(), timeframe,
                                      g["profile_sha256"], g["calendar_sha256"])


def test_frozen_origin_rebuilds_features_and_exact_range():
    groups, cutoff = native_minute_history()
    result = freeze_test_origin(groups, cutoff)
    assert result["status"] == "ORIGIN_AVAILABLE"
    assert result["levels"] == {"anchor_close": 131., "lower": 110.,
                                "upper": 131., "expansion_range": 21.}
    assert result["horizon"]["horizon_start_utc"] > cutoff
    assert result["horizon"]["horizon_end_utc"] - result["horizon"]["horizon_start_utc"] == 240
    features = memory.project_features(groups, cutoff, context_policy())
    assert result["feature_report_sha256"] == features["report_sha256"]
    assert result["feature_history"] == [
        {"timeframe": row["timeframe"], "history": row["history"]}
        for row in features["frames"]]
    assert result["origin_sha256"] == tf.digest(tf.encoded(
        {k: v for k, v in result.items() if k != "origin_sha256"}))
    assert result["label_available"] is result["training_authorized"] is False
    assert result["new_order_authorized"] is result["prospective_commitment_verified"] is False
    reverse = [dict(groups[0], artifacts=list(reversed(groups[0]["artifacts"])))]
    assert result == freeze_test_origin(reverse, cutoff)


def test_frozen_origin_uses_only_predecision_artifacts():
    groups, cutoff = native_minute_history()
    later, _ = native_minute_history(count=33)
    frozen = freeze_test_origin(groups, cutoff)
    with pytest.raises(ValueError, match="after ledger cutoff"):
        freeze_test_origin(later, cutoff)
    assert frozen == freeze_test_origin(groups, cutoff)


def test_frozen_origin_insufficient_or_discontinuous_history():
    for count, skip in ((20, ()), (32, (25,))):
        groups, cutoff = native_minute_history(count=count, skip=skip)
        result = freeze_test_origin(groups, cutoff)
        assert result["status"] == "INSUFFICIENT_ORIGIN_FEATURES"
        assert result["levels"] is None
        assert result["label_available"] is False


def test_frozen_origin_unavailable_daily_horizon():
    e = synthetic()
    groups = [group(e)]
    result = freeze_test_origin(groups, e["capture"]["as_of_utc"], "D1")
    assert result["status"] == "HORIZON_UNAVAILABLE"
    assert result["horizon"]["status"] == "INSUFFICIENT_DECLARED_SESSIONS"
    assert result["levels"] is None


def test_frozen_origin_rejects_unbound_declaration_and_bad_artifact():
    groups, cutoff = native_minute_history()
    with pytest.raises(ValueError, match="absent from origin inventory"):
        memory.freeze_label_origin(groups, cutoff, context_policy(), "M1",
                                   groups[0]["profile_sha256"], "d"*64)
    raw, pin = groups[0]["artifacts"][0]
    groups[0]["artifacts"][0] = (raw+b" ", pin)
    with pytest.raises(ValueError, match="artifact digest mismatch"):
        freeze_test_origin(groups, cutoff)


def test_frozen_origin_policy_and_timeframe_bound():
    groups, cutoff = native_minute_history()
    m1 = freeze_test_origin(groups, cutoff)
    m5 = freeze_test_origin(groups, cutoff, "M5")
    assert m5["status"] == "INSUFFICIENT_ORIGIN_FEATURES"
    assert m5["origin_sha256"] != m1["origin_sha256"]
    policy = context_policy()
    policy["M5"] *= 2
    changed = memory.freeze_label_origin(groups, cutoff, policy, "M1",
                                        groups[0]["profile_sha256"], groups[0]["calendar_sha256"])
    assert changed["levels"] == m1["levels"]
    assert changed["origin_sha256"] != m1["origin_sha256"]
