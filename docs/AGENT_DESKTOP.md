# Phase 8A — Native desktop research application

Tkinter/ttk desktop with seven tabs: overview, market, memory, directional
performance, independent financial simulation, operational diagnostics and
deterministic GTX-FIO queries. Uses 7D's integrated evidence, one verified
journal snapshot per explicit refresh. No browser, server, external GUI
package, network access, broker connection, order execution, background
collector, watchdog, auto-refresh or modification of the journal.

Select an existing SQLite research file (prefer a verified copy after the
current session). Optionally select an existing R3 backup directory and
all six original financial replay files; canceling a partial selection keeps
the previous selection. Desktop limits financial files to 16 MiB each and
64 MiB total, in addition to underlying replay budgets. Changing selections
invalidates the old report. Host metrics refer to the local computer, not
the computer that originally produced an imported journal.

Refresh and queries run in one worker thread; only Tk's main thread updates
widgets. No concurrent tasks. The window asks the operator to finish a
running read before closing. There is no hard cancellation or memory/time
bound for whole-journal verification. Display lists are capped at 100 rows,
query evidence at 24,000 characters; the full integrated report and latest
query can be exported as a new JSON file. No overwrite, no automatic
export. Independent finance timelines are omitted by 7D; use its standalone
financial report for full paths. No evidence or null value is shown as profit.

Windows with Python 3.12 and Tcl/Tk support:
    py -3.12 -m tkinter
    py -3.12 -m scripts.agent_desktop
    py -3.12 -m scripts.agent_desktop --smoke

To launch without a console, use the installed Python 3.12 pythonw.exe with
-m scripts.agent_desktop from the repository root. Linux requires a graphical
display and its distribution's Tkinter package. The smoke command creates
and closes native widgets without opening files. Ten headless tests exercise
the presentation, snapshot, queries, input bounds and exclusive export.
Actual Windows GUI smoke/manual usability testing remains required; no
installer, desktop shortcut, service or deployment to the active workstation
is provided in this phase. Depends on PR #141; validate and merge 7D first.
