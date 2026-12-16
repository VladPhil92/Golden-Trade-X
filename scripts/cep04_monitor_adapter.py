"""Offline bridge between canonical resource tracing and a retained sample journal.

All inputs are injected; no default host probe, clock, CLI, or process control.
"""
from scripts import agent_system_health as health
from scripts.cep04_resource_journal import (
    MAX_ROWS, ResourceJournal, digest, encode, integer,
)


class ResourceReviewRequired(ValueError):
    """A persisted sample is missing metrics or violates the R2 policy."""


def _free(metric):
    if metric is None:
        return None
    if type(metric) is not dict or set(metric) != {
        "total_bytes", "available_bytes", "used_percent",
    }:
        raise ValueError("invalid capacity")
    if health.capacity(metric["total_bytes"], metric["available_bytes"]) != metric:
        raise ValueError("inconsistent capacity")
    if metric["total_bytes"] > health.RESOURCE_MAX_BYTES:
        raise ValueError("capacity exceeds bound")
    return metric["available_bytes"]


def _projection(cpu, memory, volume, stamp):
    return {
        "utc_ns": stamp, "cpu_percent": cpu,
        "memory_bytes": _free(memory), "disk_bytes": _free(volume),
    }


def _healthy(row):
    return (
        row["cpu_percent"] is not None and row["cpu_percent"] <= 85
        and row["memory_bytes"] is not None and row["memory_bytes"] >= 3 * 2**29
        and row["disk_bytes"] is not None and row["disk_bytes"] >= 5 * 2**30
    )


def collect_candidate(anchor, destination, plan_sha256, *, samples,
                      read_host, wall_ns, monotonic_ns, sleep, acknowledge):
    """Trace injected samples, persist before acknowledgement, seal after review.

    Any failure propagates, leaves the original bytes, and never resumes.
    Acknowledgement is a notification, not authorization or a stop actuator.
    """
    integer(samples, 2, MAX_ROWS)
    if not all(callable(x) for x in (read_host, wall_ns, monotonic_ns, sleep, acknowledge)):
        raise ValueError("explicit injected dependencies required")
    retained = []
    platform = None
    with ResourceJournal(destination, plan_sha256, samples) as journal:
        def observe(db):
            nonlocal platform
            host = read_host(db)
            system = host["platform"]
            if (type(system) is not str or not 1 <= len(system) <= 64
                    or (platform is not None and platform != system)):
                raise ValueError("invalid platform")
            platform = system
            row = _projection(
                host["cpu_used_percent"], host["memory"], host["journal_volume"], wall_ns(),
            )
            checksum = journal.append(row)
            retained.append(row)
            healthy = _healthy(row)
            acknowledge(journal.count, checksum, healthy)
            if not healthy:
                raise ResourceReviewRequired("persisted resource alert")
            return host

        report = health.resource_trace(
            anchor, samples=samples, interval_seconds=5, read_host=observe,
            wall_ns=wall_ns, monotonic_ns=monotonic_ns, sleep=sleep,
        )
        raw = encode(report)
        health.verify_resource_trace(raw, digest(raw))
        if len(report["samples"]) != samples or len(retained) != samples:
            raise ValueError("trace and journal length mismatch")
        for row, canonical in zip(retained, report["samples"], strict=True):
            if not canonical["started_utc_ns"] <= row["utc_ns"] <= canonical["ended_utc_ns"]:
                raise ValueError("journal receipt outside trace interval")
            if row != _projection(
                canonical["cpu_used_percent"], canonical["memory"], canonical["volume"],
                row["utc_ns"],
            ):
                raise ValueError("trace and journal metric mismatch")
        seal = journal.seal()
    return {"status": "RESOURCE_ADAPTER_REVIEW_REQUIRED",
            "trace": report, "journal_seal_sha256": seal,
            "acquisition_authorized": False, "training_authorized": False,
            "new_order_authorized": False}
