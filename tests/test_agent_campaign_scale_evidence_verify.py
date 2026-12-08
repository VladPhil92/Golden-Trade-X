"""Synthetic offline verifier regression; no broker or CI credential access."""
import io
import json
import zipfile

import pytest

from scripts import agent_campaign_scale_evidence_verify as v


CHECKOUT = "a"*40
XML = (b'<testsuites><testsuite tests="2" failures="0" errors="0" skipped="0">'
       b'<testcase classname="tests.test_agent_integrated_campaign_scale" name="test_scale_geometry_respects_existing_floors"/>'
       b'<testcase classname="tests.test_agent_integrated_campaign_scale" name="test_signed_campaign_original_evidence_scale"/>'
       b'</testsuite></testsuites>')


def record(scale, xml):
    return {"schema": 1, "model": "GTX_SYNTHETIC_SCALE_EVIDENCE_V1", "synthetic_only": True,
            "acceptance_certified": False, "new_order_authorized": False, "evidence_issue": None,
            "junit_sha256": v.digest(xml), "junit_bytes": len(xml), "resource_profile": {
                "schema": 1, "model": "GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1",
                "synthetic_only": True, "new_order_authorized": False, "checkout_sha": CHECKOUT,
                "github_run_id": "123", "github_run_attempt": "1", "synthetic_origins": scale,
                "child_exit_code": 0, "sampling_errors": 0, "child_peak_rss_kib": 10,
                "sampled_peak_scratch_logical_bytes": 10, "sampled_peak_scratch_allocated_regular_file_bytes": 4096,
                "sampled_peak_regular_file_paths": 2, "scratch_samples": 2, "vanished_paths": 0,
                "scratch_observation_has_no_reported_io_errors": True, "scratch_peak_exact": False,
                "rss_is_aggregate_process_tree": False, "elapsed_seconds": 1.5,
                "sampling_interval_seconds": 1.0}}


def packed(obj, xml=XML, extra=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("resource-profile.json", json.dumps(obj))
        z.writestr("pytest.xml", xml)
        if extra:
            z.writestr(extra, b"x")
    return output.getvalue()


def screen(raw, scale=4, checkout=CHECKOUT):
    return v.screen(raw, v.digest(raw), checkout, "123", "1", scale)


@pytest.mark.parametrize("scale,status", [(4, "REHEARSAL_4_MODE_SCREEN_PASS"),
                                           (100, "RETAINED_100_MODE_SCREEN_PASS")])
def test_valid_record_is_not_acceptance(scale, status):
    result = screen(packed(record(scale, XML)), scale)
    assert result["status"] == status and result["junit_tests_passed"] == 2
    assert not result["acceptance_certified"] and not result["ci_origin_authenticated"]
    assert not result["new_order_authorized"]


def test_rehearsal_cannot_pass_as_100_or_wrong_checkout():
    raw = packed(record(4, XML))
    with pytest.raises(ValueError, match="identity mismatch"):
        screen(raw, 100)
    with pytest.raises(ValueError, match="identity mismatch"):
        screen(raw, checkout="b"*40)
    with pytest.raises(ValueError, match="retained digest"):
        v.screen(raw, "0"*64, CHECKOUT, "123", "1", 4)


@pytest.mark.parametrize("field,value", [("child_exit_code", 1), ("sampling_errors", 1),
                                         ("scratch_samples", 1), ("synthetic_origins", True)])
def test_incomplete_profile(field, value):
    obj = record(4, XML)
    obj["resource_profile"][field] = value
    with pytest.raises(ValueError):
        screen(packed(obj))


@pytest.mark.parametrize("xml", [XML.replace(b'failures="0"', b'failures="1"'),
                                 XML.replace(b'skipped="0"', b'skipped="1"'),
                                 XML.replace(b'test_signed_campaign_original_evidence_scale', b'wrong'),
                                 b'<!DOCTYPE testsuites>'+XML])
def test_repinned_bad_junit(xml):
    with pytest.raises(ValueError):
        screen(packed(record(4, xml), xml))


def test_digest_inventory_and_size_rejection(monkeypatch):
    obj = record(4, XML)
    with pytest.raises(ValueError, match="JUnit size or digest"):
        screen(packed(obj, XML+b" "))
    with pytest.raises(ValueError, match="inventory"):
        screen(packed(obj, extra="../unexpected"))
    monkeypatch.setitem(v.LIMITS, "pytest.xml", 1)
    with pytest.raises(ValueError, match="ZIP entry"):
        screen(packed(obj))
