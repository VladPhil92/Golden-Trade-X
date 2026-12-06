"""Causal dynamic-world feature and static workflow regression tests."""
import copy
import math

import pytest

from scripts import agent_dynamic_world as dynamic
from scripts import agent_evidence_gateway as gateway
from scripts import agent_intelligence_orchestrator as orch
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, parse_series
from tests.test_agent_evidence_gateway import req
from tests.test_agent_intelligence_orchestrator import assumption_data
from tests.test_agent_semantic_memory import NOW, archive, payload


@pytest.fixture
def journal(tmp_path):
    j = Journal(tmp_path / "memory.sqlite")
    j.initialize({"agent_id": "test"}, NOW-100)
    return j


def update_payload(data):
    data["original_report"] = build_world(data["perception"], NOW)
    data["capture_manifest"]["bundle_sha256"] = data["original_report"]["input_sha256"]
    return data


def dynamic_result(j):
    evidence, bundle = gateway.build_with_perception(j.path, req(j))
    return dynamic.from_verified_bundle(evidence, bundle)


def test_exact_features_and_alignment(journal):
    data = payload(NOW)
    archive(journal, "a", data)
    result = dynamic_result(journal)
    frame = result["symbols"][0]["frames"]["M15"]
    bars = data["perception"]["series"][0]["bars"]
    assert frame["momentum_log_bps"]["5"] == pytest.approx(
        math.log(bars[-1]["close"] / bars[-6]["close"]) * 10000)
    assert frame["directional_efficiency20"] == pytest.approx(1)
    assert frame["signed_close_streak"] == -31
    assert frame["quality"]["contiguous_tail_bars"] == 32
    assert frame["prior_contiguous_regime"] is not None
    assert result["symbols"][0]["alignment"]["status"] == "ALIGNED_DOWN"
    assert result["probabilities"] is None
    assert not result["liquidity_verified"]
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]


def test_recent_gap_withholds_unsupported_windows(journal):
    data = payload(NOW)
    for bar in data["perception"]["series"][0]["bars"][:-8]:
        bar["start"] -= 900
        bar["end"] -= 900
    archive(journal, "gap", update_payload(data))
    result = dynamic_result(journal)
    frame = result["symbols"][0]["frames"]["M15"]
    assert frame["quality"]["contiguous_tail_bars"] == 8
    assert frame["quality"]["observed_gap_seconds"] == 900
    assert frame["momentum_log_bps"]["5"] is not None
    assert frame["momentum_log_bps"]["10"] is None
    assert frame["acceleration_bps_per_bar"] is None
    assert frame["structure"] is None
    assert frame["regime_changed"] is None
    assert result["symbols"][0]["alignment"]["status"] == "INCOMPLETE"


def test_old_gap_does_not_erase_valid_short_window(journal):
    data = payload(NOW)
    for bar in data["perception"]["series"][0]["bars"][:2]:
        bar["start"] -= 900
        bar["end"] -= 900
    archive(journal, "gap", update_payload(data))
    frame = dynamic_result(journal)["symbols"][0]["frames"]["M15"]
    assert frame["quality"]["contiguous_tail_bars"] == 30
    assert frame["momentum_log_bps"]["20"] is not None
    assert frame["structure"] is not None
    assert frame["contiguous_regime"] is None


def test_exact_timestamp_aligned_adjacent_correlation():
    raw = payload(NOW)["perception"]["series"][0]
    _, _, _, bars = parse_series(raw, NOW, True)
    result = dynamic.paired_correlation(bars, bars)
    assert result["paired_adjacent_returns"] == 30
    assert result["pearson"] == pytest.approx(1)
    # Nonoverlapping timestamps cannot be correlated by row position.
    assert dynamic.paired_correlation(bars[:16], bars[16:])["pearson"] is None


def test_alignment_divergence_and_flat():
    def frames(values):
        return {tf: {"momentum_log_bps": {"10": v}}
                for tf, v in zip(("M15", "H1", "H4"), values, strict=True)}
    assert dynamic.aligned_momentum(frames([2, -2, 1]))["status"] == "DIVERGENT"
    assert dynamic.aligned_momentum(frames([0, 0, 0]))["status"] == "MIXED_OR_FLAT"


def test_bundle_tamper_rejected(journal):
    archive(journal, "a", payload(NOW))
    evidence, bundle = gateway.build_with_perception(journal.path, req(journal))
    changed = copy.deepcopy(bundle)
    changed["series"][0]["bars"][-1]["tick_volume"] += 1
    with pytest.raises(ValueError, match="binding mismatch"):
        dynamic.from_verified_bundle(evidence, changed)


def test_one_verified_history_read_and_stage_trace(journal, monkeypatch):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    original = Journal.history
    calls = []
    def counted(self, *args, **kwargs):
        calls.append(1)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Journal, "history", counted)
    result = orch.run(journal.path, raw, dynamic_world=True)
    assert calls == [1]
    assert result["metadata_plan"]["prerequisite_order"] == ["perception", "dynamic_world"]
    assert [s["stage"] for s in result["stages"]] == ["perception", "dynamic_world"]
    stage = result["stages"][-1]["result"]
    assert stage["evidence_sha256"] == result["evidence"]["evidence_sha256"]
    assert result["trace"][-1]["result_sha256"] == orch.sha(orch.encoded(stage))
    assert result["source_fingerprints"]["dynamic_world"]
    assert all(result[key] is False for key in orch.AUTHORITY)


def test_optional_combined_workflow_and_historical_isolation(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    supplied = orch.encoded(assumption_data())
    result = orch.run(journal.path, raw, supplied, dynamic_world=True)
    assert [s["stage"] for s in result["stages"]] == ["perception", "cognition", "dynamic_world"]
    archive(journal, "later", payload(NOW+1800))
    assert result == orch.run(journal.path, raw, supplied, dynamic_world=True)


def test_gateway_report_contract_preserved(journal):
    archive(journal, "a", payload(NOW))
    raw = req(journal)
    result, bundle = gateway.build_with_perception(journal.path, raw)
    assert gateway.build(journal.path, raw) == result
    assert bundle == payload(NOW)["perception"]


def test_regime_transition_on_final_spike(journal):
    data = payload(NOW)
    bar = data["perception"]["series"][0]["bars"][-1]
    bar["high"] += 50
    archive(journal, "spike", update_payload(data))
    frame = dynamic_result(journal)["symbols"][0]["frames"]["M15"]
    assert frame["contiguous_regime"] == "VOLATILITY_SPIKE"
    assert frame["regime_changed"] is True
