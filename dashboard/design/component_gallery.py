"""Generate a disconnected, static UI component gallery from provisional brand tokens.

Stdout only; no native toolkit, broker, credentials, network or trading interface.
"""
import argparse
import json
import re
from html import escape
from pathlib import Path

from dashboard.presentation import Evidence, Language, ShellState, Theme, View, present

TOKENS = Path(__file__).with_name("tokens.json")
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
_ROLES = ("background", "panel", "border", "accent", "text", "muted",
          "positive", "negative", "warning", "info", "focus")
_LABELS = {
    Language.ES: {
        "title": "GTX · Biblioteca de componentes", "nav": "Navegación ilustrativa",
        "metrics": "Indicadores financieros", "balance": "Balance", "equity": "Patrimonio",
        "net_pnl": "Resultado neto", "drawdown": "Caída máxima",
        "table": "Temporalidades", "frame": "Marco", "trend": "Tendencia",
        "chart": "Serie sintética sin unidad", "empty_chart": "Gráfico sin evidencia",
        "risk": "Riesgo y permisos", "denied": "No autorizado",
        "demo": "Órdenes demo", "real": "Órdenes reales", "connection": "Conexión desconocida",
        "sample": "Ejemplo no financiero", "source": "Preparación offline · no integrada",
    },
    Language.EN: {
        "title": "GTX · Component library", "nav": "Illustrative navigation",
        "metrics": "Financial indicators", "balance": "Balance", "equity": "Equity",
        "net_pnl": "Net P&L", "drawdown": "Drawdown",
        "table": "Timeframes", "frame": "Frame", "trend": "Trend",
        "chart": "Synthetic unitless series", "empty_chart": "Chart without evidence",
        "risk": "Risk and permissions", "denied": "Not authorized",
        "demo": "Demo orders", "real": "Real orders", "connection": "Unknown connection",
        "sample": "Non-financial example", "source": "Offline preparation · not integrated",
    },
}


def _theme_css(theme):
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    if tokens["schema_version"] != 1 or tokens["status"] != "PROVISIONAL_NOT_APPROVED":
        raise ValueError("Unsupported provisional token version")
    colors = tokens["themes"][theme.value]
    if set(colors) != set(_ROLES) or any(not _COLOR.fullmatch(colors[k]) for k in _ROLES):
        raise ValueError("Invalid theme colors")
    return ";".join("--" + k + ":" + colors[k] for k in _ROLES)


def render_gallery(state: ShellState):
    p = present(state)
    labels = _LABELS[state.language]
    e = escape
    def label(key):
        return e(labels[key])
    metrics = "".join(
        f'<div class="metric"><span>{label(key)}</span><strong>{e(value)}</strong></div>'
        for key, value in p["financial_display"].items()
    )
    nav = "".join(
        f'<li class="selected" aria-current="page">{e(row["label"])}</li>'
        if row["selected"] else f'<li>{e(row["label"])}</li>'
        for row in p["navigation"]
    )
    missing = p["financial_display"]["balance"]
    frames = "".join(
        f'<tr><th scope="row">{frame}</th><td>{e(missing)}</td></tr>'
        for frame in ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    )
    if state.evidence is Evidence.FIXTURE:
        chart = (
            f'<svg viewBox="0 0 320 100" role="img" aria-label="{label("chart")}">'
            '<path d="M10 20H310 M10 50H310 M10 80H310" class="grid"/>'
            '<polyline points="10,80 60,70 110,77 160,46 210,53 260,30 310,20" class="series"/>'
            f'</svg><p>{label("sample")} · {e(p["illustrative_values"]["zero"])} / '
            f'{e(p["illustrative_values"]["sample"])}</p>'
        )
    else:
        chart = f'<p class="empty">{label("empty_chart")}</p>'
    css = _theme_css(state.theme)
    return f"""<!doctype html>
<html lang="{p["language"]}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{label("title")}</title><style>
:root{{{css}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--background);color:var(--text);font:14px/1.5 Lato,Arial,sans-serif}}
header,main{{max-width:1200px;margin:auto;padding:24px}}
h1{{font:32px/1.25 'Noto Serif Display',Georgia,serif;margin:0 0 12px}}
h2{{font-size:20px;margin:0 0 16px}}
.layout{{display:grid;grid-template-columns:220px minmax(0,1fr);gap:16px}}
.content{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}
section,nav{{background:var(--panel);border:1px solid var(--border);border-radius:6px;padding:16px}}
.wide{{grid-column:1/-1}} .metrics{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.metric{{border:1px solid var(--border);padding:12px;border-radius:6px;min-width:0}}
.metric strong{{display:block;font:20px/1.5 'DejaVu Sans Mono',Consolas,monospace}}
.metric span,p{{color:var(--muted)}} .status{{color:var(--warning)}}
ul{{list-style:none;padding:0;margin:0}} li{{padding:8px;border-left:2px solid transparent}}
.selected{{border-color:var(--accent);color:var(--accent);font-weight:bold}}
table{{width:100%;border-collapse:collapse;text-align:left}}
th,td{{padding:8px;border-bottom:1px solid var(--border);text-align:left}}
svg{{width:100%;height:auto}} .grid{{stroke:var(--border);stroke-width:.75;fill:none}}
.series{{stroke:var(--accent);stroke-width:2;fill:none}}
.empty{{padding:24px;border:1px dashed var(--border)}}
@media(max-width:800px){{.layout,.content{{grid-template-columns:1fr}}.metrics{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
</style></head><body>
<header><h1>{label("title")}</h1><p>{label("source")}</p>
<p class="status">{e(p["status_label"])} · {label("connection")}</p></header>
<main class="layout">
<nav aria-label="{label("nav")}"><ul>{nav}</ul></nav>
<div class="content">
<section class="wide" aria-label="{label("metrics")}"><h2>{label("metrics")}</h2>
<div class="metrics">{metrics}</div></section>
<section aria-label="{label("table")}"><h2>{label("table")}</h2>
<table><thead><tr><th scope="col">{label("frame")}</th><th scope="col">{label("trend")}</th></tr></thead>
<tbody>{frames}</tbody></table></section>
<section aria-label="{label("chart")}"><h2>{label("chart")}</h2>{chart}</section>
<section class="wide" aria-label="{label("risk")}"><h2>{label("risk")}</h2>
<p class="status">{label("demo")}: {label("denied")} · {label("real")}: {label("denied")}</p>
<p>{e(p["mode_label"])}</p></section></div></main></body></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theme", choices=[x.value for x in Theme], default=Theme.DARK.value)
    parser.add_argument("--language", choices=[x.value for x in Language], default=Language.ES.value)
    parser.add_argument("--view", choices=[x.value for x in View], default=View.OVERVIEW.value)
    parser.add_argument("--evidence", choices=[x.value for x in Evidence], default=Evidence.EMPTY.value)
    args = parser.parse_args(argv)
    print(render_gallery(ShellState(view=View(args.view), language=Language(args.language),
                                    theme=Theme(args.theme), evidence=Evidence(args.evidence))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
