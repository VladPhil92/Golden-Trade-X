# GTX-QRL 8B.12 — Integrated Quantitative Evaluation

One offline entry point recomputes five existing components from original
shadow CSV, quote CSV, replay policy, provenance and nominal risk limits.
It does not accept arbitrary component reports. Verify original byte hashes,
validate the full plan, bound aggregate replay visits, then check each
component's exact input/plan hashes and fail-closed authority flags.

- 8B.5: statistical comparison of original arms and controls, on complete
  holdout blocks starting at the ensemble cutoff plus 24-hour embargo.
  Its discovery set is descriptive, not the ensemble training sample.
- 8B.10: frozen retrospective ensemble, evaluated on purged holdout.
- 8B.4 and 8B.11: independent comparisons and gross allocation on a
  canonical projection of the same holdout.
- 8B.9B: adversarial capital diagnostics on an explicit M15-aligned
  holdout subwindow of at most seven days.

Projected CSVs preserve original field values, row order and duplicates;
separate derived hashes are bound to the verified original report. All
original symbols must have observations and ticks in each projection;
otherwise dependent stages are unavailable, not zero. The original
manifest is not an independent attestation of these projections.
Different evaluation populations and horizons are explicit. No pooled
score, automatic ranking or claim that the full EA has been exercised.

Verdict is descriptive: insufficient evidence takes precedence; adverse
flags remain visible independently. Negative final reference changes,
closed drawdown breakers and sampled threshold breaches are individual
arm/profile diagnostics, not a verdict of system profitability. No
exposure, unresolved paths, inadequate training/holdout coverage and
unestimable dependence are conservative review flags. Even with none,
the result is DESCRIPTIVE_EVIDENCE_AVAILABLE, never an approval.
Synthetic source always remains insufficient. No actual P&L, official OOS,
promotion or order authority.

Plan example (timestamps are illustrative):
    {"schema":1,"split_broker_epoch":777600,"block_days":1,"allocation":{"schema":1,"profiles":[{"name":"CAPS","symbol_caps_bps":{"BTCUSD":50},"strategy_caps_bps":{"TREND_CONTINUATION_V1":50,"RANGE_BREAKOUT_V1":50,"MEAN_REVERSION_V1":50,"LIQUIDITY_SWEEP_V1":50}}]},"stress_window":{"start":864000,"end":867600},"stress":{"schema":1,"capital":{"schema":1,"risk_profiles_bps":[25,50],"review_drawdown_bps":20,"max_mark_age_seconds":5},"shock":{"schema":1,"shock_start":864902,"shock_end":864904}}}

    python -m scripts.agent_integrated_evaluation --observations observations.csv --ticks ticks.csv --policy policy.json --provenance provenance.json --limits limits.json --plan integrated-plan.json --output integrated-001.json

Inherited component budgets still apply. Additionally: at most two symbols,
16 KiB plan, 60 million conservative aggregate replay visits, 32 MiB
serialized output. Bounds are not runtime/memory guarantees. New output
only. This integration can reject large/high-frequency campaigns; scalable
replay and independent prospective freeze remain future work. No changes to
MQL5, local capture, SQLite, account configuration, or official campaign gates.
