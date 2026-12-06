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
