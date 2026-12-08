# GTX 14.3 corrective — research report publication

Scope: corrective finding 04 in #227, complementary to #226, with no changes
to the workflows or reconciliation files under review there.

The registration, decision and signed parity CLIs previously validated a
resolved path but opened the original CLI path with xb. Exclusive creation
already rejected an existing final link, but a change in a parent alias
between validation and publication could redirect the report. Also, direct
final-path writes could expose incomplete bytes if a write failed.

All three now use one bounded helper that resolves the parent once, rejects
existing final paths and links, checks retained inputs, and publishes flushed
complete bytes using an exclusive same-filesystem hard link. Unsupported
filesystems fail closed. No overwrite fallback. Output bytes, models, report
schemas, signature verification and trading permissions are unchanged.
Registration verification reports also receive the existing MAX_OUTPUT bound.

This is not a defense against hostile directory replacement, a guarantee
of power-loss durability, or proof of Windows filesystem compatibility.
Six synthetic test cases cover exclusivity, budget, failure cleanup,
retained inputs and real CLI use of the validated destination.

Acceptance: exact-head CI and independent review, compatible with current
main and #226; no local broker or capture changes. No performance or
profitability claims.


## Complete-write and competing-publisher regression

The shared helper now checks the byte count returned by the temporary
file write before flush, sync or exclusive link publication. A short
write is rejected as an I/O failure; no partial final artifact is
published. Existing complete-write behavior, output bounds, hard-link
exclusivity and no-overwrite policy are unchanged.

Three additional synthetic cases inject a short write, inject a sync
failure, and synchronize two competing publishers immediately before
the exclusive link. The first two must leave no final or temporary
artifact and permit a successful retry. The concurrent case must retain
exactly one complete winner, reject the other and clean both temporary
files. These are regression requirements, not a claim of power-loss
durability, hostile-directory safety or cross-platform test success.
