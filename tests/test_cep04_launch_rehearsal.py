"""Synthetic R0, launch, two seven-frame observations, one stop and offline replay."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_system_health as health
from scripts import agent_timeframe_registry as tf
from scripts import cep04_launch_rehearsal as rehearsal
from scripts import cep04_monitor_adapter as monitor
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_resource_journal as storage
from scripts import cep04_stop_runner as stop
from scripts import cep04_stop_target as target
from tests.test_agent_native_mtf_capture import setup as fake_terminal
from tests.test_cep04_stop_target import SyntheticStop


class LaunchRehearsalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.make_plan()

    def make_plan(self, symbol="BTCUSD", server="synthetic", slots=6):
        self.terminal, profile_raw, _, calendar_raw = fake_terminal()
        profile_obj, calendar_obj = json.loads(profile_raw), json.loads(calendar_raw)
        for obj in (profile_obj, calendar_obj):
            obj["source"].update(symbol=symbol, server=server)
        calendar = tf.encoded(calendar_obj)
        profile = tf.encoded(dict(profile_obj, calendar_sha256=tf.digest(calendar)))
        profile_pin = tf.digest(profile)
        self.start = self.terminal.now // 60 * 60 + 10
        pins = dict(expected_profile_sha256=profile_pin, expected_calendar_sha256=tf.digest(calendar))
        raw, _ = campaign.prepare_plan(profile, calendar, **pins, server_offset_seconds=0,
                                       declared_at_utc=self.start - 120, start_utc=self.start, slot_count=slots)
        self.sha = tf.digest(raw)
        self.inputs = raw, self.sha, profile, calendar
        pre = operator.review_preregistration(*self.inputs, **pins, as_of_utc=self.start - 115)
        raw = tf.encoded(pre)
        self.early = dict(**pins, r0_raw=raw, expected_r0_sha256=tf.digest(raw),
                          review_utc=self.start - 100, launch_utc=self.start - 50,
                          owner_scope_ok=True, controls_ok=True)
        self.live = self.root / "synthetic"
        self.copies = self.root / "first", self.root / "second"
        self.journal = self.root / "monitor.jsonl"
        self.stop_path = self.root / "stop.jsonl"
        self.backend = SyntheticStop(self.sha)
        self.decisions = []
        self.samples = []
        self.inspections = []
        self.prefixes = {}

    def snapshot(self, index, sample):
        self.terminal.now = sample.now
        runtime.step(self.live, *self.inputs, self.terminal, expected_server="synthetic",
                     expected_login=123, clock_reference="BTCUSD",
                     clock=lambda: self.terminal.now, sleep=lambda _: None)
        copy = self.copies[index]
        shutil.copytree(self.live, copy)
        report = operator.inspect_interruption(copy, *self.inputs, confirm_stopped_copy=True)
        self.inspections.append(report["report_sha256"])
        self.samples.append(sample)
        if index == 0:
            return
        result = target.review_transition(*self.copies, *self.inputs, inspection_pins=tuple(self.inspections),
                                          samples=tuple(self.samples), confirm_stopped_copies=True)
        self.decisions.append(result["advisory_action"])
        if result["advisory_action"] == "REQUEST_STOP":
            with stop.StopJournal(self.stop_path, self.sha) as log:
                outcome = stop.run(self.backend, log, self.sha, tf.digest(b"parent"), tf.digest(b"worker"),
                                   tuple(result["receipt_sha256s"]), iter(range(100)).__next__, lambda _: None)
            self.assertEqual(outcome, "STOPPED_REVIEW_REQUIRED")
        self.report_raw = tf.encoded(report)

    def simulate(self, *, fault=None):
        tick = 0
        base = self.start - 80

        def sleep(seconds):
            nonlocal tick
            tick += round(seconds * 10**9)

        def probe(_):
            return {"platform": "synthetic", "cpu_used_percent": 20,
                    "memory": health.capacity(8 * 2**30, 3 * 2**30),
                    "journal_volume": health.capacity(20 * 2**30, 10 * 2**30)}

        def ack(seq, checksum, healthy):
            prefix = self.journal.read_bytes()
            self.prefixes[seq] = prefix
            current = storage.inspect_bytes(prefix, self.sha)
            self.assertEqual(current["last_record_sha256"], checksum)
            self.assertTrue(healthy)
            row = current["samples"][-1]
            now = row["utc_ns"] // 10**9
            if now == self.early["launch_utc"]:
                self.early.update(prefix_raw=prefix, expected_prefix_sha256=tf.digest(prefix))
                decision = rehearsal.rehearse_launch(*self.inputs, **dict(self.early, **(fault or {})))
                self.launch_pin = tf.digest(tf.encoded(decision))
                self.decisions.append(decision["advisory_action"])
                if decision["advisory_action"] == "REQUEST_LAUNCH":
                    runtime.initialize(self.live, *self.inputs, now=now)
            if now in (self.start, self.start + 60):
                sample = contract.Sample(now, now, row["cpu_percent"], row["memory_bytes"] / 2**30,
                                         row["disk_bytes"] / 2**30, True, True, True)
                self.snapshot((now - self.start) // 60, sample)

        result = monitor.collect_candidate(
            self.root / "unused.sqlite", self.journal, self.sha, samples=30,
            read_host=probe, wall_ns=lambda: base * 10**9 + tick, monotonic_ns=lambda: tick,
            sleep=sleep, acknowledge=ack)
        trace = storage.encode(result["trace"])
        marker = (self.sha + "\r\n").encode()
        monitor_raw = self.journal.read_bytes()
        stopped = self.stop_path.read_bytes()
        self.late = dict(expected_launch_review_sha256=self.launch_pin, inspection_pins=tuple(self.inspections),
                         cutoffs_utc=tuple(s.now for s in self.samples),
                         monitor_journal_raw=monitor_raw, expected_monitor_journal_sha256=tf.digest(monitor_raw),
                         trace_raw=trace, expected_trace_sha256=tf.digest(trace), stop_journal_raw=stopped,
                         expected_stop_journal_sha256=tf.digest(stopped), marker_raw=marker,
                         expected_marker_sha256=tf.digest(marker), report_raw=self.report_raw,
                         expected_report_sha256=tf.digest(self.report_raw), confirm_stopped_copies=True)

    def replay(self, **changes):
        args = {**self.early, **self.late, **changes}
        return rehearsal.review_rehearsal(*self.copies, *self.inputs, **args)

    def test_single_launch_and_stop_replay_has_no_side_effects(self):
        with patch.object(self.backend, "deliver", wraps=self.backend.deliver) as deliver:
            self.simulate()
            self.assertEqual(self.decisions, ["REQUEST_LAUNCH", "REQUEST_STOP"])
            self.assertEqual(len(self.terminal.calls), 14)
            self.assertEqual({row[0] for row in self.terminal.calls}, {"BTCUSD"})
            self.assertFalse(runtime.paths(self.live, 3)[0].exists())
            result = self.replay()
            self.assertEqual(result, self.replay())
            deliver.assert_called_once_with()
        self.assertEqual(result["actions"], ["REQUEST_MONITOR", "REQUEST_LAUNCH", "OBSERVE", "REQUEST_STOP"])
        self.assertEqual(result["complete_observations"], 2)
        self.assertFalse(any(v for k, v in result.items() if k.endswith(("_sent", "_started", "_verified", "_authorized"))))
        self.assertNotIn(str(self.root), str(result))
        self.assertEqual(result.pop("report_sha256"), tf.digest(tf.encoded(result)))

    def test_missing_scope_prevents_even_synthetic_start(self):
        with self.assertRaisesRegex(ValueError, "controls"):
            self.simulate(fault={"owner_scope_ok": False})
        self.assertEqual(self.decisions, [])
        self.assertEqual(self.terminal.calls, [])
        self.assertFalse(self.live.exists())
        self.assertFalse(self.stop_path.exists())
        prefix = storage.inspect_bytes(self.journal.read_bytes(), self.sha)
        self.assertEqual(prefix["status"], "INCOMPLETE_REVIEW_REQUIRED")
        self.assertEqual(prefix["sample_count"], 7)

    def test_realistic_profile_or_other_symbol_rejected(self):
        for options in (dict(server="demo-example"), dict(symbol="GOLD")):
            with self.subTest(options=options):
                self.make_plan(**options)
                with self.assertRaisesRegex(ValueError, "synthetic BTCUSD"):
                    rehearsal.rehearse_launch(*self.inputs, **self.early, prefix_raw=b"",
                                              expected_prefix_sha256=tf.digest(b""))
                self.assertEqual(self.terminal.calls, [])

    def test_wrong_duration(self):
        self.make_plan(slots=5)
        with self.assertRaisesRegex(ValueError, "window"):
            self.simulate()
        self.assertFalse(self.live.exists())

    def test_expired_or_duplicate_preregistration(self):
        self.simulate()
        for offset in (-116, -115, -80, -1, 0):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                self.replay(review_utc=self.start + offset)
        for stamp in (False, self.start - 51, self.start, self.start + 60):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(ValueError, "window"):
                self.replay(launch_utc=stamp)

    def test_wrong_or_missing_external_pins(self):
        self.simulate()
        for key in ("expected_profile_sha256", "expected_calendar_sha256", "expected_r0_sha256",
                    "expected_prefix_sha256", "expected_monitor_journal_sha256",
                    "expected_trace_sha256", "expected_stop_journal_sha256", "expected_launch_review_sha256",
                    "expected_marker_sha256", "expected_report_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.replay(**{key: tf.digest(b"wrong")})

    def test_r0_transport_and_report_reproduction(self):
        self.simulate()
        original = self.early["r0_raw"]
        windows = original.decode("utf-8").encode("utf-16")
        args = dict(self.early, r0_raw=windows, expected_r0_sha256=tf.digest(windows))
        decision = rehearsal.rehearse_launch(*self.inputs, **args)
        self.assertEqual(self.replay(**args, expected_launch_review_sha256=tf.digest(tf.encoded(decision)))["actions"],
                         self.replay()["actions"])
        with self.assertRaisesRegex(ValueError, "launch decision"):
            self.replay(**args)
        changed = tf.encoded(dict(json.loads(original), acquisition_authorized=True))
        with self.assertRaisesRegex(ValueError, "canonical"):
            self.replay(r0_raw=changed, expected_r0_sha256=tf.digest(changed))

    def test_only_the_last_completed_prefix_is_accepted(self):
        self.simulate()
        for n, raw in self.prefixes.items():
            with self.subTest(sequence=n):
                if n == 7:
                    self.assertEqual(self.replay(prefix_raw=raw, expected_prefix_sha256=tf.digest(raw))[
                        "complete_observations"], 2)
                else:
                    with self.assertRaises(ValueError):
                        self.replay(prefix_raw=raw, expected_prefix_sha256=tf.digest(raw))

    def test_torn_or_final_journal_cannot_stand_in_for_prefix(self):
        self.simulate()
        for raw in (self.prefixes[7] + b"{", self.journal.read_bytes(), b""):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                self.replay(prefix_raw=raw, expected_prefix_sha256=tf.digest(raw))

    def mutated_prefix(self, change, requested=30):
        rows = storage.inspect_bytes(self.prefixes[7], self.sha)["samples"]
        change(rows)
        path = self.root / "other.jsonl"
        with storage.ResourceJournal(path, self.sha, requested) as journal:
            for row in rows:
                journal.append(row)
        raw = path.read_bytes()
        return dict(prefix_raw=raw, expected_prefix_sha256=tf.digest(raw))

    def test_prefix_from_another_healthy_run_cannot_be_spliced_in(self):
        self.simulate()
        changes = self.mutated_prefix(lambda rows: rows[1].update(cpu_percent=21))
        with self.assertRaisesRegex(ValueError, "sealed journal differs"):
            self.replay(**changes)

    def test_monitor_budget_too_short(self):
        self.simulate()
        changes = self.mutated_prefix(lambda rows: None, requested=28)
        with self.assertRaisesRegex(ValueError, "budget"):
            rehearsal.rehearse_launch(*self.inputs, **dict(self.early, **changes))

    def test_earlier_resource_alert_blocks_start_even_after_recovery(self):
        self.simulate()
        changes = self.mutated_prefix(lambda rows: rows[1].update(memory_bytes=1))
        with self.assertRaisesRegex(ValueError, "unhealthy"):
            rehearsal.rehearse_launch(*self.inputs, **dict(self.early, **changes))

    def test_replay_needs_explicit_stopped_copy_and_valid_controls(self):
        self.simulate()
        for key in ("confirm_stopped_copies", "owner_scope_ok", "controls_ok"):
            for bad in (False, None, 1):
                with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                    self.replay(**{key: bad})

    def test_last_second_before_window_requires_current_prefix(self):
        self.early["launch_utc"] = self.start - 5
        self.simulate()
        timely = dict(self.early, launch_utc=self.start - 1)
        decision = rehearsal.rehearse_launch(*self.inputs, **timely)
        self.assertEqual(decision["monitor_sequence"], 16)
        with self.assertRaisesRegex(ValueError, "launch decision"):
            self.replay(**timely)
        raw = self.prefixes[15]
        args = dict(self.early, launch_utc=self.start - 1, prefix_raw=raw, expected_prefix_sha256=tf.digest(raw))
        # The shorter prefix is fresh in isolation, but omits a completed sample.
        self.assertEqual(rehearsal.rehearse_launch(*self.inputs, **args)["monitor_sequence"], 15)
        with self.assertRaisesRegex(ValueError, "last completed"):
            self.replay(**args)

    def test_stale_by_one_second_is_rejected_before_replay(self):
        self.simulate()
        args = dict(self.early, launch_utc=self.start - 40)
        self.assertEqual(rehearsal.rehearse_launch(*self.inputs, **args)["monitor_sequence"], 7)
        with self.assertRaisesRegex(ValueError, "stale"):
            rehearsal.rehearse_launch(*self.inputs, **dict(args, launch_utc=self.start - 39))

    def test_early_monitor_gap_cannot_be_masked_by_a_fresh_sample(self):
        self.simulate()
        def remove_two(rows):
            del rows[1:3]

        changes = self.mutated_prefix(remove_two)
        with self.assertRaisesRegex(ValueError, "mistimed"):
            rehearsal.rehearse_launch(*self.inputs, **dict(self.early, **changes))

    def test_receipt_one_nanosecond_in_future_cannot_be_used(self):
        self.simulate()
        changes = self.mutated_prefix(lambda rows: rows[-1].update(utc_ns=rows[-1]["utc_ns"] + 1))
        with self.assertRaisesRegex(ValueError, "mistimed"):
            rehearsal.rehearse_launch(*self.inputs, **dict(self.early, **changes))
