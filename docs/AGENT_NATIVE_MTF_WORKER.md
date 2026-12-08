# GTX 14.1 — Isolated native multiframe connector

The explicit operator can supply a collector bound to a dedicated terminal64.exe
to the existing foreground runtime. No default change, automatic invocation,
CLI for campaigns, trading or credential entry. Each sweep uses a fixed Python
module command, no shell, request via bounded stdin (server/login identity pins
are not command-line arguments), private temporary staging and discarded child
stdout/stderr. The child initializes only the explicitly specified terminal
with a 10-second IPC initialization request, verifies DEMO and Python trading
disabled through the native adapter, reads closed bars and shuts down its
Python MT5 connection before publishing its receipt. MT5 initialize may start
the selected terminal; the parent does not kill the terminal itself.

The parent uses subprocess.run with at most 40 seconds and the remaining slot
budget minus one second. Timeout kills and waits for the direct Python child
under normal OS semantics; process creation, terminal lifetime, filesystem
stalls and OS cleanup are not hard bounded. No process-tree or external MT5
termination claim. Worker rejection, timeout, invalid evidence, changed
offset or deadline violation never publishes the staged artifact. The parent
replays the independent verifier and publishes exclusive original bytes only
after success. A runtime attempt marker remains on uncertain failure, stopping
subsequent acquisition; no automatic retry or fabricated evidence.

Tests use fake MT5 and simulated subprocess outcomes, not real Windows IPC.
The existing in-process runtime remains compatible; isolated operation is
explicit, and the old M15 collector is unchanged. No global cross-directory
lock, independently attested clock, source authentication, real-terminal test,
training or orders. Before a PC campaign, require real Windows timeout and
resource measurements, dedicated terminal coordination, recovery instructions
and a reviewed operator entry point.


## Parent clock-reference and publication boundary regression

The parent binds the independently verified capture's clock reference to the
operator's requested symbol; internal agreement alone is insufficient.
Immediately before exclusive publication, it also rejects a regressed host
clock or an expired slot deadline. Three additional synthetic test instances
exercise a valid but wrong clock reference, rollback and deadline expiration;
none may publish the staged artifact. These checks are not a hard filesystem
publication deadline or independent clock attestation. Fresh exact-head CI
and independent review remain required.

## Foreground campaign integration regressions

Two synthetic end-to-end scheduler/collector cases exercise a complete
three-slot foreground campaign and a timeout in its second slot. The
latter must stop the campaign, preserve the first triplet byte-for-byte,
leave the ambiguous attempt and refuse another launch even on explicit
restart. These use fake MT5 and a simulated subprocess boundary; they
are not real Windows IPC measurements. The generic spawned diagnostic
in #281 is not the operational connector: the fixed-module subprocess
path here owns staging and parent publication and is the proposed
single production candidate, subject to review. No new authority.
