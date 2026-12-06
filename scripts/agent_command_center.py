"""Generate a local, static, read-only research dashboard. No broker or server."""
from __future__ import annotations

import argparse
import base64
import hashlib
from datetime import datetime, timezone
from html import escape
from pathlib import Path
import sqlite3
import time

try:
    from scripts.agent_memory import Journal
    from scripts.agent_runtime import validate_config
    from scripts.agent_semantic_memory import evidence_report, archived_observations
    from scripts.agent_correlation_intelligence import correlation_report
    from scripts.agent_execution_state import status as lifecycle_status
except ModuleNotFoundError:
    from agent_memory import Journal
    from agent_runtime import validate_config
    from agent_semantic_memory import evidence_report, archived_observations
    from agent_correlation_intelligence import correlation_report
    from agent_execution_state import status as lifecycle_status

MODEL = "LOCAL_RESEARCH_COMMAND_CENTER_V1"
STALE_SECONDS = 1200
MAX_DISPLAY_ROWS = 100


class PinnedHistory:
    """An in-memory, already hash-verified snapshot, never a new DB read."""

    def __init__(self, events):
        self.events = events

    def history(self, checkpoint=None):
        if checkpoint is not None:
            last = self.events[-1]
            if checkpoint != (last["seq"], last["event_hash"]):
                raise ValueError("snapshot checkpoint mismatch")
        return self.events


def build_dashboard(db, now, rehearsal_db=None):
    events = Journal(db).history()
    return dashboard_from_verified_events(events, now, rehearsal_db)


def dashboard_from_verified_events(events, now, rehearsal_db=None):
    """Internal adapter: caller must supply one hash-verified Journal history."""
    if type(now) is not int or now <= 0:
        raise ValueError("invalid dashboard timestamp")
    if type(now) is not int or now <= 0:
        raise ValueError("invalid dashboard timestamp")
    events = Journal(db).history()
    config, last = events[0]["input"], events[-1]
    validate_config(config)
    if last["event_time"] > now:
        raise ValueError("journal checkpoint is in the future")
    pinned = PinnedHistory(events)
    cp = {"seq": last["seq"], "event_hash": last["event_hash"]}
    semantic = evidence_report(pinned)
    correlation = correlation_report(pinned)
    if any(r["journal_checkpoint"] != cp for r in (semantic, correlation)):
        raise ValueError("inconsistent report checkpoint")
    observations, rejected = archived_observations(events)
    latest = {}
    for o in observations:
        key = (o["server"], o["offset"], o["symbol"])
        if key not in latest or (o["as_of"], o["seq"]) > (latest[key]["as_of"], latest[key]["seq"]):
            latest[key] = o
    market = []
    for key, o in sorted(latest.items()):
        age = now-o["as_of"]
        market.append({"server": key[0], "offset": key[1], "symbol": key[2],
                       "event_id": o["event_id"], "as_of": o["as_of"],
                       "age_seconds": age, "stale": age > STALE_SECONDS,
                       "regimes": o["regimes"], "hypothesis": o["hypothesis"]})
    rehearsal = lifecycle_status(rehearsal_db) if rehearsal_db is not None else None
    return {"model": MODEL, "generated_at": now, "agent_id": config["agent_id"],
            "checkpoint": cp, "state": last["output"]["state"],
            "reason": last["output"]["reason"], "last_event_at": last["event_time"],
            "event_count": len(events), "market": market, "rejected_archives": rejected,
            "recent_events": [{"seq": e["seq"], "event_id": e["event_id"],
                               "event_time": e["event_time"], "kind": e["kind"],
                               "state": e["output"]["state"], "reason": e["output"]["reason"],
                               "event_hash": e["event_hash"]}
                              for e in reversed(events[-MAX_DISPLAY_ROWS:])],
            "semantic": {k: semantic[k] for k in ("unique_observations", "accepted_symbol_observations",
                         "duplicates_excluded", "status_counts", "groups")},
            "correlation": correlation["groups"], "rehearsal": rehearsal,
            "live_connection_verified": False, "profitability_verified": False,
            "new_order_authorized": False, "resource_acquisition_authorized": False}


def cell(value):
    return escape("—" if value is None else str(value), quote=True)


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def table(headers, rows):
    if not rows:
        return '<p class="muted">Sin evidencia disponible.</p>'
    head = "".join("<th scope=\"col\">"+cell(x)+"</th>" for x in headers)
    body = "".join("<tr>"+"".join("<td>"+cell(x)+"</td>" for x in row)+"</tr>"
                   for row in rows[:MAX_DISPLAY_ROWS])
    omitted = len(rows)-MAX_DISPLAY_ROWS
    note = '<p class="muted">'+str(omitted)+' filas adicionales no mostradas.</p>' if omitted > 0 else ""
    return '<div class="scroll"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>'+note


