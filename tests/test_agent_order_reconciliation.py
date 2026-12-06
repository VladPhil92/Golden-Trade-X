"""Offline reconciliation tests; no account access."""
import copy
import json
import pytest
from scripts.agent_order_reconciliation import report
from scripts.agent_risk_reservation import VERSION, initialize, apply, status

NOW = 1800000000


@pytest.fixture
def case(tmp_path):
    db = tmp_path/"reservations.sqlite"
    initialize(db, {"model": VERSION, "scope_id": "test",
                    "limits": {"risk_per_position_bps": 50, "max_symbol_risk_bps": 100,
                               "max_portfolio_risk_bps": 100, "max_concurrent_positions": 3}}, NOW)
    apply(db, "reserve-a", {"operation": "RESERVE", "reservation_id": "a",
                           "symbol": "BTCUSD", "risk_bps": 50}, NOW+1)
    snap = {"schema": 1, "scope_id": "test", "ledger_checkpoint": status(db)["checkpoint"],
            "observed_at": NOW+2, "account_mode": "HEDGING", "source_type": "SYNTHETIC",
            "coverage_complete_declared": True,
            "bindings": [{"reservation_id": "a", "order_ticket": "101",
                          "side": "BUY", "requested_units": 20000}],
            "orders": [{"ticket": "101", "symbol": "BTCUSD", "side": "BUY",
                        "requested_units": 20000, "remaining_units": 0, "state": "FILLED"}],
            "deals": [{"ticket": "201", "order_ticket": "101", "position_id": "301",
                       "symbol": "BTCUSD", "side": "BUY", "entry": "IN", "volume_units": 10000},
                      {"ticket": "202", "order_ticket": "101", "position_id": "301",
                       "symbol": "BTCUSD", "side": "BUY", "entry": "IN", "volume_units": 10000}],
            "positions": [{"identifier": "301", "ticket": "401", "symbol": "BTCUSD",
                           "side": "BUY", "volume_units": 20000}]}
    return db, snap


def run(db, snap):
    return report(db, json.dumps(snap).encode())


def test_consistent_fields_do_not_grant_authority(case):
    db, snap = case
    before = status(db)
    r = run(db, snap)
    assert r["status"] == "OBSERVED_FIELDS_CONSISTENT"
    assert r["findings"][0]["opening_deal_units_observed"] == 20000
    assert r["retained_nominal_risk_bps"] == 50
    assert not r["broker_reconciliation_verified"]
    assert not r["reservation_release_authorized"] and not r["new_order_authorized"]
    assert status(db) == before


def test_partial_fills_keep_risk(case):
    db, snap = case
    snap["orders"][0].update(state="PARTIAL", remaining_units=10000)
    snap["deals"].pop()
    snap["positions"][0]["volume_units"] = 10000
    r = run(db, snap)
    assert r["findings"][0]["flags"] == ["ORDER_NOT_TERMINAL"]
    assert r["retained_nominal_risk_bps"] == 50


def test_order_deal_disagreement(case):
    db, snap = case
    snap["deals"].pop()
    flags = run(db, snap)["findings"][0]["flags"]
    assert "ORDER_DEAL_VOLUME_MISMATCH" in flags
    assert "POSITION_VOLUME_REQUIRES_RECONCILIATION" in flags


def test_absence_is_not_closure(case):
    db, snap = case
    snap["positions"] = []
    r = run(db, snap)
    assert "POSITION_ABSENT_OR_CLOSED_UNKNOWN" in r["findings"][0]["flags"]
    assert r["retained_nominal_risk_bps"] == 50


def test_external_close_does_not_auto_release(case):
    db, snap = case
    snap["deals"].append({"ticket": "203", "order_ticket": "999", "position_id": "301",
                          "symbol": "BTCUSD", "side": "SELL", "entry": "OUT",
                          "volume_units": 10000})
    snap["positions"][0]["volume_units"] = 10000
    r = run(db, snap)
    assert "POSITION_HISTORY_REQUIRES_RECONCILIATION" in r["findings"][0]["flags"]
    assert r["unmatched_observation_ids"]["deals"] == ["203"]
    assert not r["reservation_release_authorized"]


