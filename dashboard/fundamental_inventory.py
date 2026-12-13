"""Read-only presentation of quarantined fundamental research inventory.

No file reads, provider calls, runtime integration, numerical interpretation,
event promotion or inference of live coverage. Reuse the structural seed audit.
"""
from types import MappingProxyType

from dashboard.presentation import Language
from scripts.audit_fundamental_research_seed import audit_seed, CATEGORY_HOSTS

_TOPICS = MappingProxyType({
    "monetary_policy": ("Política monetaria", "Monetary policy"),
    "inflation": ("Inflación", "Inflation"),
    "gold_market_review": ("Mercado del oro", "Gold market research"),
    "btc_etf_flows": ("Flujos de ETF de Bitcoin", "Bitcoin ETF flows"),
})
# Display descriptions of existing connector IDs, not a new HTTP allowlist.
_OFFICIAL = MappingProxyType({
    "FED_MONETARY": ("Reserva Federal · política monetaria", "Federal Reserve · monetary policy"),
    "BLS_CPI": ("BLS · inflación", "BLS · inflation"),
    "BLS_EMPLOYMENT": ("BLS · empleo", "BLS · employment"),
})


def present_fundamental_inventory(raw: bytes = None, language: Language = Language.ES):
    """Display only audit-derived counts; absent data is not a zero count.

    Invalid input raises the structural audit's error; a future UI must show
    an error rather than retain a previous successful projection.
    Caller-supplied bytes have no independent authenticity or availability.
    """
    if not isinstance(language, Language):
        raise TypeError("Expected Language")
    if raw is not None and type(raw) is not bytes:
        raise TypeError("Expected research seed bytes or None")
    audit = None if raw is None else audit_seed(raw)
    index = 0 if language is Language.ES else 1
    es = index == 0
    categories = [
        {"id": key, "label": _TOPICS[key][index],
         "retrospective_records": None if audit is None else audit["category_counts"].get(key, 0)}
        for key in sorted(CATEGORY_HOSTS)
    ]
    return {
        "schema_version": 1,
        "scope": "OFFLINE_RETROSPECTIVE_INVENTORY",
        "language": language.value,
        "data_status": "NOT_PROVIDED" if audit is None else "STRUCTURAL_AUDIT_ONLY",
        "notice": ("Inventario retrospectivo; no son noticias vigentes ni evidencia causal."
                   if es else "Retrospective inventory; not current news or causal evidence."),
        "seed_sha256": None if audit is None else audit["seed_sha256"],
        "record_count": None if audit is None else audit["record_count"],
        "quarantined_count": None if audit is None else audit["quarantined_count"],
        "missing_publication_date_count": None if audit is None else audit["missing_publication_date_count"],
        "causal_replay_eligible_count": None if audit is None else audit["causal_replay_eligible_count"],
        "categories": categories,
        "asset_mentions": None if audit is None else dict(audit["asset_counts"]),
        "source_review_overlay_loaded": False,
        "official_connector_sources": [
            {"id": key, "label": labels[index], "availability": "NOT_CHECKED",
             "latest_publication_utc": None, "latest_receipt_utc": None}
            for key, labels in _OFFICIAL.items()
        ],
        "current_news_count": None,
        "latest_market_impact": None,
        "economic_surprise": None,
        "decision": None,
        "connection": "UNKNOWN",
        "source_claims_verified": False,
        "historical_coverage_verified": False,
        "live_source_verified": False,
        "training_authorized": False,
        "new_order_authorized": False,
    }
