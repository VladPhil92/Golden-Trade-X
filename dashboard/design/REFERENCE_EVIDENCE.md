# UI-02 — Owner design reference evidence

GTX 15.7 offline preparation; baseline eb36c1bc37c538f78ff60fff3416ccc22bb5ab56. The previous owner-facing desktop mockup is a reference, not UI-03 or production software. The manual, original embedded primary logo PNG, standalone HTML mockup and screenshot are identified by SHA-256 in [reference_manifest.json](reference_manifest.json). Their bytes were inspected in the owner session; the primary logo PNG is byte-identical to the extracted image at PDF page 2, xref 3. This is an embedded reference, not an assertion that the original standalone master is available. The secondary monochrome reference is not included in this manifest.

The four binary/HTML artifacts remain local to the owner session; this PR does not redistribute them or change the existing visual lab. Place copies of the four named files in a separate directory, then run from a separate repository checkout:

    py -3.12 -m dashboard.design.verify_references "C:\GTX-Design-References"

The verifier reads bytes only, never executes HTML, connects to MT5, writes artifacts or grants approval. A missing or altered artifact yields a nonzero status; matching bytes do not establish visual acceptance, authorization or operational readiness. No credentials or capture data are needed.

## Remaining acceptance

- Owner explicitly approves the primary/secondary original master assets and dark/light variants against the manual; use the original master rather than reconstructing it.
- Confirm clear space, native DPI rendering, keyboard and accessible labels, icon optical checks at 16/20/24/32 px, and font/Qt licensing and distribution review.
- Complete comparative Windows benchmark and independent review in the existing UI-02 protocol. PRs #268, #271 and #272 at baseline were open; do not claim those packages merged or benchmarked.
- Review the exact PR head and CI. Only after the existing UI-01/UI-02 gate is satisfied may UI-03 integration proceed.

The HTML mockup is illustrative, uses synthetic data, and cannot be treated as a verified native executable or broker integration. No changes to the master roadmap, existing dashboards, runtime, capture, workflows, requirements, permissions or trading authorization.
