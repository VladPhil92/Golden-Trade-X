# GTX 14.3 corrective — signed campaign scale evidence retention

Audit A2/A3 follow-up. The synthetic scale workflow previously retained
timings and resource observations in job logs only. The opt-in wrapper now
also requests pytest JUnit XML and retains a small, run-attempt-specific
evidence directory, separate from the scratch tree. It records the original
resource profile, including checkout SHA, run ID, attempt and child exit code,
plus SHA-256 and exact byte length of the retained JUnit XML. Only the two
explicit evidence files are uploaded, not journals, keys, fixtures, terminal
files or arbitrary scratch contents. JUnit is bounded at 1 MiB and the profile
record at 32 KiB. Artifacts have a 30-day retention setting; download and
preserve them with the corresponding job log before expiry.

Existing directories are rejected; missing/oversized/nonordinary XML is
recorded as incomplete evidence. A successful child with incomplete evidence
fails the wrapper; a failing child is never promoted to success. I/O failures
also fail the wrapper. Upload runs after a completed scale step (including
failure), not after cancellation; abrupt cancellation or timeout can prevent
publication. The artifact is diagnostic evidence, not an acceptance signature,
a broker record or proof of profitability. It does not guarantee JUnit semantic
validity independently of pytest. Resource observation remains sampled and
Linux-specific. No changed selection of four/100 origins, time budget,
production logic, workflow permission or trading authority.

Eight lightweight regression cases exercise byte binding, exclusive retention,
missing/empty/oversized/link XML, child failure and missing-evidence rejection.
Full 100-origin execution, exact-head checks and independent review remain
required. No local capture or administrative change.
