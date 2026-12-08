"""Matched economic integration; synthetic prices are not empirical performance."""
import csv
import io
from dataclasses import asdict

import pytest

from scripts import agent_integrated_economic_replay as econ
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_probabilistic_intelligence as prob
from scripts import agent_scenario_intelligence as scenario
from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, ReplayPolicy
from tests.test_agent_causal_data_intelligence import SOURCE, journal
from tests.test_agent_capture_evidence_preservation import req
from tests.test_agent_semantic_memory import NOW, archive, payload
from tests.test_agent_probabilistic_intelligence import synthetic_rows


def inputs(start, end, boundary, *, exit_price=103.5, missing_exit=False, signal_close=100.):
    scale = signal_close/100.
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(OBS_HEADER)
    for arm, side in zip(STRATEGIES, (1, -1, 0, 1), strict=True):
        writer.writerow([1, SOURCE["server"], 1, 1, SOURCE["symbol"], 15, boundary, boundary+1,
                         boundary-900, arm, side, 1, 1, "RESEARCH_CANDIDATE" if side else "NO_SIGNAL",
                         signal_close, scale, 102*scale, 98*scale, signal_close, 99*scale,
                         signal_close, 100.01*scale, boundary+1])
    quotes = ["Server,Symbol,TimeMsc,Bid,Ask",
              f'{SOURCE["server"]},{SOURCE["symbol"]},{(boundary+2)*1000},{signal_close},{100.01*scale}']
    if not missing_exit:
        quotes.append(f'{SOURCE["server"]},{SOURCE["symbol"]},{(boundary+3)*1000},{exit_price*scale},{(exit_price+.01)*scale}')
    result = {"observations": out.getvalue().encode(), "ticks": ("\n".join(quotes)+"\n").encode(),
              "policy": preserve.encoded(asdict(ReplayPolicy(start, end, 2, 3, 60, 5, 60, 6, 1, 2, 0)))}
    result["provenance"] = preserve.encoded({
        "schema": 1, "source_type": "synthetic", "server": SOURCE["server"], "clock_id": "TEST",
        "git_sha": "a"*40, "preset_sha256": "b"*64,
        "observation_sha256": preserve.digest(result["observations"]),
        "tick_sha256": preserve.digest(result["ticks"]), "policy_sha256": preserve.digest(result["policy"])})
    return result


def request(items, start, end, data, **overrides):
    obj = {"schema": 1, "source": SOURCE, "training_cutoff_utc": start-prob.EMBARGO,
           "evaluation_start_utc": start, "evaluation_end_utc": end, "clock_id": "TEST",
           "preservation_manifest_sha256": sorted(pin for _, pin in items),
           "replay_sha256": {k: preserve.digest(v) for k, v in data.items()}}
    obj.update(overrides)
    return obj


def run(items, obj, data):
    raw = preserve.encoded(obj)
    return econ.build([p for p, _ in items], raw, preserve.digest(raw), data)


