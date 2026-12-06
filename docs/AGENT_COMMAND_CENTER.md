# Phase 7A — Intelligence Command Center V1

A lightweight local HTML export, not a live web application. Python standard
library only; no server, CDN, network requests, MT5 imports, or buttons that
could mutate trading state. Default V1 rendering is script-free; optional
Phase 7A.2 enables a fixed filtering script protected by a CSP hash. Existing dashboard/index.html and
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
## Phase 7A.2 — filters and manual refresh

    python scripts/agent_command_center.py --db agent-memory.sqlite --output-dir reports --interactive

The directory must already exist. Every export gets a new filename based on
export UTC seconds and checkpoint sequence; collisions fail rather than overwrite.
Run again against a new verified backup and open the new file to refresh.
Filters search the displayed rows only (at most 100 per table), independently
for each table; no recalculation of metrics or access to SQLite in the browser.
The recent event table shares the main checkpoint; its newest 100 events are
shown with hashes. The script creates controls using textContent and DOM APIs,
not HTML injection. With scripting disabled the tables remain readable.
No automatic polling, browser database writes or execution actions.

Future work: verified report catalog, cross-checkpoint evidence links and
operator-requested conversational read-only queries.
