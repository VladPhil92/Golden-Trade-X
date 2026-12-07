"""Synthetic tests of fixed quote admission alternatives, no broker."""
import pytest

from scripts import agent_execution_optimization as opt
from scripts import agent_liquidity_intelligence as liq
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_liquidity_intelligence import fixture
from tests.test_agent_broker_ticks import FakeMT5, START, END, OFFSET, run


def row(i, status, spread=10.):
    result = {"time_utc_candidate_ms": i*5000, "status": status}
    if status != "NO_FRESH_QUOTE":
        result.update(quote_raw_time_ms=i*5000, quote_age_ms=0, spread_bps=spread)
    return result


ASSUMPTIONS = {"assumed_slippage_bps_per_side": 2, "assumed_commission_bps_roundtrip": 1}


def test_causal_selection_and_cost_stress():
    rows = [row(0, "SPREAD_ABOVE_LIMIT", 30), row(1, "NO_FRESH_QUOTE"),
            row(2, "QUOTE_SCREEN_PASS", 12), row(3, "QUOTE_SCREEN_PASS", 1)]
    r = opt.compare(rows, ASSUMPTIONS)
    a = r["opportunity_ledger"][0]["alternatives"]
    assert a["IMMEDIATE_SPREAD_SCREEN"] is None
    assert a["BOUNDED_WAIT_SCREEN"]["delay_ms"] == 10000
    assert a["BOUNDED_WAIT_SCREEN"]["cost_proxy_bps"] == {"BASE": 17., "MODERATE": 21.5, "SEVERE": 26.}
    assert r["common_selected"] == 0
    assert r["pairwise"]["BOUNDED_WAIT_SCREEN"]["matched"] == 1
    assert r["pairwise"]["BOUNDED_WAIT_SCREEN"]["delta_vs_immediate_bps"]["BASE"]["mean"] == -18


def test_missing_and_nonoverlapping_opportunities():
    rows = [row(i, "NO_FRESH_QUOTE") for i in range(12)]
    rows[4] = row(4, "QUOTE_SCREEN_PASS")
    rows[6] = row(6, "QUOTE_SCREEN_PASS")
    result = opt.compare(rows, ASSUMPTIONS)
    assert result["opportunities"] == 2
    assert all(v is None for v in result["opportunity_ledger"][0]["alternatives"].values())
    assert result["common_selected"] == 1
    assert result["policies"]["IMMEDIATE_FRESH"]["abstained"] == 1
    assert result["policies"]["IMMEDIATE_FRESH"]["selection_fraction"] == .5
    assert opt.compare(rows[:3], ASSUMPTIONS)["opportunities"] == 0


def wrap(raw, sha, artifacts):
    source = liq.report(raw, sha, artifacts)
    req = scenario.encoded({"schema": 1, "liquidity_report_sha256": source["report_sha256"]})
    return req, preserve.digest(req), raw, sha, artifacts


def test_sparse_and_diagnostic_evidence_not_scored():
    for mode, status in (("normal", "INSUFFICIENT_QUOTE_COVERAGE"),
                         ("conflict", "BLOCKED_BY_QUOTE_DIAGNOSTICS")):
        r = opt.report(*wrap(*fixture(mode)))
        assert r["status"] == status
        assert r["assets"]["BTCUSD"]["comparison"] is None
        assert not r["new_order_authorized"]


class Dense(FakeMT5):
    def copy_ticks_range(self, symbol, start, end, flags):
        return [dict(time=t, time_msc=t*1000, bid=100., ask=100.1, flags=6)
                for t in range(start, end, 5)]


def dense():
    raw, ticks, manifest = run(Dense())
    m = scenario.encoded(manifest)
    req = scenario.encoded({"schema": 1, "start_utc_candidate": START, "end_utc_candidate": END,
                            "assets": [{"source": {"server": "TEST-DEMO", "symbol": "BTCUSD",
                                                   "offset_seconds": OFFSET},
                                        "manifest_sha256": preserve.digest(m)}],
                            "maximum_quote_age_ms": 10000, "maximum_spread_bps": 20,
                            **ASSUMPTIONS})
    return wrap(req, preserve.digest(req), {"BTCUSD": (m, raw, ticks)})


def test_reconstructed_dense_evidence_common_population():
    r = opt.report(*dense())
    assert r["status"] == "HISTORICAL_ADMISSION_COST_REVIEW"
    c = r["assets"]["BTCUSD"]["comparison"]
    assert c["opportunities"] == c["common_selected"] == 20
    assert all(p["selection_fraction"] == 1 for p in c["policies"].values())
    assert c["opportunity_ledger_sha256"] == scenario.sha(c["opportunity_ledger"])
    assert not r["net_expectancy_verified"] and not r["actual_fills_verified"]
    assert r.pop("report_sha256") == scenario.sha(r)


def test_pins_and_original_artifact_tampering():
    req, sha, raw, lsha, artifacts = dense()
    with pytest.raises(ValueError, match="request digest"):
        opt.report(req, "0"*64, raw, lsha, artifacts)
    changed = scenario.encoded({"schema": 1, "liquidity_report_sha256": "0"*64})
    with pytest.raises(ValueError, match="report digest"):
        opt.report(changed, preserve.digest(changed), raw, lsha, artifacts)
    m, projection, ticks = artifacts["BTCUSD"]
    with pytest.raises(ValueError, match="raw digest"):
        opt.report(req, sha, raw, lsha, {"BTCUSD": (m, projection+b" ", ticks)})


def test_exclusive_export(tmp_path, monkeypatch):
    req, sha, raw, lsha, artifacts = dense()
    request = tmp_path/"request.json"
    request.write_bytes(req)
    liquidity = tmp_path/"liquidity.json"
    liquidity.write_bytes(raw)
    folder = tmp_path/"quotes"
    folder.mkdir()
    for name, data in zip(("tick-manifest.json", "raw-quote-projection.csv", "ticks.csv"),
                          artifacts["BTCUSD"], strict=True):
        (folder/name).write_bytes(data)
    out = tmp_path/"report.json"
    monkeypatch.setattr("sys.argv", ["execution", "--request", str(request),
                        "--expected-request-sha256", sha, "--liquidity-request", str(liquidity),
                        "--expected-liquidity-request-sha256", lsha,
                        "--asset", "BTCUSD", str(folder), "--output", str(out)])
    opt.main()
    before = out.read_bytes()
    with pytest.raises(SystemExit) as exc:
        opt.main()
    assert exc.value.code == 2 and out.read_bytes() == before
