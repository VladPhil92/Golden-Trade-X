"""Offline CMI-02.2 registry tests: no provider requests."""
import copy
import json
from pathlib import Path

import pytest

from scripts import agent_official_context as context


def registry():
    path = Path(__file__).resolve().parents[1] / "config" / "external_financial_sources.v1.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_real_inventory_is_descriptive_and_matches_adapter():
    original = registry()
    prior = copy.deepcopy(original)
    report = context.source_registry_report(original)
    assert original == prior
    assert report == context.source_registry_report(original)
    assert report["source_count"] == 13
    assert report["existing_adapter_count"] == 3
    assert report["review_required_count"] == 10
    assert set(report["instrument_inventory"]["BTCUSD"]) == {r["id"] for r in original["sources"]}
    assert "CRYPTO_NETWORK" not in report["instrument_inventory"]["GOLD"]
    assert not report["network_requests_performed"]
    assert not report["paid_resource_authorized"]
    assert not report["automatic_schedule_authorized"]
    assert not report["training_authorized"]
    assert not report["new_order_authorized"]
    for row in report["sources"]:
        assert not row["automated_activation_authorized"]
        assert not row["live_availability_verified"]
        if row["existing_adapter_match"]:
            assert row["endpoint"] == context.SOURCES[row["id"]][0]
        else:
            assert row["endpoint"] is None


@pytest.mark.parametrize("field,value", [
    ("endpoint", "https://evil.example/feed"),
    ("endpoint", "https://www.federalreserve.gov@evil.example/feed"),
    ("proposed_poll_seconds", 1),
    ("socket_timeout_seconds", True),
    ("max_response_bytes", 1000000.0),
    ("quota_per_day", 10000),
    ("cost_amount", 0),
    ("retention_rights", "APPROVED"),
    ("provider_availability", "AVAILABLE"),
    ("instruments", ["GOLD", "GOLD"]),
    ("topic", "NEWS"),
    ("access", "AUTHENTICATED"),
])
def test_existing_policy_cannot_be_changed(field, value):
    data = registry()
    data["sources"][0][field] = value
    with pytest.raises(ValueError):
        context.source_registry_report(data)


@pytest.mark.parametrize("field,value", [
    ("endpoint", "https://example.org/rss"),
    ("status", "EXISTING_ADAPTER"),
    ("format", "RSS_METADATA"),
    ("proposed_poll_seconds", 300),
    ("cost_currency", "USD"),
    ("access", "PUBLIC_UNAUTHENTICATED"),
])
def test_candidate_cannot_enable_network(field, value):
    data = registry()
    data["sources"][3][field] = value
    with pytest.raises(ValueError):
        context.source_registry_report(data)


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "unknown", "schema", "bad_id"])
def test_invalid_inventory(mutation):
    data = registry()
    if mutation == "duplicate":
        data["sources"].append(copy.deepcopy(data["sources"][0]))
    elif mutation == "missing":
        del data["sources"][0]
    elif mutation == "unknown":
        data["sources"][0]["enabled"] = True
    elif mutation == "schema":
        data["schema"] = True
    else:
        data["sources"][3]["id"] = "https://example.org"
    with pytest.raises(ValueError):
        context.source_registry_report(data)


def test_cli_writes_exclusively_without_network(tmp_path, monkeypatch):
    source = tmp_path / "registry.json"
    source.write_text(json.dumps(registry()), encoding="utf-8")
    target = tmp_path / "report.json"
    monkeypatch.setattr(context, "fetch_feed", lambda _: pytest.fail("network requested"))
    monkeypatch.setattr("sys.argv", ["context", "source-registry", "--registry", str(source),
                                   "--output", str(target)])
    context.main()
    original = target.read_bytes()
    report = json.loads(original)
    assert report["registry_sha256"] == context.digest(source.read_bytes())
    with pytest.raises(SystemExit) as exc:
        context.main()
    assert exc.value.code == 2
    assert target.read_bytes() == original
