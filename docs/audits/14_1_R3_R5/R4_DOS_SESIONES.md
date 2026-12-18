# R4 — Continuidad entre dos sesiones prospectivas (plantilla de procedimiento)

Estado: BORRADOR. R4 empírico exige revisión y autorización separadas tras R1–R3 (protocolo §4, §5).

## 0. Precondiciones
1. Calendario de sesiones BTC vigente y verificado el día de cada ensayo (hoy no existe uno vigente en el repo: es un pendiente de Pablo).
2. Dos planes preregistrados y distintos, mismo perfil, calendario y offset; cada uno con pins retenidos antes de su inicio.
3. R0 y R1 vigentes para cada ensayo; autorización escrita de Pablo en #302 para cada uno.
4. Ventanas **sin solapamiento**. No iniciar un segundo escritor para forzar adyacencia; si hay hueco, se registra como hueco.
5. La ventana del 14/12 no puede prolongarse retrospectivamente.

## 1. Ejecución (cada sesión usa su plantilla R2 ya existente)
Misma ruta oficial (`run --max-observations 2 --stop-deadline-utc ... --monitor-journal ...`), transcript y inventario de procesos antes/después
(ver DICTAMEN_POST_ENSAYO_PLANTILLA). Cada sesión produce su propio ZIP y su propio dictamen. No mezclar cadenas.

## 2. Conciliación offline (API existente, sin CLI)
Funciones: `agent_native_mtf_campaign.compare_plan_windows` y `compare_campaign_evidence`. Entradas: bytes y pins de ambos planes, perfil, calendario,
listas `(slot, bytes, sha256)` de artefactos originales y los dos cortes terminales (`clock.json`) retenidos. Plantilla (NO PROBADA):

    # python -I r4_screen.py   (guardar fuera del repo; solo lee archivos de copias)
    from pathlib import Path
    from scripts import agent_native_mtf_campaign as c
    import hashlib
    rd = lambda p: Path(p).read_bytes()
    sha = lambda b: hashlib.sha256(b).hexdigest()
    p1, p2 = rd("<plan1.json>"), rd("<plan2.json>")
    prof, cal = rd("<perfil.json>"), rd("<calendario.json>")
    def entries(d):  # artefactos slot-NNN de la copia detenida
        out = []
        for f in sorted(Path(d).glob("<patron-artefactos>")):
            b = f.read_bytes(); out.append((f.name, b, sha(b)))
        return out
    rep = c.compare_campaign_evidence(p1, "<pin-plan1>", p2, "<pin-plan2>", prof, cal,
                                      entries("<copia-r3-sesion1>"), entries("<copia-r3-sesion2>"),
                                      <corte1_unix>, <corte2_unix>)
    print(rep)

Ejecutar con `python -I` desde una carpeta distinta del checkout con `PYTHONPATH` apuntando al checkout limpio (evita cargar módulos ajenos).
El nombre exacto de la carpeta/patrón de artefactos debe tomarse del inventario real (R3); no adivinar.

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
