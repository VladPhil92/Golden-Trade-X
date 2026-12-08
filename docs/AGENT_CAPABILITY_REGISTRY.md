# GTX 9.1 — Skills & Capability Registry

First step of integrated financial intelligence. This is a metadata-only
catalog and prerequisite planner for the existing research components. It
does not replace the 7D intelligence core, change the active collection,
create independent running agents or execute research modules.

## Components

- config/intelligence/capabilities.json: versioned, curated capability
  descriptions, source modules, maturity, mode, planning prerequisites,
  declared package requirements, required evidence and limitations.
- config/intelligence/permissions.json: explicit planning allowlist.
  Order execution, broker access, journal mutation, model promotion and
  resource acquisition must all remain false.
- scripts/agent_capability_contracts.py: strict bounded JSON validation,
  duplicate rejection, path allowlist and acyclic prerequisite ordering.
- scripts/agent_capability_audit.py: local source existence and SHA-256,
  unregistered/missing module detection, declared package metadata, host
  Python/platform checks, and propagation of missing prerequisites.
- scripts/agent_capability_registry.py: deterministic inventory and
  prerequisite planning, exclusive JSON reports.

At the original 9.1 baseline the initial catalog covered the 49 existing agent_* modules (including
8B.13) and the three new infrastructure modules: 17 capability groups.
Ten offline capabilities may be proposed for metadata planning; the other
seven are operator-only. Capture, official RSS networking, simulated order
state, runtime/journal mutations, host supervision, interfaces and the
registry itself cannot be dispatched by this layer.

## Operator usage

From a trusted repository checkout with Python 3.12:

    python -m scripts.agent_capability_registry --output capability-inventory.json

Produce a metadata-only plan:

    python -m scripts.agent_capability_registry --plan cognition quantitative --output capability-plan.json

Prerequisite order is deterministic. Unknown targets, cycles, invalid
contracts, duplicate module registration, privileged permissions and
operator-only allowlist entries are rejected. Missing or uncatalogued
modules block plans; missing packages/platform support or unready
prerequisites block affected plans. A blocked plan has no executable list
and exits with status 2 after writing its diagnostic report. New filenames
are required; the tool never overwrites existing files.

The catalog is curated, not a static import analysis or SBOM. Declared
package versions are read through installed distribution metadata without
importing target modules. Presence does not establish version compatibility,
binary integrity, broker availability or functional readiness. Dependency
relationships represent planning intent, not the Python import graph or
automatic execution prerequisites. Python 3.12 is the repository-supported
runtime; MT5 capture packages require Windows. Source hashes are fingerprints
of local bytes, not signatures of an approved release. Use a trusted, stable
checkout; no protection against a concurrent privileged filesystem writer.

Every report denies module execution, orders, broker access, journal
mutation, strategy promotion and resource acquisition. No shell, dynamic
imports, callable resolution, network, market data access or order dispatch
exists in this registry. A metadata plan is not a permission token. Editing
a JSON policy cannot grant actual execution authority because there is no
dispatcher. Future invocation requires a separately reviewed, typed adapter
allowlist and evidence gateway; this layer is not a sandbox for Python code.

## Validation and next phase

    python -m pytest tests/test_agent_capability_contracts.py tests/test_agent_capability_registry.py -q

The tests cover the actual repository catalog, deterministic fingerprints,
invalid paths, duplicate IDs/JSON keys, missing packages, cycle detection,
transitive permission denial, external source symlinks and exclusive output.
Synthetic contract tests establish neither profitability nor official OOS.

9.2 Evidence Gateway should bind exact checkpoint, provenance, schema,
event/receipt time, freshness and immutable source hashes to typed input
contracts before any invocation. 9.3 may then add a bounded research
orchestrator using static reviewed adapters. No changes to MQL5, frozen
campaign dependencies, real-trading interlocks or the active PowerShell
collection are necessary.

## Inventory at integrated cut 3934219

The curated catalog contains **77 capabilities / 113 distinct agent modules** (12 offline, 65 operator-only). Static comparison of the exact tree against the registry found no uncatalogued, missing or duplicate agent module paths. This is a structural comparison, not runtime readiness. [Capability index](CAPABILITY_INDEX.md) lists the actual IDs, source files and planning prerequisites. The pending #229 module is not counted. Re-run the registry at each later revision; do not infer approval from metadata. The [current implementation status](GTX_IMPLEMENTATION_STATUS.md) supersedes historical next-phase language above.
