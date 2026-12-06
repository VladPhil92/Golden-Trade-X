# Phase 7B.3 — Contextual Dialogue

Local terminal dialogue, not an LLM or a live trading agent. A single
hash-verified research journal snapshot is fixed at session startup.
Dashboard and explanation adapters reuse that verified event list without
reading a different checkpoint. The session stays in memory, is limited
to 100 turns, and is never saved to or used to mutate the journal.

    python scripts/agent_contextual_dialogue.py --db agent-memory.sqlite

Select an explicit event and symbol with :evento EVENT_ID BTCUSD.
Supported contextual follow-ups include "¿Por qué?", "¿Qué pasó después?",
"¿Acertaste?", "¿Qué la invalidaría?", "muestra las evidencias" and
"¿Qué limitaciones tienes?". Market, accuracy and correlation inherit the
selected symbol only; other supported topics remain global. No inference
from free-form text or selection by price. A missing valid observation
clears selection. :limpiar clears context; :salir ends the process.

:actualizar explicitly verifies the entire current chain and the prior
checkpoint before adopting new events. A changed original explanation,
invalid history or clock regression rejects the refresh, preserving the
old snapshot. Later evidence never changes the original archived facts.
The displayed timestamp and checkpoint identify the fixed session snapshot,
not the live account. No background refresh or cross-ledger rehearsal in
this version. Unrecognized questions are rejected as unsupported; no
broker, shell commands, network, orders, financial actions or persistence.
Use a verified backup after collection. Tests are synthetic and do not
prove actual broker connectivity, calibrated predictions or returns.