STYLE = """
:root{color-scheme:dark;--bg:#101218;--panel:#191d27;--line:#353b49;--text:#eef0f4;
--muted:#b0b8c7;--gold:#e9be65}*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,Segoe UI,sans-serif}
header,main{max-width:1180px;margin:auto;padding:24px}header{border-bottom:1px solid var(--line)}
h1{font-size:1.65rem;margin:0;color:var(--gold)}h2{font-size:1.05rem;margin:0 0 12px}
p{margin:8px 0}.muted{color:var(--muted)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
section,.metric{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px}
section{margin:18px 0}.metric strong{display:block;font-size:1.45rem;overflow-wrap:anywhere}
.metric span{color:var(--muted);font-size:.83rem}.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:.86rem}th,td{text-align:left;padding:9px;border-bottom:1px solid var(--line)}
th{color:var(--muted)}td{overflow-wrap:anywhere}code{overflow-wrap:anywhere;color:var(--muted)}
.notice{border-left:3px solid var(--gold);padding-left:12px}footer{color:var(--muted);font-size:.82rem}
[hidden]{display:none!important}.filter-tools{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:8px 0}
.filter-tools input,.filter-tools button{font:inherit;color:var(--text);background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:6px 9px}
.filter-tools input{max-width:100%}.filter-tools span{color:var(--muted);font-size:.82rem}
@media(max-width:600px){header,main{padding:14px}section{padding:12px}}
"""


def render(report):
    sem = report["semantic"]
    metrics = [("Estado registrado", report["state"]), ("Eventos", report["event_count"]),
               ("Observaciones únicas", sem["unique_observations"]),
               ("Resultados direccionales resueltos", sem["status_counts"].get("RESOLVED", 0))]
    cards = "".join('<div class="metric"><span>'+cell(k)+'</span><strong>'+cell(v)+'</strong></div>'
                    for k, v in metrics)
    market_rows = [[r["symbol"], r["server"], r["offset"], utc(r["as_of"]),
                    r["regimes"].get("M15"), r["regimes"].get("H1"), r["regimes"].get("H4"),
                    r["hypothesis"], "Antigua" if r["stale"] else "Reciente al exportar"]
                   for r in report["market"]]
    groups = [[g["symbol"], g["server"], g["server_offset_seconds"], g["hypothesis"], g["observations"],
               g["resolved_nonflat"], g["hits"],
               None if g["directional_accuracy_descriptive"] is None
               else format(g["directional_accuracy_descriptive"], ".1%")] for g in sem["groups"]]
    pairs = [[g["server"], g["server_offset_seconds"], p["left"], p["right"],
              p["recent"]["common_slots"], p["recent"]["expected_slots"],
              None if p["recent"]["pearson"] is None else format(p["recent"]["pearson"], ".3f"),
              p["status"]] for g in report["correlation"] for p in g["pairs"]]
    lifecycle = report["rehearsal"]
    rehearsal = '<p class="muted">No se ha proporcionado una memoria de ensayo independiente.</p>'
    if lifecycle is not None:
        rows = [[k, v["symbol"], v["status"], v["requested_units"], v["filled_units"]]
                for k, v in sorted(lifecycle["intents"].items())]
        rehearsal = ('<p>Scope: '+cell(lifecycle["scope_id"])+' · Detenido: '+
                     cell(lifecycle["halted"])+' · Reserva nominal simulada (bps): '+
                     cell(lifecycle["usage"]["reserved_bps"])+'</p><p>Checkpoint independiente: '+
                     cell(lifecycle["checkpoint"]["seq"])+' <code>'+
                     cell(lifecycle["checkpoint"]["event_hash"])+'</code></p>'+
                     table(["Solicitud","Instrumento","Estado","Volumen solicitado (unidades)",
                            "Volumen simulado acumulado (unidades)"], rows))
    sections = [
        ("Mercado archivado", '<p class="muted">Última observación válida por fuente, desfase e instrumento. '
         'Antigüedad evaluada al exportar; más de 20 minutos se marca antigua. No es un feed en vivo.</p>'+
         table(["Instrumento","Servidor","Desfase (s)","Observado","M15","H1","H4","Hipótesis","Antigüedad"],
               market_rows)),
        ("Memoria semántica", '<p>Observaciones aceptadas: '+cell(sem["accepted_symbol_observations"])+
         ' · Duplicadas excluidas: '+cell(sem["duplicates_excluded"])+'</p>'+
         table(["Estado","Cantidad"], sorted(sem["status_counts"].items()))+
         '<p class="muted">Exactitud direccional descriptiva, no win rate financiero ni probabilidad calibrada.</p>'+
         table(["Instrumento","Servidor","Desfase (s)","Hipótesis","N","Resueltas","Aciertos","Exactitud"], groups)),
        ("Dependencia entre instrumentos", '<p class="muted">Pearson M15, ventana reciente de 8 horas '
         'anclada al checkpoint. Sin descuentos de riesgo.</p>'+
         table(["Servidor","Desfase (s)","A","B","Comunes","Esperadas","Pearson","Estado"], pairs)),
        ("Historial reciente", '<p class="muted">Últimos '+cell(len(report["recent_events"]))+
         ' de '+cell(report["event_count"])+' eventos verificados. Orden descendente.</p>'+
         table(["Secuencia","Evento","Hora UTC","Tipo","Estado","Motivo","Hash"],
               [[e["seq"], e["event_id"], utc(e["event_time"]), e["kind"], e["state"],
                 e["reason"], e["event_hash"]] for e in report["recent_events"]])),
        ("Archivos rechazados", table(["Evento","Motivo"], [[r["event_id"], r["reason"]]
                                                           for r in report["rejected_archives"]])),
        ("Ensayo de ejecución (separado)", rehearsal),
        ("Resultados financieros", '<p>Rentabilidad, saldo real, patrimonio, margen y órdenes efectivas: '
         'no verificados por este informe. No se sustituyen datos ausentes por cero.</p>')]
    sections_html = "".join("<section><h2>"+cell(name)+"</h2>"+content+"</section>" for name, content in sections)
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
            '<title>Golden Trade X | Intelligence Command Center</title><style>'+STYLE+'</style></head>'
            '<body><header><h1>Golden Trade X</h1><p>Intelligence Command Center · Investigación local</p>'
            '<p class="muted">Exportado: '+cell(utc(report["generated_at"]))+'</p></header><main>'
            '<p class="notice">Instantánea estática. Sin conexión verificada en vivo, sin autorización '
            'de órdenes ni acciones financieras.</p><div class="grid">'+cards+'</div>'
            '<p>Agente: '+cell(report["agent_id"])+' · Motivo: '+cell(report["reason"])+'</p>'
            '<p>Último evento: '+cell(utc(report["last_event_at"]))+' · Checkpoint: '+
            cell(report["checkpoint"]["seq"])+' <code>'+cell(report["checkpoint"]["event_hash"])+'</code></p>'+
            sections_html+'<footer>Informe de investigación · '+MODEL+'</footer></main></body></html>')


