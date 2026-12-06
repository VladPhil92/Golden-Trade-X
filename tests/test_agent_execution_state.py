"""Offline lifecycle regression tests, no actual broker requests."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from scripts import agent_execution_state as es
from scripts import agent_risk_reservation as risk
from scripts.agent_memory import Journal

NOW = 1800000000


@pytest.fixture
def db(tmp_path):
    path = tmp_path/"lifecycle.sqlite"
    es.initialize(path, {"model": es.VERSION, "risk_config": {
        "model": risk.VERSION, "scope_id": "test", "limits": {
            "risk_per_position_bps": 50, "max_symbol_risk_bps": 50,
            "max_portfolio_risk_bps": 100, "max_concurrent_positions": 2}}}, NOW)
    return path


def event(db, event_id, op, ident="a", **extra):
    req = {"operation": op, **extra}
    if op != "HALT":
        req["intent_id"] = ident
    return es.apply(db, event_id, req, NOW+1)


def prepare(db, ident="a", **extra):
    req = dict(symbol="BTCUSD", side="BUY", requested_units=20000, risk_bps=50)
    req.update(extra)
    return event(db, "prepare-"+ident, "PREPARE", ident, **req)


def attempt(db, ident="a"):
    return event(db, "attempt-"+ident, "RECORD_ATTEMPT", ident)


def receipt(db, ident="a", eid="r1", outcome="PARTIAL", ticket="101", filled=10000):
    return event(db, "receipt-"+eid, "OBSERVE_SYNTHETIC", ident, evidence_id=eid,
                 outcome=outcome, order_ticket=ticket, filled_units=filled)


def test_attempt_and_risk_state_atomic(db):
    prepare(db)
    attempt(db)
    s = es.status(db)
    assert s["intents"]["a"]["status"] == "ATTEMPT_RECORDED"
    assert s["usage"]["reserved_bps"] == 50
    assert Journal(db).history()[-1]["output"]["risk_state"]["reservations"]["a"]["status"] == "UNCERTAIN"
    assert not s["new_order_authorized"]
    assert attempt(db)["idempotent"]
    with pytest.raises(ValueError, match="already recorded"):
        event(db, "another-attempt", "RECORD_ATTEMPT")


def test_partial_then_unknown_then_full_retains_risk(db):
    prepare(db)
    attempt(db)
    receipt(db)
    receipt(db, eid="r2", outcome="UNKNOWN")
    receipt(db, eid="r3", outcome="FILLED", filled=20000)
    assert es.status(db)["usage"]["reserved_bps"] == 50
    assert es.status(db)["intents"]["a"]["filled_units"] == 20000
    with pytest.raises(ValueError, match="receipt not allowed"):
        receipt(db, eid="r4")
    event(db, "resolve", "RESOLVE_SYNTHETIC", evidence_id="synthetic-close")
    assert es.status(db)["usage"]["reserved_bps"] == 0
    assert es.status(db)["intents"]["a"]["status"] == "RESOLVED_SYNTHETIC"
    assert attempt(db)["historical_result_only"]


def test_unknown_does_not_allow_cancel_or_new_attempt(db):
    prepare(db)
    attempt(db)
    receipt(db, outcome="UNKNOWN", ticket=None, filled=0)
    with pytest.raises(ValueError, match="unattempted"):
        event(db, "cancel", "CANCEL_PREPARED")
    before = es.status(db)
    with pytest.raises(ValueError, match="unknown receipt"):
        receipt(db, eid="r2", outcome="UNKNOWN", filled=1)
    assert es.status(db) == before
    prepare(db, "b")
    assert es.status(db)["intents"]["b"]["status"] == "RISK_REJECTED"


def test_halt_prevents_attempt_but_allows_review(db):
    prepare(db)
    prepare(db, "b", symbol="GOLD")
    attempt(db)
    event(db, "halt", "HALT")
    with pytest.raises(ValueError, match="attempt forbidden"):
        attempt(db, "b")
    event(db, "cancel-b", "CANCEL_PREPARED", "b")
    receipt(db, outcome="REJECTED", ticket=None, filled=0)
    assert es.status(db)["usage"]["reserved_bps"] == 50
    event(db, "resolve", "RESOLVE_SYNTHETIC", evidence_id="review")
    assert es.status(db)["halted"]
    assert es.status(db)["usage"]["reserved_bps"] == 0


@pytest.mark.parametrize("outcome,ticket,filled,reason", [
    ("PARTIAL", "101", 20000, "inconsistent"),
    ("FILLED", "101", 10000, "inconsistent"),
    ("PLACED", None, 0, "inconsistent"),
    ("FILLED", "101", 20001, "excessive"),
    ("UNKNOWN", "101", 10000, "unknown receipt"),
])
def test_inconsistent_receipt_rolls_back(db, outcome, ticket, filled, reason):
    prepare(db)
    attempt(db)
    before = es.status(db)
    with pytest.raises(ValueError, match=reason):
        receipt(db, outcome=outcome, ticket=ticket, filled=filled)
    assert es.status(db) == before


def test_identity_and_fill_cannot_regress(db):
    prepare(db)
    attempt(db)
    receipt(db)
    with pytest.raises(ValueError, match="identity changed"):
        receipt(db, eid="r2", ticket="102")
    with pytest.raises(ValueError, match="nonmonotonic"):
        receipt(db, eid="r2", filled=9999)
    with pytest.raises(ValueError, match="evidence identity"):
        event(db, "resolve", "RESOLVE_SYNTHETIC", evidence_id="r1")


def test_competing_preparations(db):
    barrier = Barrier(4)
    def run(i):
        barrier.wait(timeout=10)
        return prepare(db, str(i))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(run, range(4)))
    s = es.status(db)
    assert s["usage"]["reserved_bps"] == 50
    assert sum(i["status"] == "PREPARED" for i in s["intents"].values()) == 1


def test_domain_replay_rejects_inconsistent_event(db):
    prepare(db)
    Journal(db).transact("bad", "CYCLE", NOW+1,
                         {"operation": "HALT"}, lambda c, p: p)
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        es.status(db)
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        attempt(db)


def test_reconciliation_bound_to_checkpoint_and_intent(db):
    prepare(db)
    attempt(db)
    receipt(db, outcome="FILLED", filled=20000)
    before = es.status(db)
    snap = {"schema": 1, "scope_id": "test", "ledger_checkpoint": before["checkpoint"],
            "observed_at": NOW+1, "account_mode": "HEDGING", "source_type": "SYNTHETIC",
            "coverage_complete_declared": True,
            "bindings": [{"reservation_id": "a", "order_ticket": "101",
                          "side": "BUY", "requested_units": 20000}],
            "orders": [{"ticket": "101", "symbol": "BTCUSD", "side": "BUY",
                        "requested_units": 20000, "remaining_units": 0, "state": "FILLED"}],
            "deals": [{"ticket": "201", "order_ticket": "101", "position_id": "301",
                       "symbol": "BTCUSD", "side": "BUY", "entry": "IN", "volume_units": 20000}],
            "positions": [{"identifier": "301", "ticket": "401", "symbol": "BTCUSD",
                           "side": "BUY", "volume_units": 20000}]}
    def run():
        return es.reconciliation_report(db, json.dumps(snap).encode())
    r = run()
    assert r["status"] == "OBSERVED_FIELDS_CONSISTENT"
    assert not r["reservation_release_authorized"] and not r["state_transition_performed"]
    snap["deals"][0]["volume_units"] = 10000
    assert "SYNTHETIC_RECEIPT_VOLUME_MISMATCH" in run()["findings"][0]["flags"]
    snap["bindings"][0]["order_ticket"] = "999"
    with pytest.raises(ValueError, match="binding differs"):
        run()
    snap["bindings"][0]["order_ticket"] = "101"
    assert es.status(db) == before
    event(db, "halt", "HALT")
    with pytest.raises(ValueError, match="checkpoint mismatch"):
        run()
