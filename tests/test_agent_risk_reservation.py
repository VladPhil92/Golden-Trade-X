"""Research reservation concurrency, idempotency and integrity regressions."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Barrier

import pytest

from scripts.agent_memory import Journal
from scripts.agent_risk_reservation import (
    VERSION, apply, initialize, status, validate_config,
)

NOW = 1800000000


def config(**overrides):
    return {"model": VERSION, "scope_id": "synthetic-session",
            "limits": dict(dict(risk_per_position_bps=50, max_symbol_risk_bps=50,
                                max_portfolio_risk_bps=100, max_concurrent_positions=3),
                           **overrides)}


@pytest.fixture
def db(tmp_path):
    p = tmp_path/"reservation.sqlite"
    initialize(p, config(), NOW)
    return p


def reserve(p, ident, symbol="BTCUSD", risk=50, event_id=None):
    return apply(p, event_id or "reserve-"+ident,
                 {"operation": "RESERVE", "reservation_id": ident,
                  "symbol": symbol, "risk_bps": risk}, NOW+1)


def action(p, op, ident=None, **extra):
    req = {"operation": op, **extra}
    if ident is not None:
        req["reservation_id"] = ident
    return apply(p, op+"-"+(ident or "global"), req, NOW+1)


def test_atomic_competing_writers_same_symbol(db):
    barrier = Barrier(8)
    def compete(i):
        barrier.wait(timeout=10)
        return reserve(db, str(i))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(compete, range(8)))
    assert sum(r["recorded_event"]["output"]["reason"] == "SIMULATED_RESERVATION_HELD"
               for r in results) == 1
    s = status(db)
    assert s["usage"] == {"active_count": 1, "reserved_bps": 50, "by_symbol_bps": {"BTCUSD": 50}}
    assert s["checkpoint"]["seq"] == 9
    assert not s["actual_risk_reserved"] and not s["new_order_authorized"]


def test_atomic_total_cap_cross_symbol(db):
    barrier = Barrier(3)
    def compete(symbol):
        barrier.wait(timeout=10)
        return reserve(db, symbol, symbol)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(compete, ["BTCUSD", "GOLD", "EURUSD"]))
    s = status(db)
    assert s["usage"]["active_count"] == 2
    assert s["usage"]["reserved_bps"] == 100
    assert sum(r["reason"] == "PORTFOLIO_RISK_LIMIT" for r in s["reservations"].values()) == 1


def test_duplicate_event_and_conflicting_identity(db):
    first = reserve(db, "a")
    retry = reserve(db, "a")
    assert retry["idempotent"] and retry["recorded_event"] == first["recorded_event"]
    assert retry["historical_result_only"]
    with pytest.raises(ValueError, match="conflicting event identity"):
        reserve(db, "a", risk=25)
    with pytest.raises(ValueError, match="already consumed"):
        reserve(db, "a", event_id="new-event")
    assert status(db)["checkpoint"]["seq"] == 2


def test_uncertain_keeps_risk_until_simulated_resolution(db):
    reserve(db, "a")
    action(db, "MARK_UNCERTAIN", "a")
    assert status(db)["reservations"]["a"]["status"] == "UNCERTAIN"
    with pytest.raises(ValueError, match="state transition"):
        action(db, "CANCEL_HELD", "a")
    reserve(db, "b")
    assert status(db)["reservations"]["b"]["status"] == "REJECTED"
    action(db, "RESOLVE_SIMULATED", "a", evidence_id="fake-evidence")
    assert status(db)["usage"]["reserved_bps"] == 0
    reserve(db, "c")
    assert status(db)["usage"]["reserved_bps"] == 50
    assert not status(db)["broker_reconciliation_verified"]


def test_halt_blocks_new_but_allows_release(db):
    reserve(db, "a")
    action(db, "HALT")
    with pytest.raises(ValueError, match="halted"):
        reserve(db, "b")
    action(db, "CANCEL_HELD", "a")
    s = status(db)
    assert s["halted"] and s["usage"]["reserved_bps"] == 0
    assert reserve(db, "a")["idempotent"]
    assert status(db)["halted"]


def test_per_position_and_concurrent_limits(tmp_path):
    p = tmp_path/"limited.sqlite"
    initialize(p, config(max_concurrent_positions=1), NOW)
    reserve(p, "too-large", risk=51)
    reserve(p, "valid")
    reserve(p, "other", "GOLD")
    r = status(p)["reservations"]
    assert r["too-large"]["reason"] == "PER_POSITION_LIMIT"
    assert r["other"]["reason"] == "CONCURRENT_POSITION_LIMIT"


def test_failed_transition_rolls_back(db):
    reserve(db, "a")
    before = status(db)
    with pytest.raises(ValueError, match="state transition"):
        action(db, "RESOLVE_SIMULATED", "a", evidence_id="unverified")
    assert status(db) == before


def test_reopen_preserves_reservations_and_no_expiry(db):
    reserve(db, "a")
    action(db, "MARK_UNCERTAIN", "a")
    reopened = status(db)
    assert reopened["usage"]["reserved_bps"] == 50
    with pytest.raises(ValueError, match="clock regression"):
        apply(db, "old", {"operation": "HALT"}, NOW-1)
    assert status(db) == reopened


def test_existing_db_not_overwritten_and_other_journal_rejected(tmp_path, db):
    before = status(db)
    with pytest.raises(FileExistsError):
        initialize(db, config(), NOW)
    assert status(db) == before
    other = tmp_path/"agent-memory.sqlite"
    journal = Journal(other)
    journal.initialize({"agent_id": "research"}, NOW)
    history = journal.history()
    with pytest.raises(ValueError, match="config"):
        reserve(other, "a")
    assert journal.history() == history


@pytest.mark.parametrize("risk", [True, 0, -1, 1.5, 10001])
def test_invalid_risk(db, risk):
    with pytest.raises(ValueError, match="nominal risk"):
        reserve(db, "a", risk=risk)
    assert status(db)["checkpoint"]["seq"] == 1


def test_invalid_config_and_request_fields(db):
    with pytest.raises(ValueError, match="positive integers"):
        validate_config(config(risk_per_position_bps=True))
    with pytest.raises(ValueError, match="inconsistent"):
        validate_config(config(max_symbol_risk_bps=25))
    with pytest.raises(ValueError, match="request fields"):
        apply(db, "bad", {"operation": "HALT", "allow_orders": True}, NOW+1)
    assert status(db)["checkpoint"]["seq"] == 1


def test_hash_corruption_fails_closed(db):
    reserve(db, "a")
    conn = sqlite3.connect(db)
    try:
        conn.execute("DROP TRIGGER events_no_update")
        conn.execute("UPDATE events SET event_hash=? WHERE seq=2", ("f"*64,))
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(ValueError, match="hash mismatch"):
        status(db)
    with pytest.raises(ValueError, match="hash mismatch"):
        reserve(db, "b")


def test_concurrent_retries_commit_only_once(db):
    barrier = Barrier(4)
    def compete(_):
        barrier.wait(timeout=10)
        return reserve(db, "same")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(compete, range(4)))
    assert sum(not r["idempotent"] for r in results) == 1
    assert all(r["recorded_event"] == results[0]["recorded_event"] for r in results)
    assert status(db)["checkpoint"]["seq"] == 2


def test_rejected_identity_cannot_be_reused_after_capacity_freed(db):
    reserve(db, "a")
    reserve(db, "b")
    action(db, "CANCEL_HELD", "a")
    assert reserve(db, "b")["recorded_event"]["output"]["reason"] == "SYMBOL_RISK_LIMIT"
    with pytest.raises(ValueError, match="already consumed"):
        reserve(db, "b", event_id="new-b")
    assert status(db)["usage"]["reserved_bps"] == 0


def test_semantic_replay_rejects_validly_hashed_inconsistent_event(db):
    reserve(db, "a")
    journal = Journal(db)
    def inconsistent(config, previous):
        # Hash-chain integrity alone is insufficient.
        return dict(previous, usage={"active_count": 0, "reserved_bps": 0,
                                     "by_symbol_bps": {}})
    journal.transact("bad", "CYCLE", NOW+1,
                     {"operation": "MARK_UNCERTAIN", "reservation_id": "a"}, inconsistent)
    assert len(journal.history()) == 3
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        status(db)
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        reserve(db, "b")


def test_semantic_validator_checks_history_inside_writer_transaction(db, monkeypatch):
    reserve(db, "a")
    original = Journal.transact
    def inject(journal, *args, **kwargs):
        # A cooperating-domain violation arrives just before acquiring the lock.
        original(journal, "bad-race", "CYCLE", NOW+1,
                 {"operation": "MARK_UNCERTAIN", "reservation_id": "a"},
                 lambda config, previous: dict(previous, reason="inconsistent"))
        return original(journal, *args, **kwargs)
    monkeypatch.setattr(Journal, "transact", inject)
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        reserve(db, "a")
    assert len(Journal(db).history()) == 3


def test_domain_validator_rejects_invalid_append_before_commit(db):
    from scripts.agent_risk_reservation import validate_history
    reserve(db, "a")
    before = status(db)
    with pytest.raises(ValueError, match="semantic replay mismatch"):
        Journal(db).transact("invalid-output", "CYCLE", NOW+1,
                             {"operation": "MARK_UNCERTAIN", "reservation_id": "a"},
                             lambda config, previous: dict(previous, reason="bad"),
                             validate_history=validate_history)
    assert status(db) == before
