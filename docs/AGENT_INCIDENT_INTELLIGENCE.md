# Operational Resilience R4 — Incident Intelligence

Read-only local analysis of the dedicated R1 capture journal. Verifies one
hash-chain snapshot and replays the existing session contract. No broker,
network, live process manipulation, automatic recovery or journal writes.

Classifies recorded failures using R1's original incident codes; the missed
window and generic connector rejection codes do not identify root causes.
Reports recorded successes, failures, retries, consecutive failure runs
and a subsequent successful archive when observed. Attempts are counts
from finalized slot events, not a complete log of all IPC attempts.

Coverage denominators: finalized slots, due-or-finalized slots (union of
expired windows and already finalized slots), and full schedule. Zero
denominator returns null. Unfinalized expired slots remain unknown,
distinct from recorded misses, and later slots are never fabricated.
A blocked session is not complete even after the last scheduled time.
Successful recording delay is archive event time minus scheduled target.
Recovery proxy is elapsed time from first failed scheduled target to next
successful archive; neither it nor slot coverage measures actual MTTR,
outage duration, broker availability or continuous uptime.

Legacy research journals lack the R1 schedule: only archive validation
summary is reported and schedule metrics are null. Do not invent the
original 24-hour schedule from event counts. No authentication of source,
financial results or new order authorization.

    python scripts/agent_incident_intelligence.py --db research-session.sqlite
    python scripts/agent_incident_intelligence.py --db research-session.sqlite --output incidents-001.json

Output is exclusive. Use a verified backup after the current collection.
Seven additional synthetic regression cases reuse the R1 session fixtures.
Next R5: unify health, backup verification and incident review in one
operator-controlled diagnostic workflow; no automatic restarts.