def origin(start):
    boundary = (start//900+1)*900
    return {"row_id": "a"*64, "decision_at_utc": start, "horizon_start_utc": boundary,
            "horizon_end_utc": boundary+3600, "origin_contract_sha256": "b"*64,
            "features": {"momentum_direction": "UP", "timeframe_alignment": "ALIGNED_UP"}}


def references(feature, close=100.):
    end = feature["horizon_start_utc"]
    return {end-900: {"start_utc": end-900, "end_utc": end,
                     "first_archived_at_utc": end+4500,
                     "event_hash": "c"*64, "values": {"close": close}}}


def test_frozen_hypotheses_and_real_quote_replay():
    # Actual probability fit, not a hand-written probability response.
    rows = synthetic_rows(200)
    fitted = prob.fit(rows)
    assert fitted["status"] == "FROZEN_RESEARCH_MODEL"
    start = NOW+prob.EMBARGO
    end = start+7200
    f = origin(start)
    cohort = {"features": [f]}
    frozen = econ.freeze_opportunities(cohort, fitted, start, end)
    data = inputs(start, end, f["horizon_start_utc"])
    plan = request([], start, end, data)
    _, policy, groups, ticks, _ = econ.replay_inputs(plan, data)
    ledger = econ.evaluate(frozen, groups, ticks, policy, 0, references(f))
    row = ledger[0]
    assert row["net_r"]["FIXED_LONG"] > 0
    assert row["net_r"]["FIXED_SHORT"] < 0
    assert row["net_r"]["ABSTENTION_BASELINE"] == 0.
    assert row["net_r"][STRATEGIES[0]] == row["net_r"]["FIXED_LONG"]
    assert row["net_r"][STRATEGIES[1]] == row["net_r"]["FIXED_SHORT"]
    assert row["net_r"][STRATEGIES[2]] == 0.
    # The quote path changes returns but not the origin-only hypothesis ledger.
    changed = inputs(start, end, f["horizon_start_utc"], exit_price=96.5)
    _, policy, groups, ticks, _ = econ.replay_inputs(request([], start, end, changed), changed)
    other = econ.evaluate(frozen, groups, ticks, policy, 0, references(f))
    assert other[0]["net_r"]["FIXED_LONG"] < 0
    assert other[0]["net_r"]["FIXED_SHORT"] > 0
    assert econ.freeze_opportunities(cohort, fitted, start, end) == frozen
    assert other[0]["directions"] == row["directions"]


def test_unknown_quote_path_not_zero_and_no_common_metrics():
    start, end = NOW+prob.EMBARGO, NOW+prob.EMBARGO+7200
    f = origin(start)
    frozen = econ.freeze_opportunities({"features": [f]}, prob.fit(synthetic_rows(200)), start, end)
    data = inputs(start, end, f["horizon_start_utc"], missing_exit=True)
    _, policy, groups, ticks, _ = econ.replay_inputs(request([], start, end, data), data)
    ledger = econ.evaluate(frozen, groups, ticks, policy, 0, references(f))
    assert ledger[0]["net_r"]["FIXED_LONG"] is None
    assert ledger[0]["net_r"]["ABSTENTION_BASELINE"] == 0.
    result = econ.summarize(ledger, {"labels": [], "features": [], "cutoff_utc": end})
    assert result["common_complete"] == 0
    assert result["descriptive_metrics"]["CONDITIONAL"]["mean_net_r"] is None
    assert "LOW_COMMON_REPLAY_COVERAGE" in result["review_flags"]
    assert econ.evaluate(frozen, {}, ticks, policy, 0, references(f))[0]["statuses"]["FIXED_LONG"] == "MISSING_SHADOW_BOUNDARY"


def test_preserved_insufficient_training_blocks_replay(tmp_path):
    j = journal(tmp_path, "train")
    archive(j, "a", payload(NOW))
    start, end = NOW+prob.EMBARGO, NOW+prob.EMBARGO+7200
    archive(j, "b", payload(start))
    dest = tmp_path/"retained"
    _, pin = preserve.create(j.path, dest, req(SOURCE), start+1)
    items = [(dest, pin)]
    data = inputs(start, end, origin(start)["horizon_start_utc"])
    obj = request(items, start, end, data)
    result = run(items, obj, data)
    assert result["ledger"] is None and result["comparison"] is None
    assert "INSUFFICIENT_FROZEN_TRAINING" in result["review_flags"]
    assert result["shadow_action"] == "NO_TRADE"
    assert result["actual_account_pnl"] is None
    assert not result["new_order_authorized"] and not result["profitability_verified"]
    assert result["report_sha256"] == scenario.sha({k: v for k, v in result.items() if k != "report_sha256"})
    with pytest.raises(ValueError, match="retained replay digest"):
        run(items, obj, dict(data, ticks=data["ticks"]+b"\n"))
    with pytest.raises(ValueError, match="embargo"):
        run(items, dict(obj, training_cutoff_utc=NOW+1), data)
    with pytest.raises(ValueError, match="clock mismatch"):
        run(items, dict(obj, clock_id="WRONG"), data)


def test_exact_window_and_work_budget(monkeypatch):
    start, end = NOW+prob.EMBARGO, NOW+prob.EMBARGO+7200
    f = origin(start)
    data = inputs(start, end, f["horizon_start_utc"])
    obj = request([], start, end, data)
    with pytest.raises(ValueError, match="exactly match"):
        econ.replay_inputs(dict(obj, evaluation_end_utc=end+1), data)
    _, policy, groups, ticks, _ = econ.replay_inputs(obj, data)
    frozen = econ.freeze_opportunities({"features": [f]}, prob.fit(synthetic_rows(200)), start, end)
    monkeypatch.setattr(econ, "MAX_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        econ.evaluate(frozen, groups, ticks, policy, 0, references(f))


def test_full_preserved_evidence_to_matched_economics(tmp_path):
    from tests.test_agent_integrated_decision_engine import sufficient_evidence, run as single_decision

    items, original = sufficient_evidence(tmp_path)
    start = original["decision_at_utc"]
    end = start+7200
    boundary = origin(start)["horizon_start_utc"]
    close = next(bar["close"] for bar in payload(start+4500)["perception"]["series"][0]["bars"]
                 if bar["start"] == boundary-900)
    data = inputs(start, end, boundary, signal_close=close)
    obj = request(items, start, end, data, training_cutoff_utc=original["training_cutoff_utc"])
    result = run(items, obj, data)
    # Reproduce the identical model and exact hypothesis from the integrated
    # single-origin decision API, not a test double or imported model report.
    single = single_decision([p for p, _ in items], original)
    assert result["frozen_model_sha256"] == single["frozen_model_sha256"]
    assert result["frozen_hypotheses"][0]["row_id"] == original["origin_event_sha256"]
    assert result["frozen_hypotheses"][0]["directions"]["CONDITIONAL"] == -1
    assert single["research_hypothesis"] == "SHORT"
    assert result["comparison"]["common_complete"] == 1
    assert result["ledger"][0]["reference_price"]["preserved_close"] == close
    assert result["reference_snapshot_sha256"]
    assert result["comparison"]["descriptive_metrics"]["CONDITIONAL"]["mean_net_r"] < 0
    assert result["comparison"]["descriptive_metrics"]["FIXED_LONG"]["mean_net_r"] > 0
    assert result["comparison"]["descriptive_metrics"]["ABSTENTION_BASELINE"]["mean_net_r"] == 0
    assert "INSUFFICIENT_MATCHED_HOLDOUT_SAMPLE" in result["review_flags"]
    assert result["status"] == "RESEARCH_REVIEW_REQUIRED"
    assert result["shadow_action"] == "NO_TRADE" and not result["new_order_authorized"]


@pytest.mark.parametrize("kind,status", [
    ("missing", "REFERENCE_PRICE_NOT_OBSERVED"),
    ("mismatch", "REFERENCE_PRICE_MISMATCH"),
    ("wrong_end", "REFERENCE_PRICE_MISMATCH"),
])
def test_reference_price_failure_keeps_origin_and_unknown_returns(kind, status):
    start, end = NOW+prob.EMBARGO, NOW+prob.EMBARGO+7200
    f = origin(start)
    frozen = econ.freeze_opportunities({"features": [f]}, prob.fit(synthetic_rows(200)), start, end)
    data = inputs(start, end, f["horizon_start_utc"])
    _, policy, groups, ticks, _ = econ.replay_inputs(request([], start, end, data), data)
    index = references(f, close=101. if kind == "mismatch" else 100.)
    if kind == "missing":
        index = {}
    elif kind == "wrong_end":
        index[f["horizon_start_utc"]-900]["end_utc"] += 900
    row = econ.evaluate(frozen, groups, ticks, policy, 0, index)[0]
    assert row["row_id"] == f["row_id"]
    assert row["statuses"] == dict.fromkeys(econ.ARMS, status)
    assert row["net_r"] == dict.fromkeys(econ.ARMS)
    assert row["outcomes"] == {}
    assert row["directions"]["CONDITIONAL"] == frozen[0]["directions"]["CONDITIONAL"]
    assert (row["reference_price"] is None) == (kind == "missing")


def test_reference_snapshot_rejects_conflicts_and_wrong_source():
    snapshot = {"source": SOURCE, "status": "REVIEW_REQUIRED", "observed_closed_bars": []}
    with pytest.raises(ValueError, match="source or conflict"):
        econ.signal_index(snapshot, SOURCE)
    snapshot["status"] = "CAUSAL_BAR_SNAPSHOT_AVAILABLE"
    with pytest.raises(ValueError, match="source or conflict"):
        econ.signal_index(snapshot, dict(SOURCE, symbol="GOLD"))


def test_boundary_inventory_retains_missing_and_unused_groups():
    from dataclasses import replace

    start = NOW+prob.EMBARGO
    end = start+14400
    first = origin(start)
    second = dict(origin(start+7200), row_id="b"*64)
    frozen = econ.freeze_opportunities({"features": [first, second]},
                                        prob.fit(synthetic_rows(200)), start, end)
    boundary = first["horizon_start_utc"]
    data = inputs(start, end, boundary)
    _, policy, groups, ticks, _ = econ.replay_inputs(request([], start, end, data), data)
    other = boundary+900
    groups[other] = {arm: replace(obs, decision=other, observed=other+1,
                                  signal=other-900, quote_time=other+1)
                     for arm, obs in groups[boundary].items()}
    result = econ.boundary_inventory(frozen, groups, 0)
    assert (result["eligible_origins"], result["retained_replay_groups"]) == (2, 2)
    assert (result["matched_groups"], result["missing_groups"], result["unused_groups"]) == (1, 1, 1)
    assert result["match_fraction"] == .5
    assert result["matched"][0]["origin_event_sha256"] == first["row_id"]
    assert result["missing"][0]["origin_event_sha256"] == second["row_id"]
    assert result["unused"][0]["boundary_utc"] == other
    assert not result["new_order_authorized"] and not result["economic_parity_verified"]
    assert result == econ.boundary_inventory(frozen, dict(reversed(list(groups.items()))), 0)
    assert result["report_sha256"] == scenario.sha({k: v for k, v in result.items()
                                                    if k != "report_sha256"})
    ledger = econ.evaluate(frozen, groups, ticks, policy, 0, references(first))
    assert len(ledger) == 2
    assert ledger[1]["net_r"] == dict.fromkeys(econ.ARMS)
    assert ledger[1]["statuses"] == dict.fromkeys(econ.ARMS, "MISSING_SHADOW_BOUNDARY")
    with pytest.raises(ValueError, match="share a replay boundary"):
        econ.boundary_inventory([frozen[0], dict(frozen[0], row_id="c"*64)], groups, 0)


def test_boundary_inventory_normalizes_clock_offset_and_empty_denominator():
    start = NOW+prob.EMBARGO
    f = origin(start)
    frozen = econ.freeze_opportunities({"features": [f]}, prob.fit(synthetic_rows(200)),
                                        start, start+7200)
    offset = 3600
    data = inputs(start+offset, start+7200+offset, f["horizon_start_utc"]+offset)
    obj = request([], start, start+7200, data, source=dict(SOURCE, offset_seconds=offset))
    _, _, groups, _, _ = econ.replay_inputs(obj, data)
    result = econ.boundary_inventory(frozen, groups, offset)
    assert result["matched"][0]["boundary_utc"] == f["horizon_start_utc"]
    empty = econ.boundary_inventory([], groups, offset)
    assert empty["match_fraction"] is None and empty["unused_groups"] == 1
    assert empty["eligible_origins"] == 0


def test_opt_in_inventory_is_null_when_original_training_is_blocked(tmp_path):
    j = journal(tmp_path, "inventory")
    archive(j, "a", payload(NOW))
    start, end = NOW+prob.EMBARGO, NOW+prob.EMBARGO+7200
    archive(j, "b", payload(start))
    dest = tmp_path/"retained-inventory"
    _, pin = preserve.create(j.path, dest, req(SOURCE), start+1)
    data = inputs(start, end, origin(start)["horizon_start_utc"])
    raw = preserve.encoded(request([(dest, pin)], start, end, data))
    legacy = econ.build([dest], raw, preserve.digest(raw), data)
    result = econ.build([dest], raw, preserve.digest(raw), data, include_boundary_inventory=True)
    assert "boundary_inventory" not in legacy
    assert result["boundary_inventory"] is None
    assert result["ledger"] is None and result["comparison"] is None
    assert {k: v for k, v in result.items() if k not in ("boundary_inventory", "report_sha256")} == {
        k: v for k, v in legacy.items() if k != "report_sha256"}
