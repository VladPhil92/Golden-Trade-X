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


def summary(scale):
    return {"schema": 1, "model": "GTX_SYNTHETIC_SCALE_RECONCILIATION_V1",
            "synthetic_origins": scale, "report_sha256": "b"*64,
            "repeat_report_sha256": "b"*64, "repeated_exact_bytes": True,
            "status": ("OBSERVED_CAMPAIGN_PREDICTIVE_SCREEN_SCORED" if scale == 100
                       else "CAMPAIGN_REVIEW_REQUIRED"),
            "observed_eligible_origins": scale, "signed_commitments": scale,
            "resolved_outcomes": scale, "missing_case_observed_origins": scale,
            "missing_case_signed_commitments": scale-1,
            "missing_case_conditional_is_null": True, "tampered_receipt_rejected": True,
            "adversarial_cases_passed": 4, "synthetic_only": True,
            "acceptance_certified": False, "new_order_authorized": False}


def summary_xml(obj, *, wrong_case=False, duplicate=False):
    import xml.etree.ElementTree as ET

    root = ET.fromstring(XML)
    cases = root.findall(".//testcase")
    props = ET.SubElement(cases[0 if wrong_case else 1], "properties")
    value = obj if isinstance(obj, str) else json.dumps(obj)
    ET.SubElement(props, "property", name=v.RECONCILIATION_PROPERTY, value=value)
    if duplicate:
        ET.SubElement(props, "property", name=v.RECONCILIATION_PROPERTY, value=value)
    return ET.tostring(root, encoding="utf-8")


def strict_screen(xml, scale):
    raw = packed(record(scale, xml), xml)
    return v.screen(raw, v.digest(raw), CHECKOUT, "123", "1", scale,
                    require_reconciliation=True)


@pytest.mark.parametrize("scale", [4, 100])
def test_reconciliation_claims_are_retained_without_authentication(scale):
    xml = summary_xml(summary(scale))
    result = strict_screen(xml, scale)
    assert result["retained_reconciliation_summary"] == summary(scale)
    assert not result["acceptance_certified"] and not result["ci_origin_authenticated"]
    assert not result["new_order_authorized"]
    assert screen(packed(record(scale, xml), xml), scale) == result


def test_legacy_summary_is_optional_but_strict_mode_rejects_absence():
    assert "retained_reconciliation_summary" not in screen(packed(record(4, XML)))
    with pytest.raises(ValueError, match="summary required"):
        strict_screen(XML, 4)


@pytest.mark.parametrize("field,value", [
    ("synthetic_origins", 100), ("signed_commitments", True),
    ("resolved_outcomes", 3), ("missing_case_observed_origins", 3),
    ("missing_case_signed_commitments", 4), ("adversarial_cases_passed", 3),
    ("missing_case_conditional_is_null", False), ("repeated_exact_bytes", False),
    ("tampered_receipt_rejected", False), ("acceptance_certified", True),
    ("new_order_authorized", True), ("status", "OBSERVED_CAMPAIGN_PREDICTIVE_SCREEN_SCORED"),
    ("report_sha256", "0"*64), ("repeat_report_sha256", "c"*64),
])
def test_repinned_inconsistent_reconciliation_rejected_even_without_strict_flag(field, value):
    obj = dict(summary(4), **{field: value})
    xml = summary_xml(obj)
    raw = packed(record(4, xml), xml)
    with pytest.raises(ValueError, match="reconciliation"):
        screen(raw)


@pytest.mark.parametrize("options", [{"wrong_case": True}, {"duplicate": True}])
def test_reconciliation_property_placement_and_uniqueness(options):
    with pytest.raises(ValueError, match="property inventory or placement"):
        strict_screen(summary_xml(summary(4), **options), 4)


def test_reconciliation_json_duplicate_keys_and_unknown_fields():
    duplicate = json.dumps(summary(4))[:-1] + ', "schema": 1}'
    with pytest.raises(ValueError, match="duplicate JSON key"):
        strict_screen(summary_xml(duplicate), 4)
    with pytest.raises(ValueError, match="reconciliation"):
        strict_screen(summary_xml(dict(summary(4), extra=True)), 4)


def test_reconciliation_rejects_oversized_property(monkeypatch):
    xml = summary_xml(summary(4))
    monkeypatch.setattr(v, "MAX_RECONCILIATION_BYTES", 10)
    with pytest.raises(ValueError, match="summary size"):
        strict_screen(xml, 4)


@pytest.mark.parametrize("location,field", [
    ("record", "profitability_verified"),
    ("record", "unexpected"),
    ("profile", "acceptance_certified"),
    ("profile", "economic_parity_verified"),
])
def test_repinned_unknown_evidence_claims_rejected(location, field):
    obj = record(4, XML)
    target = obj if location == "record" else obj["resource_profile"]
    target[field] = True
    with pytest.raises(ValueError, match="invalid evidence record|profile identity mismatch"):
        screen(packed(obj))


@pytest.mark.parametrize("location,field", [
    ("record", "evidence_issue"), ("profile", "sampling_errors"),
])
def test_missing_evidence_fields_rejected(location, field):
    obj = record(4, XML)
    target = obj if location == "record" else obj["resource_profile"]
    del target[field]
    with pytest.raises(ValueError):
        screen(packed(obj))


