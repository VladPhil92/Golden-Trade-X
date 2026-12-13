# UI-03 — Financial Supervision Center preparation

Independent offline UX preparation under GTX 15.7. 14.1/W02/#302 remains the sole active critical-path phase. UI-02 acceptance and all operational dependencies remain binding. This package is independent of #342.

The new dashboard/financial_preview.py presents three invented reference-index scenarios: closed gain, unresolved exposure, and closed loss. The existing scripts/agent_financial_reporting.py OFFLINE_FINANCIAL_REPORT_V1 remains the research calculation authority; this package reuses field meanings, not its calculation logic or raw data. The examples have no historical, predictive or financial evidentiary value. They are not account currency, broker balances, recomputed replay outcomes or recommendations.

Seven reference metrics use index points, basis points or counts. Closed-results drawdown and sampled liquidation drawdown remain distinct; sampled observations cannot establish continuous extrema. An unresolved example shows a nominal remaining reserve and an unavailable final balance. Actual account balance, equity, net P&L, drawdown, exposure, costs, currency and asset-level performance remain unavailable. Zero is distinct from missing. Empty and invalid states clear all example values. No profitability or capital preservation is verified, and all permissions remain false.

Run from repository root:

    python -m pytest -q tests/test_dashboard_financial_preview.py

27 new cases defined: 18 scenario/evidence/language combinations, one unresolved example, two closed examples, one localization case, one isolation case and four untyped inputs. Exact-head CI and independent review required. No actual account or report ingestion, no financial calculation or ledger modification, no native GUI, new dependency, runtime, capture, training, risk, order or workflow change.

Next permitted auxiliary work is consolidating the disconnected presentation contracts and their navigation/invalidation tests. Actual financial integration requires reconciled authoritative sources, account and currency binding, explicit checkpoints and the relevant roadmap acceptance. Do not promote this fixture to a real account adapter.
