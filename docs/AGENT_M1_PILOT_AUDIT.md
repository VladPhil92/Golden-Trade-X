# GTX 14.1 — MTF-01: isolated frame profile and M1 pilot audit

The owner requested 300 M1 closed bars per instrument. The independent
Windows pilot exports gtx_m1_300.csv; this package does not start it,
replace it, or read the active M15 journal. The new seven-frame registry
is nominal and separate from V1 perception. D1 close boundaries require
broker calendar evidence. No MT5 calls, orders, training, or runtime migration.

Offline review in PowerShell, from the repository root after integration:

    python scripts/agent_m1_pilot_audit.py "$HOME\GTX_M1_300\gtx_m1_300.csv"

For a single-symbol campaign:

    python scripts/agent_m1_pilot_audit.py "$HOME\GTX_M1_GOLD\gtx_m1_300.csv" --symbols GOLD

Exit 0: structurally complete (300 unique M1 rows for every expected symbol).
Exit 1: valid but incomplete; exit 2: rejected. Keep the original SQLite and
CSV intact. Copy a stable snapshot after pausing or completion if necessary.
The report hashes the bytes reviewed; it does not authenticate the broker,
account, clock or receipt history. Grid gaps are not proven market outages.
No inferred timestamps, no backfill, no labels, no training acceptance.
A later 14.2 package must verify original evidence, provenance and causal
label availability before importing any pilot data into training datasets.

The existing M15 benchmark and capture remain unchanged. Synthetic tests
cover registry, incomplete/complete cases, chronology, price geometry,
mixed source, duplicate and size/count constraints. Windows/MT5 evidence
remains pending. No change to G1–G5 or horizon 15.10.

## Canonical registry consolidation

The pilot profile is now a compatibility view of the already integrated
agent_timeframe_registry.py; no duplicate period constants. Its existing
report profile identifier remains unchanged. Both pilot modules are listed
under the existing operator-only capture capability, without a new runtime
or planning permission. Regression checks compare the complete registry
and institutional inventory. This is an offline CSV screen only.
