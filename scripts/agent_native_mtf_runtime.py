"""Explicit operator-only foreground step for a bounded native MTF campaign.

No terminal initialization, scheduler service, automatic retry, order or
training authority. A dedicated directory is a cooperative local lock scope.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import time

from scripts import agent_timeframe_registry as tf
from scripts import agent_daily_session_calendar as calendar
from scripts import agent_native_mtf_campaign as campaign
from scripts import agent_native_mtf_capture as capture
from scripts import agent_native_mtf_evidence as evidence
from scripts import agent_report_publication as publication

MODEL = "GTX_NATIVE_MTF_RUNTIME_V1"
MAX_RECORD_BYTES = 8192


def read(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError("retained runtime file missing or invalid")
    with path.open("rb") as stream:
        # Avoid reserving the full artifact budget for small regular files.
        first = min(limit+1, 16*1024)
        raw = stream.read(first)
        if len(raw) == first and first < limit+1:
            raw += stream.read(limit+1-first)
    if len(raw) > limit:
        raise ValueError("runtime file byte budget exceeded")
    return raw


def put(path, obj):
    publication.publish_bytes(publication.output_path(path, ()),
                              tf.encoded(obj), MAX_RECORD_BYTES)


def load(path):
    return json.loads(read(path, MAX_RECORD_BYTES).decode("utf-8"),
                      object_pairs_hook=tf.strict_object,
                      parse_constant=calendar.reject_constant)


def directory(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("dedicated runtime directory required")
    return path.resolve()


def manifest(plan_sha):
    return {"schema": 1, "model": MODEL, "plan_sha256": plan_sha}


def initialize(path, plan_raw, plan_sha, profile_raw, calendar_raw, *, now):
    """Create a new isolated directory before the first scheduled slot."""
    p = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    now = tf.integer(now, 1, tf.MAX_TIMESTAMP-1)
    if not p["declared_at_utc"] <= now < p["start_utc"]:
        raise ValueError("initialize before first slot")
    root = Path(path)
    root.mkdir(mode=0o700, parents=False, exist_ok=False)
    root = directory(root)
    put(root/"manifest.json", manifest(plan_sha))
    put(root/"clock.json", clock_record(plan_sha, now))


def clock_record(plan_sha, now):
    return {"schema": 1, "plan_sha256": plan_sha, "observed_at_utc": now}


def clock_high_water(root, plan_sha, declared):
    obj = load(root/"clock.json")
    tf.exact(obj, ("schema", "plan_sha256", "observed_at_utc"))
    now = tf.integer(obj["observed_at_utc"], declared, tf.MAX_TIMESTAMP-1)
    if not evidence.exact_bytes(obj, clock_record(plan_sha, now)):
        raise ValueError("runtime clock checkpoint identity mismatch")
    return now


def advance_clock(root, plan_sha, now):
    """Atomically replace only the mutable local clock checkpoint under lock."""
    path = root/"clock.json"
    raw = tf.encoded(clock_record(plan_sha, now))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=root, prefix=".clock-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            if stream.write(raw) != len(raw):
                raise OSError("incomplete clock checkpoint write")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def locked(root):
    # Exclusive creation, no stale-lock removal after process crash.
    path = root/".runtime.lock"
    with path.open("x", encoding="ascii") as stream:
        stream.write("GTX native campaign\n")
    try:
        yield
    finally:
        path.unlink()


def paths(root, i):
    base = f"slot-{i:03d}"
    return root/(base+".attempt.json"), root/(base+".artifact.json"), root/(base+".receipt.json")


def exists(path):
    return path.exists() or path.is_symlink()


def _verify_triplet(root, plan, plan_sha, i, now, last, remaining_bytes):
    """Return original bytes and the screen from the same verification."""
    attempt, artifact, receipt = paths(root, i)
    a, r = load(attempt), load(receipt)
    tf.exact(a, ("schema", "plan_sha256", "slot", "attempted_at_utc"))
    tf.exact(r, ("schema", "plan_sha256", "slot", "artifact_sha256", "artifact_bytes"))
    for obj in (a, r):
        if (type(obj["schema"]) is not int or obj["schema"] != 1
                or obj["plan_sha256"] != plan_sha
                or type(obj["slot"]) is not int or obj["slot"] != i):
            raise ValueError("runtime checkpoint identity mismatch")
    due = plan["start_utc"]+(i-1)*campaign.CADENCE
    attempted = tf.integer(a["attempted_at_utc"], due, due+campaign.CADENCE-1)
    raw = read(artifact, evidence.MAX_BYTES)
    if tf.integer(r["artifact_bytes"], 1, evidence.MAX_BYTES) != len(raw):
        raise ValueError("runtime checkpoint byte length mismatch")
    if len(raw) > remaining_bytes:
        raise ValueError("runtime input byte budget exceeded")
    s = evidence.verify(raw, r["artifact_sha256"], plan["profile_sha256"], plan["calendar_sha256"])
    if (not last <= attempted <= s["capture_started_at_utc"] <= s["capture_as_of_utc"] < due+campaign.CADENCE
            or s["capture_as_of_utc"] > now or s["server_offset_seconds"] != plan["server_offset_seconds"]):
        raise ValueError("runtime checkpoint chronology mismatch")
    return (i, raw, r["artifact_sha256"]), s


def verify_triplet(root, plan, plan_sha, i, now, last, remaining_bytes):
    """Verify a complete original triplet without granting recovery authority."""
    entry, screen = _verify_triplet(root, plan, plan_sha, i, now, last, remaining_bytes)
    return entry, screen["capture_as_of_utc"]


def recover(root, plan, plan_sha, now):
    """Original-byte recovery API retained for offline audits."""
    return _recover(root, plan, plan_sha, now, compact=False)


def _recover(root, plan, plan_sha, now, *, compact):
    """Reverify all originals; optionally retain only in-step projections."""
    if not evidence.exact_bytes(load(root/"manifest.json"), manifest(plan_sha)):
        raise ValueError("runtime plan pin mismatch")
    high_water = clock_high_water(root, plan_sha, plan["declared_at_utc"])
    if now < high_water:
        raise ValueError("runtime clock regression against persisted high-water mark")
    allowed = {"manifest.json", ".runtime.lock", "clock.json"}
    slot_paths = [paths(root, i) for i in range(1, plan["slot_count"]+1)]
    allowed.update(p.name for triplet in slot_paths for p in triplet)
    # Fail closed before expensive evidence verification for an invalid inventory.
    if any(p.name not in allowed for p in root.iterdir()):
        raise ValueError("unexpected runtime file; operator inspection required")
    entries, total, last = [], 0, plan["declared_at_utc"]
    for i, (attempt, artifact, receipt) in enumerate(slot_paths, 1):
        present = [exists(p) for p in (attempt, artifact, receipt)]
        if not any(present):
            continue
        if not all(present):
            raise ValueError("ambiguous interrupted slot; operator inspection required")
        entry, screen = _verify_triplet(root, plan, plan_sha, i, now, last,
                                        campaign.MAX_INPUT_BYTES-total)
        total += len(entry[1])
        last = screen["capture_as_of_utc"]
        if compact:
            entries.append((i, campaign._project_verified_screen(plan, i, screen, now)))
        else:
            entries.append(entry)
        del entry, screen
    if any(p.name not in allowed for p in root.iterdir()):
        raise ValueError("unexpected runtime file; operator inspection required")
    if now < last or high_water < last:
        raise ValueError("runtime clock regression or inconsistent checkpoint")
    return entries, total


class ObservationLimitReached(ValueError):
    """Preserve evidence and require review; never resume automatically."""


class DeadlineReached(ValueError):
    """Hard stop deadline reached before another slot could finish; review."""


MAX_STOP_DEADLINE_SPAN = 360
STOP_POLL_SECONDS = 5


def _stop_deadline(deadline, start):
    if deadline is not None and (
            type(deadline) is not int
            or not start < deadline <= start+MAX_STOP_DEADLINE_SPAN):
        raise ValueError("stop deadline must be an integer within six minutes of start")


def _check_stop(start, deadline, stop_check, now):
    """Raise before a step may begin when a hard stop applies. Never retries."""
    if stop_check is not None:
        stop_check()
    if deadline is None:
        return
    if now >= deadline:
        raise DeadlineReached("stop deadline reached; preserve for review")
    if now >= start:
        slot_end = start+((now-start)//campaign.CADENCE+1)*campaign.CADENCE
        if slot_end > deadline:
            raise DeadlineReached("next slot would end after stop deadline; preserve for review")


def _observation_limit(limit):
    if limit is not None and (type(limit) is not int or limit != 2):
        raise ValueError("R2 observation limit must be exactly two")


def _guard_observations(entries, limit):
    _observation_limit(limit)
    if limit is not None and len(entries) >= limit:
        raise ObservationLimitReached("R2 observation limit reached; preserve for review")


def step(path, plan_raw, plan_sha, profile_raw, calendar_raw, mt5, *,
         expected_server, expected_login, clock_reference,
         clock=time.time, sleep=time.sleep, collector=None, observation_limit=None):
    """Process at most the currently open slot, never an elapsed one.

    After a crash between intent, artifact and receipt, fail closed. No
    self-generated replacement pin or automatic ambiguous-slot adoption.
    """
    _observation_limit(observation_limit)
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    root = directory(path)
    previous = None
    high_water = None

    def current():
        nonlocal previous, high_water
        now = tf.integer(int(clock()), 1, tf.MAX_TIMESTAMP-1)
        if previous is not None and now < previous:
            raise ValueError("runtime clock regression")
        if high_water is not None:
            if now < high_water:
                raise ValueError("runtime clock regression against persisted high-water mark")
            if now > high_water:
                advance_clock(root, plan_sha, now)
                high_water = now
        previous = now
        return now

    def result(status, entries, now):
        report = campaign._report_from_verified_slots(plan, plan_sha, dict(entries), now)
        return {"schema": 1, "model": MODEL, "status": status,
                "reconciliation": report, "training_authorized": False,
                "new_order_authorized": False}

    with locked(root):
        now = current()
        entries, total = _recover(root, plan, plan_sha, now, compact=True)
        _guard_observations(entries, observation_limit)
        high_water = clock_high_water(root, plan_sha, plan["declared_at_utc"])
        if now > high_water:
            advance_clock(root, plan_sha, now)
            high_water = now
        now = current()
        start = plan["start_utc"]
        if now < start:
            return result("WAITING", entries, now)
        i = (now-start)//campaign.CADENCE+1
        if i > plan["slot_count"]:
            return result("CAMPAIGN_ELAPSED", entries, now)
        if any(entry[0] == i for entry in entries):
            return result("SLOT_ALREADY_RETAINED", entries, now)
        if total+capture.MAX_ARTIFACT_BYTES > campaign.MAX_INPUT_BYTES:
            raise ValueError("runtime remaining byte budget insufficient")
        due = start+(i-1)*campaign.CADENCE
        deadline = due+campaign.CADENCE

        def slot_clock():
            instant = current()
            if not due <= instant < deadline:
                raise ValueError("runtime slot window expired")
            return instant

        attempt, artifact, receipt = paths(root, i)
        attempted = slot_clock()
        put(attempt, {"schema": 1, "plan_sha256": plan_sha,
                      "slot": i, "attempted_at_utc": attempted})
        options = {"expected_server": expected_server, "expected_login": expected_login,
                   "server_offset_seconds": plan["server_offset_seconds"],
                   "clock_reference": clock_reference, "clock": slot_clock}
        if collector is None:
            r = capture.capture_to_file(artifact, mt5, profile_raw, plan["profile_sha256"],
                                        calendar_raw, sleep=sleep, **options)
        else:
            r = collector(artifact, profile_raw, plan["profile_sha256"], calendar_raw,
                          deadline_utc=deadline, **options)
        raw = read(artifact, evidence.MAX_BYTES)
        if len(raw) != r["artifact_bytes"]:
            raise ValueError("producer receipt byte length mismatch")
        if total+len(raw) > campaign.MAX_INPUT_BYTES:
            raise ValueError("campaign input byte budget exceeded")
        screen = evidence.verify(raw, r["artifact_sha256"], plan["profile_sha256"], plan["calendar_sha256"])
        now = slot_clock()
        if not attempted <= screen["capture_started_at_utc"] <= screen["capture_as_of_utc"] <= now:
            raise ValueError("runtime capture outside attempt chronology")
        entries.append((i, campaign._project_verified_screen(plan, i, screen, now)))
        output = result("SLOT_RETAINED", entries, now)
        put(receipt, {"schema": 1, "plan_sha256": plan_sha, "slot": i,
                      "artifact_sha256": r["artifact_sha256"], "artifact_bytes": len(raw)})
        return output


def run_foreground(path, plan_raw, plan_sha, profile_raw, calendar_raw, mt5, *,
                   expected_server, expected_login, clock_reference,
                   clock=time.time, sleep=time.sleep, collector=None, on_progress=None,
                   observation_limit=None, stop_deadline_utc=None, stop_check=None):
    """Explicit bounded loop over one campaign, never retries an uncertain read.

    No daemon or terminal initialization. An operator interruption propagates.
    Each step retains its own lock and checkpoint; other cooperating callers
    may run between steps, but cannot duplicate a retained slot.
    """
    plan = campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    _observation_limit(observation_limit)
    start = plan["start_utc"]
    _stop_deadline(stop_deadline_utc, start)
    if stop_check is not None and not callable(stop_check):
        raise ValueError("stop check must be callable")
    guarded = stop_deadline_utc is not None or stop_check is not None
    target = None
    end = start+plan["slot_count"]*campaign.CADENCE
    # At most one initial WAITING, one call per slot, and one final elapsed call.
    for _ in range(plan["slot_count"]+2):
        if guarded:
            _check_stop(start, stop_deadline_utc, stop_check, int(clock()))
        outcome = step(path, plan_raw, plan_sha, profile_raw, calendar_raw, mt5,
                       expected_server=expected_server, expected_login=expected_login,
                       clock_reference=clock_reference, clock=clock, sleep=sleep,
                       collector=collector, observation_limit=observation_limit)
        now = outcome["reconciliation"]["as_of_utc"]
        if target is not None and now < target:
            raise ValueError("foreground wait returned before next scheduled boundary")
        if on_progress is not None:
            on_progress(outcome)
        if observation_limit is not None:
            counts = outcome["reconciliation"]["counts"]
            retained = [counts[key] for key in ("COMPLETE_ARTIFACT", "PARTIAL_ARTIFACT")]
            if any(type(count) is not int or count < 0 for count in retained):
                raise ValueError("invalid retained observation count")
            if sum(retained) >= observation_limit:
                raise ObservationLimitReached("R2 observation limit reached; preserve for review")
        if outcome["status"] == "CAMPAIGN_ELAPSED":
            return outcome
        if outcome["status"] == "WAITING":
            target = start
        elif outcome["status"] in ("SLOT_RETAINED", "SLOT_ALREADY_RETAINED"):
            target = min(end, start+((now-start)//campaign.CADENCE+1)*campaign.CADENCE)
        else:
            raise ValueError("unexpected foreground runtime outcome")
        delay = target-now
        if not 0 < delay <= campaign.CADENCE:
            raise ValueError("foreground wait outside bounded minute interval")
        # Do not retain a completed outcome during the wait or next step.
        del outcome
        if not guarded:
            sleep(delay)
            continue
        # Guarded wait: short polls so an alert or the deadline is seen before
        # the next boundary instead of up to a minute late.
        while True:
            remaining = target-int(clock())
            if remaining <= 0:
                break
            sleep(min(remaining, STOP_POLL_SECONDS))
            _check_stop(start, stop_deadline_utc, stop_check, int(clock()))
    raise ValueError("foreground step budget exhausted")

MAX_WORKER_TIMEOUT_SECONDS = 60
WORKER_STOP_GRACE_SECONDS = 2


def _isolated_step(factory, args, options):
    # Trusted caller-supplied factory, executed only inside the child.
    step(*args, factory(), **options)


def _stop_worker(process):
    if process.is_alive():
        process.terminate()
        process.join(WORKER_STOP_GRACE_SECONDS)
    if process.is_alive():
        process.kill()
        process.join(WORKER_STOP_GRACE_SECONDS)
    if process.is_alive():
        raise RuntimeError("worker termination not confirmed; operator inspection required")


def supervise_step(path, plan_raw, plan_sha, profile_raw, calendar_raw, factory, *,
                   expected_server, expected_login, clock_reference,
                   timeout_seconds, clock=time.time, sleep=time.sleep):
    """One explicit spawned step. No retry, state adoption or authority."""
    import multiprocessing

    timeout = tf.integer(timeout_seconds, 1, MAX_WORKER_TIMEOUT_SECONDS)
    if not callable(factory):
        raise ValueError("trusted importable worker factory required")
    campaign.parse_plan(plan_raw, plan_sha, profile_raw, calendar_raw)
    root = directory(path)
    ctx = multiprocessing.get_context("spawn")
    args = (root, plan_raw, plan_sha, profile_raw, calendar_raw)
    options = {"expected_server": expected_server, "expected_login": expected_login,
               "clock_reference": clock_reference, "clock": clock, "sleep": sleep}
    process = ctx.Process(target=_isolated_step, args=(factory, args, options))
    timed_out = False
    try:
        process.start()
        process.join(timeout)
        if process.is_alive():
            timed_out = True
            _stop_worker(process)
        code = process.exitcode
        if code is None:
            raise RuntimeError("worker exit not confirmed; operator inspection required")
    finally:
        if process.pid is not None:
            if process.is_alive():
                _stop_worker(process)
            process.close()
    return {"schema": 1, "model": "GTX_NATIVE_MTF_WORKER_DIAGNOSTIC_V1",
            "status": ("WORKER_TIMEOUT_REVIEW_REQUIRED" if timed_out else
                       "WORKER_EXITED_REVIEW_REQUIRED" if code == 0 else
                       "WORKER_FAILED_REVIEW_REQUIRED"),
            "worker_exit_code": code, "timeout_seconds": timeout,
            "worker_termination_confirmed": True,
            "runtime_recovery_required": True, "training_authorized": False,
            "acquisition_authorized": False, "new_order_authorized": False}
