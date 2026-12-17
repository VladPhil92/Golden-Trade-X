"""Synthetic regression for the opt-in R2 cap; no terminal or filesystem."""
import unittest
from unittest.mock import patch

from scripts import agent_native_mtf_runtime as rt


class ObservationCapTests(unittest.TestCase):
    def test_guard(self):
        for count in (0, 1):
            rt._guard_observations([None] * count, 2)
        for count in (2, 3, 4):
            with self.assertRaises(rt.ObservationLimitReached):
                rt._guard_observations([None] * count, 2)

    def test_invalid_limits(self):
        for limit in (True, 0, 1, 3, 2.0, "2"):
            with self.assertRaises(ValueError):
                rt._observation_limit(limit)

    def test_no_third_step_or_wait(self):
        def outcome(complete, partial, now):
            return {"status": "SLOT_RETAINED", "reconciliation": {
                "as_of_utc": now, "counts": {"COMPLETE_ARTIFACT": complete, "PARTIAL_ARTIFACT": partial}}}
        with patch.object(rt.campaign, "parse_plan", return_value={
            "start_utc": 100, "slot_count": 6
        }), patch.object(rt, "step", side_effect=[
            outcome(1, 0, 101), outcome(1, 1, 161)
        ]) as step, patch.object(rt.time, "sleep") as sleep:
            with self.assertRaises(rt.ObservationLimitReached):
                rt.run_foreground(None, None, None, None, None, None,
                                  expected_server=None, expected_login=None,
                                  clock_reference=None, sleep=sleep,
                                  observation_limit=2)
            self.assertEqual(step.call_count, 2)
            sleep.assert_called_once_with(59)
            self.assertEqual(step.call_args.kwargs["observation_limit"], 2)

    def test_two_partial_observations_stop_without_extra_wait(self):
        outcomes = [
            {"status": "SLOT_RETAINED", "reconciliation": {
                "as_of_utc": now, "counts": {
                    "COMPLETE_ARTIFACT": 0, "PARTIAL_ARTIFACT": count}}}
            for count, now in ((1, 101), (2, 161))
        ]
        with patch.object(rt.campaign, "parse_plan", return_value={
            "start_utc": 100, "slot_count": 6
        }), patch.object(rt, "step", side_effect=outcomes) as step, patch.object(rt.time, "sleep") as sleep:
            with self.assertRaises(rt.ObservationLimitReached):
                rt.run_foreground(None, None, None, None, None, None,
                                  expected_server=None, expected_login=None,
                                  clock_reference=None, sleep=sleep,
                                  observation_limit=2)
            self.assertEqual(step.call_count, 2)
            sleep.assert_called_once_with(59)