def test_no_binding_no_guessing(case):
    db, snap = case
    snap["bindings"] = []
    r = run(db, snap)
    assert "NO_EXPLICIT_ORDER_BINDING" in r["findings"][0]["flags"]
    assert r["unmatched_observation_ids"] == {"orders": ["101"], "deals": ["201", "202"],
                                             "positions": ["301"]}


def test_incomplete_coverage_and_missing_order(case):
    db, snap = case
    snap["orders"] = []
    snap["coverage_complete_declared"] = False
    flags = run(db, snap)["findings"][0]["flags"]
    assert "ORDER_NOT_OBSERVED" in flags
    assert "COVERAGE_NOT_DECLARED_COMPLETE" in flags


def test_identity_and_overfill_mismatch(case):
    db, snap = case
    snap["deals"][0]["symbol"] = "GOLD"
    snap["deals"][0]["volume_units"] = 20001
    flags = run(db, snap)["findings"][0]["flags"]
    assert "DEAL_IDENTITY_MISMATCH" in flags
    assert "FILLED_VOLUME_EXCEEDS_REQUEST" in flags


@pytest.mark.parametrize("kind", ["orders", "deals", "positions"])
def test_duplicate_identities_rejected(case, kind):
    db, snap = case
    snap[kind].append(copy.deepcopy(snap[kind][0]))
    with pytest.raises(ValueError, match="duplicate"):
        run(db, snap)


@pytest.mark.parametrize("value", [True, 101, "0", "001", "18446744073709551616"])
def test_ticket_representation_strict(case, value):
    db, snap = case
    snap["bindings"][0]["order_ticket"] = value
    with pytest.raises(ValueError, match="ticket"):
        run(db, snap)


def test_stale_checkpoint_rejected(case):
    db, snap = case
    apply(db, "uncertain", {"operation": "MARK_UNCERTAIN", "reservation_id": "a"}, NOW+2)
    with pytest.raises(ValueError, match="checkpoint mismatch"):
        run(db, snap)


def test_scope_account_mode_and_chronology(case):
    db, snap = case
    for field, value, reason in (("scope_id", "other", "scope mismatch"),
                                 ("account_mode", "NETTING", "hedging"),
                                 ("observed_at", NOW, "precedes")):
        with pytest.raises(ValueError, match=reason):
            run(db, dict(snap, **{field: value}))


def test_non_integer_volume_and_inconsistent_state(case):
    db, snap = case
    snap["orders"][0]["remaining_units"] = True
    with pytest.raises(ValueError, match="volume"):
        run(db, snap)
    snap["orders"][0]["remaining_units"] = 1
    with pytest.raises(ValueError, match="volume/state"):
        run(db, snap)


def test_duplicate_json_keys(case):
    db, snap = case
    with pytest.raises(ValueError, match="duplicate JSON key"):
        report(db, b'{"schema":1,'+json.dumps(snap).encode()[1:])


def test_multiple_reservations_claiming_same_position(case):
    db, snap = case
    apply(db, "reserve-b", {"operation": "RESERVE", "reservation_id": "b",
                           "symbol": "BTCUSD", "risk_bps": 50}, NOW+2)
    snap["ledger_checkpoint"] = status(db)["checkpoint"]
    snap["bindings"].append(dict(snap["bindings"][0], reservation_id="b", order_ticket="102"))
    snap["orders"].append(dict(snap["orders"][0], ticket="102"))
    snap["deals"].append(dict(snap["deals"][0], ticket="203", order_ticket="102", volume_units=20000))
    r = run(db, snap)
    assert all("POSITION_CLAIMED_BY_MULTIPLE_RESERVATIONS" in f["flags"] for f in r["findings"])
    assert r["retained_nominal_risk_bps"] == 100
