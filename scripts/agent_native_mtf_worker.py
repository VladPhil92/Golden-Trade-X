"""Operator-only, isolated native MTF connector for a single DEMO sweep.

The parent owns campaign state. The worker can write only its private
staging artifact/receipt under normal cooperative use. No orders or retry.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_capture as capture
from scripts import agent_native_mtf_evidence as evidence
from scripts import agent_report_publication as publication

MAX_REQUEST_BYTES = 1024**2
MAX_RECEIPT_BYTES = 8192
MAX_TIMEOUT_SECONDS = 40
ROOT = Path(__file__).resolve().parents[1]


# Fixed process protocol; neither exception strings nor worker stdout are trusted.
WORKER_EXIT_CODES = {
    20: "WORKER_REQUEST", 21: "WORKER_DEPENDENCY", 22: "MT5_INITIALIZATION",
    23: "WORKER_SWEEP", 24: "MT5_SHUTDOWN", 25: "WORKER_RECEIPT",
    26: "WORKER_CLOCK", 130: "WORKER_INTERRUPTED",
}
MESSAGES = {
    "WORKER_REQUEST": "isolated connector request rejected",
    "WORKER_DEPENDENCY": "isolated connector dependency unavailable",
    "MT5_INITIALIZATION": "isolated connector MT5 initialization rejected",
    "WORKER_SWEEP": "isolated connector sweep rejected",
    "MT5_SHUTDOWN": "isolated connector MT5 shutdown rejected",
    "WORKER_RECEIPT": "isolated connector worker receipt rejected",
    "WORKER_CLOCK": "isolated connector worker clock rejected",
    "WORKER_INTERRUPTED": "isolated connector worker interrupted",
    "WORKER_UNKNOWN": "isolated connector worker rejected; operator inspection required",
    "PARENT_TIMEOUT": "isolated connector timeout; operator inspection required",
    "PARENT_LAUNCH": "isolated connector launch rejected",
    "PARENT_TERMINATION_UNCONFIRMED": "worker exit unconfirmed; preserve evidence and inspect processes",
    "PARENT_CLOCK": "isolated connector clock or deadline rejected",
    "PARENT_RECEIPT": "isolated connector receipt invalid",
    "PARENT_REFERENCE": "isolated connector clock reference mismatch",
    "PARENT_PUBLISH_CLOCK": "isolated connector publication clock or deadline rejected",
    "PARENT_PUBLICATION": "isolated connector publication rejected",
    "OPERATOR_START_TOO_EARLY": "GTX launch more than 60 seconds before the planned start; review schedule.",
    "OPERATOR_REJECTED": "GTX rejected operation; inspect retained inputs and runtime. No automatic retry.",
    "OPERATOR_UNEXPECTED": "GTX unexpected operator failure; preserve evidence for inspection.",
    "OPERATOR_OBSERVATION_LIMIT": "GTX stopped after two retained observations; preserve evidence, no resume or retry.",
    "OPERATOR_DEADLINE": "GTX stopped at the hard deadline; preserve evidence, no resume or retry.",
    "OPERATOR_RESOURCE_STOP": "GTX stopped on resource alert, stale or invalid monitor; preserve evidence, no resume or retry.",
    "OPERATOR_INTERRUPTED": "GTX stopped; inspect retained runtime and operator lease before resuming.",
}


class DiagnosticError(ValueError):
    """A stage classification, not proof of the underlying root cause."""

    def __init__(self, code):
        self.code = code if type(code) is str and code in MESSAGES else "WORKER_UNKNOWN"
        super().__init__(MESSAGES[self.code])


@contextmanager
def stage(code):
    try:
        yield
    except DiagnosticError:
        raise
    except Exception:
        raise DiagnosticError(code) from None


def failure_record(code):
    safe = DiagnosticError(code).code
    return {"schema": 1, "model": "GTX_NATIVE_FAILURE_V1", "status": "OPERATOR_REVIEW_REQUIRED",
            "code": safe, "root_cause_verified": False, "retry_authorized": False,
            "acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False}


def read(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("isolated connector output missing or invalid")
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if not 0 < len(raw) <= limit:
        raise ValueError("isolated connector byte budget exceeded")
    return raw


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=tf.strict_object,
                      parse_constant=calendar.reject_constant)


def terminal_path(value):
    path = Path(value).resolve(strict=True)
    if not path.is_file() or path.name.lower() != "terminal64.exe":
        raise ValueError("explicit terminal64.exe required")
    return path


def _supervised_worker(command, request, timeout, stop_check):
    """Poll one child while blocked in native code. Never relaunch on failure.

    The stop callback may reject a stale or unhealthy monitor. Only the Python
    worker is owned here; terminal exit is not asserted.
    """
    if not callable(stop_check):
        raise ValueError("stop check must be callable")
    stop_check()
    # A seekable input file avoids a blocking pipe write on Windows if the
    # child stalls before reading its request.
    with tempfile.TemporaryFile() as input_file:
        input_file.write(request)
        input_file.seek(0)
        stop_check()
        process = subprocess.Popen(command, stdin=input_file, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, cwd=ROOT, shell=False)
        try:
            deadline = time.monotonic() + timeout
            while True:
                stop_check()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise DiagnosticError("PARENT_TIMEOUT")
                try:
                    process.wait(timeout=min(1.0, remaining))
                    stop_check()
                    return subprocess.CompletedProcess(command, process.returncode)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                try:
                    process.kill()
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    raise DiagnosticError("PARENT_TERMINATION_UNCONFIRMED") from None


def collect(output, profile_raw, profile_sha256, calendar_raw, *,
            terminal, expected_server, expected_login, server_offset_seconds,
            clock_reference, deadline_utc, clock=time.time, stop_check=None):
    """Launch one fixed worker command; never publish on timeout or rejection.

    The subprocess timeout covers the worker after process creation,
    including MT5 initialization, reads, shutdown and staging writes.
    It does not bound OS process creation, native terminal lifetime, or
    filesystem stalls. A failed attempt remains ambiguous in the runtime.
    """
    destination = publication.output_path(output, ())
    if not destination.parent.is_dir():
        raise FileNotFoundError("capture output directory unavailable")
    terminal = terminal_path(terminal)
    profile = tf.parse_profile(profile_raw, profile_sha256)
    calendar.parse_calendar(calendar_raw, profile_raw, profile_sha256)
    source = profile["source"]
    if (source["server"] != expected_server or source["account_binding_sha256"]
            != capture.account_binding(expected_server, expected_login)):
        raise ValueError("profile account binding mismatch")
    tf.integer(server_offset_seconds, -50400, 50400)
    if server_offset_seconds % 900:
        raise ValueError("invalid fixed offset")
    tf.identity(clock_reference, 64)
    deadline = tf.integer(deadline_utc, 1, tf.MAX_TIMESTAMP-1)
    request = {"schema": 1, "profile_utf8": profile_raw.decode("utf-8"),
               "calendar_utf8": calendar_raw.decode("utf-8"), "profile_sha256": profile_sha256,
               "terminal": str(terminal), "server": expected_server, "login": expected_login,
               "offset": server_offset_seconds, "reference": clock_reference,
               "deadline_utc": deadline}
    raw_request = tf.encoded(request)
    if len(raw_request) > MAX_REQUEST_BYTES:
        raise ValueError("isolated connector request byte budget exceeded")
    with tempfile.TemporaryDirectory(prefix="gtx-mtf-worker-") as folder:
        staging = Path(folder)
        before = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
        timeout = min(MAX_TIMEOUT_SECONDS, deadline-before-1)
        if timeout < 1:
            raise ValueError("insufficient isolated connector slot budget")
        command = [sys.executable, "-m", "scripts.agent_native_mtf_worker", "--worker", str(staging)]
        try:
            if stop_check is None:
                result = subprocess.run(command, input=raw_request, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, cwd=ROOT, timeout=timeout,
                                        check=False, shell=False)
            else:
                result = _supervised_worker(command, raw_request, timeout, stop_check)
        except subprocess.TimeoutExpired:
            raise DiagnosticError("PARENT_TIMEOUT") from None
        except OSError:
            raise DiagnosticError("PARENT_LAUNCH") from None
        with stage("PARENT_CLOCK"):
            after = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
            if not before <= after < deadline:
                raise DiagnosticError("PARENT_CLOCK")
        if result.returncode != 0:
            raise DiagnosticError(WORKER_EXIT_CODES.get(result.returncode, "WORKER_UNKNOWN"))
        with stage("PARENT_RECEIPT"):
            receipt = decode(read(staging/"receipt.json", MAX_RECEIPT_BYTES))
            tf.exact(receipt, ("artifact_sha256", "artifact_bytes", "capture_sha256", "status",
                               "training_authorized", "new_order_authorized"))
            raw = read(staging/"artifact.json", capture.MAX_ARTIFACT_BYTES)
            if (tf.integer(receipt["artifact_bytes"], 1, capture.MAX_ARTIFACT_BYTES) != len(raw)
                    or receipt["training_authorized"] is not False or receipt["new_order_authorized"] is not False):
                raise ValueError("isolated connector receipt invalid")
            screen = evidence.verify(raw, receipt["artifact_sha256"], profile_sha256, tf.digest(calendar_raw))
            if (screen["capture_sha256"] != receipt["capture_sha256"]
                    or screen["capture_status"] != receipt["status"]
                    or screen["server_offset_seconds"] != server_offset_seconds
                    or not before <= screen["capture_started_at_utc"] <= screen["capture_as_of_utc"] <= after):
                raise ValueError("isolated connector evidence chronology or receipt mismatch")
        # The structural verifier establishes matching before/after references,
        # but the caller must also pin that reference to the requested symbol.
        with stage("PARENT_REFERENCE"):
            report = decode(raw)["capture"]
            if report["clock_check_before"]["reference"] != clock_reference:
                raise DiagnosticError("PARENT_REFERENCE")
        with stage("PARENT_PUBLISH_CLOCK"):
            prepublish = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
            if not after <= prepublish < deadline:
                raise DiagnosticError("PARENT_PUBLISH_CLOCK")
        with stage("PARENT_PUBLICATION"):
            publication.publish_bytes(destination, raw, capture.MAX_ARTIFACT_BYTES)
        return receipt


def worker(staging, request, mt5, *, clock=time.time, sleep=time.sleep):
    """Single explicit terminal connection; shutdown before receipt publication."""
    tf.exact(request, ("schema", "profile_utf8", "calendar_utf8", "profile_sha256",
                       "terminal", "server", "login", "offset", "reference", "deadline_utc"))
    if type(request["schema"]) is not int or request["schema"] != 1:
        raise ValueError("unsupported worker request")
    terminal = terminal_path(request["terminal"])
    profile_raw = request["profile_utf8"].encode("utf-8")
    calendar_raw = request["calendar_utf8"].encode("utf-8")
    profile = tf.parse_profile(profile_raw, request["profile_sha256"])
    calendar.parse_calendar(calendar_raw, profile_raw, request["profile_sha256"])
    if (profile["source"]["server"] != request["server"]
            or profile["source"]["account_binding_sha256"] != capture.account_binding(request["server"], request["login"])):
        raise ValueError("worker account binding mismatch")
    offset = tf.integer(request["offset"], -50400, 50400)
    if offset % 900:
        raise ValueError("worker offset invalid")
    tf.identity(request["reference"], 64)
    deadline = tf.integer(request["deadline_utc"], 1, tf.MAX_TIMESTAMP-1)
    previous = None

    def checked_clock():
        nonlocal previous
        with stage("WORKER_CLOCK"):
            now = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
            if now >= deadline or (previous is not None and now < previous):
                raise DiagnosticError("WORKER_CLOCK")
        previous = now
        return now

    checked_clock()
    with stage("MT5_INITIALIZATION"):
        initialized = mt5.initialize(str(terminal), timeout=10000)
        if not initialized:
            raise DiagnosticError("MT5_INITIALIZATION")
    try:
        checked_clock()
        with stage("WORKER_SWEEP"):
            receipt = capture.capture_to_file(
                staging/"artifact.json", mt5, profile_raw, request["profile_sha256"], calendar_raw,
                expected_server=request["server"], expected_login=request["login"],
                server_offset_seconds=offset, clock_reference=request["reference"],
                clock=checked_clock, sleep=sleep)
    finally:
        with stage("MT5_SHUTDOWN"):
            mt5.shutdown()
    checked_clock()
    with stage("WORKER_RECEIPT"):
        publication.publish_bytes(publication.output_path(staging/"receipt.json", ()),
                                  tf.encoded(receipt), MAX_RECEIPT_BYTES)


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--worker":
        return 20
    try:
        with stage("WORKER_REQUEST"):
            staging = Path(sys.argv[2])
            if staging.is_symlink() or not staging.is_dir() or any(staging.iterdir()):
                return 20
            raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES+1)
            if not 0 < len(raw) <= MAX_REQUEST_BYTES:
                return 20
            request = decode(raw)
        with stage("WORKER_DEPENDENCY"):
            import MetaTrader5 as mt5
        with stage("WORKER_REQUEST"):
            worker(staging, request, mt5)
    except KeyboardInterrupt:
        return 130
    except DiagnosticError as exc:
        return next((n for n, code in WORKER_EXIT_CODES.items() if code == exc.code), 2)
    except Exception:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

