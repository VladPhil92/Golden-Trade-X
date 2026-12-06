"""Synthetic coverage, alignment, conflicts and archive integration."""
import math

import pytest

from scripts.agent_correlation_intelligence import (
    assemble, window, pair_diagnostics, correlation_report, PERIOD, SHORT, LONG,
)
from scripts.agent_memory import Journal
from scripts.agent_perception import build_world, TIMEFRAMES

END = 1800000000


def returns(n=LONG, sign=1, end=END):
    return {end-(n-1-i)*PERIOD: sign*((i%7)-3)*.001 for i in range(n)}


def test_positive_and_negative_dependence():
    a = returns()
    for sign in (1, -1):
        r = pair_diagnostics(a, returns(sign=sign), END)
        assert r["recent"]["pearson"] == pytest.approx(sign)
        assert r["long"]["common_slots"] == LONG
        assert r["recent"]["sample_covariance"]*sign > 0
        assert "HIGH_ABSOLUTE_DEPENDENCE" in r["review_flags"]
        assert r["recent_minus_previous"] == pytest.approx(0)


def test_disjoint_correlation_change():
    a = returns()
    b = {t: v if t <= END-SHORT*PERIOD else -v for t, v in a.items()}
    r = pair_diagnostics(a, b, END)
    assert r["recent"]["pearson"] == pytest.approx(-1)
    assert r["previous_disjoint"]["pearson"] == pytest.approx(1)
    assert r["recent_minus_previous"] == pytest.approx(-2)
    assert "CORRELATION_CHANGE" in r["review_flags"]


def test_coverage_uses_calendar_not_last_common():
    a = returns()
    b = returns(end=END-9*PERIOD)
    w = window(a, b, END, SHORT)
    assert w["common_slots"] == 23
    assert w["pearson"] is None
    assert w["status"] == "INSUFFICIENT_COVERAGE"
    assert window(a, returns(end=END-8*PERIOD), END, SHORT)["common_slots"] == 24
    assert window(a, returns(end=END-8*PERIOD), END, SHORT)["pearson"] is not None


def test_zero_variance():
    a = returns()
    w = window(a, {t: 0. for t in a}, END, SHORT)
    assert w["status"] == "ZERO_VARIANCE"
    assert w["pearson"] is None and w["sample_covariance"] is None


def observation(symbol="BTCUSD", server="TEST", offset=0, starts=None):
    starts = starts if starts is not None else [END-4*PERIOD+i*PERIOD for i in range(4)]
    bars = []
    for t in starts:
        price = 100+((t-END)//PERIOD)
        bars.append({"start": t, "end": t+PERIOD, "received_at": END+1,
                     "open": price, "close": price, "high": price+1, "low": price-1})
    return {"symbol": symbol, "server": server, "offset": offset, "as_of": END+1,
            "archived_at": END+1, "bars": bars}


def test_no_gap_bridging_and_source_isolation():
    a = observation(starts=[END-4*PERIOD, END-3*PERIOD, END-PERIOD])
    b = observation(offset=7200)
    result = assemble([a, b, observation(server="OTHER")], END+1)
    assert set(result) == {("TEST", 0, "BTCUSD"), ("TEST", 7200, "BTCUSD"),
                           ("OTHER", 0, "BTCUSD")}
    assert list(result["TEST", 0, "BTCUSD"]["returns"]) == [END-2*PERIOD]


def test_conflict_quarantines_both_adjacent_returns():
    a, b = observation(), observation()
    b["bars"][1]["high"] += .1
    result = assemble([a, b], END+1)["TEST", 0, "BTCUSD"]
    assert result["conflicting_bar_starts"] == [END-3*PERIOD]
    assert result["repeated_identical_price_rows"] == 3
    assert list(result["returns"]) == [END]
    assert result["returns"][END] == pytest.approx(math.log(99)-math.log(98))


def test_future_archive_rejected():
    with pytest.raises(ValueError, match="cutoff"):
        assemble([observation()], END)


def make_bundle(symbols, now):
    series = []
    for s in symbols:
        for tf, period in TIMEFRAMES.items():
            end = now//period*period
            bars = []
            for i in range(32):
                start = end-(32-i)*period
                # Vary price by absolute timestamp, not row number.
                close = 10000+(start//period)%100*.3
                bars.append({"start": start, "end": start+period, "received_at": now,
                             "open": close-.1, "high": close+.2, "low": close-.2,
                             "close": close, "tick_volume": 100})
            series.append({"symbol": s, "timeframe": tf, "source": "MT5:TEST", "bars": bars})
    return {"schema": 2, "clock_id": "UTC_UNIX_SECONDS", "series": series, "context": []}


def archive(j, event_id, symbols, now):
    bundle = make_bundle(symbols, now)
    report = build_world(bundle, now)
    check = {"reference": "BTCUSD", "raw_tick_time": now-1, "host_utc": now,
             "corrected_tick_utc": now-1, "corrected_tick_age_seconds": 1}
    manifest = {"source": "MT5", "server": "TEST", "server_offset_seconds": 0,
                "captured_at": now, "status": "COMPLETE_DESCRIPTIVE_CAPTURE",
                "capture_errors": [], "missing_or_rejected_series": [],
                "new_order_authorized": False, "clock_check_before": check,
                "clock_check_after": check, "bundle_sha256": report["input_sha256"]}
    def evaluate(config, previous):
        return {"state": "RESEARCH", "action": "NO_TRADE", "reason": "MARKET_OBSERVATION_ARCHIVED",
                "new_order_authorized": False, "resource_acquisition_authorized": False,
                "world_model": report}
    j.transact(event_id, "CYCLE", now, {"perception": bundle, "capture_manifest": manifest,
                                      "original_report": report}, evaluate)


def test_journal_single_symbol_and_aligned_pair(tmp_path):
    journal = Journal(tmp_path/"memory.sqlite")
    journal.initialize({"agent_id": "test"}, END-10)
    archive(journal, "single", ["BTCUSD"], END+1)
    single = correlation_report(journal)
    assert single["status"] == "INSUFFICIENT_PAIR_EVIDENCE"
    assert single["groups"][0]["status"] == "INSUFFICIENT_INSTRUMENTS"
    archive(journal, "pair", ["BTCUSD", "GOLD"], END+PERIOD+1)
    before = journal.history()
    report = correlation_report(journal)
    assert report["rejected_archives"] == []
    assert report["status"] == "DESCRIPTIVE_PAIR_EVIDENCE"
    assert report["groups"][0]["pairs"][0]["recent"]["pearson"] == pytest.approx(1)
    assert not report["risk_discount_authorized"]
    assert not report["new_order_authorized"]
    assert journal.history() == before
