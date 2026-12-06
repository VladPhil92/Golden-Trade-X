"""Synthetic chronology, consensus and comparison regressions."""
import csv
import io
import json
from dataclasses import replace

import pytest

from scripts import agent_strategy_ensemble as qrl
from scripts.strategy_shadow_replay import OBS_HEADER, STRATEGIES, ReplayPolicy, digest, parse_observations, Tick
from tests.test_agent_dynamic_equity import LIMITS

DAY = 86400
START = 1800
SPLIT = 9*DAY
END = 19*DAY
P = ReplayPolicy(1000, END, 2, 3, 60, 5, 60, 6, 1, 2, 0)


def raw(x):
    return json.dumps(x).encode()


def dataset(holdout_exit=103.5, training=True, holdout_directions=(1, 1, 0, -1)):
    decisions = ([START+d*DAY+i*900 for d in range(8) for i in range(15)] if training else [])
    decisions += [SPLIT+DAY+900, SPLIT+DAY+1800]
    f = io.StringIO()
    writer = csv.writer(f)
    writer.writerow(OBS_HEADER)
    quotes = ["Server,Symbol,TimeMsc,Bid,Ask"]
    for stamp in decisions:
        directions = (1, 1, 1, -1) if stamp < SPLIT else holdout_directions
        for arm, side in zip(STRATEGIES, directions, strict=True):
            writer.writerow([1, "XM-DEMO", 1, 1, "BTCUSD", 15, stamp, stamp+1, stamp-900,
                             arm, side, 1, 1, "RESEARCH_CANDIDATE" if side else "NO_SIGNAL",
                             100, 1, 102, 98, 100, 99, 100, 100.01, stamp+1])
        exit_price = 103.5 if stamp < SPLIT else holdout_exit
        quotes += [f"XM-DEMO,BTCUSD,{(stamp+2)*1000},100,100.01",
                   f"XM-DEMO,BTCUSD,{(stamp+3)*1000},{exit_price},{exit_price+.01}"]
    obs = f.getvalue().encode()
    ticks = ("\n".join(quotes)+"\n").encode()
    policy = raw(P.__dict__)
    provenance = raw(dict(schema=1, source_type="synthetic", server="XM-DEMO", clock_id="TEST",
                          git_sha="a"*40, preset_sha256="b"*64, observation_sha256=digest(obs),
                          tick_sha256=digest(ticks), policy_sha256=digest(policy)))
    return obs, ticks, policy, provenance, raw(LIMITS), raw({"schema":1,"split_broker_epoch":SPLIT})


def segment(**kwargs):
    return qrl.report(*dataset(**kwargs))["segments"][0]


def test_training_weights_and_fixed_disagreement():
    s = segment()
    model = s["training_model"]
    assert model["status"] == "FROZEN_RESEARCH_WEIGHTS"
    assert model["training_matched"] == 120
    assert model["weights"][STRATEGIES[-1]] == 0
    assert all(model["weights"][a] > 0 for a in STRATEGIES[:3])
    r = s["holdout_ledger"][0]
    assert r["directions"][qrl.FIXED] == 0
    assert r["directions"][qrl.WEIGHTED] == 1
    assert r["values"][qrl.FIXED] == 0
    assert s["weighted_arm_available"]
    assert len(s["comparisons"]) == 2
    assert "INSUFFICIENT_MATCHED_HOLDOUT" in s["comparisons"][0]["review_flags"]


def test_future_outcomes_do_not_change_training_model():
    a, b = segment(), segment(holdout_exit=97)
    assert a["training_model"] == b["training_model"]
    assert a["holdout_ledger"][0]["directions"] == b["holdout_ledger"][0]["directions"]
    assert a["holdout_ledger"][0]["values"][qrl.WEIGHTED] != b["holdout_ledger"][0]["values"][qrl.WEIGHTED]


