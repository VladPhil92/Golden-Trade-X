# Execution integrity correction — ambiguous broker outcomes

TIMEOUT, CONNECTION, LOCKED and PLACED are classified as unknown, not
automatic retries. The shared retry predicate now permits only REQUOTE,
PRICE_CHANGED, PRICE_OFF and TOO_MANY_REQUESTS. All existing operations
using that predicate stop the current retry loop on ambiguity.
An OPEN execution code without confirmed deal/position identity is unknown.
Returned order/deal IDs are retained for investigation; the existing EA
entry kill switch is latched on an ambiguous or fatal failed open.
The initial market-entry stop guard rejects nonfinite or nonpositive
values and is repeated after broker-distance adjustment and normalization.
Local geometry rejection cannot be mistaken for a stale fatal retcode.

This reduces duplicate-request risk within a single invocation. It does not
provide a persistent broker reconciliation state machine across subsequent
ticks, other EAs or terminals. In particular, position management may still
invoke a close/modify later; partial fills, residual pending orders, account
scope and atomic actual risk reservations need separate integration.
Do not treat the change as production readiness. No permissions changed,
no orders sent by tests, and no local installation or capture updated.
