# Phase 6E.5 — Supervised DEMO preflight (read-only)

Operator-run preflight, not an execution protocol that submits orders.
Use only after the separate capture ends. Requires the independent
Phase 6E.4 rehearsal database and an explicitly specified existing local
terminal executable, DEMO login/server, exact symbol, offset, approved
frozen environment file and read-only acknowledgement. No login or password
is written to the report. Do not upload the report publicly.

Reads the validated rehearsal checkpoint before and after MT5 observations.
Checks halted rehearsal, absence of retained nominal risk and at least
one explicitly resolved synthetic intent. These are rehearsal diagnostics,
not proof of a completed real order or authenticated account relationship.

Reuses Phase 6E.1 symbol contract verification and frozen environment
comparison, fresh instrument quote (five-second whole-second tolerance)
and clock-reference check. Reads all open positions and pending orders
twice without a symbol or magic filter. None is an unavailable inventory,
not an empty account. Duplicate/invalid tickets reject the diagnostic.
Only counts and equality of observed ticket sets are exported, not tickets.
An empty inventory at two observations is not proof of an empty interval
or atomic account snapshot. Nonempty inventory, nonzero margin, nonpositive
equity/free margin, frozen mismatch, unfinished rehearsal or changed
inventory require review. No automatic closure or cancellation.

The status READ_ONLY_CHECKS_CONSISTENT only means the defined local checks
did not flag a discrepancy. It is never execution-ready. The report always
retains mandatory unresolved requirements: authenticated broker history,
actual account-wide atomic risk, independent execution/recovery validation
and separate explicit operator execution authorization. No order_check,
order_send, position sizing, margin calculation or permission changes.
The existing margin diagnostic remains a separate read-only tool.

Example command shape (replace placeholders locally, after capture):
    python scripts/agent_demo_preflight.py --terminal TERMINAL_EXE --db rehearsal.sqlite --server SERVER --login DEMO_LOGIN --symbol BTCUSD --server-offset-seconds OFFSET --frozen-environment data/research/environment-freeze/XM/BTCUSD/execution_environment.approved.json --acknowledge-read-only --output preflight.json

Use a new output file. MT5 initialization may start the specified terminal;
use a dedicated already-open terminal. No actual terminal access in CI.
Synthetic fake-terminal tests do not authenticate XM behavior.
The original local server/build mismatch and existing manual position
require review; never change an approved contract to suppress a flag.
