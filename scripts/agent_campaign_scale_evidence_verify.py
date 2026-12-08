"""Offline screen of a retained synthetic scale ZIP; not CI authentication."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

MAX_ZIP = 2*1024**2
LIMITS = {"resource-profile.json": 32768, "pytest.xml": 1024**2}
TESTS = {"test_scale_geometry_respects_existing_floors",
         "test_signed_campaign_original_evidence_scale"}
CLASSNAME = "tests.test_agent_integrated_campaign_scale"
EVIDENCE_FIELDS = {"schema", "model", "synthetic_only", "acceptance_certified",
                   "new_order_authorized", "evidence_issue", "junit_sha256",
                   "junit_bytes", "resource_profile"}
PROFILE_FIELDS = {
    "schema", "model", "synthetic_only", "new_order_authorized", "checkout_sha",
    "github_run_id", "github_run_attempt", "synthetic_origins", "child_exit_code",
    "sampling_errors", "child_peak_rss_kib", "sampled_peak_scratch_logical_bytes",
    "sampled_peak_scratch_allocated_regular_file_bytes", "sampled_peak_regular_file_paths",
    "scratch_samples", "vanished_paths", "scratch_observation_has_no_reported_io_errors",
    "scratch_peak_exact", "rss_is_aggregate_process_tree", "elapsed_seconds",
    "sampling_interval_seconds",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def strict_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def invalid_constant(_value):
    raise ValueError("nonfinite JSON constant")


RECONCILIATION_PROPERTY = "gtx_scale_reconciliation_v1"
SCALE_CASE = "test_signed_campaign_original_evidence_scale"
MAX_RECONCILIATION_BYTES = 8192
ECONOMIC_PROPERTY = "gtx_economic_scale_reconciliation_v1"
ECONOMIC_CASE = "test_original_evidence_signed_economic_scale"
ECONOMIC_TESTS = {"test_multiple_quote_groups_share_exact_policy", ECONOMIC_CASE}
ECONOMIC_CLASSNAME = "tests.test_agent_signed_campaign_economic_scale"
ECONOMIC_PROFILE = "GTX_SYNTHETIC_ECONOMIC_CAMPAIGN_RESOURCE_PROFILE_V1"


def read_summary(suite, cases, property_name, target_name, required, forbidden):
    """Read one bounded property in its exact test case, never the other mode."""
    if any(p.get("name") == forbidden for p in suite.iter("property")):
        raise ValueError("reconciliation property belongs to another mode")
    properties = [p for p in suite.iter("property")
                  if p.get("name") == property_name]
    if not properties:
        if required:
            raise ValueError("retained reconciliation summary required")
        return None
    target = next(c for c in cases if c.get("name") == target_name)
    if (len(properties) != 1
            or properties[0] not in target.findall("./properties/property")):
        raise ValueError("unexpected reconciliation property inventory or placement")
    raw = properties[0].get("value")
    if not isinstance(raw, str) or not 0 < len(raw.encode("utf-8")) <= MAX_RECONCILIATION_BYTES:
        raise ValueError("invalid reconciliation summary size")
    return json.loads(raw, object_pairs_hook=strict_object, parse_constant=invalid_constant)


def reconciliation_summary(suite, cases, scale, required):
    """Validate retained predictive claims, not authenticity of the runner."""
    obj = read_summary(suite, cases, RECONCILIATION_PROPERTY, SCALE_CASE,
                       required, ECONOMIC_PROPERTY)
    if obj is None and not any(p.get("name") == RECONCILIATION_PROPERTY
                               for p in suite.iter("property")):
        return None
    counts = {"schema": 1, "synthetic_origins": scale,
              "observed_eligible_origins": scale, "signed_commitments": scale,
              "resolved_outcomes": scale, "missing_case_observed_origins": scale,
              "missing_case_signed_commitments": scale-1, "adversarial_cases_passed": 4}
    booleans = {"repeated_exact_bytes": True, "missing_case_conditional_is_null": True,
                "tampered_receipt_rejected": True, "synthetic_only": True,
                "acceptance_certified": False, "new_order_authorized": False}
    fields = set(counts) | set(booleans) | {"model", "status", "report_sha256",
                                          "repeat_report_sha256"}
    if (type(obj) is not dict or set(obj) != fields
            or obj["model"] != "GTX_SYNTHETIC_SCALE_RECONCILIATION_V1"
            or obj["status"] != ("OBSERVED_CAMPAIGN_PREDICTIVE_SCREEN_SCORED" if scale == 100
                                 else "CAMPAIGN_REVIEW_REQUIRED")
            or any(type(obj[k]) is not int or obj[k] != n for k, n in counts.items())
            or any(obj[k] is not v for k, v in booleans.items())):
        raise ValueError("reconciliation summary counts, status or claims mismatch")
    report = obj["report_sha256"]
    if (not isinstance(report, str) or not re.fullmatch("[0-9a-f]{64}", report)
            or report == "0"*64 or obj["repeat_report_sha256"] != report):
        raise ValueError("reconciliation report digest mismatch")
    return obj


def economic_summary(suite, cases, scale):
    obj = read_summary(suite, cases, ECONOMIC_PROPERTY, ECONOMIC_CASE,
                       True, RECONCILIATION_PROPERTY)
    counts = {"schema": 1, "synthetic_origins": scale,
              "observed_eligible_origins": scale, "signed_commitments": scale,
              "matched_quote_groups": scale, "missing_case_observed_origins": scale,
              "missing_case_matched_quote_groups": scale-1, "missing_quote_groups": 1}
    booleans = {"same_cost_policy": True, "missing_case_aggregate_suppressed": True,
                "synthetic_only": True, "acceptance_certified": False,
                "new_order_authorized": False}
    fields = set(counts) | set(booleans) | {
        "model", "economic_status", "missing_case_status",
        "economic_report_sha256", "missing_quote_report_sha256"}
    blocked = "ECONOMIC_CAMPAIGN_REVIEW_REQUIRED"
    if (type(obj) is not dict or set(obj) != fields
            or obj["model"] != "GTX_SYNTHETIC_ECONOMIC_SCALE_RECONCILIATION_V1"
            or obj["economic_status"] != ("SIGNED_OBSERVED_ECONOMIC_SCREEN_SCORED"
                                         if scale == 100 else blocked)
            or obj["missing_case_status"] != blocked
            or any(type(obj[k]) is not int or obj[k] != n for k, n in counts.items())
            or any(obj[k] is not v for k, v in booleans.items())):
        raise ValueError("economic reconciliation summary counts, status or claims mismatch")
    digests = [obj[k] for k in ("economic_report_sha256", "missing_quote_report_sha256")]
    if (any(not isinstance(d, str) or not re.fullmatch("[0-9a-f]{64}", d)
            or d == "0"*64 for d in digests) or digests[0] == digests[1]):
        raise ValueError("economic reconciliation report digest mismatch")
    return obj


def screen(raw, expected_zip, checkout, run_id, attempt, scale, *,
           require_reconciliation=False, economic=False):
    if type(economic) is not bool:
        raise ValueError("explicit evidence mode required")
    profile_model = ECONOMIC_PROFILE if economic else "GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1"
    expected_tests = ECONOMIC_TESTS if economic else TESTS
    classname = ECONOMIC_CLASSNAME if economic else CLASSNAME
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_ZIP or digest(raw) != expected_zip:
        raise ValueError("ZIP size or retained digest mismatch")
    if (not isinstance(checkout, str) or not re.fullmatch("[0-9a-f]{40}", checkout)
            or checkout == "0"*40
            or not all(isinstance(x, str) and re.fullmatch("[1-9][0-9]{0,19}", x)
                       for x in (run_id, attempt))
            or type(scale) is not int or scale not in (4, 100)):
        raise ValueError("invalid expected run identity or scale")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if len(infos) != len(LIMITS) or {i.filename for i in infos} != set(LIMITS):
            raise ValueError("unexpected ZIP inventory")
        blobs = {}
        for info in infos:
            limit = LIMITS[info.filename]
            # No extraction; reject encrypted, oversized, or unsupported entries.
            if (info.is_dir() or info.flag_bits & 1 or not 0 < info.file_size <= limit
                    or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise ValueError("invalid ZIP entry")
            with archive.open(info) as stream:
                data = stream.read(limit+1)
            if len(data) != info.file_size or len(data) > limit:
                raise ValueError("ZIP entry size mismatch")
            blobs[info.filename] = data
    obj = json.loads(blobs["resource-profile.json"].decode("utf-8"),
                     object_pairs_hook=strict_object, parse_constant=invalid_constant)
    if (type(obj) is not dict or set(obj) != EVIDENCE_FIELDS
            or type(obj.get("schema")) is not int or obj["schema"] != 1
            or obj.get("model") != "GTX_SYNTHETIC_SCALE_EVIDENCE_V1"
            or obj.get("synthetic_only") is not True
            or obj.get("acceptance_certified") is not False
            or obj.get("new_order_authorized") is not False
            or "evidence_issue" not in obj or obj["evidence_issue"] is not None):
        raise ValueError("incomplete or invalid evidence record")
    xml = blobs["pytest.xml"]
    if (type(obj.get("junit_bytes")) is not int or obj["junit_bytes"] != len(xml)
            or obj.get("junit_sha256") != digest(xml)):
        raise ValueError("JUnit size or digest mismatch")
    p = obj.get("resource_profile")
    if (type(p) is not dict or set(p) != PROFILE_FIELDS
            or type(p.get("schema")) is not int or p["schema"] != 1
            or p.get("model") != profile_model
            or p.get("synthetic_only") is not True or p.get("new_order_authorized") is not False
            or p.get("checkout_sha") != checkout or p.get("github_run_id") != run_id
            or p.get("github_run_attempt") != attempt or type(p.get("synthetic_origins")) is not int
            or p["synthetic_origins"] != scale):
        raise ValueError("resource profile identity mismatch")
    ints = ("child_exit_code", "sampling_errors", "child_peak_rss_kib",
            "sampled_peak_scratch_logical_bytes", "sampled_peak_scratch_allocated_regular_file_bytes",
            "sampled_peak_regular_file_paths", "scratch_samples", "vanished_paths")
    if (any(type(p.get(k)) is not int or p[k] < 0 for k in ints)
            or p["child_exit_code"] != 0 or p["sampling_errors"] != 0
            or p["scratch_samples"] < 2 or p["child_peak_rss_kib"] <= 0
            or p.get("scratch_observation_has_no_reported_io_errors") is not True
            or p.get("scratch_peak_exact") is not False
            or p.get("rss_is_aggregate_process_tree") is not False):
        raise ValueError("resource profile failed or incomplete")
    for k in ("elapsed_seconds", "sampling_interval_seconds"):
        if type(p.get(k)) not in (int, float) or not math.isfinite(p[k]) or p[k] <= 0:
            raise ValueError("invalid resource duration")
    # Bounded UTF-8 XML, no DTD/entity declarations and no external extraction.
    xml_text = xml.decode("utf-8")
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        raise ValueError("DTD and entity declarations forbidden")
    root = ET.fromstring(xml_text)
    suites = list(root) if root.tag == "testsuites" else [root]
    if len(suites) != 1 or suites[0].tag != "testsuite":
        raise ValueError("unexpected JUnit suite inventory")
    suite = suites[0]
    if any(suite.get(k) != v for k, v in
           {"tests": "2", "failures": "0", "errors": "0", "skipped": "0"}.items()):
        raise ValueError("JUnit tests not fully successful")
    # Pytest emits direct testcase children. Nested suites or wrapped
    # cases are not equivalent to the producer's two-test evidence.
    cases = suite.findall("./testcase")
    if (len(list(suite.iter("testsuite"))) != 1
            or len(list(suite.iter("testcase"))) != len(cases)
            or len(cases) != 2 or {c.get("name") for c in cases} != expected_tests
            or any(c.get("classname") != classname or any(
                child.tag in ("failure", "error", "skipped") for child in c.iter()) for c in cases)):
        raise ValueError("JUnit test identities or outcomes mismatch")
    summary = (economic_summary(suite, cases, scale) if economic else
               reconciliation_summary(suite, cases, scale, require_reconciliation))
    result = {"schema": 1, "model": "GTX_SCALE_EVIDENCE_SCREEN_V1",
            "status": "RETAINED_100_MODE_SCREEN_PASS" if scale == 100 else "REHEARSAL_4_MODE_SCREEN_PASS",
            "archive_sha256": expected_zip, "junit_sha256": digest(xml), "checkout_sha": checkout,
            "github_run_id": run_id, "github_run_attempt": attempt, "reported_synthetic_origins": scale,
            "junit_tests_passed": 2, "resource_profile": p,
            "ci_origin_authenticated": False, "acceptance_certified": False,
            "new_order_authorized": False,
            "limitations": ["Checks retained bytes and claimed run identity, not GitHub origin authentication.",
                            "Does not reconstruct the signed campaign or verify log-only report digests.",
                            "Independent review and exact integrated revision remain required."]}
    if economic:
        result["model"] = "GTX_ECONOMIC_SCALE_EVIDENCE_SCREEN_V1"
        result["status"] = ("RETAINED_ECONOMIC_100_MODE_SCREEN_PASS" if scale == 100
                            else "ECONOMIC_REHEARSAL_4_MODE_SCREEN_PASS")
    if summary is not None:
        result["retained_reconciliation_summary"] = summary
        result["limitations"][1] = (
            "Retained claims are internally consistent; does not reconstruct the campaign "
            "or independently verify the reported reconciliation digest.")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--expected-zip-sha256", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--scale", required=True, type=int, choices=(4, 100))
    parser.add_argument("--require-reconciliation", action="store_true",
                        help="reject artifacts without the retained reconciliation property")
    parser.add_argument("--economic", action="store_true",
                        help="require the distinct V2 economic profile, tests and summary")
    args = parser.parse_args()
    try:
        if args.artifact.is_symlink() or not args.artifact.is_file():
            raise ValueError("ordinary ZIP required")
        with args.artifact.open("rb") as stream:
            raw = stream.read(MAX_ZIP+1)
        result = screen(raw, args.expected_zip_sha256, args.checkout_sha,
                        args.run_id, args.attempt, args.scale,
                        require_reconciliation=args.require_reconciliation, economic=args.economic)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError,
            zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
        parser.exit(2, "Scale evidence rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
