"""Bayesian optimization tests; all quote data is synthetic."""
import copy
import csv
import io

import pytest

from scripts import agent_bayesian_optimization as opt
from scripts.strategy_shadow_replay import OBS_HEADER, TICK_HEADER, STRATEGIES, digest

START = 1800000000


def csv_data(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode()


def inputs(start=START, count=35, missing=False, server="TEST-DEMO", extra_tick=False):
    observations, ticks = [], []
    for i in range(count):
        decision = start+(i//5)*86400+(i%5)*7200
        for j, strategy in enumerate(STRATEGIES):
            observations.append([1, server, 123, 42, "BTCUSD", 15, decision, decision+1,
                                 decision-900, strategy, int(j == 0), 1, 1,
                                 "RESEARCH_CANDIDATE" if j == 0 else "NO_SIGNAL",
                                 100, 1, 103, 97, 101, 100, 100, 100.01, decision+1])
        ticks.append([server, "BTCUSD", (decision+2)*1000, 100, 100.01])
        if not (missing and i == count-1):
            # Both favorable and adverse quotes resolve all grid geometries.
            price = 106 if i%3 else 96
            ticks.append([server, "BTCUSD", (decision+3)*1000, price, price+.01])
    end = start+7*86400
    if extra_tick:
        ticks.append([server, "BTCUSD", end*1000, 100, 100.01])
    obs = csv_data(OBS_HEADER, observations)
    tick = csv_data(TICK_HEADER, ticks)
    policy = opt.json_bytes(dict(window_start=start, window_end=end, sl_atr=2, tp_atr=3,
                  hold_seconds=900, entry_timeout_seconds=5, max_tick_gap_seconds=60,
                  max_spread_bps=10, slippage_bps_per_side=1,
                  commission_bps_roundtrip=2, financing_bps_roundtrip=0))
    prov = opt.json_bytes(dict(schema=1, source_type="synthetic", server=server,
                     clock_id="TEST", git_sha="a"*40, preset_sha256="b"*64,
                     observation_sha256=digest(obs), tick_sha256=digest(tick),
                     policy_sha256=digest(policy)))
    return obs, tick, policy, prov


def package(*args, **kwargs):
    return opt.load_package(*inputs(*args, **kwargs), "BTCUSD", STRATEGIES[0])


def test_frozen_gp_search_and_common_population():
    p = package()
    report = opt.freeze(p)
    assert report["status"] == "FROZEN_EXPLORATORY_CANDIDATE"
    assert len(report["trials"]) == opt.TRIALS
    assert len({tuple(t["parameters"]) for t in report["trials"]}) == opt.TRIALS
    assert report["trials"][0]["parameters"] == [2, 3, 900]
    assert all(t["complete_common_population"] for t in report["trials"])
    assert all(s["resolved"] == 35 for t in report["trials"] for s in t["scenarios"].values())
    assert report["selected_parameters"] == max(report["trials"], key=lambda t: t["score"])["parameters"]
    assert opt.json_bytes(report) == opt.json_bytes(opt.freeze(p))
    assert not report["automatic_promotion_authorized"] and not report["new_order_authorized"]


def test_holdout_only_frozen_and_baseline():
    train = package()
    frozen = opt.freeze(train)
    holdout = package(START+14*86400)
    result = opt.validate_holdout(train, frozen, holdout)
    assert result["status"] == "DESCRIPTIVE_HOLDOUT_COMPARISON"
    assert result["results"]["candidate"]["parameters"] == frozen["selected_parameters"]
    assert result["results"]["baseline"]["parameters"] == [2, 3, 900]
    assert not result["official_oos"] and not result["profitability_verified"]


def test_frozen_tampering_and_embargo():
    train = package()
    frozen = opt.freeze(train)
    with pytest.raises(ValueError, match="separation"):
        opt.validate_holdout(train, frozen, package(START+7*86400))
    bad = copy.deepcopy(frozen)
    bad["selected_parameters"] = [3, 5, 3600]
    # Change another field too, so the test is independent of the winning tuple.
    bad["status"] = "TAMPERED"
    with pytest.raises(ValueError, match="does not reproduce"):
        opt.validate_holdout(train, bad, package(START+14*86400))


def test_source_mismatch():
    train = package(count=5)
    with pytest.raises(ValueError, match="provenance differs"):
        opt.validate_holdout(train, opt.freeze(train), package(START+14*86400, server="OTHER"))


def test_insufficient_training_and_censored_baseline():
    report = opt.freeze(package(count=5))
    assert report["status"] == "INSUFFICIENT_TRAINING_EVIDENCE"
    assert report["trials"] == [] and report["selected_parameters"] is None
    report = opt.freeze(package(missing=True))
    assert report["status"] == "BASELINE_INCOMPLETE"
    assert report["trials"][0]["score"] is None
    assert report["selected_parameters"] is None


def test_tick_outside_window_and_hash_mismatch():
    with pytest.raises(ValueError, match="tick outside"):
        package(extra_tick=True)
    obs, tick, policy, prov = inputs(count=5)
    # Change a valid CSV row without changing its bound hash.
    changed = tick.replace(b",100,100.01", b",100,100.02", 1)
    assert changed != tick
    with pytest.raises(ValueError, match="digest mismatch"):
        opt.load_package(obs, changed, policy, prov, "BTCUSD", STRATEGIES[0])


def test_holdout_insufficient_and_censored():
    train = package()
    frozen = opt.freeze(train)
    small = opt.validate_holdout(train, frozen, package(START+14*86400, count=5))
    assert small["status"] == "INSUFFICIENT_HOLDOUT_EVIDENCE"
    incomplete = opt.validate_holdout(train, frozen, package(START+14*86400, missing=True))
    assert incomplete["status"] == "INCOMPLETE_HOLDOUT_REPLAY"
    assert incomplete["results"]["score_delta"] is None
