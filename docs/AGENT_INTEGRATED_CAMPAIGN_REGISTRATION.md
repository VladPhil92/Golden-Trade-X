# GTX 14.3 — Integrated campaign registration

First bounded campaign task after single-origin signed decision parity.
No campaign execution or completeness claim. Retain a request containing
schema 1, source, declared_source_type (DEMO_SHADOW or SYNTHETIC),
training_cutoff_utc, window_start_utc, window_end_utc, sorted unique
preservation_manifest_sha256 and trust_policy_sha256. The window spans
7–90 days with the existing 24-hour training embargo. All registered
training checkpoint times must precede or equal the training cutoff.
Declared preservation creation times must precede the window.

Reconstruct the frozen 14.3 model from exact original training inputs.
An insufficient or conflicting training registration is blocked even
with valid signatures. Register exact output bytes, retain their hash
and obtain external GENERIC_ARTIFACT Ed25519 receipts. Count only
configured distinct valid witnesses claiming receipt after the
registration inputs existed and strictly before the window opens.

Prepare an unsigned campaign decision envelope from exact original
decision bytes and their pinned request. Reconstruct the decision
using the single-origin parity module. Require exact registered source,
training cutoff, retained training pins, frozen model and decision
policy identity, and the entire scenario horizon inside the registered
window. The signed envelope binds the registration digest, exact
decision bytes, origin, model, policy and horizon together. The generic
receipt signature now covers that envelope, not a naked decision
artifact that could be reused in another campaign. Verify its exact
reconstruction and require receipt claims at or after the input
publication times and strictly before the horizon starts. A local
research abstention is retained; shadow action stays NO_TRADE.

    python -m scripts.agent_integrated_campaign_registration register --training-bundle training-a --campaign campaign.json --expected-campaign-sha256 RETAINED --output registration.json

Other actions: verify-registration adds --registration, --trust-policy
and --registration-receipts; prepare-commitment adds --decision-bundle
(repeat for all pinned inputs), --decision-request, --expected-decision-sha256
and --decision; verify-commitment also requires --envelope and
--envelope-receipts. Every action requires a new exclusive output outside
the retained inputs. Existing byte, witness and cohort budgets apply.
No network, signing or broker activity. Claimed times are not certified
timestamps, and configured witness identities do not prove independence.
Campaign accounting across all eligible observed origins, missing
commitments, labels, economic parity, and independent empirical
validation are separate remaining tasks. No gate is promoted.

Six synthetic tests, including 200 actual reconstructed training
scenarios and signed registration/decision-envelope checks, exercise
the full model-binding path, insufficient training, request integrity,
future checkpoint rejection and strict receipt times. These are
synthetic fixtures, not evidence of financial performance.


### Continued training journals

A new preserved prefix may repeat events already present in a registered
training snapshot. The decision artifact still binds every supplied
manifest, so its full frozen-model digest can differ solely from extra
witness memberships. On a mismatch, reconstruct the decision training
cut, check its complete cohort and frozen-model digest against the exact
verified decision, intersect every origin and outcome witness membership
with the originally registered pins, and reproduce the entire registered
model from that projection. No feature, event identity, outcome evidence,
label, time, model parameter or policy may change; missing registered
witnesses or a different projected digest reject the commitment.
The envelope retains both actual and registered frozen-model digests and
the binding method. The full-path regression continues a real synthetic
training journal and retains both snapshots, rather than constructing
an independent decision journal. No preservation file is edited.
