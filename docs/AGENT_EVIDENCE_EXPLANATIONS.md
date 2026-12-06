# Phase 7B.2 — Evidence-Based Explanations

Read-only explanation of one explicitly selected event and exact symbol.
Uses the same verified journal, archived observation validation and semantic
scoring as the dashboard. Original hypothesis, rules, M15/H1/H4 features,
alternative hypotheses, invalidation text, source and event hash are separate
from subsequent evidence. Original context is not rewritten using later bars.
The perception rule uses M15 regime; higher frames are context, not a
calibrated vote. Macro context count is disclosed but is not an input to
the hypothesis rule.

Later outcome uses the existing deduplicated semantic result and shared
temporal eligibility predicate. Contradictory direction is disclosed as
a miss; conflicting OHLC records are not scored. Duplicate observations
do not borrow the earlier observation's outcome. Other sources and offsets
are excluded. At most 100 candidate witnesses are displayed, prioritizing
distinct OHLC values, with full counts and omissions. A missing or rejected
event returns insufficient evidence, never an invented hypothesis.
Hashes identify local records, not authenticated broker evidence.

    python scripts/agent_conversational_query.py --db agent-memory.sqlite --question "explica hipotesis" --event-id EVENT_ID --symbol BTCUSD

Use a real event ID from the dashboard, ideally against a verified backup
after capture. Optional --output NEW.json uses exclusive creation.
No LLM, live market access, trade advice, permissions or DB mutations.
All execution and profitability flags remain false. Tests are synthetic;
full journal verification is still not bounded by a memory ceiling.
