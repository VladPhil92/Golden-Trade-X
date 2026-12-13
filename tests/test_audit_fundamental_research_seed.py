"""Offline regression coverage for quarantined retrospective research data."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.audit_fundamental_research_seed import audit_seed, MAX_BYTES

SEED = Path(__file__).resolve().parents[1] / "docs/research/GTX_FUNDAMENTAL_SEED_2026H2.json"


@pytest.fixture
def seed():
    return json.loads(SEED.read_bytes())


def encode(value):
    return json.dumps(value).encode("utf-8")


def test_committed_seed():
    raw = SEED.read_bytes()
    report = audit_seed(raw)
    assert report["seed_sha256"] == hashlib.sha256(raw).hexdigest()
    assert report["record_count"] == report["quarantined_count"] == 10
    assert report["missing_publication_date_count"] == 3
    assert report["category_counts"] == {
        "monetary_policy": 3, "inflation": 1, "gold_market_review": 3, "btc_etf_flows": 3
    }
    assert report["asset_counts"] == {"XAUUSD": 7, "BTCUSD": 7, "BTCUSDT": 7}
    assert report["causal_replay_eligible_count"] == 0
    for key in ("source_claims_verified", "historical_coverage_verified",
                "training_authorized", "new_order_authorized"):
        assert report[key] is False
    assert SEED.read_bytes() == raw
    assert audit_seed(raw) == report


@pytest.mark.parametrize(("field", "value"), [
    ("eligible_for_causal_replay", True),
    ("eligible_for_execution", True),
    ("eligible_for_execution", 0),
    ("received_at_utc", "2026-09-16T18:00:00Z"),
    ("available_at_utc", "2026-09-16T18:00:00Z"),
    ("evidence_status", "VERIFIED"),
    ("published_date", "2026-12-14"),
    ("published_date", "2026-09-15"),
    ("event_date", "2026-06-12"),
    ("event_date", "20260916"),
    ("source", "https://www.federalreserve.gov.evil.example/a"),
    ("source", "http://www.federalreserve.gov/a"),
    ("source", "https://www.federalreserve.gov@evil.example/a"),
    ("source", "https://www.bls.gov/a"),
    ("category", "unknown"),
    ("assets", ["BTCUSD", "BTCUSD"]),
    ("assets", ["GOLD"]),
    ("facts", {"test": True}),
    ("facts", {"test": float("inf")}),
    ("hypothesis", ""),
    ("reference_month", "2027-01"),
    ("reference_months", []),
])
def test_reject_bad_event(seed, field, value):
    seed["events"][0][field] = value
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_missing_required_key(seed):
    del seed["events"][0]["received_at_utc"]
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_duplicate_id(seed):
    seed["events"].append(copy.deepcopy(seed["events"][0]))
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_ambiguous_months(seed):
    seed["events"][4]["reference_months"] = ["2026-06"]
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_unknown_event_field(seed):
    seed["events"][0]["live_signal"] = "BUY"
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_overflow_float(seed):
    seed["events"][0]["facts"] = {"overflow": 1}
    raw = encode(seed).replace(b'"overflow": 1', b'"overflow": 1e400')
    with pytest.raises(ValueError):
        audit_seed(raw)


@pytest.mark.parametrize("raw", [b"", b"x" * (MAX_BYTES + 1), b'{"x":1,"x":2}', b'{"x":NaN}'])
def test_invalid_bytes(raw):
    with pytest.raises(ValueError):
        audit_seed(raw)


def test_boolean_schema(seed):
    seed["schema_version"] = True
    with pytest.raises(ValueError):
        audit_seed(encode(seed))


def test_missing_publication_remains_unknown(seed):
    seed["events"][0]["published_date"] = None
    report = audit_seed(encode(seed))
    assert report["missing_publication_date_count"] == 4
    assert report["causal_replay_eligible_count"] == 0
    assert report["training_authorized"] is False
