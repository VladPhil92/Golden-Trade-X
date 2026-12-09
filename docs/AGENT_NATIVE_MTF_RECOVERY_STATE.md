# GTX 14.1 — Recovery state machine (offline preparation)

This package extends the connection health probe in PR #310; it must be
rebased and independently reviewed after PR #309 and #310 are integrated.
It does not supersede the interrupted campaign inspector, the strict native
runtime recovery rules or the existing local operational supervisor.

The health observation now binds the explicitly supplied server, login,
reference and fixed offset in a policy digest. The digest is a local
identity binding, not broker authentication or protection against a
malicious observer. Keep account information and reports under operator
control; do not publish them.

The pure evaluate() reducer accepts up to 128 ordered health reports,
an independently supplied expected policy digest, explicit spacing
(1–60 seconds), maximum observation gap (spacing–300 seconds), and a
caller-supplied UTC cutoff. It checks exact fields, report digests,
policy identity, bounded chronology, authority flags and reported
reference freshness. It does not prove continuity outside the supplied
inventory or establish current terminal connectivity.

| State | Interpretation |
| --- | --- |
| REVALIDATING | Fewer than two sufficiently spaced fresh reports |
| CONNECTED_OBSERVED | Two fresh reports, no disruption in supplied inventory |
| DEGRADED | Reference unavailable, stale, future, or diagnostic unverified |
| DISCONNECTED | Terminal explicitly reported disconnected |
| REVALIDATED_REVIEW_REQUIRED | Two fresh reports after an observed disruption or gap |
| OBSERVATION_EXPIRED | Latest report exceeds policy age |
| BLOCKED | Latched account, permission or clock inconsistency |

A disruption or unobserved gap resets the fresh count. Critical failures
remain latched throughout the supplied sequence. This is not durable latch
storage; truncating the supplied history can remove evidence of a prior
failure. The future supervisor must preserve and verify a complete
checkpoint chain, exclusive process ownership, and bounded IPC timeouts.
The two observations do not prove two distinct ticks or uninterrupted
market access. No recovery state grants authority to resume a campaign.

Nineteen synthetic regression instances are defined; execute exact-head
CI and independent review before integration. No local terminal access,
new capture, scheduler activation, clock advancement, backfill, automatic
reconnection, trading or training. The current M1 capture is unaffected.
Issue #302 remains open; 14.1 remains the active phase.
