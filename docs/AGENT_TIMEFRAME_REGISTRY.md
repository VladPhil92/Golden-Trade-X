# GTX 14.1 — Versioned timeframe acquisition foundation

Companion implementation to proposed architecture PR #255. The isolated
standard-library module `scripts/agent_timeframe_registry.py` defines an
immutable seven-frame registry and two explicit acquisition profile names.
Its profile schema is independent of the legacy perception schema. It
validates bounded original profile bytes, digest, exact ordered inventory,
source/account/clock identity, proposed observation interval, nominal
periods, phases and a declared broker calendar pin for the seven-frame
research profile. Four bars is the initial research horizon, not holding
duration, operating permission or an optimized policy.

The boundary validator checks a single declared closed interval, actual
receipt and as-of ordering, exact source, fixed intraday geometry or
explicit daily session boundaries. It never derives D1 closure by adding
86400 seconds. For daily observations nominal staleness is unknown; the
declared calendar hash alone cannot prove membership, session gaps, DST,
holidays, completeness, or upstream authenticity. The next adapter must
validate exact retained calendar bytes and membership before accepting
D1 evidence. The 48-hour bound is only a defensive input budget, not a
calendar rule. Intraday nominal staleness is diagnostic, not a trading veto.

Seven-frame polling interval is a proposed contract (1–60 seconds), not an
activated timer. Legacy remains 900 seconds with M15/H1/H4. No existing
perception, capture, journal, scenario, EA, broker or order path is imported
or changed by the module. Legacy byte identity is preserved by isolation;
the regression additionally checks the existing legacy registry. No
historical or prospective capture is started. No current data is migrated.
  
Next: retained calendar membership and isolated read-only acquisition
adapter with bounded fetch/receipt and source verification; then causal
cohort and decision/replay integration. Actual resource budgets, cadence
and per-frame sufficiency must be measured before any migration.


## Institutional inventory

The isolated timeframe contract is registered exactly once under the existing
operator-only capture capability. This is inventory metadata, not permission
to plan or execute capture. The permissions file, legacy runtime, and static
workflow gates remain unchanged. A regression checks the exact catalog owner
and absence of planning authority. This corrects the uncatalogued-module
failure in PR #257 CI run 48056964034; fresh exact-head CI remains required.

## Retained D1 calendar membership (additive)

The existing declared-boundary V1 API remains unchanged. The new
`parse_daily_calendar` and `validate_retained_daily_boundary` functions
check exact original calendar bytes against the profile pin. Calendar V1
has exactly schema, model (GTX_DECLARED_DAILY_BAR_CALENDAR_V1), source and
intervals (ordered UTC start/end pairs). Limits: 512 KiB, 4096 intervals,
existing 48-hour maximum interval. Exact source/account identity required.
Duplicate, overlapping and unordered intervals reject. Gaps are allowed
without assigning a reason; no missing bars or holidays are inferred.
A separate result model indicates exact membership and counts later declared
closes at the observation cutoff. Calendar authenticity and completeness
remain explicitly false; nominal D1 staleness remains unknown. This is not
an MT5 calendar importer, native acquisition adapter or verified exchange
schedule. No cadence activation, legacy data migration or authority change.
Twelve new synthetic regression cases cover variable duration, gaps,
digest, source, inventory and legacy isolation. Full CI and independent
review required. The economic 100-origin test is a separate dependency.
