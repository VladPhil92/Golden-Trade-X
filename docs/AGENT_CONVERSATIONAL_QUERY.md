# Phase 7B.1 — Conversational Query Engine

Deterministic local Spanish question router. It shares build_dashboard with
Phase 7A, so market, semantic and correlation outputs refer to one verified
research checkpoint. An optional independent rehearsal ledger retains its
own checkpoint. No language model, external API, live broker connection,
arbitrary command interpreter, executable actions or automatic trading.
No database modifications. Hash verification is not source authentication.

Recognized topics: estado, mercado, memoria, aciertos, correlaciones,
riesgo, ejecucion, calidad de datos, rentabilidad, ayuda. A small documented
alias vocabulary accepts accented and unaccented natural Spanish questions
such as "¿Cuál es tu estado?", "¿Qué has aprendido?", "¿Por qué no operas?",
and "¿Cuánto has ganado?". Exact normalization and routing, not open-ended
natural language understanding. Unknown questions return supported topics,
never actions. Control characters and questions longer than 240 characters
are rejected. Optional exact symbol filter applies only to market, accuracy
and correlations, without merging broker sources or declared offsets.

    python scripts/agent_conversational_query.py --db agent-memory.sqlite --question "¿Cuál es tu estado?"
    python scripts/agent_conversational_query.py --db agent-memory.sqlite --question "mercado" --symbol BTCUSD

Optional --rehearsal-db rehearsal.sqlite and --output new-query.json (exclusive
creation). Standard output is JSON with Spanish prose, structured evidence,
checkpoint, scope and limitations. Maximum 100 rows per result, with total
and omitted counts. All financial results not evidenced remain null, not zero.
Directional accuracy keeps denominators and is not financial win rate.
This is a one-shot local query, not a continuously running chatbot.
Use a verified backup after capture. Do not publish private reports.

Future phase 7B.2: explicit evidence links and richer explanations based on
verified source records. No external model or trading permission implied.
