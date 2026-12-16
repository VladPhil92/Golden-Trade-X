# CEP-04J — Write-ahead stop journal and Windows stop backend (candidate)

Base dd29575 (#383). Isolated candidate; no collector wiring, no CLI, no
workflow change. #302 / 14.1 stays DEFERRED. Not R2/R3 acceptance.

Closes two gaps named in CEP-04D and the R2 launch contract:

1. **Durable one-shot stop state.** `StopJournal` (scripts/cep04_stop_runner.py)
   is hash-chained, exclusive-create, fsync per record, no resume. The stop
   *intent* is fsynced BEFORE delivery. A crash between intent and delivery
   leaves `delivery_unknown=True` on inspection: the stop is never retried
   and the copy is preserved for review. Duplicate intent/delivery records
   are rejected by `inspect_bytes`.
2. **Native Windows control path.** `WindowsStopBackend`
   (scripts/cep04_windows_stop.py) sends one CTRL_BREAK_EVENT to a process
   group created with CREATE_NEW_PROCESS_GROUP, and observes parent/worker
   exit through handles opened before delivery (no PID-reuse ambiguity).
   It never terminates processes and never touches MT5.

`run()` drives the pure CEP-04D model: any backend error, failed delivery,
early exit, wrong exit code (not 130), unstable inventory, marker mismatch
or the 5 s grace expiring (synthetic design value, not an approved limit)
ends in `DEFERRED`, with no retry.

## Revisión técnica (exact head d9cfb66) — correcciones

- `run()` rechaza un diario de otro plan o ya usado, antes de cualquier entrega; `begin` persiste plan, identidades parent/worker y las dos receipt pins.
- `inspect_bytes` aplica gramática estricta (header, begin, observation*, [intent, delivery, observation*], final), esquema por registro, coherencia terminal y cola siempre INCOMPLETE. Una excepción en `deliver()` se registra como `effect_unknown` y mantiene `delivery_unknown`.
- Backend Windows: el parent se crea dentro del backend con grupo propio; el worker solo se acepta si es hijo directo del parent propio (Toolhelp) y creado después; `WAIT_FAILED` lanza error; handles se cierran en errores; argumentos validados. `deliver()` indica solicitud aceptada, no recepción. El inventario compara hashes de contenido en dos lecturas: no prueba que estén todas las salidas de todos los workers (limitación explícita).
- Presupuesto acumulado de bytes antes de cada append; pruebas con fallo de fsync y escritura corta inyectados. Prueba nativa con readiness del worker y limpieza del árbol sintético en `finally`.
- Nada de esto se ejecutó en Windows; el gate nativo sigue pendiente y fuera de CI.

## Tests

Everywhere (synthetic backend):
`python -m pytest -q tests/test_cep04_stop_runner.py`

Native, Windows only, synthetic child processes only (parent plus worker in
one new process group, each handling SIGBREAK and exiting 130):
`python -m pytest -q tests/test_cep04_stop_runner.py -k native -v`

The native test is NOT in the CI workflow yet: CTRL_BREAK delivery depends
on a console being attached, which hosted runners may not give. Run it on
the owner's PC first; add it to CI only after it proves stable.

## Not covered

Triplet-byte verification, authentication of inputs, a prospective R2 plan
and owner scope, integration with the real collector, durability of the
physical medium, independent review. A new R2 rehearsal still needs
explicit preregistration and authorization.

## Semantic replay of a claimed stop (CEP-04J follow-up)

The journal now records marker and inventory-stability observations. A claimed
STOPPED_REVIEW_REQUIRED is accepted for review only if replay of CEP-04D from
its bound plan, identities and receipt pins reproduces every phase/action and
the final controlled stop. Hash-correct but logically contradictory claims are
rejected; ten regression fixtures cover missing exit observations, inconsistent
marker, exit code, worker state, delivery, clock and duplicate receipts or
terminal observations. Deferred/incomplete copies remain diagnostic only;
this change does not authenticate supplied observations, prove physical
durability or establish independent custody. Earlier candidate stop journals
without these observation fields cannot establish a successful stop under the
new reader. No migration, repair or retry. Native validation remains pending.

## Bounded post-exit evidence reads (CEP-04J follow-up)

Marker reads are capped at 66 bytes and require a lowercase SHA-256 pin;
inventory enumeration stops at the configured file-count budget, and each
regular file read is limited to its configured byte budget. Pre/open/post
metadata and byte length must agree. Reparse entries and nonregular entries
are rejected. These are conservative diagnostics for a trusted exclusive
synthetic directory; they do not establish hostile-path safety, atomic
snapshots, independent custody or complete worker inventory. Three additional
regression tests exercise budgets, metadata changes and nonregular entries.
Native Windows validation remains pending. No collector integration.

## Gate nativo: limpieza y evidencia (revisión de cierre)

- La limpieza de la prueba nativa usa los handles retenidos del backend (`cleanup_synthetic`, solo con `synthetic_cleanup=True`): primero worker, luego parent, espera acotada y error si algo sigue vivo. Ya no hay `taskkill` por PID tras soltar handles. `PROCESS_TERMINATE` solo se pide en ese modo de prueba.
- `deliver()` revalida el linaje del worker (hijo directo del parent propio) con el handle retenido antes de enviar.
- Sin consola, la prueba falla (`DEFERRED`), no se omite.
- Cada caso imprime `CEP04J_NATIVE_EVIDENCE {json}` con SHA git, Python/Windows, resultado, ruta y hash de transporte del diario, y confirmación de limpieza; con `GTX_CEP04J_EVIDENCE_DIR` también lo escribe a un archivo exclusivo. Los omitidos no cuentan como PASS.
- Solo procesos sintéticos; nunca MT5 ni el colector. Sigue sin ejecutarse en Windows.

- Si falla la preparación (readiness) y el worker no se adjuntó, `cleanup_synthetic` lo localiza como hijo directo del parent retenido (creado después de él) y lo termina por su propio handle; la prueba `unattached_worker_cleanup` lo verifica.
- Todo caso nativo registra evidencia aunque falle pronto (sin consola, spawn, readiness): contexto `native_case` con etapa alcanzada y fallo.
- Las pruebas nativas lanzan el intérprete base (`sys._base_executable`): el `python.exe` de un venv es un lanzador que crea el intérprete real como hijo y rompería la verificación de linaje.

## Revalidation of discovered synthetic children

A child discovered through a process snapshot is not trusted solely on its
PID and creation time. After opening its retained handle the cleanup routine
also rechecks the direct parent relationship, and fails closed on mismatch.
No success receipt is returned and no signal or termination is issued to
that ambiguous process. Two injected-handle regression cases cover stale
creation time and changed lineage. This is not a complete process-tree
containment guarantee; native Windows validation remains required. No runtime
or collector use is authorized.

## Metadatos en Windows (medición del 16-dic)

En el PC de Windows 11 / Python 3.12.10, de 300 archivos recién escritos, 50 mostraron `st_ctime_ns` distinto entre `os.lstat(ruta)` y `os.fstat(fd)`; ningún otro campo (dev, ino, tamaño, mtime) difirió. Provocó un DEFERRED intermitente en la prueba nativa de parada. En Windows `_regular_snapshot` ya no compara `st_ctime_ns` (es el tiempo de creación); en otros sistemas sí. Sigue valiendo la limitación documentada: no es una garantía ante escritores concurrentes adversarios.
