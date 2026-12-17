"""Retained R1 inventory and prospective chronology; no MT5 or process access."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_timeframe_registry as tf
from scripts import cep04_r1_evidence_review as r1
from tests.test_agent_native_mtf_capture import setup


def junit():
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", tests="4", errors="0", failures="0", skipped="0")
    for module, cases in r1.R1_CASES.items():
        for case in cases:
            ET.SubElement(suite, "testcase", classname=module, name=case)
    return ET.tostring(root, encoding="utf-8")


class R1ReviewTests(unittest.TestCase):
    def setUp(self):
        self.make_plan()

    def make_plan(self, symbol="BTCUSD", count=6):
        terminal, profile, _, calendar = setup()
        p, c = json.loads(profile), json.loads(calendar)
        p["source"]["symbol"] = c["source"]["symbol"] = symbol
        self.calendar = tf.encoded(c)
        self.profile = tf.encoded(dict(p, calendar_sha256=tf.digest(self.calendar)))
        self.start = terminal.now // 60 * 60 + 130
        pins = dict(expected_profile_sha256=tf.digest(self.profile),
                    expected_calendar_sha256=tf.digest(self.calendar))
        self.plan, _ = campaign.prepare_plan(
            self.profile, self.calendar, **pins, server_offset_seconds=0,
            declared_at_utc=self.start - 220, start_utc=self.start, slot_count=count)
        self.plan_pin = tf.digest(self.plan)
        self.r0 = tf.encoded(operator.review_preregistration(
            self.plan, self.plan_pin, self.profile, self.calendar, **pins, as_of_utc=self.start - 210))
        self.junit = junit()
        self.revision = "a" * 40
        self.context = dict(
            schema=1, model=r1.CONTEXT_MODEL, checkout_revision=self.revision,
            plan_sha256=self.plan_pin, profile_sha256=pins["expected_profile_sha256"],
            calendar_sha256=pins["expected_calendar_sha256"], r0_report_sha256=tf.digest(self.r0),
            r0_review_utc=self.start - 200, r1_started_utc=self.start - 195,
            r1_finished_utc=self.start - 100, r1_exit_code=0, junit_sha256=tf.digest(self.junit))
        self.now = self.start - 81
        self.opts = dict(expected_checkout_revision=self.revision, as_of_utc=self.now, **pins,
                         expected_plan_sha256=self.plan_pin, expected_r0_report_sha256=tf.digest(self.r0))

    def check(self, *, context=None, xml=None, raw=None, **override):
        ctx = self.context if context is None else context
        raw = tf.encoded(ctx) if raw is None else raw
        return r1.review_r1(self.plan, self.profile, self.calendar, self.r0,
                            self.junit if xml is None else xml, raw,
                            **{**self.opts, "expected_context_sha256": tf.digest(raw), **override})

    def test_pass_is_reproducible_and_read_only(self):
        with patch.object(operator, "lease_directory", side_effect=AssertionError), \
                patch.object(operator.runtime, "initialize", side_effect=AssertionError), \
                patch.object(operator.worker, "collect", side_effect=AssertionError):
            result = self.check()
            self.assertEqual(result, self.check())
        self.assertEqual(result["reported_passing_cases"], 4)
        self.assertEqual(result["seconds_until_monitor_request"], 1)
        self.assertTrue(result["case_inventory_matches"])
        self.assertFalse(any(v for k, v in result.items()
                             if k.endswith(("_verified", "_authenticated", "_authorized"))))
        self.assertEqual(result.pop("report_sha256"), tf.digest(tf.encoded(result)))

    def test_plan_shape(self):
        for options in (dict(symbol="GOLD"), dict(count=5)):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "six-minute"):
                self.make_plan(**options)
                self.check()

    def test_context_pins_are_external(self):
        for key in ("plan_sha256", "profile_sha256", "calendar_sha256", "r0_report_sha256"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "separately retained"):
                self.check(context=dict(self.context, **{key: tf.digest(b"rewritten")}))
        with self.assertRaisesRegex(ValueError, "context pin"):
            self.check(expected_context_sha256=tf.digest(b"wrong"))

    def test_checkout_claim_must_match_expected(self):
        for bad in ("b" * 40, "a" * 7, "0" * 40, None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check(context=dict(self.context, checkout_revision=bad))

    def test_r1_exit_code_must_be_integer_zero(self):
        for bad in (1, False, "0", 0.0, None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "exit zero"):
                self.check(context=dict(self.context, r1_exit_code=bad))

    def test_r0_r1_order_and_monitor_window(self):
        faults = (
            {"r0_review_utc": self.start - 210},
            {"r0_review_utc": self.start - 194},
            {"r1_started_utc": self.start - 201},
            {"r1_finished_utc": self.start - 195},
            {"r1_finished_utc": self.start - 80},
            {"r1_started_utc": False},
        )
        for fault in faults:
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.check(context=dict(self.context, **fault))
        for now in (self.start - 101, self.start - 80, self.start, False):
            with self.subTest(now=now), self.assertRaises(ValueError):
                self.check(as_of_utc=now)

    def test_context_transport_and_exact_fields(self):
        raw = json.dumps(self.context).encode("utf-16")
        self.assertEqual(self.check(raw=raw)["status"], "R0_R1_STRUCTURE_REVIEW_REQUIRED")
        faults = (b"[]", b"{", b'{"schema":1,"schema":1}', b"x" * (r1.MAX_CONTEXT_BYTES + 1),
                  tf.encoded(dict(self.context, schema=True)),
                  tf.encoded(dict(self.context, acquisition_authorized=True)))
        for raw in faults:
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                self.check(raw=raw)

    def test_junit_rejects_nonpassing_and_substituted_cases(self):
        for fault in ("missing", "duplicate", "unexpected", "failure", "error", "skipped", "hidden"):
            with self.subTest(fault=fault):
                root = ET.fromstring(self.junit)
                suite = root[0]
                if fault == "missing":
                    suite.remove(suite[0])
                elif fault == "duplicate":
                    suite[1].set("name", suite[0].get("name"))
                elif fault == "unexpected":
                    suite[0].set("name", "test_fake_pass")
                elif fault == "hidden":
                    ET.SubElement(ET.SubElement(suite[0], "properties"), "testcase")
                else:
                    ET.SubElement(suite[0], fault)
                xml = ET.tostring(root, encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.check(context=dict(self.context, junit_sha256=tf.digest(xml)), xml=xml)

    def test_junit_pin_and_transport(self):
        for xml in (self.junit + b" ", b"<!DOCTYPE testsuites><testsuites/>",
                    b"x" * (operator.MAX_LOCAL_TEST_REPORT_BYTES + 1)):
            with self.subTest(size=len(xml)), self.assertRaises(ValueError):
                self.check(xml=xml)
        xml = b"<!DOCTYPE testsuites><testsuites/>"
        with self.assertRaises(ValueError):
            self.check(context=dict(self.context, junit_sha256=tf.digest(xml)), xml=xml)

    def test_cli_reads_only_and_rejects_wrong_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = dict(plan=self.plan, profile=self.profile, calendar=self.calendar,
                          **{"r0-report": self.r0}, junit=self.junit, context=tf.encoded(self.context))
            args = []
            inventory = {}
            for name, raw in inputs.items():
                path = root / name
                path.write_bytes(raw)
                inventory[path] = raw
                args += ["--" + name, str(path)]
            for name in ("plan", "profile", "calendar", "r0-report", "context"):
                args += ["--" + name + "-sha256", tf.digest(inputs[name])]
            args += ["--expected-checkout-revision", self.revision, "--as-of-utc", str(self.now)]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(r1.main(args), 0)
            self.assertEqual(json.loads(out.getvalue()), self.check())
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                r1.main(args + ["--context-sha256", tf.digest(b"wrong")])
            self.assertEqual(error.exception.code, 2)
            self.assertEqual({p: p.read_bytes() for p in root.iterdir()}, inventory)