def test_insufficient_training_disables_weighted_not_zero():
    s = segment(training=False)
    assert s["training_model"]["weights"] is None
    assert not s["weighted_arm_available"]
    assert qrl.WEIGHTED not in s["holdout_ledger"][0]["values"]
    assert len(s["comparisons"]) == 1


def test_no_signal_has_no_portfolio_return():
    s = segment(holdout_directions=(0, 0, 0, 0))
    for arm in s["holdout_arms"]:
        assert arm["nominal_portfolio"]["admitted"] == 0
        assert arm["nominal_portfolio"]["final_reference_balance_index"] is None


def test_partition_and_training_future_tick_rejection():
    obs = parse_observations(dataset()[0])[0]
    group = {o.strategy:o for o in obs if o.decision == START}
    def shifted(stamp):
        return {a:replace(o, decision=stamp, observed=stamp+1) for a,o in group.items()}
    late = shifted(SPLIT-900)
    late = {a:replace(o, observed=SPLIT-1) for a,o in late.items()}
    tr, ho, flags = qrl.partition([group, late, shifted(SPLIT), shifted(SPLIT+DAY)],
                                   P, SPLIT)
    assert len(tr) == len(ho) == 1
    assert flags == {"EMBARGO":1, "TRAINING_BOUNDARY_PURGE":1}
    with pytest.raises(ValueError, match="future tick"):
        qrl.fit([], {"BTCUSD":[Tick(SPLIT*1000,100,100.01)]}, replace(P, window_end=SPLIT))


def test_missing_execution_excluded_from_common():
    arms = (*STRATEGIES, qrl.FIXED)
    vals = dict.fromkeys(arms, 0.)
    vals[STRATEGIES[0]] = None
    statuses = dict.fromkeys(arms, "NO_SIGNAL")
    statuses[STRATEGIES[0]] = "ENTRY_MISSING"
    c = qrl.comparison([{"decision":1800,"values":vals,"statuses":statuses}], arms)
    assert c["matched_opportunities"] == 0
    assert all(v is None for v in c["mean_net_r_per_matched_opportunity"].values())


def test_provenance_and_work_budget(monkeypatch):
    obs, ticks, policy, provenance, limits, plan = dataset()
    with pytest.raises(ValueError, match="digest mismatch"):
        qrl.report(obs, ticks+b"\n", policy, provenance, limits, plan)
    monkeypatch.setattr(qrl, "MAX_WORK", 1)
    with pytest.raises(ValueError, match="work budget"):
        qrl.report(obs, ticks, policy, provenance, limits, plan)


def test_plan_and_determinism():
    args = dataset()
    assert qrl.report(*args) == qrl.report(*args)
    with pytest.raises(ValueError, match="integers"):
        qrl.report(*args[:-1], raw({"schema":True,"split_broker_epoch":SPLIT}))
    with pytest.raises(ValueError, match="split"):
        qrl.report(*args[:-1], raw({"schema":1,"split_broker_epoch":SPLIT+1}))


def test_training_model_binds_unused_causal_snapshot_fields():
    obs, ticks, policy, provenance, limits, plan = dataset()
    original = qrl.report(obs, ticks, policy, provenance, limits, plan)["segments"][0]["training_model"]
    # Change one shared training snapshot field on all rows, leaving replay unchanged.
    changed = obs.replace(b",102,98,100,99,100,100.01,", b",102,98,101,99,100,100.01,", 4)
    assert changed != obs
    manifest = json.loads(provenance)
    manifest["observation_sha256"] = digest(changed)
    revised = qrl.report(changed, ticks, policy, raw(manifest), limits, plan)["segments"][0]["training_model"]
    assert original["weights"] == revised["weights"]
    assert original["training_ledger_sha256"] == revised["training_ledger_sha256"]
    assert original["training_observations_sha256"] != revised["training_observations_sha256"]
    assert original["model_sha256"] != revised["model_sha256"]
