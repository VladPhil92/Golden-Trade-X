"""Archived strategy comparison: fixed rules, causal targets and auditability."""
from dataclasses import replace

import pytest

from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES
from scripts.agent_strategy_comparison import (
    BASELINE, STRATEGIES, Snapshot, candidates, snapshot,
    compare_observations, summarize, comparison_report,
)

NOW = 1440010
S = Snapshot(100, 103, 99, 102, 101, 99, 100, 110, 90, 100, 99, 2)


def mirror(s):
    return Snapshot(200-s.open, 200-s.low, 200-s.high, 200-s.close,
                    200-s.previous_low, 200-s.previous_high, 200-s.previous_close,
                    200-s.prior_low, 200-s.prior_high, 200-s.fast_mean,
                    200-s.slow_mean, s.atr)


@pytest.mark.parametrize("strategy,s", [
    (STRATEGIES[0], S),
    (STRATEGIES[1], replace(S, open=110, high=112, low=109, close=111)),
    (STRATEGIES[2], replace(S, open=92, high=94, low=91, close=93,
                            previous_high=94, previous_low=91, previous_close=92,
                            fast_mean=100, slow_mean=100)),
    (STRATEGIES[3], replace(S, open=90, high=92, low=89, close=91)),
])
def test_fixed_rule_both_directions(strategy, s):
    assert candidates(s)[strategy] == 1
    assert candidates(mirror(s))[strategy] == -1


def test_strategy_guards():
    assert candidates(replace(S, fast_mean=100, slow_mean=100))[STRATEGIES[0]] == 0
    assert candidates(replace(S, open=109, high=111, close=110.1))[STRATEGIES[1]] == 0
    assert candidates(replace(S, low=89, high=111))[STRATEGIES[3]] == 0


def bars(now, seconds=900):
    end = now//seconds*seconds
    result = []
    for i in range(32):
        start = end-(32-i)*seconds
        close = 10000-start/900*.4
        result.append({"start": start, "end": start+seconds, "received_at": now,
                       "open": close+.2, "close": close, "high": close+.3,
                       "low": close-.1, "tick_volume": 100})
    return result


def obs(seq, now, server="DEMO", offset=7200):
    series = bars(now)
    return {"seq": seq, "event_id": str(seq), "event_hash": "hash-"+str(seq),
            "as_of": now, "archived_at": now, "server": server, "symbol": "BTCUSD",
            "offset": offset, "bars": series,
            "frame": {"last_closed_at": series[-1]["end"]},
            "hypothesis": "CONTINUATION_DOWN",
            "regimes": {tf: "TREND_DOWN" for tf in TIMEFRAMES}}


def test_prior_context_excludes_signal():
    series = bars(NOW)
    before = snapshot(series)
    series[-1]["close"] += 50
    series[-1]["high"] += 50
    after = snapshot(series)
    assert (before.atr, before.fast_mean, before.slow_mean, before.prior_high,
            before.prior_low) == (after.atr, after.fast_mean, after.slow_mean,
                                after.prior_high, after.prior_low)
    assert before.close != after.close
    series.pop(-2)
    with pytest.raises(ValueError, match="noncontiguous"):
        snapshot(series)


def test_future_full_bar_and_paired_counts():
    a, b, c = obs(1, NOW), obs(2, NOW+900), obs(3, NOW+1800)
    first, _ = compare_observations([a, b])
    assert first[0]["status"] == "PENDING"
    rows, duplicates = compare_observations([a, b, c])
    assert not duplicates
    assert rows[0]["status"] == "RESOLVED"
    assert rows[0]["target_start"] == 1440900
    assert rows[0]["target_end"] == 1441800
    assert rows[0]["observed_direction"] == -1
    assert rows[0]["outcome_event_id"] == "3"
    segment = summarize(rows)[0]
    baseline = next(s for s in segment["strategies"] if s["strategy"] == BASELINE)
    assert baseline["resolved_nonflat"] == baseline["hits"] == 1
    assert baseline["signals"] == 3
    for strategy in segment["strategies"]:
        assert strategy["signals"] + strategy["no_signal"] == strategy["eligible_windows"]


def test_conflicting_outcome_excluded():
    a, b, c = obs(1, NOW), obs(2, NOW+1800), obs(3, NOW+2700)
    target = next(x for x in c["bars"] if x["start"] == 1440900)
    target["open"] = target["close"]-.05
    rows, _ = compare_observations([a, b, c])
    assert rows[0]["status"] == "CONFLICTING_OUTCOME"
    assert rows[0]["observed_direction"] is None


def test_source_isolation_duplicate_and_late():
    a, duplicate, other = obs(1, NOW), obs(2, NOW+1), obs(3, NOW+1800, offset=0)
    rows, count = compare_observations([a, duplicate, other])
    assert count == 1
    assert rows[0]["status"] == "PENDING"
    a["archived_at"] = NOW+1800
    rows, _ = compare_observations([a, other])
    assert rows[0]["status"] == "ARCHIVED_TOO_LATE"
    group = next(s for s in summarize(rows) if s["offset"] == 7200)
    assert all(s["eligible_windows"] == 0 for s in group["strategies"])


def test_flat_outcome_not_counted():
    a, b = obs(1, NOW), obs(2, NOW+1800)
    target = next(x for x in b["bars"] if x["start"] == 1440900)
    target["open"] = target["close"]
    rows, _ = compare_observations([a, b])
    assert rows[0]["status"] == "FLAT_OUTCOME"
    assert all(s["resolved_nonflat"] == 0 for s in summarize(rows)[0]["strategies"])


def test_actual_journal_compatibility(tmp_path):
    journal = Journal(tmp_path/"memory.sqlite")
    journal.initialize({"agent_id": "test"}, NOW-1)
    bundle = {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "context": [],
              "series": [{"symbol": "BTCUSD", "timeframe": tf, "source": "MT5:DEMO",
                          "bars": bars(NOW, seconds)} for tf, seconds in TIMEFRAMES.items()]}
    report = build_world(bundle, NOW)
    check = {"reference": "BTCUSD", "raw_tick_time": NOW+7199, "host_utc": NOW,
             "corrected_tick_utc": NOW-1, "corrected_tick_age_seconds": 1}
    manifest = {"source": "MT5", "server": "DEMO", "captured_at": NOW,
                "server_offset_seconds": 7200, "status": "COMPLETE_DESCRIPTIVE_CAPTURE",
                "capture_errors": [], "missing_or_rejected_series": [],
                "new_order_authorized": False, "clock_check_before": check,
                "clock_check_after": check, "bundle_sha256": report["input_sha256"]}
    def archive(config, previous):
        return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "MARKET_OBSERVATION_ARCHIVED",
                "new_order_authorized": False, "resource_acquisition_authorized": False,
                "world_model": report}
    journal.transact("a", "CYCLE", NOW, {"perception": bundle, "capture_manifest": manifest,
                                         "original_report": report}, archive)
    result = comparison_report(journal)
    assert result["unique_windows"] == 1
    assert len(result["segments"][0]["strategies"]) == 5
    assert not result["new_order_authorized"]
    assert not result["profitability_verified"]
    assert len(journal.history()) == 2
