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


def screen(raw, expected_zip, checkout, run_id, attempt, scale):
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
    if (type(obj) is not dict or type(obj.get("schema")) is not int or obj["schema"] != 1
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
    if (type(p) is not dict or type(p.get("schema")) is not int or p["schema"] != 1
            or p.get("model") != "GTX_SYNTHETIC_CAMPAIGN_RESOURCE_PROFILE_V1"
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
    cases = list(suite.iter("testcase"))
    if (len(cases) != 2 or {c.get("name") for c in cases} != TESTS
            or any(c.get("classname") != CLASSNAME or any(
                child.tag in ("failure", "error", "skipped") for child in c.iter()) for c in cases)):
        raise ValueError("JUnit test identities or outcomes mismatch")
    return {"schema": 1, "model": "GTX_SCALE_EVIDENCE_SCREEN_V1",
            "status": "RETAINED_100_MODE_SCREEN_PASS" if scale == 100 else "REHEARSAL_4_MODE_SCREEN_PASS",
            "archive_sha256": expected_zip, "junit_sha256": digest(xml), "checkout_sha": checkout,
            "github_run_id": run_id, "github_run_attempt": attempt, "reported_synthetic_origins": scale,
            "junit_tests_passed": 2, "resource_profile": p,
            "ci_origin_authenticated": False, "acceptance_certified": False,
            "new_order_authorized": False,
            "limitations": ["Checks retained bytes and claimed run identity, not GitHub origin authentication.",
                            "Does not reconstruct the signed campaign or verify log-only report digests.",
                            "Independent review and exact integrated revision remain required."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--expected-zip-sha256", required=True)
    parser.add_argument("--checkout-sha", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--scale", required=True, type=int, choices=(4, 100))
    args = parser.parse_args()
    try:
        if args.artifact.is_symlink() or not args.artifact.is_file():
            raise ValueError("ordinary ZIP required")
        with args.artifact.open("rb") as stream:
            raw = stream.read(MAX_ZIP+1)
        result = screen(raw, args.expected_zip_sha256, args.checkout_sha,
                        args.run_id, args.attempt, args.scale)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, OverflowError, RecursionError,
            zipfile.BadZipFile, ET.ParseError, RuntimeError) as exc:
        parser.exit(2, "Scale evidence rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
