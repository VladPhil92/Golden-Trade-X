# Operational Resilience R2 — System Health Monitor

One-shot local read-only diagnostic for a research journal. Separate from
MQL5 HealthMonitor.mqh and live_monitor.py. Does not import MetaTrader,
modify positions, connect to a broker, restart processes, send signals
(other than POSIX signal zero existence check), change power settings,
install services or write the journal. No external dependencies.

On Windows use GetSystemTimes, GlobalMemoryStatusEx and optionally a
zero-wait SYNCHRONIZE-only process handle. On Linux use aggregate /proc/stat,
MemAvailable and optional PID existence check. CPU is a 250 ms sample,
not sustained utilization; system-wide counters may differ from container
or processor-group totals. PID presence does not authenticate a collector,
prove responsiveness or exclude PID reuse/zombies. Disk headroom describes
the volume containing the database, not a quota. Unsupported or failed
probes report null/unknown, never zero. Thresholds are descriptive defaults:
90% CPU/RAM/disk use, <1 GiB free disk, observation age >20 minutes.
No network or live terminal connectivity inferred from historical evidence.

Reads one hash-verified Journal history and validates runtime config.
R1 sessions additionally undergo domain replay, exposing recorded/missed/
IPC-exhausted/blocked slot counts, recorded coverage relative to the entire
schedule (including pending slots), and overdue next slot after 120 seconds.
Legacy journals expose valid archive age and rejection counts but no inferred
schedule. A completed session is archival. Missing, invalid or future
history is unverified, not repaired. Hash verification is local integrity,
not external authentication or proof of uninterrupted capture.
Full history validation is not constant-memory or a real-time watchdog.

    python scripts/agent_system_health.py --db research-session.sqlite
    python scripts/agent_system_health.py --db research-session.sqlite --pid PID --output health-001.json

Use a verified backup after the current collection ends. Optional output
is exclusive, never overwritten; no automatic polling. Reports are local
and may contain private operational metrics. No actual Windows native
integration or live MT5 connection exercised by synthetic tests. No
financial authorization. Future R3: verified backup and restore review.


## 14.1 — Advisory local resource admission

The existing system-health probe supplies CPU, available physical memory
and available volume bytes. The new library function resource_admission()
evaluates those observations against an explicit task policy: sample age,
CPU ceiling, minimum free memory and disk, requested memory and disk
bytes, and an operator claim about active acquisition. Task types are
ACQUISITION, OFFLINE_AUDIT, RESEARCH and TRAINING. A declared active
collector defers every proposed additional local task. Missing/stale
measurements and exhausted headroom require review. Capacity metrics
must be internally consistent. CPU at the ceiling is deferred; memory
and disk exactly at the requested reserve boundary pass. The result
contains projected headroom and a digest of the advisory report.

This is preparation for coordinated resource admission, not an OS quota,
scheduler, hard resource reservation or actual process exclusion. It
does not verify the caller's clock, collector ownership, measured
sample provenance or workload estimates. Disk headroom applies only to
the sampled volume; do not infer free space on another volume. No
default task budgets, no training permission and no automatic launch,
process termination, priority change or changes to the existing probe
and health CLI. A passing screen is not an execution authorization.
Seventeen synthetic regression instances cover limits, exact boundaries,
declared acquisition, missing/stale metrics, invalid policy, inconsistent
capacity and deterministic report integrity. CI and independent review
remain necessary. No local collection or benchmarking has been started.


## 14.1 — Sustained host resource trace (preparation)

A bounded foreground observation mode reuses the existing native host
probe. Example on a reviewed checkout (choose a new output file):

    python -m scripts.agent_system_health --db PATH_TO_VOLUME_ANCHOR --trace-samples 60 --trace-interval-seconds 10 --output resource-trace.json

The db argument identifies the volume through its parent directory; this
mode does not open or inspect a journal. Explicit 2–360 samples at
1–60 second start spacing, no PID argument, no catch-up bursts. Retain
actual wall and monotonic observation boundaries, missing metrics as
null, observed CPU maximum and minimum available physical RAM/disk.
Reject clock regression and inconsistent capacity. The trace is bounded
in sample count, not a hard wall-time deadline. Native reads or sleep
may overrun, and a suspended or interrupted run may not publish a report.
Output is exclusive and only written at completion. No automatic
launch or termination of processes. Eleven deterministic regression
instances are defined; not yet executed on this branch.

Host metrics are not collector-specific usage, process ownership or
continuous coverage. Do not infer exact peaks, resource policy acceptance
or broker connectivity. The example is illustrative, not a preregistered
acceptance policy. A dedicated resource-validation campaign must bind
workload, revision, volume, thresholds, and original samples before
evaluation. No operator measurement or actual MT5 test is claimed.
No new acquisition, training, permission change or trading. Integrate
after PR #317 passes, with exact-head CI and independent review.
Issue #302 remains open.
