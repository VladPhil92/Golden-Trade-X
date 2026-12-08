"""Offline module-specific presentation catalog (UI-03 preparation only).

No broker, journal, network, external snapshot, credentials or action interfaces.
Uses the existing immutable local presentation state; never authorizes integration.
"""
from types import MappingProxyType

from dashboard.presentation import Language, ShellState, View, present

# Stable row ID, Spanish label, English label. Values are deliberately unavailable.
_CATALOG = MappingProxyType({
    View.OVERVIEW: ("14.7–14.8", (
        ("balance", "Balance", "Balance"), ("equity", "Patrimonio", "Equity"),
        ("net_pnl", "Resultado neto", "Net P&L"), ("drawdown", "Caída máxima", "Drawdown"))),
    View.ACCOUNTS: ("14.5", (
        ("account", "Cuenta", "Account"), ("server", "Servidor", "Server"),
        ("currency", "Divisa", "Currency"), ("preflight", "Comprobación previa", "Preflight"))),
    View.MARKET: ("14.2–14.3", tuple(
        ("frame_" + frame.lower(), "Tendencia " + frame, "Trend " + frame)
        for frame in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"))),
    View.DECISIONS: ("14.3", (
        ("decision", "Decisión", "Decision"), ("reason", "Motivo", "Reason"),
        ("uncertainty", "Incertidumbre", "Uncertainty"), ("evidence", "Evidencia", "Evidence"))),
    View.OPERATIONS: ("14.5–14.6", (
        ("positions", "Posiciones", "Positions"), ("orders", "Órdenes", "Orders"),
        ("deals", "Ejecuciones", "Deals"), ("reconciliation", "Conciliación", "Reconciliation"))),
    View.RISK: ("14.4", (
        ("guardian", "Guardián", "Guardian"), ("exposure", "Exposición", "Exposure"),
        ("limits", "Límites", "Limits"), ("latch", "Bloqueo persistente", "Persistent latch"))),
    View.PORTFOLIO: ("13 / 14.4 / 14.8", (
        ("allocation", "Asignación", "Allocation"), ("exposure", "Exposición", "Exposure"),
        ("correlation", "Correlación", "Correlation"))),
    View.PERFORMANCE: ("14.8 / 15.4", (
        ("net_pnl", "Resultado neto", "Net P&L"), ("costs", "Costes", "Costs"),
        ("flows", "Flujos", "Cash flows"), ("ledger", "Libro conciliado", "Reconciled ledger"))),
    View.MEMORY: ("14.1–14.2 / D8 / 15.7", (
        ("coverage", "Cobertura", "Coverage"), ("quality", "Calidad", "Quality"),
        ("checkpoint", "Punto de control", "Checkpoint"), ("hash", "Huella", "Hash"))),
    View.LEARNING: ("15.3–15.4", (
        ("model", "Modelo congelado", "Frozen model"), ("evaluation", "Evaluación", "Evaluation"),
        ("split", "Partición", "Split"), ("experiment", "Experimento", "Experiment"))),
    View.SYSTEM: ("14.7 / 15.6", (
        ("heartbeat", "Pulso", "Heartbeat"), ("cpu", "CPU", "CPU"),
        ("ram", "RAM", "RAM"), ("incidents", "Incidentes", "Incidents"))),
    View.ADMINISTRATION: ("15.2 / 15.7", (
        ("policy", "Política", "Policy"), ("operator", "Operador", "Operator"),
        ("authorization", "Autorización", "Authorization"))),
})


def present_module(state: ShellState):
    """Return a fresh local projection with view-specific unavailable fields.

    Dependencies are roadmap identifiers, not proof of their completion.
    Synthetic fixture status does not populate any authoritative module field.
    """
    report = present(state)
    dependency, fields = _CATALOG[state.view]
    es = state.language is Language.ES
    report["module"] = {
        "id": state.view.value,
        "integration_status": "NOT_INTEGRATED",
        "roadmap_dependency": dependency,
        "notice": ("Vista preparatoria · fuentes no integradas" if es
                   else "Preparatory view · sources not integrated"),
        "fields": [
            {"id": row_id, "label": label_es if es else label_en,
             "display": "N/D" if es else "N/A", "status": "NOT_PROVIDED",
             "source_ref": None}
            for row_id, label_es, label_en in fields
        ],
    }
    return report
