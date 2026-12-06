# Phase 6E.1 — Margin and contract intelligence

One-shot local Windows DEMO diagnostic. Run after the existing 24-hour
capture, not concurrently against the same MT5 terminal. No orders, order
checks, account switching, symbol selection, journal writes or policy
changes. External Python trading must remain disabled. The operator supplies
a volume and hypothetical adverse distance; the module does not recommend
a volume, stop, direction or financial action.

Compare observed server, company, currency, leverage, build and the existing
approved symbol contract with an explicitly supplied frozen environment.
The repository's approved BTCUSD file refers to XMGlobal-MT5 2 / build
6204, not the observed local XMGlobal-MT5 6 / build 6230. A mismatch is
reported, never repaired by changing the approved file. A different symbol
in the frozen file is rejected outright. Even matching fields
do not establish official attestation or order permission.

Read contract size, tick size/value, profit/loss tick values, volume bounds,
step/limit, calculation and margin modes, currency fields, stop/freeze levels,
order/filling masks, and initial/maintenance margin fields. Validate decimal
volume and quote increments without rounding the requested size. Check
explicit DEMO server/login and disabled Python trading before and after
reads/calculations; reject changed static context. Fresh reference and
instrument quotes are required, with explicit raw server offset. Instrument
quote age <=5 whole seconds before and after; the initial instrument quote
must remain within that age at report completion. Clock-reference quotes
use the inherited 60-second bound. Host clock is sampled in whole seconds; this
is a diagnostic, not an atomic broker snapshot. Current offset is not
historical clock attestation.

Use MetaTrader's order_calc_margin and order_calc_profit for both sides,
at the captured ask for BUY and bid for SELL, with a hypothetical adverse
price at an explicit integer number of ticks. Results use account currency.
Zero standalone margin is retained as returned, not proof of zero risk.
Gross P/L excludes commission, financing and slippage. Standalone margin
does not account for existing positions or pending orders; account balance,
equity, used and free margin are separately reported before and after.
No affordability or order eligibility verdict. No position/margin forecast
or account risk reservation. Contract limits are observations, not a
certification that the market is currently tradable.

Official API references:
- https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcmargin_py
- https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py
- https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfo_py

Example command shape (replace placeholders locally only after capture ends):
    python scripts/agent_margin_contract.py --server SERVER --login DEMO_LOGIN --symbol BTCUSD --volume VOLUME --adverse-ticks TICKS --server-offset-seconds OFFSET --frozen-environment data/research/environment-freeze/XM/BTCUSD/execution_environment.approved.json --output margin-diagnostic.json

Use a new output path. Do not publish the report: it includes account
financial figures, though no login or password is written. No automatic
deployment, financial authorization or resource acquisition. Tests use fake
MT5 only. Actual API behavior must be verified on the local DEMO terminal.
Next: separate atomic reservation and reconciliation contract, not order
submission.
