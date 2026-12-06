# Phase 7A — Intelligence Command Center V1

A lightweight local HTML export, not a live web application. Python standard
library only; no server, JavaScript, CDN, network requests, MT5 imports, or
buttons that could mutate trading state. Existing dashboard/index.html and
dashboard/research.html remain unchanged.

Use the existing runtime SQLite journal, preferably a verified backup after
collection. The exporter reads once through Journal.history (read-only,
hash-chain checked) and verifies the runtime configuration. All market,
semantic and correlation diagnostics share that exact in-memory checkpoint.
Latest accepted observations are grouped by broker, declared offset and
symbol. Invalid archives are disclosed, not displayed as market facts.
At export time, archived observations older than 20 minutes are marked old;
this is an experimental display convention, not a live feed freshness test.
An open connection cannot be inferred from archival data. The HTML remains
static until a new export is explicitly generated.

Optional separate rehearsal SQLite file is verified using the Phase 6E.4
semantic replay, with a distinct checkpoint and nominal risk units. No
assumed account binding or cross-database atomicity. No actual balances,
performance, broker margin, profitability, or execution permission inferred.
Directional accuracy is not trade win rate. All data text is HTML-escaped,
a restrictive CSP is included, and tables display at most 100 rows with
an omission count. The underlying journal may be larger; no runtime or
memory ceiling is guaranteed by this exporter.

    python scripts/agent_command_center.py --db agent-memory.sqlite --output command-center-001.html

Optional: --rehearsal-db rehearsal.sqlite. Use a new output path and open
the resulting HTML in a local browser. Do not publish private diagnostics.
No change to the active capture, no journal migration, no automated refresh.
Synthetic tests cover empty evidence, invalid archives, stale data, one
checkpoint despite concurrent append, escaped content and separate rehearsal.
Future work: verified report catalog, cross-checkpoint evidence links, accessible
interactive filters, operator-requested conversational read-only queries.
