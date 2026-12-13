"""Offline diagnostic examples; no device probes or external reports."""
import pytest

from dashboard.diagnostic_guidance import Example, diagnostic_examples, present_example
from dashboard.presentation import Language
from scripts.agent_system_health import assess


@pytest.mark.parametrize("example", list(Example))
@pytest.mark.parametrize("language", list(Language))
def test_example_is_not_detected_incident(example, language):
    report = present_example(example, language)
    assert report["code"] == example.value
    assert report["language"] == language.value
    assert report["scope"] == "SYNTHETIC_DIAGNOSTIC_EXAMPLE"
    assert report["title"] and report["interpretation"] and report["review_guidance"]
    assert report["notice"]
    assert report["actual_incident_confirmed"] is False
    assert report["observed_at_utc"] is None
    assert report["connection"] == "UNKNOWN"
    for key in ("automatic_recovery_authorized", "new_order_authorized",
                "resource_acquisition_authorized"):
        assert report[key] is False


@pytest.mark.parametrize("example", list(Example))
def test_bilingual_copy(example):
    es = present_example(example, Language.ES)
    en = present_example(example, Language.EN)
    for key in ("title", "interpretation", "review_guidance", "notice"):
        assert es[key] != en[key]
    assert es["category"] == en["category"]


def test_registry_and_mutation_isolation():
    assert len(diagnostic_examples()) == len(set(diagnostic_examples())) == 15
    report = present_example(Example.SESSION_BLOCKED)
    report["actual_incident_confirmed"] = True
    assert present_example(Example.SESSION_BLOCKED)["actual_incident_confirmed"] is False


@pytest.mark.parametrize(("example", "language"), [
    ("HIGH_MEMORY_USAGE", Language.ES),
    (Example.HIGH_MEMORY_USAGE, "es"),
    ({"status": "HIGH_MEMORY_USAGE"}, Language.ES),
])
def test_untyped_input_rejected(example, language):
    with pytest.raises(TypeError):
        present_example(example, language)


def test_examples_cover_existing_monitor_flags_with_synthetic_inputs():
    """Use the existing pure assess function; never invoke the health probe."""
    now = 1800000000
    missing = {"cpu_used_percent": None, "memory": None,
               "journal_volume": None, "pid_status": "PID_UNVERIFIED"}
    busy = {"cpu_used_percent": 90, "memory": {"used_percent": 90},
            "journal_volume": {"used_percent": 91, "available_bytes": 0},
            "pid_status": "PID_OBSERVED"}
    journal = {"verification": "HASH_CHAIN_VERIFIED", "state": "CAUTIOUS",
               "rejected_archives": 1, "session": None,
               "last_valid_observation_age_seconds": None}
    flags = set(assess(missing, {"verification": "UNVERIFIED"}, now)["review_flags"])
    flags.update(assess(busy, journal, now)["review_flags"])
    flags.update(assess(busy, dict(journal, last_valid_observation_age_seconds=1201),
                        now)["review_flags"])
    session = {"state": "BLOCKED", "next_slot_overdue": False,
               "counts": {"missed": 1, "ipc_exhausted": 0, "blocked": 1}}
    flags.update(assess(busy, dict(journal, session=session), now)["review_flags"])
    flags.update(assess(busy, dict(journal, session=dict(session, state="PENDING",
                        next_slot_overdue=True)), now)["review_flags"])
    assert flags == {example.value for example in diagnostic_examples()}
