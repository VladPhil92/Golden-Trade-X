# GTX 11.8 — Operational Security & Fault Tolerance

One-shot operator-run guard for the offline 11.2 research pipeline.
It does not supervise MT5, the live collector, orders or operating
accounts. It complements the existing local operational diagnostics,
without modifying their protective state or restarting anything.

## Attempt lifecycle

1. Require a retained 11.1 evidence manifest digest and new attempt
   directory outside the original preserved bundle. Screen free disk
   space (512 MiB on both destination and temporary filesystems).
2. Stage only the five exact original bundle files in a private
   temporary directory. Reject missing, extra or symlinked files.
   Check the retained manifest and each artifact's byte length and
   SHA-256. The worker reconstructs the original preservation audit.
   Optional original dataset and walk-forward requests are staged
   with exact byte digests; no other pipeline workloads are dispatched.
3. Run the fixed pipeline command using the current Python interpreter,
   isolated Python mode, no shell, reduced environment, temporary
   working directory and no inherited standard input. Discard stdout
   and stderr rather than buffering unbounded or sensitive diagnostics.
   Numerical library thread environment requests are limited to one;
   this is not a CPU quota. Dependencies must be available in the
   interpreter's supported isolated environment.
4. Enforce a direct-child subprocess timeout (1–1,800 seconds, default
   300). Record timeout, nonzero exit, launch failure, rejected output
   or publication failure without automatically retrying.
5. For a zero exit, verify the private pipeline bundle and bind its
   input hashes, preserved audit, evidence digest, source and checkpoint
   to the original request. Publish exclusive files with manifest last.
   Verify published bytes again before producing the attempt report.
   Only a successful attempt report plus the bound verified research
   bundle is accepted. A partial publication is not an accepted result.

## Usage

    python -m scripts.agent_research_worker_guard run --bundle evidence-pilot --expected-manifest-sha256 RETAINED-EVIDENCE-DIGEST --destination attempt-001 --timeout 300

Optionally add --dataset-request and --walk-request with original
requests. Use a stable preserved bundle, not an active journal. Do not
run heavy experiments on a host actively collecting evidence.

    python -m scripts.agent_research_worker_guard verify --directory attempt-001 --expected-report-sha256 RETAINED-ATTEMPT-DIGEST

The printed attempt digest is SHA-256 of the exact report file bytes.
The report also contains its canonical body digest. A failed attempt
returns exit code 2; keep its report for manual investigation and choose
a new destination if explicitly authorized to rerun. No repair,
replacement, restart or automatic retry. A verified research output
can still contain insufficient evidence or blocked experiment stages.

## Boundaries

The direct-child timeout excludes staging, process creation, publication
and cleanup. It does not guarantee termination of descendants. This
is process separation and controlled invocation, not an OS security
sandbox, network policy, hard RSS/disk quota, persistent circuit breaker
or watchdog. Preflight disk space can change. Trusted repository and
interpreter required; hostile local administrators/processes are outside
the threat model. No automatic restore or capture resumption. All
execution and trading authority flags remain false. No new packages.

Six synthetic tests cover actual subprocess success, injected timeout
and failure, invalid outputs, tampered inputs, reduced environment,
disk checks, exclusive attempt publication and verification. Full CI
required before integration.

Next: GTX 11.9 Prospective Shadow Campaign.
