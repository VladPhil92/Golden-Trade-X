# R4 — Continuidad entre dos sesiones prospectivas (plantilla de procedimiento)

Estado: BORRADOR. R4 empírico exige revisión y autorización separadas tras R1–R3 (protocolo §4, §5).

## 0. Precondiciones
1. Calendario de sesiones declarado que cubra ambas ventanas, validado con `agent_daily_session_calendar.parse_calendar` el día del ensayo. Si la cobertura termina antes, se extiende y el cambio se declara por escrito antes de crear los planes (ejemplo: declaración del 20-dic-2026 en #302, que extendió la cobertura un día y listó los hashes anterior y nuevo del calendario y del perfil).
2. Dos planes preregistrados y distintos, mismo perfil, calendario y offset; cada uno con pins retenidos antes de su inicio.
3. R0 y R1 vigentes para cada ensayo; autorización escrita de Pablo en #302 para cada uno.
4. Ventanas **sin solapamiento**. No iniciar un segundo escritor para forzar adyacencia; si hay hueco, se registra como hueco.
5. La ventana del 14/12 no puede prolongarse retrospectivamente.

## 1. Ejecución (cada sesión usa su plantilla R2 ya existente)
Misma ruta oficial (`run --max-observations 2 --stop-deadline-utc ... --monitor-journal ...`), transcript y inventario de procesos antes/después
(ver DICTAMEN_POST_ENSAYO_PLANTILLA). Cada sesión produce su propio ZIP y su propio dictamen. No mezclar cadenas.

## 2. Conciliación offline (API existente, sin CLI)
Funciones: `agent_native_mtf_campaign.compare_plan_windows` y `compare_campaign_evidence`. Entradas: bytes y pins de ambos planes, perfil, calendario,
listas de artefactos originales y los dos cortes terminales.

Corrección (20-dic-2026, a partir de la auditoría preliminar externa): la versión anterior de esta plantilla pasaba el **nombre de archivo** como
índice de slot y calculaba el SHA desde los bytes del archivo. La API rechaza lo primero y el pin debe venir del **recibo**. La forma correcta es obtener
las entradas con `agent_native_mtf_runtime.recover`, que devuelve `(slot, bytes, sha256-del-recibo)`. Plantilla, usada con `r4_par6.py` en los pares
w/x e y/z del 20-dic (solo sobre copias detenidas del runtime):

    # python -I r4_screen.py   (guardar fuera del repo; solo lee copias detenidas)
    from pathlib import Path
    import hashlib
    from scripts import agent_native_mtf_campaign as c
    from scripts import agent_native_mtf_runtime as runtime
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

    def window(plan_dir, runtime_copy):
        pl = Path(plan_dir) / "plan.json"; pf = Path(plan_dir) / "profile.json"; ca = Path(plan_dir) / "calendar.json"
        plan = c.parse_plan(pl.read_bytes(), sha(pl), pf.read_bytes(), ca.read_bytes())
        root = runtime.directory(Path(runtime_copy))
        with runtime.locked(root):
            hw = runtime.clock_high_water(root, sha(pl), plan["declared_at_utc"])
            entries, _ = runtime.recover(root, plan, sha(pl), hw)   # [(slot, bytes, sha256 del recibo)]
        end = plan["start_utc"] + plan["slot_count"] * c.CADENCE    # corte DECLARADO por el revisor
        return pl.read_bytes(), sha(pl), pf.read_bytes(), ca.read_bytes(), entries, end

    a = window("<carpeta-plan1>", "<copia-runtime-sesion1>")
    b = window("<carpeta-plan2>", "<copia-runtime-sesion2>")
    rep = c.compare_campaign_evidence(a[0], a[1], b[0], b[1], a[2], a[3], a[4], b[4], a[5], b[5])
    print(rep["status"], rep["windows"])

Ejecutar con `python -I` desde una carpeta distinta del checkout con `PYTHONPATH` apuntando al checkout limpio (evita cargar módulos ajenos).
Antes, correr `inspect-interruption --confirm-stopped-copy` sobre cada copia (R3). Los planes deben tener exactamente 6 slots (360 s): el revisor de CEP-04Q rechaza otros tamaños.

Limitación declarada: con `--max-observations 2` el `clock.json` queda antes del fin de la ventana y el verificador rechaza el par con ese corte
(`terminal campaign cutoffs required in order`). Por eso el corte lo **declara el revisor** como el fin de cada ventana planificada, no se lee del
runtime. Eso vacía parte de la comprobación (cualquier valor mayor o igual al fin de ventana pasa): el resultado prueba adyacencia planificada e integridad,
**no continuidad operativa**. Debe quedar escrito en cada dictamen.

## 3. Qué comprobar
| Punto | Criterio |
|---|---|
| Ventanas | Extremos UTC, hueco exacto en segundos, adyacentes, sin solape |
| Declaraciones | Ambas anteriores al primer inicio; si no, se informa, no se oculta |
| Ledger | Orígenes deduplicados con testigos; orígenes en conflicto en cuarentena; ninguno "rellenado" |
| Huecos | Los del plan y las ausencias de evidencia se mantienen separados |
| Transición | Salida del primer operador observada (transcript + procesos) antes del segundo inicio |

## 4. Resultado permitido
SOLO_REVIEW_READY o DEFERRED/FAILED. Un hueco no explicado o un conflicto no puesto en cuarentena = DEFERRED. No confundir origen compartido con vela nueva.
La salida del API tiene estado `CAMPAIGN_PAIR_REVIEW_REQUIRED`: siempre exige revisión humana.
