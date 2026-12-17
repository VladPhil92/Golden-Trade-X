"""Offline subprocess tests. No MT5 import, terminal or market access."""
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from scripts import agent_native_mtf_worker as worker


class SupervisedWorkerTests(unittest.TestCase):
    def test_success_checks_before_and_after(self):
        check = Mock()
        result = worker._supervised_worker(
            [sys.executable, "-c", "import sys; sys.stdin.buffer.read()"],
            b"test", 5, check)
        self.assertEqual(result.returncode, 0)
        self.assertGreaterEqual(check.call_count, 3)

    def test_alert_kills_inflight_worker_without_retry(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [subprocess.TimeoutExpired("worker", 1), 0]
        check = Mock(side_effect=[None, None, None, worker.DiagnosticError("OPERATOR_RESOURCE_STOP")])
        with patch.object(worker.subprocess, "Popen", return_value=child) as launch:
            with self.assertRaises(worker.DiagnosticError) as caught:
                worker._supervised_worker(["worker"], b"request", 5, check)
        self.assertEqual(caught.exception.code, "OPERATOR_RESOURCE_STOP")
        launch.assert_called_once()
        child.kill.assert_called_once()
        self.assertEqual(child.wait.call_args_list[-1].kwargs, {"timeout": 2})
        self.assertEqual(child.wait.call_count, 2)

    def test_alert_prevents_launch(self):
        check = Mock(side_effect=worker.DiagnosticError("OPERATOR_RESOURCE_STOP"))
        with patch.object(worker.subprocess, "Popen") as launch:
            with self.assertRaises(worker.DiagnosticError):
                worker._supervised_worker(["worker"], b"", 5, check)
        launch.assert_not_called()

    def test_unconfirmed_termination_is_explicit(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = subprocess.TimeoutExpired("worker", 2)
        check = Mock(side_effect=[None, None, worker.DiagnosticError("OPERATOR_RESOURCE_STOP")])
        with patch.object(worker.subprocess, "Popen", return_value=child):
            with self.assertRaises(worker.DiagnosticError) as caught:
                worker._supervised_worker(["worker"], b"", 5, check)
        self.assertEqual(caught.exception.code, "PARENT_TERMINATION_UNCONFIRMED")


if __name__ == "__main__":
    unittest.main()
