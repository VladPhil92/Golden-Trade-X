"""Golden Trade X desktop: explicit read-only local research workflows.

Tk is imported only by the GUI entrypoint. No network, broker or process control.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.agent_memory import Journal
    from scripts import agent_intelligence_core as core
    from scripts import agent_system_health as health
    from scripts.agent_financial_reporting import INPUT_NAMES
except ModuleNotFoundError:
    from agent_memory import Journal
    import agent_intelligence_core as core
    import agent_system_health as health
    from agent_financial_reporting import INPUT_NAMES

MAX_ROWS = 100
MAX_QUERY_CHARS = 24000
MAX_FINANCIAL_FILE = 16*1024**2
MAX_FINANCIAL_TOTAL = 64*1024**2


@dataclass(frozen=True)
class Snapshot:
    report: dict
    events: object


def financial_bytes(paths):
    if paths is None:
        return None
    if len(paths) != len(INPUT_NAMES):
        raise ValueError("six original financial files required")
    items, total = [], 0
    for path in paths:
        with Path(path).open("rb") as f:
            raw = f.read(MAX_FINANCIAL_FILE+1)
        total += len(raw)
        if not 0 < len(raw) <= MAX_FINANCIAL_FILE or total > MAX_FINANCIAL_TOTAL:
            raise ValueError("desktop financial input budget exceeded")
        items.append(raw)
    return tuple(items)


def load_snapshot(db, bundle=None, paths=None):
    """Run only on a worker; share the same verified events with explanations."""
    db = Path(db)
    if not db.is_file():
        raise ValueError("select an existing research journal")
    host = health.probe(db)
    try:
        events = Journal(db).history()
    except core.ERRORS:
        events = None
    now = int(time.time())
    result = core.assemble(events, now, host=host, bundle=bundle,
                           financial_inputs=financial_bytes(paths))
    core.deny_authority(result)
    return Snapshot(result, events)


def ask(snapshot, question, event_id=None, symbol=None):
    result = core.answer(snapshot.report, question, events=snapshot.events,
                         event_id=event_id, symbol=symbol)
    core.deny_authority(result)
    if result["research_checkpoint"] != snapshot.report["research_checkpoint"]:
        raise ValueError("query checkpoint mismatch")
    return result


def export(snapshot, destination, query=None):
    destination = Path(destination)
    if destination.suffix.lower() != ".json":
        raise ValueError("new JSON report required")
    result = dict(snapshot.report)
    core.deny_authority(result)
    if query is not None:
        core.deny_authority(query)
        if query["research_checkpoint"] != result["research_checkpoint"]:
            raise ValueError("query checkpoint mismatch")
        result["query"] = query
    # Validate serializability before creating an exclusive output.
    raw = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    with destination.open("x", encoding="utf-8") as f:
        f.write(raw+"\n")


def show(value):
    return "No disponible" if value is None else str(value)


def percent(value):
    return "No disponible" if value is None else format(value, ".2%")


def number(value):
    return "No disponible" if value is None else format(value, ".4f")


def lines_limited(rows, formatter):
    result = [formatter(row) for row in rows[:MAX_ROWS]]
    if len(rows) > MAX_ROWS:
        result.append(f"... {len(rows)-MAX_ROWS} registros adicionales en la exportación.")
    return "\n".join(result) if result else "Sin evidencia disponible."


def section_text(report):
    """Pure presentation, preserving unknowns and separate evidence scopes."""
    cp = report["research_checkpoint"]
    m = report["market_memory"]["report"]
    p = report["performance"]["report"]
    f = report["finance"]["report"]
    op = report["operations"]
    journal = op["health"]["journal"]
    host = op["health"]["host"]
    memory, disk = host["memory"], host["journal_volume"]
    overview = [
        "GOLDEN TRADE X | GTX-FIO",
        "Estado de diagnóstico: "+report["status"],
        "Instante del informe (UTC epoch): "+show(report["observed_at_utc"]),
        "Checkpoint: "+(show(cp["seq"])+" / "+cp["event_hash"] if cp else "No verificado"),
        "Consistencia entre motores: "+("Verificada" if report["research_snapshot_consistent"] else "No verificada"),
        "Eventos en memoria: "+show(journal["event_count"]),
        "Conexión en vivo: NO VERIFICADA",
        "Saldo / P&L real: NO DISPONIBLE",
        "Autorización de órdenes: NO",
        "", "Alertas:", *report["review_flags"]]
    market = ("Estado: "+report["market_memory"]["status"]+"\n\n")
    if m is not None:
        market += lines_limited(m["market"], lambda r: (
            f'{r["symbol"]} | {r["server"]} | UTC offset {r["offset"]}\n'
            f'  M15 {r["regimes"].get("M15")} | H1 {r["regimes"].get("H1")} | H4 {r["regimes"].get("H4")}\n'
            f'  {r["hypothesis"]} | antigüedad al consultar: {r["age_seconds"]} s | '
            f'{"Antigua" if r["stale"] else "Reciente al consultar"}\n  Evento: {r["event_id"]}\n'))
    memory_text = "Estado: "+report["market_memory"]["status"]+"\n"
    if m is not None:
        sem = m["semantic"]
        memory_text += (f'\nObservaciones únicas: {sem["unique_observations"]}\n'
                        f'Duplicados excluidos: {sem["duplicates_excluded"]}\n'
                        f'Archivos rechazados: {len(m["rejected_archives"])}\n'
                        '\nResultados semánticos:\n'+lines_limited(list(sem["status_counts"].items()),
                                                                   lambda x: f"{x[0]}: {x[1]}")
                        +'\n\nEventos recientes:\n'+lines_limited(
                            m["recent_events"], lambda e: f'{e["seq"]} | {e["event_id"]} | {e["reason"]}'))
    perf = "Estado: "+report["performance"]["status"]+"\nLa exactitud direccional no equivale a rentabilidad.\n"
    if p is not None:
        def perf_row(g):
            a = g["overall"]
            return (f'{g["symbol"]} | {g["server"]} | UTC offset {g["offset"]}\n'
                    f'  Resueltas: {a["resolved_nonflat"]} | aciertos: {a["hits"]} | errores: {a["misses"]}\n'
                    f'  Exactitud: {percent(a["accuracy"])} | balanceada: {percent(a["balanced_accuracy"])}\n'
                    f'  Umbral descriptivo: {"Cumple" if a["meets_descriptive_sample_floor"] else "Insuficiente"}\n')
        perf += "\n"+lines_limited(p["directional"]["segments"], perf_row)
        perf += "\n\nEstrategias comparadas (ventanas propias):\n"+lines_limited(
            [dict(x, symbol=g["symbol"]) for g in p["strategy_comparison"]["segments"] for x in g["strategies"]],
            lambda x: f'{x["symbol"]} | {x["strategy"]}: {x["resolved_nonflat"]} resueltas, '
                      f'exactitud {percent(x["directional_accuracy_descriptive"])}')
    finance = ("Estado: "+report["finance"]["status"]+
               "\nSimulación independiente de la memoria. No es P&L real.\n")
    if f is not None:
        a, s = f["admitted_closed_results"], f["sampled_liquidation"]
        c = a["closed_metrics"]
        finance += ("\nAdmitidas: "+show(a["admitted"])+" | Cerradas: "+show(a["closed"])
                    +" | No resueltas: "+show(a["unresolved_admitted"])
                    +"\nExpectativa neta (R): "+number(c["mean_net_r"])
                    +"\nProfit factor: "+number(c["profit_factor_r"])
                    +"\nWin rate: "+percent(c["win_rate"])
                    +"\nDrawdown cerrado (bps): "+number(a["max_closed_drawdown_bps"])
                    +"\nDrawdown observado (bps): "+number(s["max_observed_drawdown_bps"])
                    +"\nÍndice final de referencia: "+number(a["final_reference_balance_index"])
                    +"\nMuestras desconocidas: "+show(s["unknown_samples"])
                    +"\nRiesgo aún reservado (bps): "+show(a["remaining_reserved_bps"]))
    diag = ("Estado: "+op["status"]+"\nCPU (%): "+show(host["cpu_used_percent"])
            +"\nRAM (%): "+show(memory["used_percent"] if memory else None)
            +"\nDisco libre (bytes): "+show(disk["available_bytes"] if disk else None)
            +"\nMemoria: "+journal["verification"]+"\nRespaldo: "+op["backup"]["status"]
            +"\n\n"+lines_limited(op["operator_guidance"], lambda g: g["flag"]+" | "+g["message"]))
    inc = op["incidents"]
    if inc is not None and inc["schedule"] is not None:
        sc = inc["schedule"]
        diag += ("\n\nSesión: "+sc["state"]+" | Intervalos finalizados: "+show(sc["finalized_slots"])
                 +"/"+show(sc["scheduled_slots"])+" | Vencidos sin resultado: "+show(sc["expired_without_outcome"]))
        diag += "\n"+lines_limited(inc["incidents"], lambda r: f'{r["slot"]} | {r["classification"]}')
    return {"Resumen": "\n".join(overview), "Mercado": market, "Memoria": memory_text,
            "Rendimiento": perf, "Finanzas": finance, "Diagnóstico": diag}


def query_text(result):
    raw = json.dumps(result.get("evidence"), ensure_ascii=False, indent=2, allow_nan=False)
    if len(raw) > MAX_QUERY_CHARS:
        raw = raw[:MAX_QUERY_CHARS]+"\n... evidencia adicional disponible al exportar."
    return result["answer"]+"\n\n"+result["status"]+"\n\n"+raw


def launch(root, tk, ttk, filedialog, messagebox):
    """Create native widgets; only the main Tk thread touches the GUI."""
    root.title("Golden Trade X | GTX-FIO — Investigación")
    root.geometry("1040x720")
    root.minsize(760, 520)
    root.configure(bg="#101218")
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure("TFrame", background="#101218")
    style.configure("TLabel", background="#101218", foreground="#eef0f4")
    style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"), foreground="#e9be65")
    style.configure("TButton", padding=6)
    style.configure("TNotebook", background="#101218")
    style.configure("TNotebook.Tab", padding=(11, 8))
    header = ttk.Frame(root, padding=12)
    header.pack(fill="x")
    ttk.Label(header, text="GOLDEN TRADE X  /  GTX-FIO", style="Title.TLabel").pack(anchor="w")
    ttk.Label(header, text="Investigación local · Solo lectura · Sin autorización financiera").pack(anchor="w")
    toolbar = ttk.Frame(root, padding=(12, 0, 12, 8))
    toolbar.pack(fill="x")
    source_label = tk.StringVar(value="Selecciona una memoria SQLite existente.")
    status = tk.StringVar(value="Sin instantánea cargada.")
    ttk.Label(root, textvariable=source_label, wraplength=900).pack(fill="x", padx=12)
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=12, pady=8)
    widgets = {}
    names = ("Resumen", "Mercado", "Memoria", "Rendimiento", "Finanzas", "Diagnóstico", "GTX-FIO")
    for name in names:
        frame = ttk.Frame(tabs, padding=8)
        tabs.add(frame, text=name)
        widgets[name] = frame
    texts = {}
    for name, frame in widgets.items():
        area = ttk.Frame(frame)
        area.pack(side="bottom", fill="both", expand=True)
        scroll = ttk.Scrollbar(area)
        scroll.pack(side="right", fill="y")
        text = tk.Text(area, wrap="word", bg="#191d27", fg="#eef0f4", insertbackground="#e9be65",
                       font=("Segoe UI", 11), padx=12, pady=12, borderwidth=0,
                       yscrollcommand=scroll.set, state="disabled")
        text.pack(side="left", fill="both", expand=True)
        scroll.configure(command=text.yview)
        texts[name] = text

    def put(name, value):
        text = texts[name]
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("1.0", value)
        text.configure(state="disabled")

    qbar = ttk.Frame(widgets["GTX-FIO"], padding=(0, 0, 0, 8))
    qbar.pack(side="top", fill="x")
    question = ttk.Entry(qbar)
    event_id = ttk.Entry(qbar, width=24)
    symbol = ttk.Entry(qbar, width=14)
    ttk.Label(qbar, text="Consulta").grid(row=0, column=0, sticky="w")
    question.grid(row=0, column=1, columnspan=3, sticky="ew", padx=4)
    ttk.Label(qbar, text="Evento (opcional)").grid(row=1, column=0, sticky="w")
    event_id.grid(row=1, column=1, sticky="ew", padx=4)
    ttk.Label(qbar, text="Símbolo").grid(row=1, column=2)
    symbol.grid(row=1, column=3, sticky="ew", padx=4)
    qbar.columnconfigure(1, weight=1)
    question.insert(0, "integracion")
    ttk.Label(root, textvariable=status, wraplength=900).pack(fill="x", padx=12, pady=(0, 8))

    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gtx-readonly")
    state = {"db": None, "bundle": None, "paths": None, "snapshot": None, "query": None, "busy": False}
    controls = []
    report_controls = []

    def toggle(busy):
        state["busy"] = busy
        for control in controls:
            control.configure(state="disabled" if busy else "normal")
        for control in report_controls:
            control.configure(state="normal" if not busy and state["snapshot"] is not None else "disabled")

    def invalidate():
        state["snapshot"] = state["query"] = None
        for name in names:
            put(name, "Actualiza explícitamente para consultar la evidencia seleccionada.")
        toggle(False)
        source_label.set("Memoria: "+show(state["db"])+" | Respaldo: "+
                         ("seleccionado" if state["bundle"] else "no seleccionado")+
                         " | Simulación: "+("6 archivos" if state["paths"] else "no seleccionada"))
        status.set("Sin instantánea para esta selección.")

    def submit(work, done):
        if state["busy"]:
            return
        toggle(True)
        status.set("Procesando diagnóstico local. No se modifica la memoria.")
        future = pool.submit(work)

        def poll():
            if not future.done():
                root.after(100, poll)
                return
            try:
                done(future.result())
            except Exception as exc:
                status.set("Consulta rechazada: "+type(exc).__name__+". Revisa los archivos seleccionados.")
            finally:
                toggle(False)
        root.after(100, poll)

    def select_db():
        path = filedialog.askopenfilename(title="Memoria de investigación", filetypes=[
            ("SQLite", "*.sqlite *.db"), ("Todos los archivos", "*")])
        if path:
            state["db"] = Path(path)
            invalidate()

    def select_backup():
        path = filedialog.askdirectory(title="Directorio de respaldo verificado")
        if path:
            state["bundle"] = Path(path)
            invalidate()

    def select_finance():
        paths = []
        for name in INPUT_NAMES:
            path = filedialog.askopenfilename(title="Archivo original de simulación: "+name)
            if not path:
                return
            paths.append(Path(path))
        state["paths"] = tuple(paths)
        invalidate()

    def clear_optional():
        state["bundle"] = state["paths"] = None
        invalidate()

    def refresh():
        if state["db"] is None:
            messagebox.showinfo("GTX-FIO", "Selecciona primero una memoria SQLite existente.")
            return
        db, bundle, paths = state["db"], state["bundle"], state["paths"]
        invalidate()

        def done(s):
            sections = section_text(s.report)
            for name, text in sections.items():
                put(name, text)
            put("GTX-FIO", "Consultas: integracion, operaciones, rendimiento, simulacion financiera.\n"
                "También puedes consultar mercado, memoria o hipótesis con evento y símbolo explícitos.")
            state["snapshot"] = s
            status.set("Instantánea consultada: "+s.report["status"]+". No representa datos en vivo.")
        submit(lambda: load_snapshot(db, bundle, paths), done)

    def query():
        snap = state["snapshot"]
        if snap is None:
            return
        q, e, s = question.get(), event_id.get().strip() or None, symbol.get().strip() or None
        state["query"] = None

        def done(result):
            put("GTX-FIO", query_text(result))
            state["query"] = result
            status.set("Consulta de la instantánea fijada. No se ejecutan órdenes.")
        submit(lambda: ask(snap, q, e, s), done)

    def save():
        snap, result = state["snapshot"], state["query"]
        if snap is None:
            return
        path = filedialog.asksaveasfilename(title="Exportar informe nuevo", defaultextension=".json",
                                            filetypes=[("JSON", "*.json")])
        if path:
            submit(lambda: export(snap, path, result),
                   lambda _: status.set("Informe JSON exportado. La memoria original no cambió."))

    for label, command, report_only in (
            ("Abrir memoria", select_db, False), ("Respaldo", select_backup, False),
            ("Simulación (6 archivos)", select_finance, False), ("Limpiar opcionales", clear_optional, False),
            ("Actualizar", refresh, False), ("Exportar JSON", save, True)):
        b = ttk.Button(toolbar, text=label, command=command)
        b.pack(side="left", padx=(0, 5))
        (report_controls if report_only else controls).append(b)
    query_button = ttk.Button(qbar, text="Consultar", command=query)
    query_button.grid(row=0, column=4, rowspan=2, padx=4)
    controls.extend((question, event_id, symbol))
    report_controls.append(query_button)

    def close():
        if state["busy"]:
            messagebox.showinfo("GTX-FIO", "Hay una lectura en curso. Cierra después de que finalice.")
            return
        pool.shutdown(wait=False)
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", close)
    toggle(False)
    put("Resumen", "Abre una memoria de investigación y selecciona Actualizar.\n"
        "No se establece conexión con MetaTrader ni se inicia la recopilación.")
    return close


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", action="store_true", help="construct and close native GUI without reading data")
    args = parser.parse_args()
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError:
        parser.exit(2, "Tkinter is unavailable. Install the optional Tcl/Tk support for your Python.\n")
    try:
        root = tk.Tk()
        close = launch(root, tk, ttk, filedialog, messagebox)
        if args.smoke:
            root.update_idletasks()
            close()
            print("GTX desktop native widget smoke passed")
        else:
            root.mainloop()
    except tk.TclError:
        print("GTX desktop requires a working graphical display and Tcl/Tk.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
