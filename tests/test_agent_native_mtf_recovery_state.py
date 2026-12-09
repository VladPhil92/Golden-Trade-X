"""Deterministic offline recovery state tests using the existing fake MT5."""
from copy import deepcopy

import pytest

from scripts.agent_mt5_capture import connection_health, health_digest
from scripts.agent_native_mtf_recovery_state import evaluate
from tests.test_agent_mt5_capture import FakeMT5, NOW

PIN = health_digest({"server": "TEST-DEMO", "login": 12345678,
                     "offset": 0, "reference": "BTCUSD"})


def sample(at, mode="fresh"):
    mt5 = FakeMT5()
    from types import SimpleNamespace
    mt5.symbol_info_tick = lambda _: SimpleNamespace(time=at)
    if mode == "disconnected":
        mt5.terminal.connected = False
    elif mode == "stale":
        mt5.symbol_info_tick = lambda _: SimpleNamespace(time=at-61)
    elif mode == "account":
        mt5.account.login += 1
    elif mode == "permission":
        mt5.terminal.tradeapi_disabled = False
    elif mode == "real":
        mt5.account.trade_mode = 2
    elif mode == "clock":
        moments = iter([at, at, at-1])
        return connection_health(mt5, expected_server="TEST-DEMO",
                                 expected_login=12345678, offset=0,
                                 clock=lambda: next(moments))
    return connection_health(mt5, expected_server="TEST-DEMO",
                             expected_login=12345678, offset=0, clock=lambda: at)


def state(reports, **overrides):
    options = dict(expected_policy_sha256=PIN, min_spacing_seconds=5,
                   max_observation_gap_seconds=60,
                   as_of_utc=reports[-1]["last_observed_utc"])
    options.update(overrides)
    return evaluate(reports, **options)


def test_two_spaced_checks_required():
    first, early, second = [sample(NOW+i) for i in (0, 1, 5)]
    assert state([first])["state"] == "REVALIDATING"
    assert state([first, early])["fresh_observations_credited"] == 1
    assert state([first, early, second])["state"] == "CONNECTED_OBSERVED"


@pytest.mark.parametrize("failure,expected", [
    ("disconnected", "DISCONNECTED"), ("stale", "DEGRADED"),
])
def test_disruption_resets_fresh_count(failure, expected):
    reports = [sample(NOW), sample(NOW+5), sample(NOW+10, failure)]
    assert state(reports)["state"] == expected
    reports.append(sample(NOW+15))
    assert state(reports)["state"] == "REVALIDATING"
    reports.append(sample(NOW+20))
    result = state(reports)
    assert result["state"] == "REVALIDATED_REVIEW_REQUIRED"
    assert result["disruption_observed_in_inventory"]
    assert not result["resume_authorized"]
    assert not result["automatic_reconnect_authorized"]
    assert not result["new_order_authorized"]


@pytest.mark.parametrize("failure", ["account", "permission", "real", "clock"])
def test_serious_failures_latch_even_after_fresh_quotes(failure):
    reports = [sample(NOW, failure), sample(NOW+5), sample(NOW+10)]
    result = state(reports)
    assert result["state"] == "BLOCKED"
    assert result["blocking_latched"]
    assert result["fresh_observations_credited"] == 0


def test_unobserved_gap_and_expired_observation():
    reports = [sample(NOW), sample(NOW+61)]
    assert state(reports)["state"] == "REVALIDATING"
    assert state(reports, as_of_utc=NOW+122)["state"] == "OBSERVATION_EXPIRED"
    reports.append(sample(NOW+66))
    assert state(reports)["state"] == "REVALIDATED_REVIEW_REQUIRED"


@pytest.mark.parametrize("mode", ["digest", "policy", "replay", "overlap", "future", "authority", "freshness"])
def test_rejects_inconsistent_inventory(mode):
    first, second = sample(NOW), sample(NOW+5)
    if mode == "digest":
        second["status"] = "TERMINAL_DISCONNECTED"
    elif mode == "policy":
        second["policy_sha256"] = "0"*64
    elif mode == "replay":
        second = deepcopy(first)
    elif mode == "overlap":
        second["started_at_utc"] = NOW-1
    elif mode == "future":
        with pytest.raises(ValueError):
            state([first, second], as_of_utc=NOW+4)
        return
    elif mode == "authority":
        second["resume_authorized"] = True
    elif mode == "freshness":
        second["corrected_tick_age_at_reference_seconds"] = 61
    if mode != "digest":
        second["report_sha256"] = health_digest(
            {k: v for k, v in second.items() if k != "report_sha256"})
    with pytest.raises(ValueError):
        state([first, second])


def test_determinism_and_no_mutation():
    reports = [sample(NOW), sample(NOW+5)]
    before = deepcopy(reports)
    first = state(reports)
    assert first == state(reports)
    assert reports == before
    assert first["report_sha256"] == health_digest(
        {k: v for k, v in first.items() if k != "report_sha256"})
    assert not first["continuous_availability_verified"]
    assert not first["source_authentication_verified"]


@pytest.mark.parametrize("kwargs", [
    {"min_spacing_seconds": True}, {"max_observation_gap_seconds": 4},
    {"expected_policy_sha256": "not-a-pin"},
])
def test_rejects_invalid_policy(kwargs):
    with pytest.raises(ValueError):
        state([sample(NOW)], **kwargs)
