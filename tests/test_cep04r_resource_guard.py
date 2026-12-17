"""Synthetic resource snapshots; no host or terminal access."""
import unittest

from scripts import cep04_resource_journal as j
from scripts.cep04r_resource_guard import ResourceGuard, ResourceStopRequired

PIN = "a" * 64
NS = 10**9


def snapshot(*samples):
    raw, prev = j.line("header", 0, j.ZERO, {
        "schema": 1, "plan_sha256": PIN, "requested_samples": 90})
    for seq, (stamp, cpu) in enumerate(samples, 1):
        line, prev = j.line("sample", seq, prev, {
            "utc_ns": stamp * NS, "cpu_percent": cpu,
            "memory_bytes": 2**31, "disk_bytes": 6 * 2**30})
        raw += line
    return raw


class ResourceGuardTests(unittest.TestCase):
    def test_fresh_extension(self):
        guard = ResourceGuard(PIN)
        self.assertFalse(guard.check(snapshot((100, 85)), 105 * NS)["acquisition_authorized"])
        self.assertEqual(guard.check(snapshot((100, 85), (105, 20)), 110 * NS)["sample_count"], 2)

    def test_alert_latches(self):
        guard = ResourceGuard(PIN)
        with self.assertRaises(ResourceStopRequired):
            guard.check(snapshot((100, 87.5)), 100 * NS)
        with self.assertRaises(ResourceStopRequired):
            guard.check(snapshot((100, 20)), 100 * NS)

    def test_bad_snapshots(self):
        for raw, now in (
            (snapshot(), 100), (snapshot((100, 20)), 111),
            (snapshot((100, 20)), 99), (snapshot((100, 20)) + b"x", 100),
            (snapshot((100, 20), (111, 20)), 111),
        ):
            with self.assertRaises(ResourceStopRequired):
                ResourceGuard(PIN).check(raw, now * NS)

    def test_regression(self):
        guard = ResourceGuard(PIN)
        guard.check(snapshot((100, 20), (105, 20)), 105 * NS)
        with self.assertRaises(ResourceStopRequired):
            guard.check(snapshot((100, 20)), 106 * NS)
