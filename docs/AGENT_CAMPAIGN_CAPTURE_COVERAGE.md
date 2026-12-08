# GTX 14.3 — Declared capture schedule coverage (audit A5)

Separate bounded offline screen after #222; independent of #224.
Retain exact campaign request bytes and a separate signed schedule:
schema 1, campaign_request_sha256, account_binding (existing durable
session SHA-256 identity), and sessions (ordered start_at_utc, slots).
Each session is 1–96 slots on M15 boundaries +10 seconds; the whole
120-second grace interval must fit in the frozen campaign. No overlap,
maximum 90 sessions. This does not launch a session or access an account.
Use the existing pinned witness policy and GENERIC_ARTIFACT signatures
on the exact schedule bytes. Claimed receipt quorum must fall between
training cutoff and strictly before window start. This is not trusted
timestamp certification or verified registration of the model.

The separately pinned evaluation index is schema 1, schedule_sha256,
sessions (sorted start_at_utc and preservation_manifest_sha256).
Missing sessions are allowed and stay in the denominator. Each indexed
ordinary bundle is copied privately, verified against its retained
manifest and checked using the existing durable session state machine.
The source, account binding, slot count and start must match the
schedule. The cutoff is the campaign window end; later slot records
are not backfilled. Keep successful archives, misses, exhausted IPC,
blocked sessions, absent and post-window records distinct. An absent
record does not establish a failed capture attempt. Report the planned
capture fraction and unscheduled aligned intervals separately.
Budget: 90 sessions, 256 MiB cumulative original evidence, 8 MiB report.
A complete declared-schedule screen never proves complete market
capture or all campaign origins. No integration with economic/predictive
acceptance gates in this task.

    python -m scripts.agent_campaign_capture_coverage --bundle-root retained-bundles --campaign campaign.json --expected-campaign-sha256 PIN --schedule schedule.json --expected-schedule-sha256 PIN --trust-policy policy.json --schedule-receipts receipts.json --index index.json --expected-index-sha256 PIN --output coverage.json

Bundle directories are named by exact manifest digest, as in campaign
reconciliation. Output uses the existing exclusive atomic publisher.
Five synthetic tests exercise actual preserved durable journal records,
read-only reproducibility, missing sessions, missed/blocked slots, late
records, account mismatch, pinned index, overlaps and claimed signature
timing. No genuine market data, account access or independent time
attestation. The 100-origin benchmark remains a separate acceptance gap.


## Linked declared schedule and observed signed decisions

Optional all-or-none CLI inputs: `--commitment-root`, `--registration`,
`--registration-receipts`, `--evaluation`, `--expected-evaluation-sha256`,
`--commitment-index`. Existing arguments retain their original meaning.
The linked mode reconstructs the schedule and predictive campaign from
original evidence with their existing verifiers, then re-collects exact
pinned evaluation archives at the frozen cutoff. It joins by event hash,
manifest membership and time, keeps unsuccessful and absent slots,
distinguishes captured but noneligible origins from missing evidence,
and lists unscheduled archives and eligible origins separately. No
exclusion reason is invented and no missing capture is assigned a return.
Schedule manifests absent from evaluation, absent archives, unscheduled
archives/origins and any existing predictive or schedule review flag
block the combined screen. Additional reconstruction is subject to the
existing causal byte/event bounds; no measured speedup claim.
The result is not full market coverage or economic approval. This
independent diagnostic is a prerequisite to integrating declared
coverage into future economic evaluation; it does not alter #231.
Both modes now use the shared exclusive publisher with the validated
absolute output path. Three extra regressions cover original evidence,
omitted scheduled evidence, unscheduled vs noneligible lineage and
partial CLI arguments. Exact-head checks are required.


### Necessary manifest capacity (A3)

The linked report also diagnoses a structural lower bound: registered
training manifests plus one distinct retained final manifest per declared
session. A complete declared schedule cannot fit if this sum exceeds the
existing causal limit of 32 manifests. For example, 20 training manifests
leave at most 12 session manifests; 52 daily sessions would require at
least 72 total manifests. The synthetic scale test deliberately uses
five multi-day evaluation journals, not 52 durable daily sessions.
It cannot establish capacity for a real 52-day daily-session campaign.
This diagnostic does not change the legacy coverage report, authorize
a new campaign, raise limits, merge chains or infer byte/event/sample
sufficiency. A capacity-feasible count is only necessary, not sufficient;
additional outcome evidence and other budgets can still block a run.
Four parameterized regression cases exercise exact capacity, overflow,
52 days and exhausted training capacity. The full original-evidence
linked test also checks the returned diagnostic.


## Preflight for new declared schedule proposals

Before signing a new schedule, run:
```text
python -m scripts.agent_campaign_capture_coverage --preflight --campaign campaign.json --expected-campaign-sha256 PIN --schedule schedule.json --expected-schedule-sha256 PIN --output preflight.json
```

This mode requires only exact pinned proposal bytes. It does not open
retained bundles, verify receipts or authorize capture. In addition to
the existing manifest capacity bound, it computes an optimistic maximum
of nonoverlapping four-M15 horizons by chronological interval selection.
The grace window stays within the same M15 interval; any future change
that violates that premise is rejected. Horizons extending beyond the
evaluation cutoff do not count. Maximum possible decision span uses
earliest and latest eligible slot times including grace. Count and span
are necessary independent bounds, not joint feasibility, class balance,
actual observed availability, resolved labels or cost/byte sufficiency.
For example 96 consecutive scheduled captures allow at most 24 independent
four-bar horizons; 100 raw captures are not 100 nonoverlapping decisions.
Legacy coverage and linked report bytes remain unchanged. Four new
regressions cover insufficient count/span, nominal feasible geometry,
cutoff exclusion and exclusive offline preflight CLI publication.
