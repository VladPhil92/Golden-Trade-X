"""Frozen joint synthetic stress regressions; no market access."""
import pytest

from scripts import agent_capital_preservation as cp
from scripts import agent_portfolio_stress_validation as stress
from scripts import agent_capture_evidence_preservation as preserve
from scripts import agent_scenario_intelligence as scenario
from tests.test_agent_capital_preservation import config, reserve, assess, NOW


@pytest.fixture
def db(tmp_path):
    path = tmp_path/"stress.sqlite"
    cp.initialize(path, config(), NOW)
    return path


def inputs(db):
    obj = {"schema": 1, "source_type": "SYNTHETIC", "checkpoint": cp.status(db)["checkpoint"],
           "quote_assumptions": {s: {"spread_bps": 10, "assumed_slippage_bps_per_side": 2,
                                     "assumed_commission_bps_roundtrip": 1}
                                 for s in ("BTCUSD", "GOLD")}}
    raw = scenario.encoded(obj)
    return raw, preserve.digest(raw)


def test_joint_cost_arithmetic_and_no_double_count(db):
    reserve(db, "a")
    reserve(db, "b", symbol="GOLD")
    result = stress.report(*inputs(db), db)
    assert result["status"] == "SYNTHETIC_STRESS_BREACH"
    c = result["comparison"]
    rows = {r["scenario"]: r for r in c["cases"]}
    base = rows["JOINT_BASE"]
    assert base["indicative_equity_cents"] == 99970
    assert base["declared_cost_by_symbol_cents"] == {"BTCUSD": 15, "GOLD": 15}
    assert rows["JOINT_EXTREME"]["mark_loss_by_symbol_cents"] == {"BTCUSD": 3000, "GOLD": 3000}
    assert rows["ISOLATED_BTCUSD"]["mark_loss_by_symbol_cents"]["GOLD"] == 0
    assert c["cases_sha256"] == scenario.sha(c["cases"])
    assert not result["new_order_authorized"]
    assert result.pop("report_sha256") == scenario.sha(result)


def test_missing_quotes_suppress_and_keep_reservations(db):
    reserve(db, "a")
    c = stress.report(*inputs(db), db)["comparison"]
    outage = c["cases"][-1]
    assert outage["verdict"] == "BLOCKED"
    assert outage["indicative_equity_cents"] is None and outage["free_margin_cents"] is None
    assert c["reserved_risk"]["reserved_bps"] == 50
    assert c["quote_outage_fail_closed"]
    assert cp.status(db)["snapshot"]["notionals_cents"] == {"a": 10000}


def test_absent_snapshot_and_zero_exposure(db):
    assert stress.report(*inputs(db), db)["comparison"] is None
    assess(db, "empty", 100000)
    result = stress.report(*inputs(db), db)
    assert result["status"] == "NO_SYNTHETIC_EXPOSURE"
    assert result["comparison"]["quote_outage_fail_closed"] is None
    reserve(db, "a")
    cp.apply(db, "uncertain", {"operation": "MARK_UNCERTAIN", "reservation_id": "a"}, NOW+1)
    assert stress.report(*inputs(db), db)["comparison"] is None


def test_exact_checkpoint_and_request_pin(db):
    reserve(db, "a")
    raw, sha = inputs(db)
    with pytest.raises(ValueError, match="digest"):
        stress.report(raw, "0"*64, db)
    assess(db, "later", 100000)
    with pytest.raises(ValueError, match="later events"):
        stress.report(raw, sha, db)


def test_protective_state_and_inventory(db):
    reserve(db, "a")
    assess(db, "loss", 90000)
    r = stress.report(*inputs(db), db)
    assert all("EXISTING_PROTECTIVE_STATE" in row["flags"] for row in r["comparison"]["cases"])
    raw, _ = inputs(db)
    req = stress.forward.parse(raw, stress.MAX_INPUT)
    del req["quote_assumptions"]["GOLD"]
    raw = scenario.encoded(req)
    with pytest.raises(ValueError, match="exact portfolio"):
        stress.report(raw, preserve.digest(raw), db)


def test_exclusive_output_and_read_only(db, tmp_path, monkeypatch):
    reserve(db, "a")
    raw, sha = inputs(db)
    req = tmp_path/"request.json"
    req.write_bytes(raw)
    out = tmp_path/"report.json"
    before = cp.status(db)
    monkeypatch.setattr("sys.argv", ["stress", "--db", str(db), "--request", str(req),
                                   "--expected-request-sha256", sha, "--output", str(out)])
    stress.main()
    saved = out.read_bytes()
    with pytest.raises(SystemExit) as exc:
        stress.main()
    assert exc.value.code == 2 and out.read_bytes() == saved
    assert cp.status(db) == before
