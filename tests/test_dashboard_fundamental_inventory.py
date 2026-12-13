"""Offline research inventory projection tests; no network or runtime calls."""
import json
from pathlib import Path

import pytest

from dashboard.fundamental_inventory import present_fundamental_inventory
from dashboard.presentation import Language
from scripts.audit_fundamental_research_seed import audit_seed, CATEGORY_HOSTS
from scripts.agent_official_context import SOURCES


@pytest.fixture
def seed():
    return (Path(__file__).resolve().parents[1] /
            "docs/research/GTX_FUNDAMENTAL_SEED_2026H2.json").read_bytes()


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("provided", [True, False])
def test_inventory_scope(seed, language, provided):
    report = present_fundamental_inventory(seed if provided else None, language)
    assert report["language"] == language.value
    assert report["scope"] == "OFFLINE_RETROSPECTIVE_INVENTORY"
    assert report["data_status"] == ("STRUCTURAL_AUDIT_ONLY" if provided else "NOT_PROVIDED")
    assert {row["id"] for row in report["categories"]} == set(CATEGORY_HOSTS)
    assert {row["id"] for row in report["official_connector_sources"]} == set(SOURCES)
    for row in report["official_connector_sources"]:
        assert row["availability"] == "NOT_CHECKED"
        assert row["latest_publication_utc"] is row["latest_receipt_utc"] is None
    for key in ("source_review_overlay_loaded", "source_claims_verified",
                "historical_coverage_verified", "live_source_verified",
                "training_authorized", "new_order_authorized"):
        assert report[key] is False
    for key in ("current_news_count", "latest_market_impact", "economic_surprise", "decision"):
        assert report[key] is None
    assert report["connection"] == "UNKNOWN"
    if provided:
        audit = audit_seed(seed)
        for key in ("seed_sha256", "record_count", "quarantined_count",
                    "missing_publication_date_count", "causal_replay_eligible_count"):
            assert report[key] == audit[key]
        assert report["asset_mentions"] == audit["asset_counts"]
        assert report["causal_replay_eligible_count"] == 0
        assert sum(row["retrospective_records"] for row in report["categories"]) == report["record_count"]
    else:
        for key in ("seed_sha256", "record_count", "quarantined_count",
                    "missing_publication_date_count", "causal_replay_eligible_count", "asset_mentions"):
            assert report[key] is None
        assert all(row["retrospective_records"] is None for row in report["categories"])


def test_bilingual_labels(seed):
    es = present_fundamental_inventory(seed, Language.ES)
    en = present_fundamental_inventory(seed, Language.EN)
    for key in ("categories", "official_connector_sources"):
        for a, b in zip(es[key], en[key]):
            assert a["id"] == b["id"]
            assert a["label"] != b["label"]
    assert es["notice"] != en["notice"]


@pytest.mark.parametrize(("field", "value"), [
    ("eligible_for_causal_replay", True),
    ("eligible_for_execution", True),
    ("received_at_utc", "2026-12-13T00:00:00Z"),
    ("available_at_utc", "2026-12-13T00:00:00Z"),
])
def test_reject_promotion(seed, field, value):
    doc = json.loads(seed)
    doc["events"][0][field] = value
    with pytest.raises(ValueError):
        present_fundamental_inventory(json.dumps(doc).encode())


@pytest.mark.parametrize("raw", [b"", b"{}", b'{"a":1,"a":2}', b"not-json"])
def test_invalid_seed_rejected(raw):
    with pytest.raises(ValueError):
        present_fundamental_inventory(raw)


@pytest.mark.parametrize("raw", ["{}", {}, [], True])
def test_untyped_data_rejected(raw):
    with pytest.raises(TypeError):
        present_fundamental_inventory(raw)


def test_untyped_language_rejected():
    with pytest.raises(TypeError):
        present_fundamental_inventory(language="es")


def test_projection_isolation_and_no_cache(seed):
    report = present_fundamental_inventory(seed)
    report["categories"][0]["retrospective_records"] = 999
    report["training_authorized"] = True
    fresh = present_fundamental_inventory(seed)
    assert fresh["training_authorized"] is False
    assert fresh["categories"][0]["retrospective_records"] != 999
    assert present_fundamental_inventory()["record_count"] is None


def test_known_zero_distinct_from_missing(seed):
    doc = json.loads(seed)
    doc["events"] = [doc["events"][0]]
    result = present_fundamental_inventory(json.dumps(doc).encode())
    assert result["record_count"] == 1
    assert sum(row["retrospective_records"] == 0 for row in result["categories"]) == 3
    assert all(row["retrospective_records"] is None
               for row in present_fundamental_inventory()["categories"])
