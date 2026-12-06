# GTX 13.5 — Portfolio Correlation Intelligence

Read-only common-return dependence and risk decomposition of the
original GTX 13.2 dynamic and equal-weight allocation decisions.
Reconstruct the original 13.1 matrix and 13.2 allocation from the
retained requests and verified asset bundles. Require the original
canonical allocation report digest and identical matrix digest.
No economic evaluation, correlation-optimized weights or new orders.

## Inputs

Retain a schema-1 JSON request with exactly allocation_report_sha256
and schema. Pin its exact byte digest. Supply original matrix and
allocation requests, their exact byte digests and the same individually
preserved asset bundles. A blocked or insufficient allocation blocks
the dependence comparison. No new market collection.

## Estimation

Use common-case M15 log returns; do not pairwise-fill or interpolate.
For each historical sample, require 100 common returns spanning at
least three days. Estimate population covariance from centered
returns, and Pearson correlations from the same sample. Report
covariance even for degenerate asset variance; suppress the entire
correlation matrix if any asset volatility is below the original
allocation floor of 0.000001. High absolute correlations are flagged
at 0.8 (positive or negative; not identical risk implications).

The reference sample is the initial seven-day rolling training
history ending and available by the 13.2 cutoff. Compare its
correlation matrix against the disjoint historical evaluation
sample beginning after the original 24-hour embargo. Flag absolute
pairwise shifts of at least 0.25. These are descriptive review
thresholds, not tests of significance, stability or causation.

For each retained scheduled allocation decision, rebuild exactly
its seven-day available history; verify count, history digest and
volatility parity. Compute covariance using only that history.
Retain a covariance digest and the original decision hash.
Evaluation-wide estimates never enter earlier risk diagnostics.

## Portfolio diagnostics

For the original dynamic and baseline risky weights w, compute
portfolio log-return variance proxy w' C w and volatility proxy.
Report signed contributions w_i (Cw)_i and their shares of total
variance. Negative contributions are possible and not guaranteed
hedges or loss limits. For positive variance above 1e-16, report
the weighted individual volatility sum divided by portfolio
volatility (diversification ratio). Suppress normalized shares
and ratio near zero variance. Cash is assumed to have zero
variance. Report risky-sleeve HHI and inverse HHI effective asset
count separately from covariance; cash-only weights have no
effective risky asset count. No annualization.

All risk calculations are proxies of weighted log returns, not
actual tradable portfolio returns or account covariance.
Common-case selection and sparse or changing dependence may bias
estimates. No tail dependence, correlation forecast calibration,
covariance shrinkage, statistical inference or automatic reweighting.

## Usage

    python -m scripts.agent_portfolio_correlation_intelligence --matrix-request multi-asset.json --expected-matrix-request-sha256 RETAINED-MATRIX --allocation-request allocation.json --expected-allocation-request-sha256 RETAINED-ALLOCATION --asset BTCUSD evidence-btc --asset GOLD evidence-gold --request correlation.json --expected-request-sha256 RETAINED-CORRELATION --output correlation-research.json

Exclusive JSON outside preserved evidence, max 16 MiB. Inherited
matrix and allocation bounds; two independent reconstructions are
intentional to preserve public report contracts. No new dependencies.
Do not run expensive reconstruction on an active capture host.

    python -m pytest tests/test_agent_portfolio_correlation_intelligence.py -q

Six regression cases test covariance and correlation parity, signed
contributions, near-zero variance, sample gates, future isolation,
original preserved insufficient evidence, retained digest binding
and exclusive output. Full CI required.

Next: GTX 13.6 — Tail Risk Management.
