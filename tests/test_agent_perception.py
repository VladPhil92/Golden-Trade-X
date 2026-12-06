"""Causal perception, aligned market context and persistent world-model integration."""
import copy
import json

import pytest

from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES
from scripts.agent_runtime import run_cycle
from tests.test_agent_runtime import config, inputs


NOW = 1440000 + 10


def series(symbol="GOLD", tf="M15", direction=1):
    seconds = TIMEFRAMES[tf]
    end = NOW // seconds * seconds
    bars = []
    for i in range(32):
        close = 100 + direction * i * .7 + (i % 3) * .2
        start = end - (32-i)*seconds
        bars.append({"start": start, "end": start+seconds, "received_at": start+seconds,
                     "open": close-.1, "high": close+.3, "low": close-.3,
                     "close": close, "tick_volume": 100+i})
    return {"symbol": symbol, "timeframe": tf, "source": "synthetic", "bars": bars}


def bundle(*series_rows, context=None):
    return {"schema": 1, "clock_id": "UTC_UNIX_SECONDS", "series": list(series_rows),
            "context": context or []}


def test_multitimeframe_and_no_calibrated_probability():
    report = build_world(bundle(series(), series(tf="H1"), series(tf="H4")), NOW)
    s = report["symbols"][0]
    assert s["missing_timeframes"] == []
    assert all(f["regime"] == "TREND_UP" for f in s["frames"].values())
    assert s["hypotheses"][0]["support"] is True
    assert all(h["probability"] is None for h in s["hypotheses"])
    assert not report["calibration_verified"] and not report["new_order_authorized"]
    assert len(report["input_sha256"]) == 64


@pytest.mark.parametrize("field,value", [("received_at", NOW+1), ("high", 1),
                                         ("tick_volume", True), ("end", NOW)])
def test_invalid_bar_rejects_series_not_valid_sibling(field, value):
    bad = series()
    bad["bars"][-1][field] = value
    r = build_world(bundle(bad, series("BTCUSD", direction=-1)), NOW)
    assert [s["symbol"] for s in r["symbols"]] == ["BTCUSD"]
    assert r["symbols"][0]["frames"]["M15"]["regime"] == "TREND_DOWN"
    assert len(r["rejected"]) == 1


def test_missing_stale_gap_and_duplicate_history():
    stale = series()
    stale["bars"].pop()
    assert build_world(bundle(stale), NOW)["status"] == "INSUFFICIENT_MARKET_DATA"
    gap = series()
    gap["bars"].pop(10)
    assert build_world(bundle(gap), NOW)["status"] == "INSUFFICIENT_MARKET_DATA"
    with pytest.raises(ValueError, match="duplicate"):
        build_world(bundle(series(), series()), NOW)


def test_spike_and_prior_range_excludes_signal():
    s = series()
    last = s["bars"][-1]
    last.update(close=200, high=201)
    f = build_world(bundle(s), NOW)["symbols"][0]["frames"]["M15"]
    assert f["regime"] == "VOLATILITY_SPIKE"
    assert f["prior_range_high"] < 200 and f["breakout"] == "UP"


def test_correlation_uses_aligned_returns():
    a = series()
    b = copy.deepcopy(a)
    b["symbol"] = "BTCUSD"
    for bar in b["bars"]:
        for k in ("open", "high", "low", "close"):
            bar[k] *= 2
    r = build_world(bundle(a, b, series(tf="H1")), NOW)
    assert len(r["correlations"]) == 1
    assert r["correlations"][0]["pearson"] == pytest.approx(1)
    assert r["correlations"][0]["paired_returns"] == 30


def event(kind="MACRO_RELEASE"):
    return {"event_id": "macro1", "kind": kind, "source": "synthetic",
            "symbol": "USD", "published_at": NOW-10, "received_at": NOW-5,
            "event_at": NOW-10, "expires_at": NOW+60, "value": 3.1, "unit": "pct"}


def test_macro_news_and_scheduled_event_time_guards():
    macro = event()
    future = dict(event(), event_id="future", received_at=NOW+1)
    schedule = dict(event("SCHEDULED_EVENT"), event_id="scheduled", event_at=NOW+30, value=None)
    leaked = dict(schedule, event_id="leaked", value=2)
    news = dict(event("NEWS_EVENT"), event_id="news", value=None, unit="event")
    r = build_world(bundle(series(), context=[macro, future, schedule, leaked, news]), NOW)
    assert {e["event_id"] for e in r["context"]} == {"macro1", "scheduled", "news"}
    assert len(r["rejected"]) == 2
    assert not r["source_authentication_verified"]


def test_runtime_v2_world_is_persisted_and_stop_blocks_world(tmp_path):
    journal = Journal(tmp_path / "agent.sqlite")
    journal.initialize(config(), NOW-10)
    payload = inputs()
    payload.update(schema=2, perception=bundle(series()), facts=[], candidates=[])
    payload["financial"]["observed_at"] = NOW
    out = run_cycle(journal, "world", payload, NOW)["event"]["output"]
    assert out["reason"] == "WORLD_MODEL_EVALUATED"
    assert out["world_model"]["symbols"][0]["symbol"] == "GOLD"
    assert not out["new_order_authorized"] and not out["evidence_verified"]
    assert Journal(journal.path).history()[-1]["output"]["world_model"] == out["world_model"]
    payload["financial"]["equity"] = 900
    out = run_cycle(journal, "protect", payload, NOW+1)["event"]["output"]
    assert out["state"] == "CAPITAL_PRESERVATION" and "world_model" not in out


def test_runtime_no_valid_market_data_abstains(tmp_path):
    j = Journal(tmp_path / "agent.sqlite")
    j.initialize(config(), NOW-10)
    payload = inputs()
    payload.update(schema=2, perception=bundle(), facts=[], candidates=[])
    payload["financial"]["observed_at"] = NOW
    result = run_cycle(j, "empty", payload, NOW)["event"]["output"]
    assert result["reason"] == "INSUFFICIENT_MARKET_DATA"
    assert not result["research_results"]


def test_json_round_trip_deterministic():
    b = bundle(series())
    assert build_world(b, NOW) == build_world(json.loads(json.dumps(b)), NOW)