# Fixed script; no journal values enter executable code.
FILTER_SCRIPT = """(() => {
  "use strict";
  for (const panel of document.querySelectorAll(".scroll")) {
    const rows = Array.from(panel.querySelectorAll("tbody tr"));
    const tools = document.createElement("div");
    tools.className = "filter-tools";
    const label = document.createElement("label");
    label.textContent = "Filtrar filas visibles: ";
    const input = document.createElement("input");
    input.type = "search";
    input.autocomplete = "off";
    label.append(input);
    const clear = document.createElement("button");
    clear.type = "button";
    clear.textContent = "Limpiar";
    const count = document.createElement("span");
    count.setAttribute("role", "status");
    count.setAttribute("aria-live", "polite");
    const texts = rows.map(row => row.textContent.toLocaleLowerCase("es"));
    function update() {
      const query = input.value.trim().toLocaleLowerCase("es");
      let visible = 0;
      rows.forEach((row, i) => {
        const matched = texts[i].includes(query);
        row.hidden = !matched;
        if (matched) visible += 1;
      });
      count.textContent = visible + " de " + rows.length + " filas exportadas";
    }
    input.addEventListener("input", update);
    clear.addEventListener("click", () => {
      input.value = "";
      update();
      input.focus();
    });
    tools.append(label, clear, count);
    panel.before(tools);
    update();
  }
})();"""
FILTER_HASH = base64.b64encode(hashlib.sha256(FILTER_SCRIPT.encode("utf-8")).digest()).decode("ascii")


def render_interactive(report):
    html = render(report)
    policy = "default-src 'none'; "
    if html.count(policy) < 1 or not html.endswith("</body></html>"):
        raise ValueError("unexpected dashboard template")
    # Only the first occurrence is the policy in the static template head.
    html = html.replace(policy, policy+"script-src 'sha256-"+FILTER_HASH+"'; ", 1)
    note = '<p class="muted">Filtros de filas exportadas; no recalculan indicadores ni consultan SQLite.</p>'
    return html[:-len("</body></html>")]+note+"<script>"+FILTER_SCRIPT+"</script></body></html>"


def export_dashboard(report, *, output=None, output_dir=None, interactive=False):
    if (output is None) == (output_dir is None):
        raise ValueError("choose output or output directory")
    if output_dir is not None:
        output = Path(output_dir)/("command-center-"+str(report["generated_at"])+"-seq-"+
                                   str(report["checkpoint"]["seq"])+".html")
    output = Path(output)
    if output.suffix.lower() != ".html":
        raise ValueError("output must be a new .html file")
    html = render_interactive(report) if interactive else render(report)
    with output.open("x", encoding="utf-8") as handle:
        handle.write(html)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True, type=Path)
    p.add_argument("--rehearsal-db", type=Path)
    out = p.add_mutually_exclusive_group(required=True)
    out.add_argument("--output", type=Path)
    out.add_argument("--output-dir", type=Path)
    p.add_argument("--interactive", action="store_true")
    args = p.parse_args()
    try:
        report = build_dashboard(args.db, int(time.time()), args.rehearsal_db)
        path = export_dashboard(report, output=args.output, output_dir=args.output_dir,
                                interactive=args.interactive)
        print("Local research dashboard exported: "+str(path)+"; no orders authorized.")
    except (ValueError, TypeError, KeyError, OSError, OverflowError, sqlite3.Error) as exc:
        p.exit(2, "GTX dashboard rejected: "+str(exc)+"\n")


if __name__ == "__main__":
    main()
