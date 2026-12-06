# Phase 8B.1 — System integration and functional audit

Baseline: main ecd08696e56d7e20f13c5cfcfcd929b9f0c1863c, 910 Python tests
passed in its CI coverage job, four workflows passed. Coverage 85.96% is
for the configured coverage targets, not the entire agent.

New cross-module tests exercise the real capture function against a
synthetic terminal, the session connector's artifact ingestion with a
substituted subprocess, persistent slots, SQLite backup and restore,
semantic labels, performance, integrated report, desktop presentation,
explanations and exclusive export. OHLC values are keyed to candle
timestamps so overlapping reads are consistent. Deliberately favorable
synthetic directional outcomes only verify accounting; they prove no edge.
Additional cases cover restart/missed windows, backup lag, rejected
permissions, wrong account identity, in-place account mutation, corrupt
hash chain, tampered capture digest, and independent synthetic financial
replay. No actual broker access or order placement. The capture adapter
now carries explicit account/server pins throughout a read rather than
relying only on CLI checks outside it.

CI adds a mandatory Windows Python integration job and Tk widget smoke.
The smoke is native widget construction, not full desktop usability,
resource profiling, broker IPC, installer or financial validation.
The tests remain isolated in temporary directories. The local operator's
legacy PowerShell session is not migrated or modified.

Run from repository root:
    python -m pytest tests/test_agent_system_integration.py -v
    python -m scripts.agent_desktop --smoke

Remaining empirical gates: verified local evidence extraction, authenticated
historical ticks and symbol environment, matched comparative experiments,
frozen OOS/robustness, forward DEMO and independent manual release review.
No capital or order authorization follows from a functional test pass.
