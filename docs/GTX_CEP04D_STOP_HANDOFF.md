# CEP-04D — Offline stop-delivery contract

Extends the sole isolated CEP-04C candidate on gtx/cep04c-monitor-adapter.
Base 6b62f49a68ad2db9b4645bdfa9b949293bc63f1a; postmerge gates not all
completed at initial inspection. No second PR or operational activation.

The pure model accepts supplied session-scoped parent and worker
identities and two distinct receipt pins. It issues one advisory stop
request, never retries delivery, requires acknowledgement and consistent
parent/worker exit observations, exit code 130, matching plan marker
and stable retained inventory. Contradictions, excess receipts, timeout
or identity mismatch defer review. Five-second grace is a synthetic
design assumption, not an approved operational limit.

The model does not verify triplet bytes, authenticate inputs, discover
or signal processes, implement Windows Ctrl+C, enforce a deadline,
persist state or release locks. Its output is not R2/R3 acceptance.
A separate native adapter must verify original triplets, bind owned
process handles, persist one-shot state, test delivery and exit with
synthetic Windows processes and handle unconfirmed stop by isolation.
No automatic termination of MT5, retries, acquisition, training or orders.

21 isolated pytest instances passed on locally reproduced source;
compare Git blob hashes with publication. Full CI and native tests remain
pending. #302 / 14.1 remains DEFERRED.
