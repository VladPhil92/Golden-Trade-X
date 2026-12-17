"""Cross-check a synthetic stopped copy without a broker, signals or a live worker."""
import json
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_operator as operator
from scripts import agent_native_mtf_runtime as runtime
from scripts import agent_system_health as health
from scripts import agent_timeframe_registry as tf
from scripts import cep04_monitor_adapter as monitor
from scripts import cep04_resource_journal as storage
from scripts import cep04_r2_launch_contract as contract
from scripts import cep04_stop_runner as stop
from scripts.cep04_monitored_stop import review_monitored_stop, review_monitored_transition
from scripts.cep04_stop_target import review_target, review_transition
from tests.test_agent_native_mtf_capture import setup as fake_terminal


class SyntheticStop:
    stopped = False

    def __init__(self, plan):
        self.plan = plan

    def deliver(self):
        self.stopped = True
        return True

    def snapshot(self):
        return dict(marker_plan=self.plan, parent_exited=self.stopped,
                    workers_exited=self.stopped, inventory_stable=self.stopped,
                    exit_code=130 if self.stopped else None)


class StopTargetTests(unittest.TestCase):
    def observe(self, *, slots=6, observed=(1, 2), missing_frame=None, preserve_first=False):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "runtime"
        terminal, pr, psha, cr = fake_terminal()
        self.start = terminal.now // 60 * 60 + 10
        raw, _ = campaign.prepare_plan(
            pr, cr, expected_profile_sha256=psha, expected_calendar_sha256=tf.digest(cr),
            server_offset_seconds=0, declared_at_utc=self.start - 120,
            start_utc=self.start, slot_count=slots)
        self.sha = tf.digest(raw)
        self.inputs = (self.root, raw, self.sha, pr, cr)
        runtime.initialize(*self.inputs, now=self.start - 1)
        pins = []
        for i in observed:
            terminal.now = self.start + (i - 1) * 60
            terminal.missing = missing_frame if i == 2 else None
            runtime.step(*self.inputs, terminal, expected_server="synthetic", expected_login=123,
                         clock_reference="BTCUSD", clock=lambda: terminal.now, sleep=lambda _: None)
            pins.append(tf.digest(runtime.paths(self.root, i)[2].read_bytes()))
            if i == 1 and preserve_first:
                self.first = self.root.parent / "first"
                shutil.copytree(self.root, self.first)
        return pins

    def build(self, *, reverse=False, **kwargs):
        pins = self.observe(**kwargs)
        if reverse:
            pins.reverse()
        path = self.root.parent / "stop.jsonl"
        with stop.StopJournal(path, self.sha) as journal:
            stop.run(SyntheticStop(self.sha), journal, self.sha, tf.digest(b"parent"), tf.digest(b"worker"),
                     tuple(pins[:2]), iter(range(100)).__next__, lambda _: None)
        marker = (self.sha + "\r\n").encode()
        data = path.read_bytes()
        self.options = dict(journal_raw=data, expected_journal_sha256=tf.digest(data),
                            marker_raw=marker, expected_marker_sha256=tf.digest(marker),
                            confirm_stopped_copy=True)
        self.refresh()

    def refresh(self):
        inspection = operator.inspect_interruption(*self.inputs, confirm_stopped_copy=True)
        raw = tf.encoded(inspection)
        self.options.update(report_raw=raw, expected_report_sha256=tf.digest(raw))

    def review(self, **changes):
        return review_target(*self.inputs, **dict(self.options, **changes))

    def test_two_verified_slots_read_only(self):
        self.build()

        def inventory():
            return {p.name: p.read_bytes() for p in self.root.iterdir()}

        before = inventory()
        result = self.review()
        self.assertEqual(result["status"], "STOP_TARGET_MATCH_REVIEW_REQUIRED")
        self.assertEqual(result["complete_observations"], 2)
        self.assertEqual(result["not_due"], 4)
        self.assertEqual(result, self.review())
        self.assertFalse(any(v for k, v in result.items() if k.endswith(("_verified", "_authorized"))))
        self.assertEqual(before, inventory())
        self.assertNotIn(str(self.root), str(result))

    def test_wrong_geometry(self):
        self.build(slots=3)
        with self.assertRaisesRegex(ValueError, "six-minute"):
            self.review()

    def test_wrong_order(self):
        self.build(reverse=True)
        with self.assertRaisesRegex(ValueError, "ordered receipt"):
            self.review()

    def test_partial_artifact_with_valid_triplet(self):
        self.build(missing_frame="M5")
        with self.assertRaisesRegex(ValueError, "first two"):
            self.review()

    def test_gap_or_extra_observation(self):
        for observed in ((1, 3), (1, 2, 3)):
            with self.subTest(observed=observed):
                self.build(observed=observed)
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.review()

    def test_partial_third_or_interrupted_clock(self):
        for name in ("slot-003.attempt.json", ".clock-abcdefgh.tmp"):
            with self.subTest(name=name):
                self.build()
                (self.root / name).write_bytes(b"partial")
                self.refresh()
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.review()

    def test_third_window_already_open(self):
        self.build()
        runtime.advance_clock(self.root, self.sha, self.start + 120)
        self.refresh()
        with self.assertRaisesRegex(ValueError, "first two"):
            self.review()

    def test_unconfirmed_or_bad_pins(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            self.review(confirm_stopped_copy=1)
        for key in ("expected_report_sha256", "expected_journal_sha256", "expected_marker_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.review(**{key: tf.digest(b"wrong")})

    def test_torn_journal_even_if_repinned(self):
        self.build()
        torn = self.options["journal_raw"] + b"tail"
        with self.assertRaisesRegex(ValueError, "controlled stop"):
            self.review(journal_raw=torn, expected_journal_sha256=tf.digest(torn))

    def test_inventory_changed_between_reads(self):
        self.build()
        original = operator.inspect_interruption
        calls = []

        def changed(*args, **kwargs):
            if calls:
                (self.root / ".runtime.lock").write_bytes(b"changed")
            calls.append(True)
            return original(*args, **kwargs)

        with patch.object(operator, "inspect_interruption", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "between inspections"):
                self.review()

    def prepare_transition(self, **options):
        self.observe(preserve_first=True, **options)
        self.snapshots = (self.first, *self.inputs)
        self.samples = tuple(contract.Sample(t, t, 20, 3, 10, True, True, True)
                             for t in (self.start, self.start + 60))
        self.pins = self.inspections()

    def inspections(self):
        return tuple(operator.inspect_interruption(
            root, *self.inputs[1:], confirm_stopped_copy=True)["report_sha256"]
            for root in (self.first, self.root))

    def transition(self, **changes):
        options = dict(inspection_pins=self.pins, samples=self.samples, confirm_stopped_copies=True)
        return review_transition(*self.snapshots, **dict(options, **changes))

    def test_transition_through_one_shot_runner_and_final_review(self):
        self.prepare_transition()
        self.check_synthetic_stop(self.transition())

    def check_synthetic_stop(self, result):
        backend = SyntheticStop(self.sha)
        self.assertFalse(result["signal_sent"])
        self.assertEqual(result["advisory_action"], "REQUEST_STOP")
        self.assertEqual(result["reason"], "TARGET")
        path = self.root.parent / "simulation.jsonl"
        with patch.object(backend, "deliver", wraps=backend.deliver) as deliver:
            with stop.StopJournal(path, self.sha) as journal:
                phase = stop.run(backend, journal, self.sha, tf.digest(b"p"), tf.digest(b"w"),
                                 tuple(result["receipt_sha256s"]), iter(range(100)).__next__, lambda _: None)
            deliver.assert_called_once_with()
        self.assertEqual(phase, "STOPPED_REVIEW_REQUIRED")
        data = path.read_bytes()
        marker = (self.sha + "\n").encode()
        self.options = dict(journal_raw=data, expected_journal_sha256=tf.digest(data),
                            marker_raw=marker, expected_marker_sha256=tf.digest(marker),
                            confirm_stopped_copy=True)
        self.refresh()
        self.assertEqual(result["receipt_sha256s"], self.review()["receipt_sha256s"])

    def test_transition_delivery_failure_is_not_retried(self):
        self.prepare_transition()
        backend = SyntheticStop(self.sha)
        result = self.transition()
        path = self.root.parent / "simulation.jsonl"
        with patch.object(backend, "deliver", side_effect=OSError("unknown")) as deliver:
            with stop.StopJournal(path, self.sha) as journal:
                phase = stop.run(backend, journal, self.sha, tf.digest(b"p"), tf.digest(b"w"),
                                 tuple(result["receipt_sha256s"]), iter(range(100)).__next__, lambda _: None)
            deliver.assert_called_once_with()
        self.assertEqual(phase, "DEFERRED")
        with self.assertRaises(FileExistsError):
            stop.StopJournal(path, self.sha)

    def test_transition_requires_previous_bytes_even_with_new_pin(self):
        self.prepare_transition()
        for path in runtime.paths(self.root, 1)[::2]:
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "first observation changed"):
                self.transition(inspection_pins=self.inspections())
            path.write_bytes(original)

    def test_transition_rejects_partial_or_late_target(self):
        for settings in (dict(missing_frame="M5"), dict(observed=(1, 3)), dict(observed=(1, 2, 3))):
            with self.subTest(settings=settings):
                self.prepare_transition(**settings)
                with self.assertRaisesRegex(ValueError, "first two"):
                    self.transition()

    def test_transition_requires_retained_copies(self):
        self.prepare_transition()
        for changes in (dict(confirm_stopped_copies=1), dict(inspection_pins=self.pins[::-1]),
                        dict(samples=self.samples[:1]), dict(inspection_pins=self.pins[:1])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.transition(**changes)

    def test_transition_rejects_invalid_health_scope_clock_or_counts(self):
        self.prepare_transition()
        for i in range(2):
            for changes in (dict(complete=1), dict(partial=True), dict(missing=1),
                            dict(now=self.start + 20), dict(monitor_time=self.start - 11),
                            dict(cpu=86), dict(ram_gib=1), dict(disk_gib=4), dict(cpu=10**400),
                            dict(controls_ok=False), dict(owner_scope_ok=False),
                            dict(monitor_persisted=False), dict(worker_exited=True)):
                samples = list(self.samples)
                samples[i] = replace(samples[i], **changes)
                with self.subTest(i=i, changes=changes), self.assertRaises(ValueError):
                    self.transition(samples=tuple(samples))

    def prepare_monitor(self, *, offset=-80, count=30, latency=250_000_000, gap=0):
        self.prepare_transition()
        path = self.root.parent / "monitor.jsonl"
        tick = 0
        calls = 0

        def probe(_):
            nonlocal tick, calls
            calls += 1
            tick += latency
            return {"platform": "synthetic", "cpu_used_percent": 85,
                    "memory": health.capacity(8 * 2**30, 3 * 2**29),
                    "journal_volume": health.capacity(20 * 2**30, 5 * 2**30)}

        def sleep(seconds):
            nonlocal tick
            tick += round(seconds * 10**9) + (gap if calls == 8 else 0)

        report = monitor.collect_candidate(
            path.parent / "unused.sqlite", path, self.sha, samples=count, read_host=probe,
            wall_ns=lambda: (self.start + offset) * 10**9 + tick, monotonic_ns=lambda: tick,
            sleep=sleep, acknowledge=lambda *_: None)
        journal = path.read_bytes()
        trace = storage.encode(report["trace"])
        self.monitor_options = dict(
            inspection_pins=self.pins, cutoffs_utc=(self.start, self.start + 60),
            journal_raw=journal, expected_journal_sha256=tf.digest(journal),
            trace_raw=trace, expected_trace_sha256=tf.digest(trace),
            controls_ok=True, owner_scope_ok=True, confirm_stopped_copies=True)

    def monitored(self, **changes):
        return review_monitored_transition(*self.snapshots, **dict(self.monitor_options, **changes))

    def test_monitored_cutoffs_exclude_measurement_still_underway(self):
        self.prepare_monitor()
        result = self.monitored()
        self.assertEqual(result["monitor_sequences"], [16, 28])
        self.assertEqual(result["sample_count"], 30)
        self.assertEqual(result["receipt_sha256s"], self.transition()["receipt_sha256s"])
        self.assertEqual(result["advisory_action"], "REQUEST_STOP")
        self.assertEqual(result, self.monitored())
        self.assertFalse(any(v for k, v in result.items() if k.endswith(
            ("_verified", "_authenticated", "_sent", "_authorized", "_approved"))))
        self.assertEqual(result.pop("report_sha256"), tf.digest(storage.encode(result)))

    def test_monitored_measurements_exactly_at_cutoffs(self):
        self.prepare_monitor(latency=0)
        self.assertEqual(self.monitored()["monitor_sequences"], [17, 29])

    def test_monitored_rejects_missing_controls_and_external_pins(self):
        self.prepare_monitor()
        for field in ("expected_journal_sha256", "expected_trace_sha256", "controls_ok",
                      "owner_scope_ok", "confirm_stopped_copies"):
            for value in (None, 1, "a" * 64):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.monitored(**{field: value})

    def test_monitored_rejects_clock_and_inventory_mismatch(self):
        self.prepare_monitor()
        for cutoffs in ((self.start, self.start + 59), (self.start + 1, self.start + 60),
                        (self.start, self.start + 61), (False, self.start + 60)):
            with self.subTest(cutoffs=cutoffs), self.assertRaises(ValueError):
                self.monitored(cutoffs_utc=cutoffs)
        with self.assertRaises(ValueError):
            self.monitored(inspection_pins=self.pins[::-1])

    def test_monitored_rejects_unsealed_or_torn_even_with_fresh_hash(self):
        self.prepare_monitor()
        prefix = b"".join(self.monitor_options["journal_raw"].splitlines(keepends=True)[:-1])
        for raw in (prefix, prefix + b"torn"):
            with self.assertRaisesRegex(ValueError, "not sealed"):
                self.monitored(journal_raw=raw, expected_journal_sha256=tf.digest(raw))

    def test_monitored_rejects_late_start_early_end_and_internal_gap(self):
        for settings in (dict(offset=-79), dict(count=28), dict(gap=5_000_000_001)):
            with self.subTest(settings=settings):
                self.prepare_monitor(**settings)
                with self.assertRaisesRegex(ValueError, "span|gap"):
                    self.monitored()

    def replace_monitor(self, *, alter_journal=None, alter_trace=None, plan=None):
        stored = storage.inspect_bytes(self.monitor_options["journal_raw"], self.sha)
        samples = stored["samples"]
        trace = json.loads(self.monitor_options["trace_raw"])
        if alter_journal:
            alter_journal(samples)
        if alter_trace:
            alter_trace(trace)
        path = self.root.parent / "modified.jsonl"
        with storage.ResourceJournal(path, plan or self.sha, len(samples)) as journal:
            for row in samples:
                journal.append(row)
            journal.seal()
        trace.pop("report_sha256")
        trace["report_sha256"] = tf.digest(storage.encode(trace))
        trace_raw = storage.encode(trace)
        journal_raw = path.read_bytes()
        return dict(journal_raw=journal_raw, expected_journal_sha256=tf.digest(journal_raw),
                    trace_raw=trace_raw, expected_trace_sha256=tf.digest(trace_raw))

    def test_monitored_rejects_another_plan_even_with_resealed_journal(self):
        self.prepare_monitor()
        with self.assertRaisesRegex(ValueError, "journal header"):
            self.monitored(**self.replace_monitor(plan=tf.digest(b"another plan")))

    def test_monitored_rejects_disagreement_even_away_from_decisions(self):
        for field, value, reason in (("cpu_percent", 80, "disagree"),
                                     ("disk_bytes", 8 * 2**30, "disagree"),
                                     ("memory_bytes", 2**31, "disagree"),
                                     ("utc_ns", None, "outside trace")):
            self.prepare_monitor()

            def alter(samples):
                samples[8][field] = value if value is not None else samples[8][field] + 1

            with self.subTest(field=field), self.assertRaisesRegex(ValueError, reason):
                self.monitored(**self.replace_monitor(alter_journal=alter))

    def test_monitored_rejects_recomputed_alert_between_decisions(self):
        for metric in ("cpu", "memory", "volume"):
            self.prepare_monitor()

            def alter(samples):
                if metric == "cpu":
                    samples[20]["cpu_percent"] = 85.01
                else:
                    key = "memory_bytes" if metric == "memory" else "disk_bytes"
                    samples[20][key] -= 1

            def align(trace):
                row = trace["samples"][20]
                if metric == "cpu":
                    row["cpu_used_percent"] = trace["summary"]["max_sampled_cpu_percent"] = 85.01
                else:
                    free = row[metric]["available_bytes"] - 1
                    row[metric] = health.capacity(row[metric]["total_bytes"], free)
                    key = "memory" if metric == "memory" else "disk"
                    trace["summary"]["min_sampled_available_" + key + "_bytes"] = free

            with self.subTest(metric=metric), self.assertRaisesRegex(ValueError, "resource alert"):
                self.monitored(**self.replace_monitor(alter_journal=alter, alter_trace=align))

    def test_monitored_rejects_different_declared_cadence(self):
        self.prepare_monitor()
        changed = self.replace_monitor(alter_trace=lambda trace: trace.update(interval_seconds=4))
        with self.assertRaisesRegex(ValueError, "schedule"):
            self.monitored(**changed)

    def setup_monitored_stop(self):
        self.prepare_monitor()
        self.check_synthetic_stop(self.monitored())

    def final_check(self, **changes):
        args = dict(self.monitor_options)
        args["monitor_journal_raw"] = args.pop("journal_raw")
        args["expected_monitor_journal_sha256"] = args.pop("expected_journal_sha256")
        args.update(self.options)
        args["stop_journal_raw"] = args.pop("journal_raw")
        args["expected_stop_journal_sha256"] = args.pop("expected_journal_sha256")
        args.pop("confirm_stopped_copy")
        return review_monitored_stop(*self.snapshots, **dict(args, **changes))

    def test_monitored_stop_through_single_delivery_and_retained_report(self):
        self.setup_monitored_stop()
        result = self.final_check()
        self.assertEqual(result["status"], "MONITORED_STOP_REVIEW_REQUIRED")
        self.assertEqual(result["transition_sha256"], self.monitored()["report_sha256"])
        self.assertEqual(result["stop_review_sha256"], self.review()["report_sha256"])
        self.assertEqual(result["stop_journal_sha256"], self.options["expected_journal_sha256"])
        self.assertFalse(result["stop_timing_verified"])
        self.assertFalse(result["marker_release_authorized"])
        self.assertNotIn(str(self.root), str(result))
        self.assertEqual(result.pop("report_sha256"), tf.digest(storage.encode(result)))

    def test_monitored_stop_rejects_wrong_report_marker_or_stop_journal(self):
        self.setup_monitored_stop()
        for key in ("expected_stop_journal_sha256", "expected_marker_sha256", "expected_report_sha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.final_check(**{key: tf.digest(b"different evidence")})

    def test_monitored_stop_detects_replacement_after_decision(self):
        self.setup_monitored_stop()
        original = review_monitored_transition

        def substitute(*args, **kwargs):
            decision = original(*args, **kwargs)
            (self.root / ".runtime.lock").write_bytes(b"replacement")
            return decision

        (self.root / ".runtime.lock").write_bytes(b"replacement")
        self.refresh()
        (self.root / ".runtime.lock").unlink()
        with patch("scripts.cep04_monitored_stop.review_monitored_transition", side_effect=substitute):
            with self.assertRaisesRegex(ValueError, "final inspection differs"):
                self.final_check()

    def test_monitored_clock_drift_despite_individually_bounded_gaps(self):
        self.prepare_monitor()

        def change(trace):
            for i, row in enumerate(trace["samples"]):
                row["start_elapsed_ns"] += i * 10**9
                row["end_elapsed_ns"] += i * 10**9
            trace["elapsed_ns"] = trace["samples"][-1]["end_elapsed_ns"]
            trace["max_start_spacing_ns"] = 6 * 10**9

        with self.assertRaisesRegex(ValueError, "clocks diverged"):
            self.monitored(**self.replace_monitor(alter_trace=change))

    def test_monitored_maximum_journal_capacity_preserves_inputs(self):
        self.prepare_monitor(count=storage.MAX_ROWS)
        self.check_synthetic_stop(self.monitored())

        def retained():
            return {p.relative_to(self.root.parent): p.read_bytes()
                    for p in self.root.parent.rglob("*") if p.is_file()}

        before = retained()
        result = self.final_check()
        self.assertEqual(result["sample_count"], storage.MAX_ROWS)
        self.assertEqual(result["monitor_journal_sha256"], self.monitor_options["expected_journal_sha256"])
        self.assertEqual(before, retained())

    def test_monitored_post_cutoff_overrun_requires_review(self):
        self.prepare_monitor()
        # A slow probe at the end is still part of the retained evidence.
        def overrun(trace):
            last = trace["samples"][-1]
            last["ended_utc_ns"] += 11 * 10**9
            last["end_elapsed_ns"] += 11 * 10**9
            trace["elapsed_ns"] = last["end_elapsed_ns"]

        with self.assertRaisesRegex(ValueError, "too slow"):
            self.monitored(**self.replace_monitor(alter_trace=overrun))

    def test_monitored_duplicate_trace_key_even_with_new_transport_digest(self):
        self.prepare_monitor()
        duplicate = b'{"schema":1,' + self.monitor_options["trace_raw"][1:]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.monitored(trace_raw=duplicate, expected_trace_sha256=tf.digest(duplicate))
