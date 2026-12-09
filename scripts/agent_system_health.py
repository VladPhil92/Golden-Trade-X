"""One-shot local research health monitor; no broker, process control or writes to the journal."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import shutil
import sqlite3
import time
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts.agent_runtime import validate_config
    from scripts.agent_semantic_memory import archived_observations
    from scripts.agent_capture_session import validate_history, target, GRACE, MODEL as SESSION_MODEL
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_runtime import validate_config
    from agent_semantic_memory import archived_observations
    from agent_capture_session import validate_history, target, GRACE, MODEL as SESSION_MODEL

MODEL = "LOCAL_SYSTEM_HEALTH_V1"
STALE_SECONDS = 1200
MIN_DISK_BYTES = 1024**3
CPU_SAMPLE_SECONDS = .25
LIMIT_PERCENT = 90


def windows_cpu():
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = kernel.GetSystemTimes
    fn.argtypes = [ctypes.POINTER(wintypes.FILETIME)]*3
    fn.restype = wintypes.BOOL
    idle, k, user = (wintypes.FILETIME() for _ in range(3))
    if not fn(ctypes.byref(idle), ctypes.byref(k), ctypes.byref(user)):
        raise OSError("GetSystemTimes failed")
    def value(t):
        return (t.dwHighDateTime << 32) | t.dwLowDateTime
    return value(idle), value(k)+value(user)


def linux_cpu():
    with open("/proc/stat", encoding="ascii") as f:
        row = f.readline().split()
    if row[0] != "cpu" or len(row) < 9:
        raise ValueError("aggregate CPU counters unavailable")
    # guest/guest_nice are already included in user/nice.
    values = [int(x) for x in row[1:9]]
    if any(x < 0 for x in values):
        raise ValueError("negative CPU counter")
    return values[3]+values[4], sum(values)


def utilization(first, second):
    idle, total = second[0]-first[0], second[1]-first[1]
    if total <= 0 or not 0 <= idle <= total:
        return None
    return round(100*(total-idle)/total, 2)


def windows_memory():
    from ctypes import wintypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD)]+[
            (key, ctypes.c_ulonglong) for key in ("total_phys", "avail_phys", "total_page",
                                                 "avail_page", "total_virtual", "avail_virtual",
                                                 "avail_extended")]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = kernel.GlobalMemoryStatusEx
    fn.argtypes = [ctypes.POINTER(MemoryStatus)]
    fn.restype = wintypes.BOOL
    m = MemoryStatus()
    m.length = ctypes.sizeof(m)
    if not fn(ctypes.byref(m)):
        raise OSError("GlobalMemoryStatusEx failed")
    return m.total_phys, m.avail_phys


def linux_memory():
    with open("/proc/meminfo", encoding="ascii") as f:
        values = {}
        for line in f:
            key, _, rest = line.partition(":")
            if key in ("MemTotal", "MemAvailable"):
                value, unit = rest.split()
                if unit != "kB":
                    raise ValueError("unsupported memory units")
                values[key] = int(value)*1024
    return values["MemTotal"], values["MemAvailable"]


def capacity(total, available):
    if type(total) is not int or type(available) is not int or not 0 <= available <= total or total <= 0:
        raise ValueError("invalid capacity counters")
    return {"total_bytes": total, "available_bytes": available,
            "used_percent": round(100*(total-available)/total, 2)}


def windows_pid(pid):
    """Zero-wait observation of a process handle, never terminate or modify it."""
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process, wait, close = kernel.OpenProcess, kernel.WaitForSingleObject, kernel.CloseHandle
    open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    open_process.restype = wintypes.HANDLE
    wait.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    wait.restype = wintypes.DWORD
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    handle = open_process(0x00100000, False, pid)  # SYNCHRONIZE only
    if not handle:
        return "PID_NOT_OBSERVED" if ctypes.get_last_error() == 87 else "PID_UNVERIFIED"
    try:
        result = wait(handle, 0)
        return {0: "PID_EXITED", 258: "PID_OBSERVED"}.get(result, "PID_UNVERIFIED")
    finally:
        close(handle)


def linux_pid(pid):
    try:
        # Signal zero checks existence/access only on POSIX; never used on Windows.
        os.kill(pid, 0)
    except ProcessLookupError:
        return "PID_NOT_OBSERVED"
    except PermissionError:
        return "PID_UNVERIFIED"
    return "PID_OBSERVED"


def probe(db, pid=None, *, system=None, sleep=time.sleep):
    if pid is not None and (type(pid) is not int or not 1 <= pid <= 2**31-1):
        raise ValueError("invalid explicit PID")
    system = platform.system() if system is None else system
    cpu = memory = disk = None
    process = "NOT_REQUESTED" if pid is None else "PID_UNVERIFIED"
    cpu_reader, memory_reader, pid_reader = {
        "Windows": (windows_cpu, windows_memory, windows_pid),
        "Linux": (linux_cpu, linux_memory, linux_pid),
    }.get(system, (None, None, None))
    if cpu_reader is not None:
        try:
            first = cpu_reader()
            sleep(CPU_SAMPLE_SECONDS)
            cpu = utilization(first, cpu_reader())
        except (OSError, ValueError, IndexError, AttributeError, OverflowError):
            pass
        try:
            memory = capacity(*memory_reader())
        except (OSError, ValueError, KeyError, AttributeError, OverflowError):
            pass
    try:
        usage = shutil.disk_usage(Path(db).resolve().parent)
        disk = capacity(usage.total, usage.free)
    except (OSError, ValueError, OverflowError):
        pass
    if pid is not None and pid_reader is not None:
        try:
            process = pid_reader(pid)
        except (OSError, ValueError, AttributeError, OverflowError):
            pass
    return {"platform": system, "cpu_used_percent": cpu, "cpu_sample_seconds": CPU_SAMPLE_SECONDS,
            "memory": memory, "journal_volume": disk, "pid_status": process,
            "process_identity_verified": False}


def inspect_journal(db, now):
    if type(now) is not int or now <= 0:
        raise ValueError("invalid health timestamp")
    try:
        events = Journal(db).history()
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError):
        return unverified_journal()
    return inspect_verified_events(events, now)


def unverified_journal():
    return {"verification": "UNVERIFIED", "checkpoint": None, "state": None,
            "event_count": None, "last_event_age_seconds": None,
            "last_valid_observation_age_seconds": None, "accepted_symbol_observations": None,
            "rejected_archives": None, "session": None}


def inspect_verified_events(events, now):
    """Internal adapter: use only an already hash-verified snapshot."""
    if type(now) is not int or now <= 0:
        raise ValueError("invalid health timestamp")
    try:
        validate_config(events[0]["input"])
        last = events[-1]
        if last["event_time"] > now:
            raise ValueError("future journal checkpoint")
        observations, rejected = archived_observations(events)
        age = now-max(o["as_of"] for o in observations) if observations else None
        session = None
        # A session marker must pass full R1 domain validation.
        if any(e["event_id"] == "session-open" or (
                isinstance(e["input"], dict) and e["input"].get("model") == SESSION_MODEL)
               for e in events[1:]):
            config, counts, blocked = validate_history(events)
            consumed = len(events)-2
            pending = not blocked and consumed < config["slots"]
            next_at = target(config, consumed+1) if pending else None
            session = {"state": "BLOCKED" if blocked else "PENDING" if pending else "COMPLETE",
                       "scheduled_slots": config["slots"], "consumed_slots": consumed,
                       "counts": counts, "next_target_utc": next_at,
                       "next_slot_overdue": pending and now > next_at+GRACE,
                       "recorded_coverage_percent": round(100*counts["recorded"]/config["slots"], 2)}
        return {"verification": "HASH_CHAIN_VERIFIED", "checkpoint": {
                    "seq": last["seq"], "event_hash": last["event_hash"]},
                "state": last["output"]["state"], "event_count": len(events),
                "last_event_age_seconds": now-last["event_time"],
                "last_valid_observation_age_seconds": age,
                "accepted_symbol_observations": len(observations), "rejected_archives": len(rejected),
                "session": session}
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error, OverflowError):
        # Do not publish local paths or exception payloads.
        return unverified_journal()


def assess(host, journal, now):
    flags = []
    if host["cpu_used_percent"] is None:
        flags.append("CPU_UNAVAILABLE")
    elif host["cpu_used_percent"] >= LIMIT_PERCENT:
        flags.append("HIGH_CPU_SAMPLE")
    if host["memory"] is None:
        flags.append("MEMORY_UNAVAILABLE")
    elif host["memory"]["used_percent"] >= LIMIT_PERCENT:
        flags.append("HIGH_MEMORY_USAGE")
    if host["journal_volume"] is None:
        flags.append("DISK_UNAVAILABLE")
    elif (host["journal_volume"]["available_bytes"] < MIN_DISK_BYTES
          or host["journal_volume"]["used_percent"] >= LIMIT_PERCENT):
        flags.append("LOW_DISK_HEADROOM")
    if host["pid_status"] not in ("NOT_REQUESTED", "PID_OBSERVED"):
        flags.append("PID_REQUIRES_REVIEW")
    if journal["verification"] != "HASH_CHAIN_VERIFIED":
        flags.append("JOURNAL_UNVERIFIED")
    else:
        if journal["state"] != "RESEARCH":
            flags.append("JOURNAL_NOT_IN_RESEARCH")
        if journal["rejected_archives"]:
            flags.append("ARCHIVE_REJECTIONS")
        s = journal["session"]
        if s is not None:
            if s["state"] == "BLOCKED":
                flags.append("SESSION_BLOCKED")
            if s["next_slot_overdue"]:
                flags.append("SLOT_OVERDUE")
            if any(s["counts"][k] for k in ("missed", "ipc_exhausted", "blocked")):
                flags.append("RECORDED_COVERAGE_GAPS")
        # A completed session is archival, not expected to be producing new data.
        if s is None or s["state"] == "PENDING":
            age = journal["last_valid_observation_age_seconds"]
            if age is None:
                flags.append("NO_VALID_OBSERVATION")
            elif age > STALE_SECONDS:
                flags.append("OBSERVATION_OLDER_THAN_20_MINUTES")
    return {"schema": 1, "model": MODEL, "observed_at_utc": now,
            "status": "REVIEW_REQUIRED" if flags else "OBSERVED_CHECKS_CONSISTENT",
            "review_flags": sorted(flags), "host": host, "journal": journal,
            "thresholds": {"cpu_percent": LIMIT_PERCENT, "memory_percent": LIMIT_PERCENT,
                           "disk_used_percent": LIMIT_PERCENT, "disk_free_bytes": MIN_DISK_BYTES,
                           "observation_age_seconds": STALE_SECONDS},
            "live_connection_verified": False, "collector_identity_verified": False,
            "session_gaps_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False, "automatic_recovery_authorized": False}



RESOURCE_MODEL = "GTX_LOCAL_RESOURCE_ADMISSION_V1"
RESOURCE_MAX_BYTES = 2**63 - 1
RESOURCE_TASKS = frozenset({"ACQUISITION", "OFFLINE_AUDIT", "RESEARCH", "TRAINING"})


def resource_admission(host, *, observed_at_utc, as_of_utc, task,
                       acquisition_active, max_sample_age_seconds,
                       max_cpu_percent, min_memory_free_bytes,
                       min_disk_free_bytes, requested_memory_bytes,
                       requested_disk_bytes):
    """Advisory point-in-time admission for a proposed local task.

    Reuse probe() counters. Explicit budgets, no default resource entitlement.
    Caller-supplied timestamps and ownership state are not independently
    verified. No launch, reservation, lock, priority change or enforcement.
    """
    import hashlib
    import math

    def integer(value, low, high):
        if type(value) is not int or not low <= value <= high:
            raise ValueError("invalid resource admission integer")
        return value

    def percent(value):
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError("invalid resource admission percentage")
        return value

    def available(metric):
        if metric is None:
            return None
        if type(metric) is not dict or set(metric) != {"total_bytes", "available_bytes", "used_percent"}:
            raise ValueError("invalid resource capacity observation")
        total = integer(metric["total_bytes"], 1, RESOURCE_MAX_BYTES)
        free = integer(metric["available_bytes"], 0, total)
        if percent(metric["used_percent"]) != capacity(total, free)["used_percent"]:
            raise ValueError("inconsistent resource capacity observation")
        return free

    observed = integer(observed_at_utc, 1, 253402300799)
    cutoff = integer(as_of_utc, observed, 253402300799)
    freshness = integer(max_sample_age_seconds, 1, 300)
    cpu_limit = percent(max_cpu_percent)
    if cpu_limit == 0:
        raise ValueError("invalid CPU admission ceiling")
    memory_floor = integer(min_memory_free_bytes, 0, RESOURCE_MAX_BYTES)
    disk_floor = integer(min_disk_free_bytes, 0, RESOURCE_MAX_BYTES)
    memory_request = integer(requested_memory_bytes, 0, RESOURCE_MAX_BYTES)
    disk_request = integer(requested_disk_bytes, 0, RESOURCE_MAX_BYTES)
    if (type(task) is not str or task not in RESOURCE_TASKS
            or type(acquisition_active) is not bool):
        raise ValueError("invalid task or acquisition ownership claim")
    if type(host) is not dict or not {"cpu_used_percent", "memory", "journal_volume"} <= set(host):
        raise ValueError("incomplete host resource observation")
    cpu = host["cpu_used_percent"]
    if cpu is not None:
        cpu = percent(cpu)
    memory = available(host["memory"])
    disk = available(host["journal_volume"])
    flags = []
    if cutoff-observed > freshness:
        flags.append("RESOURCE_SAMPLE_EXPIRED")
    # A second acquisition or discretionary task must not contend with a
    # declared active collector. This is guidance, not verified exclusion.
    if acquisition_active:
        flags.append("ACTIVE_ACQUISITION_REQUIRES_EXCLUSIVE_PRIORITY")
    if cpu is None:
        flags.append("CPU_UNAVAILABLE")
    elif cpu >= cpu_limit:
        flags.append("CPU_CEILING_REACHED")
    if memory is None:
        flags.append("MEMORY_UNAVAILABLE")
    elif memory < memory_floor + memory_request:
        flags.append("MEMORY_HEADROOM_INSUFFICIENT")
    if disk is None:
        flags.append("DISK_UNAVAILABLE")
    elif disk < disk_floor + disk_request:
        flags.append("DISK_HEADROOM_INSUFFICIENT")
    report = {
        "schema": 1, "model": RESOURCE_MODEL,
        "status": "DEFER_AND_REVIEW" if flags else "RESOURCE_SCREEN_PASS",
        "review_flags": sorted(flags), "task": task,
        "observed_at_utc": observed, "as_of_utc": cutoff,
        "acquisition_active_claim": acquisition_active,
        "observed_cpu_percent": cpu, "observed_available_memory_bytes": memory,
        "observed_available_disk_bytes": disk,
        "policy": {"max_sample_age_seconds": freshness, "max_cpu_percent": cpu_limit,
                   "min_memory_free_bytes": memory_floor, "min_disk_free_bytes": disk_floor,
                   "requested_memory_bytes": memory_request, "requested_disk_bytes": disk_request},
        "projected_memory_headroom_bytes": None if memory is None else memory-memory_request,
        "projected_disk_headroom_bytes": None if disk is None else disk-disk_request,
        "resource_reservation_verified": False, "process_exclusion_verified": False,
        "resource_enforcement_active": False, "sample_authentication_verified": False,
        "task_launch_authorized": False, "resource_acquisition_authorized": False,
        "automatic_recovery_authorized": False, "acquisition_authorized": False,
        "training_authorized": False, "new_order_authorized": False,
    }
    raw = json.dumps(report, sort_keys=True, separators=(",", ":"),
                     allow_nan=False, ensure_ascii=True).encode("utf-8")
    report["report_sha256"] = hashlib.sha256(raw).hexdigest()
    return report



TRACE_MODEL = "GTX_HOST_RESOURCE_TRACE_V1"
TRACE_MAX_SAMPLES = 360
TRACE_MAX_INTERVAL = 60


def resource_trace(db, *, samples, interval_seconds, read_host=probe,
                   wall_ns=time.time_ns, monotonic_ns=time.monotonic_ns,
                   sleep=time.sleep):
    """Collect bounded foreground host observations without reading the journal.

    Space sample starts by at least the requested interval, without
    catch-up bursts. Actual elapsed times are retained; this is not a
    hard OS deadline, a process-tree measurement or continuous coverage.
    """
    import hashlib
    import math

    if (type(samples) is not int or not 2 <= samples <= TRACE_MAX_SAMPLES
            or type(interval_seconds) is not int or not 1 <= interval_seconds <= TRACE_MAX_INTERVAL):
        raise ValueError("invalid resource trace schedule")
    if not Path(db).resolve().parent.is_dir():
        raise ValueError("resource trace volume unavailable")
    interval_ns = interval_seconds * 10**9

    def stamp(reader):
        value = reader()
        if type(value) is not int or not 0 <= value <= 2**63-1:
            raise ValueError("invalid resource trace clock")
        return value

    def metric(value):
        if value is None:
            return None
        if type(value) is not dict or set(value) != {"total_bytes", "available_bytes", "used_percent"}:
            raise ValueError("invalid trace capacity counters")
        if capacity(value["total_bytes"], value["available_bytes"]) != value:
            raise ValueError("inconsistent trace capacity counters")
        if value["total_bytes"] > RESOURCE_MAX_BYTES:
            raise ValueError("trace capacity exceeds bound")
        return dict(value)

    origin = stamp(monotonic_ns)
    previous_end, previous_wall, previous_start = origin, None, None
    rows = []
    for index in range(samples):
        started = stamp(monotonic_ns)
        if started < previous_end:
            raise ValueError("monotonic resource clock regressed")
        if previous_start is not None and started-previous_start < interval_ns:
            sleep((interval_ns-(started-previous_start))/10**9)
            started = stamp(monotonic_ns)
            if started < previous_end or started-previous_start < interval_ns:
                raise ValueError("resource trace sleep or clock inconsistent")
        before = stamp(wall_ns)
        if previous_wall is not None and before < previous_wall:
            raise ValueError("wall resource clock regressed")
        host = read_host(db)
        after = stamp(wall_ns)
        ended = stamp(monotonic_ns)
        if after < before or ended < started:
            raise ValueError("resource trace observation clock regressed")
        cpu = host["cpu_used_percent"]
        if cpu is not None and (type(cpu) not in (float, int) or
                                not math.isfinite(cpu) or not 0 <= cpu <= 100):
            raise ValueError("invalid trace CPU observation")
        system = host["platform"]
        if type(system) is not str or not 1 <= len(system) <= 64:
            raise ValueError("invalid resource trace platform")
        if rows and system != rows[0]["platform"]:
            raise ValueError("resource trace platform changed")
        rows.append({"sequence": index+1, "platform": system,
                     "start_elapsed_ns": started-origin, "end_elapsed_ns": ended-origin,
                     "started_utc_ns": before, "ended_utc_ns": after,
                     "cpu_used_percent": cpu, "memory": metric(host["memory"]),
                     "volume": metric(host["journal_volume"])})
        previous_start, previous_end, previous_wall = started, ended, after
    cpus = [r["cpu_used_percent"] for r in rows if r["cpu_used_percent"] is not None]
    memories = [r["memory"]["available_bytes"] for r in rows if r["memory"] is not None]
    disks = [r["volume"]["available_bytes"] for r in rows if r["volume"] is not None]
    gaps = [b["start_elapsed_ns"]-a["start_elapsed_ns"] for a,b in zip(rows, rows[1:])]
    report = {"schema": 1, "model": TRACE_MODEL, "status": "RESOURCE_TRACE_REVIEW_REQUIRED",
              "requested_samples": samples, "interval_seconds": interval_seconds,
              "samples": rows, "elapsed_ns": rows[-1]["end_elapsed_ns"],
              "max_start_spacing_ns": max(gaps),
              "summary": {"cpu_observations": len(cpus), "memory_observations": len(memories),
                          "disk_observations": len(disks), "max_sampled_cpu_percent": max(cpus, default=None),
                          "min_sampled_available_memory_bytes": min(memories, default=None),
                          "min_sampled_available_disk_bytes": min(disks, default=None)},
              "continuous_coverage_verified": False, "collector_identity_verified": False,
              "collector_resource_usage_verified": False, "source_authentication_verified": False,
              "resource_policy_accepted": False, "resource_reservation_verified": False,
              "acquisition_authorized": False, "training_authorized": False,
              "new_order_authorized": False}
    report["report_sha256"] = hashlib.sha256(json.dumps(
        report, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True).encode("utf-8")).hexdigest()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--trace-samples", type=int)
    parser.add_argument("--trace-interval-seconds", type=int)
    args = parser.parse_args()
    try:
        if args.trace_samples is not None or args.trace_interval_seconds is not None:
            if (args.trace_samples is None or args.trace_interval_seconds is None
                    or args.pid is not None or args.output is None
                    or args.output.suffix.lower() != ".json" or args.output.exists()):
                raise ValueError("trace requires explicit schedule and new JSON output; no PID")
            result = resource_trace(args.db, samples=args.trace_samples,
                                    interval_seconds=args.trace_interval_seconds)
        else:
            host = probe(args.db, args.pid)
            now = int(time.time())
            result = assess(host, inspect_journal(args.db, now), now)
        raw = json.dumps(result, indent=2, allow_nan=False)
        if args.output is not None:
            if args.output.suffix.lower() != ".json":
                raise ValueError("new JSON output required")
            with args.output.open("x", encoding="utf-8") as f:
                f.write(raw+"\n")
        print(raw)
    except (ValueError, TypeError, OSError, OverflowError) as exc:
        parser.exit(2, "Health diagnostic rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