@pytest.mark.parametrize("wrapper", ["testsuite", "wrapper", "testcase"])
def test_nested_junit_cases_rejected_even_with_repinned_xml(wrapper):
    import xml.etree.ElementTree as ET

    root = ET.fromstring(XML)
    suite = root.find("testsuite")
    case = suite.findall("testcase")[1]
    suite.remove(case)
    if wrapper == "testcase":
        suite.find("testcase").append(case)
    else:
        ET.SubElement(suite, wrapper).append(case)
    raw_xml = ET.tostring(root, encoding="utf-8")
    with pytest.raises(ValueError, match="JUnit test identities"):
        screen(packed(record(4, raw_xml), raw_xml))


def economic_claims(scale):
    blocked = "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    return {"schema": 1, "model": "GTX_SYNTHETIC_ECONOMIC_SCALE_RECONCILIATION_V1",
            "synthetic_origins": scale,
            "economic_status": "SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED" if scale == 100 else blocked,
            "economic_report_sha256": "a"*64, "missing_quote_report_sha256": "b"*64,
            "observed_eligible_origins": scale, "signed_commitments": scale,
            "matched_quote_groups": scale, "missing_case_observed_origins": scale,
            "missing_case_matched_quote_groups": scale-1, "missing_quote_groups": 1,
            "missing_case_status": blocked, "missing_case_aggregate_suppressed": True,
            "same_cost_policy": True, "synthetic_only": True, "acceptance_certified": False,
            "new_order_authorized": False}


def economic_xml(claims, *, misplaced=False, duplicate=False, cross_mode=False):
    import xml.etree.ElementTree as ET

    root = ET.fromstring(XML)
    cases = root.findall(".//testcase")
    for case, name in zip(cases, ("test_multiple_quote_groups_share_exact_policy",
                                  v.ECONOMIC_CASE), strict=True):
        case.set("classname", v.ECONOMIC_CLASSNAME)
        case.set("name", name)
    if claims is not None:
        props = ET.SubElement(cases[0 if misplaced else 1], "properties")
        value = claims if isinstance(claims, str) else json.dumps(claims)
        ET.SubElement(props, "property", name=v.ECONOMIC_PROPERTY, value=value)
        if duplicate:
            ET.SubElement(props, "property", name=v.ECONOMIC_PROPERTY, value=value)
        if cross_mode:
            ET.SubElement(props, "property", name=v.RECONCILIATION_PROPERTY, value="{}")
    return ET.tostring(root, encoding="utf-8")


def economic_archive(scale, xml):
    obj = record(scale, xml)
    obj["resource_profile"]["model"] = v.ECONOMIC_PROFILE
    return packed(obj, xml)


def economic_screen(scale, xml):
    raw = economic_archive(scale, xml)
    return v.screen(raw, v.digest(raw), CHECKOUT, "123", "1", scale, economic=True)


@pytest.mark.parametrize("scale", [4, 100])
def test_economic_evidence_mode_is_separate_and_never_authorizes(scale):
    xml = economic_xml(economic_claims(scale))
    result = economic_screen(scale, xml)
    assert result["model"] == "GTX_ECONOMIC_SCALE_EVIDENCE_SCREEN_V1"
    assert result["status"] == ("RETAINED_ECONOMIC_100_MODE_SCREEN_PASS" if scale == 100
                                else "ECONOMIC_REHEARSAL_4_MODE_SCREEN_PASS")
    assert result["retained_reconciliation_summary"] == economic_claims(scale)
    assert not result["acceptance_certified"] and not result["new_order_authorized"]
    assert not result["ci_origin_authenticated"]
    with pytest.raises(ValueError, match="profile identity mismatch"):
        screen(economic_archive(scale, xml), scale)
    raw = packed(record(scale, XML))
    with pytest.raises(ValueError, match="profile identity mismatch"):
        v.screen(raw, v.digest(raw), CHECKOUT, "123", "1", scale, economic=True)


@pytest.mark.parametrize("field,value", [
    ("synthetic_origins", 100), ("signed_commitments", True), ("matched_quote_groups", 3),
    ("missing_case_observed_origins", 3), ("missing_case_matched_quote_groups", 4),
    ("missing_quote_groups", 0), ("same_cost_policy", False),
    ("missing_case_aggregate_suppressed", False), ("acceptance_certified", True),
    ("new_order_authorized", True), ("economic_status", "SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED"),
    ("missing_case_status", "SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED"),
    ("economic_report_sha256", "0"*64), ("missing_quote_report_sha256", "a"*64),
    ("profitability_verified", True),
])
def test_repinned_economic_claims_rejected(field, value):
    claims = dict(economic_claims(4), **{field: value})
    with pytest.raises(ValueError, match="economic reconciliation"):
        economic_screen(4, economic_xml(claims))


@pytest.mark.parametrize("options", [{"misplaced": True}, {"duplicate": True}, {"cross_mode": True}])
def test_economic_property_placement_and_mode(options):
    with pytest.raises(ValueError, match="reconciliation property"):
        economic_screen(4, economic_xml(economic_claims(4), **options))


def test_economic_summary_required_even_without_strict_flag():
    with pytest.raises(ValueError, match="summary required"):
        economic_screen(4, economic_xml(None))
    with pytest.raises(ValueError, match="economic reconciliation"):
        economic_screen(4, economic_xml("null"))
    with pytest.raises(ValueError, match="duplicate JSON key"):
        economic_screen(4, economic_xml(json.dumps(economic_claims(4))[:-1]+', "schema": 1}'))
