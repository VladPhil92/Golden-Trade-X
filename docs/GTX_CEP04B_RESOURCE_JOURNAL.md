# CEP-04B: incremental resource evidence (candidate)

Extends the same CEP-04 offline package and PR #371. The 08:25 R2 attempt
lost the final resource trace after KeyboardInterrupt. The existing
resource_trace accumulates rows in memory before returning its report.

The new isolated ResourceJournal writes a canonical JSON line per sample
with sequence, predecessor digest and record SHA256, fsync before success,
exclusive new-file creation, bounded record count and size, explicit seal,
and no resume. A stopped-copy inspector verifies the retained prefix and
reports a torn tail without adopting it. Full rows following a failed fsync
may still be visible: inspection does not prove they were durable at the
time of failure. A chain is not authentication; an independent retained
transport pin is optional and its presence is disclosed. Missing metrics
are kept as null, never interpreted as healthy. No clock source or host
sampling, continuous coverage, cadence enforcement, process stop or broker
identity is attested.

This is an isolated prototype, not a replacement for resource_trace or its
canonical report. Next acceptance requires CI on exact head and Windows
filesystem/interruption tests, integration contract for acknowledged sample
publication, external pin custody, bounded process exit and durable output.
No runtime changes, host probes, acquisition, training, orders, or retries.
14.1 / #302 remains DEFERRED.

Synthetic tests:
python -m pytest -q tests/test_cep04_resource_journal.py
