# GTX post-merge corrective review — 2026-12-07 Colombia

Base main: 230b824a37e0b60da93be6660732d644fa7f9c7c (#222). This is bounded corrective maintenance under GTX 14.3 / 15.1 / 15.6; not a new phase, not an empirical or trading approval.

## Check attribution

The latest returned four named workflow conclusions for each final PR head #214–223 were successful. For main #222, original runs 47961267794 (MQL5), 47961267801 (reproducibility) and 47961267892 (security) succeeded; CI 47961267723 was still running its Python tests + coverage job at inspection.

The red aggregate checks were from a separate push of the **same SHA** to development/gtx-14-3-reuse-verified-registration:
- 47961489624 (CI), 47961489597 (MQL5), 47961489754 (reproducibility): cancelled; their required gates failed because required jobs were cancelled. This is not proof that a test assertion failed.
- #223 main runs 47899897136 and 47899902835 show startup_failure. Cause not established from run metadata; no claim of repair for that historical incident.

## Corrective scope

Restrict duplicate development-branch push workflows to main pushes and PRs targeting main; security retains its schedule. Unsubmitted branch pushes no longer launch the three duplicated workflows; opening a PR is required for automated verification. Separate concurrency by event and ref; main push groups include SHA and do not cancel running checks. Only older runs of the same PR are superseded. Required gate jobs, success criteria, test selection, pinned actions, permission boundaries and coverage thresholds are unchanged. No cancellation is treated as success. Historical check records remain unchanged.

Code review found the reconciliation CLI resolved the final output component before exclusive publication, following a dangling symlink and potentially creating its target instead of rejecting the existing link. Resolve parents only, reject existing paths/links and retained-input descendants, preserve exclusive hard-link publication. Add regression tests for trigger policy, dangling/existing symlinks and retained inputs. No authority flags or financial policy changed.

#224 is an existing independent optimization, not duplicated here. Prior audit A2 full signed passing campaign, A3 capacity, A5 completeness and independent review remain open. Main protection reported false; no protection settings changed. No local suite or Windows capture executed. Exact-head CI and independent review required before merging this corrective PR. Review the latest main and open PR for integration conflicts first. No changes to active capture or orders.

Follow-up review: the CLI computed a validated parent-resolved output path but still passed the original argument to the publisher. The correction now passes the validated path, with a CLI-level regression asserting the actual publisher destination and exact report bytes. This fixes an unused validated variable and avoids re-resolving an operator-supplied relative or aliased path during publication. It does not establish resistance to arbitrary concurrent filesystem mutations.

Integration follow-up: merged main e4e52e8 (#224) into the corrective branch, retaining the invocation-local registration verification optimization, its forged-registration regression, all output-path protections and CLI regression, and the workflow changes. The merge commit is on the PR branch only; main remains unchanged. Exact new-head checks and independent review are required.
