# GTX 14.3 — Signed campaign scale regression (audit A2/A3)

This is an independent synthetic acceptance test on integrated #224 and
#225. It changes neither the production policy nor ordinary CI gates.
The ordinary test suite checks the fixture geometry; the expensive
original-evidence test is explicitly opt-in. Existing mandatory
regressions are unchanged. This does not close A2/A3 until the actual
run succeeds and its measured evidence is reviewed.

In a clean checked-out repository with its supported Python environment,
run a small four-origin rehearsal first:

PowerShell:
```powershell
$env:GTX_SIGNED_CAMPAIGN_SCALE = "4"
python -m pytest tests/test_agent_integrated_campaign_scale.py -v -s
```

For the full acceptance case set the value to "100". On a POSIX shell:
```sh
GTX_SIGNED_CAMPAIGN_SCALE=100 python -m pytest tests/test_agent_integrated_campaign_scale.py -v -s
```

The fixture uses the existing 200-resolved-scenario original training
journals; 100 distinct decisions, evenly distributed across the four
outcome classes, a 52-day frozen evaluation window and ephemeral Ed25519
signatures. Every decision has its actual preserved pre-horizon checkpoint,
request, reconstructed artifact and signed envelope. Separate late
outcome archives provide closed bars without creating another eligible
origin; this is intentional synthetic geometry, not a capture policy
recommendation. Final evaluation snapshots preserve the complete
synthetic observed cohort. No mock PASS screen or altered sample floor.

The test requires 100 resolved, signed and candidate-parity origins;
a scored predictive screen, exact report reproduction on repeat, an
unchanged denominator and null scores after omission of one commitment,
and rejection of altered receipt bytes. Four-origin mode instead
requires blocked sample sufficiency with complete accounting.
Actual wall-clock durations, total fixture file bytes and report digest
are printed only after execution. The direct pytest invocation does not measure memory or transient disk usage;
use the profiled workflow below for resource observations.
Runtime can be substantial. Existing causal, byte and work bounds remain
unchanged; any budget rejection is a finding, not a reason to lower
criteria. No actual market prices, independent timestamp evidence,
financial validation, permission changes or trading.


## Targeted GitHub Actions verification

The separate Signed Campaign Scale Validation workflow automatically runs
the four-origin original-evidence rehearsal on relevant PR changes.
Ordinary CI still performs its existing full mandatory suite; no existing
test or required gate has been removed. After this workflow is merged to
main, select Actions → Signed Campaign Scale Validation → Run workflow,
choose 100 and the reviewed main revision. The full scale run is manual,
not scheduled or automatically triggered by unrelated changes. The job
uses the frozen Python dependency lock and least-privilege read-only
repository permissions, no secrets, and a five-hour timeout. No
financial or broker activity is involved. Actual timings and report
digest appear only in a successful test log. A timeout or failure is
not a passing result. Keep the run URL and exact commit alongside the
review evidence. The workflow addition itself is not a measured result.

## Recorded synthetic rehearsal

At PR #228 head `d69b557c`, [the four-origin job](https://github.com/VladPhil92/Golden-Trade-X/actions/runs/47964528639/job/147134994185) actually completed: 2 passed in 198.55 s, fixture generation 77.40 s, first reconciliation 42.86 s, repeat 42.90 s, missing commitment 35.15 s, final fixture file total 18,887,260 bytes. Report SHA-256: `b2796377729caad6d67636b217533e54b4faca8faadfd8549a98f5f4ceb215ff`. The ordinary suite intentionally skipped the expensive case; it was executed separately in mode 4. Mode 100, peak memory and peak temporary disk remain unmeasured at this cut. Do not extrapolate a runtime estimate or claim economic validation.

## Resource observation (A3)

The existing scale workflow now invokes the standard-library Linux profiler.
It preserves the original pytest exit code and test selection and reports one
GTX_SCALE_RESOURCE_PROFILE JSON line tied to the checked-out SHA/run/attempt.
The four-origin PR rehearsal and the manually selected 100-origin run retain
their existing trigger semantics and five-hour limit. For a local Linux
rehearsal, set GTX_SIGNED_CAMPAIGN_SCALE and run
`python -m scripts.agent_campaign_scale_profile` from the repository root.

Measurements: elapsed test wall time, Linux child maximum RSS (KiB, not the
sum of concurrent descendants), sampled logical scratch bytes, sampled
allocated regular-file blocks (deduplicated hard links), sampled file paths,
sampling count and errors. A dedicated scratch directory contains both
pytest base temp and standard temporary files. Repository writes, filesystem
metadata, page cache and unrelated processes are not counted. The samples are
nominally one second apart plus scan time; short-lived peaks may be missed.
File-deletion races are counted, other sampling I/O errors fail the wrapper
after the child completes. Scratch is removed after the run. Abrupt runner
termination may prevent the final record. No exact disk high-water or
aggregate process-tree memory claim is made.

Capacity acceptance still requires a completed 100-origin run and review of
its measured resource record, reproducible report digest, failure cases and
current budgets. Do not raise limits automatically. The four-origin result
is not full acceptance. No actual market or trading activity.

## Adversarial original-evidence checks (A2)

The existing opt-in scale test now runs four additional negative cases:
a cryptographically invalid receipt with a recomputed artifact/index/evaluation
digest; a genuinely signed but changed frozen-model envelope; a genuine receipt
at the exclusive horizon start; and an actual preserved outcome archived after
the frozen evaluation cutoff. The first two must reject at signature or
reconstruction validation rather than at the outer digest check. The third
keeps the complete observed denominator with no eligible signed commitment.
The fourth is a separate one-origin experiment with valid commitment and
post-window preserved outcome; the label must remain unresolved. No synthetic
PASS flags, production algorithm changes, sample reductions or authority.

These cases reuse the existing synthetic fixture and index just one commitment
to bound additional verification. They do not replace the full 100-origin
positive path, missing-commitment case, original byte-tampering check, or exact
repeat report. The four extra cases and their separate elapsed time appear
only in a successfully completed opt-in run. The five-hour workflow budget
is unchanged; a timeout is not acceptance. A 100-origin positive run and
independent review are still required.


## Retained reconciliation summary

New profiled runs use pytest xunit1 JUnit output to retain a single
`gtx_scale_reconciliation_v1` JSON property on the original-evidence scale
test case. It is written only after the positive, exact-byte repeat,
missing-commitment, receipt-tampering and four adversarial assertions
complete. It records both report digests, the observed/signed/resolved
counts, the missing-commitment denominator and null-score assertion,
the synthetic status and explicit false authority/acceptance fields.
The existing profiler binds the exact JUnit bytes to the retained
resource record; the two-file ZIP inventory, size bounds and triggers
do not change. Older artifacts lack this property and are not retroactively
upgraded. A subsequent verifier enhancement can explicitly screen these
fields; their presence alone is not proof of CI authenticity, independent
acceptance, real market observations or economic performance.
The inexpensive regression exercises actual pytest XML serialization and
retention, not a 100-origin campaign.
