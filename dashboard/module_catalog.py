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


# Local explanatory copy only. The existing catalog and navigation remain
# authoritative for the view IDs; this mapping never describes live state.
_GUIDANCE = MappingProxyType({
    View.OVERVIEW: (
        "Comprende el estado general del sistema y sus resultados conciliados.",
        "Understand overall system status and reconciled results.",
        "Un balance o rendimiento no disponible no equivale a cero.",
        "An unavailable balance or return is not zero."),
    View.ACCOUNTS: (
        "Consulta la identidad verificada de la cuenta y del bróker.",
        "Review verified account and broker identity.",
        "Esta preparación no detecta MT5 ni solicita credenciales.",
        "This preparation does not detect MT5 or request credentials."),
    View.MARKET: (
        "Compara las siete temporalidades y, cuando se integre, el contexto económico.",
        "Compare seven timeframes and, once integrated, economic context.",
        "Los datos sintéticos no son cotizaciones ni señales de mercado.",
        "Synthetic data is not a market quote or signal."),
    View.DECISIONS: (
        "Examina los motivos, la incertidumbre y la evidencia de cada decisión.",
        "Examine decision rationale, uncertainty and evidence.",
        "Una hipótesis o abstención no es una orden ni un permiso de ejecución.",
        "A hypothesis or abstention is not an order or execution permission."),
    View.OPERATIONS: (
        "Distingue posiciones, órdenes y ejecuciones confirmadas.",
        "Distinguish confirmed positions, orders and fills.",
        "Un resultado desconocido no confirma que una orden haya fallado.",
        "An unknown result does not confirm an order failed."),
    View.RISK: (
        "Consulta exposición, límites y bloqueos del guardián independiente.",
        "Review exposure, limits and independent guardian locks.",
        "La interfaz no puede modificar límites ni levantar bloqueos.",
        "The interface cannot modify limits or clear locks."),
    View.PORTFOLIO: (
        "Examina la exposición agregada y la dependencia entre activos.",
        "Review aggregate exposure and dependence between assets.",
        "La correlación no garantiza protección ni diversificación.",
        "Correlation does not guarantee protection or diversification."),
    View.PERFORMANCE: (
        "Consulta resultados netos, costes y flujos conciliados.",
        "Review reconciled net results, costs and cash flows.",
        "Un resultado de simulación no representa rendimiento de una cuenta.",
        "A simulation result is not account performance."),
    View.MEMORY: (
        "Consulta cobertura, calidad y procedencia de la evidencia.",
        "Review evidence coverage, quality and provenance.",
        "Una huella digital no demuestra por sí sola la autenticidad del origen.",
        "A digest alone does not establish source authenticity."),
    View.LEARNING: (
        "Consulta experimentos, particiones y modelos evaluados.",
        "Review experiments, splits and evaluated models.",
        "Evaluar un modelo no autoriza su promoción ni su uso operativo.",
        "Evaluating a model does not authorize promotion or operational use."),
    View.SYSTEM: (
        "Consulta recursos, incidentes y continuidad del sistema.",
        "Review system resources, incidents and continuity.",
        "Sin evidencia actual, la salud del sistema es desconocida.",
        "Without current evidence, system health is unknown."),
    View.ADMINISTRATION: (
        "Comprende las preferencias y el alcance de las autorizaciones.",
        "Understand preferences and the scope of authorizations.",
        "Cerrar una ventana no equivale a detener el motor.",
        "Closing a window is not equivalent to stopping the engine."),
})


def present_operator_guidance(state: ShellState):
    """Return bilingual, disconnected help copy for the current local view.

    This function does not modify the existing presentation contract. It does
    not load evidence, infer availability, recommend trades, expose commands or
    execute any action. Even the built-in fixture leaves all guidance offline.
    """
    module = present_module(state)["module"]
    es = state.language is Language.ES
    copy = _GUIDANCE[state.view]
    return {
        "schema_version": 1,
        "view": module["id"],
        "language": state.language.value,
        "scope": "OFFLINE_GUIDANCE_ONLY",
        "integration_status": module["integration_status"],
        "roadmap_dependency": module["roadmap_dependency"],
        "purpose": copy[0 if es else 1],
        "limitation": copy[2 if es else 3],
        "notice": ("Ayuda preparatoria; no describe el estado actual de GTX."
                   if es else "Preparatory help; not the current state of GTX."),
        "connection": "UNKNOWN",
        "new_order_authorized": False,
        "risk_changes_authorized": False,
        "model_promotion_authorized": False,
    }
