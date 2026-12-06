"""Registration contract checks with synthetic evidence only."""
import json

import pytest

from scripts import agent_evaluation_registration as registration
from scripts import agent_integrated_evaluation as qrl
from scripts.strategy_shadow_replay import digest
from tests.test_agent_integrated_evaluation import plan
from tests.test_agent_strategy_ensemble import dataset


def inputs():
    obs, ticks, policy, provenance, limits, _ = dataset()
    manifest = json.loads(provenance)
    source = {k: manifest[k] for k in registration.SOURCE_FIELDS}
    source["symbols"] = ["BTCUSD"]
    return obs, ticks, policy, provenance, limits, qrl.encoded(plan()), qrl.encoded(source)


def freeze(args):
    return registration.registration_bytes(args[2], args[4], args[5], args[6])


def test_registered_evaluation_is_recomputed():
    args = inputs()
    raw = freeze(args)
    assert raw == freeze(args)
    result = registration.evaluate(raw, digest(raw), *args)
    assert result["status"] == "REGISTERED_CONFIGURATION_MATCH"
    assert result["integrated_report"] == qrl.report(*args[:6])
    assert not result["prospective_registration_verified"]
    assert not result["profitability_verified"]
    assert not result["new_order_authorized"]


def test_external_digest_and_exact_configuration_required():
    args = inputs()
    raw = freeze(args)
    with pytest.raises(ValueError, match="digest mismatch"):
        registration.evaluate(raw + b" ", digest(raw), *args)
    changed = (*args[:5], args[5] + b" ", args[6])
    with pytest.raises(ValueError, match="configuration mismatch"):
        registration.evaluate(raw, digest(raw), *changed)
    with pytest.raises(ValueError, match="SHA-256 required"):
        registration.evaluate(raw, "", *args)


def test_source_identity_cannot_be_substituted():
    args = inputs()
    raw = freeze(args)
    manifest = json.loads(args[3])
    manifest["server"] += "-other"
    changed = (*args[:3], qrl.encoded(manifest), *args[4:])
    with pytest.raises(ValueError, match="source identity mismatch"):
        registration.evaluate(raw, digest(raw), *changed)


def test_original_evidence_still_verified():
    args = inputs()
    raw = freeze(args)
    changed = (args[0], args[1] + b"\n", *args[2:])
    with pytest.raises(ValueError, match="digest mismatch"):
        registration.evaluate(raw, digest(raw), *changed)


def test_source_validation_and_duplicate_keys():
    args = inputs()
    source = json.loads(args[6])
    source["symbols"] = ["BTCUSD", "BTCUSD"]
    with pytest.raises(ValueError, match="unique"):
        freeze((*args[:6], qrl.encoded(source)))
    duplicate = args[6].replace(b'"symbols":', b'"symbols":[],"symbols":')
    with pytest.raises(ValueError):
        freeze((*args[:6], duplicate))


def test_freeze_does_not_claim_independent_attestation():
    result = json.loads(freeze(inputs()))
    assert result["status"] == "LOCAL_CONFIGURATION_COMMITMENT"
    assert not result["independent_timestamp_verified"]
    assert not result["official_oos"]
    assert not result["strategy_promotion_authorized"]
