"""Offline structural audit of the retrospective fundamental research seed.

This is not an importer, provider verifier, signal generator or runtime service.
It returns counts and provenance only; it cannot promote an event to live use.
"""
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

from scripts.agent_memory import strict_json

MAX_BYTES = 256_000
MAX_EVENTS = 256
ASSETS = {"XAUUSD", "BTCUSD", "BTCUSDT"}
CATEGORY_HOSTS = {
    "monetary_policy": {"www.federalreserve.gov"},
    "inflation": {"www.bls.gov"},
    "gold_market_review": {"www.gold.org"},
    "btc_etf_flows": {"www.theblock.co", "am.galaxy.com"},
}
TOP_FIELDS = {"schema_version", "kind", "period_start", "period_end", "as_of_date",
              "scope", "events", "restrictions"}
REQUIRED = {"id", "published_date", "category", "assets", "facts", "source",
            "hypothesis", "received_at_utc", "available_at_utc", "evidence_status",
            "eligible_for_causal_replay", "eligible_for_execution"}
OPTIONAL = {"event_date", "reference_month", "reference_months"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _date(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
             "invalid date")
    return date.fromisoformat(value)


def _text(value, limit):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and len(value) <= limit


def _month(value):
    _require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}", value),
             "invalid reference month")
    return _date(value + "-01")


def audit_seed(raw):
    """Validate structure and quarantine, not the truth or completeness of claims."""
    _require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "invalid seed size")
    doc = strict_json(raw.decode("utf-8"))
    _require(isinstance(doc, dict) and set(doc) == TOP_FIELDS, "invalid seed envelope")
    _require(type(doc["schema_version"]) is int and doc["schema_version"] == 1
             and doc["kind"] == "curated_fundamental_research_seed", "invalid seed schema")
    start, end, cutoff = map(_date, (doc["period_start"], doc["period_end"], doc["as_of_date"]))
    _require(start <= end <= cutoff, "invalid seed interval")
    _require(_text(doc["scope"], 2048), "missing scope")
    restrictions = doc["restrictions"]
    _require(isinstance(restrictions, list) and 1 <= len(restrictions) <= 32
             and all(_text(x, 1024) for x in restrictions), "invalid restrictions")
    rows = doc["events"]
    _require(isinstance(rows, list) and 1 <= len(rows) <= MAX_EVENTS, "invalid event count")
    ids, categories, assets = set(), Counter(), Counter()
    missing_publication = 0
    for row in rows:
        _require(isinstance(row, dict) and REQUIRED <= set(row) <= REQUIRED | OPTIONAL,
                 "invalid event fields")
        identity = row["id"]
        _require(isinstance(identity, str) and re.fullmatch(r"[a-z0-9-]{1,128}", identity)
                 and identity not in ids, "invalid or duplicate event identity")
        ids.add(identity)
        _require(row["evidence_status"] == "RETROSPECTIVE_RESEARCH_ONLY"
                 and row["received_at_utc"] is None and row["available_at_utc"] is None
                 and row["eligible_for_causal_replay"] is False
                 and row["eligible_for_execution"] is False, "quarantine violation")
        category = row["category"]
        _require(isinstance(category, str) and category in CATEGORY_HOSTS, "unknown category")
        instruments = row["assets"]
        _require(isinstance(instruments, list) and 1 <= len(instruments) <= len(ASSETS)
                 and all(isinstance(a, str) and a in ASSETS for a in instruments)
                 and len(set(instruments)) == len(instruments), "invalid asset labels")
        _require("reference_month" not in row or "reference_months" not in row,
                 "ambiguous reference period")
        _require(any(k in row for k in OPTIONAL), "missing event reference")
        published = row["published_date"]
        if published is None:
            missing_publication += 1
        else:
            published = _date(published)
            _require(start <= published <= cutoff, "publication outside audit interval")
        if "event_date" in row:
            event = _date(row["event_date"])
            _require(start <= event <= end and (published is None or event <= published),
                     "event date outside interval or after publication")
        months = row.get("reference_months", [row["reference_month"]] if "reference_month" in row else [])
        _require(isinstance(months, list) and len(months) <= 12
                 and ("reference_months" not in row or bool(months)), "invalid reference months")
        parsed_months = [_month(m) for m in months]
        _require(len(set(parsed_months)) == len(parsed_months), "duplicate reference month")
        # An observation month may predate the event window (e.g. November CPI).
        # Never turn it into an actual event or receipt timestamp.
        _require(all(m <= end and (published is None or m <= published) for m in parsed_months),
                 "reference month after cutoff or publication")
        source = row["source"]
        _require(_text(source, 1024) and all(ord(c) > 32 and c != chr(92) for c in source),
                 "invalid source link")
        url = urlsplit(source)
        _require(url.scheme == "https" and url.netloc in CATEGORY_HOSTS[category]
                 and url.path.startswith("/") and not url.fragment, "unrecognized source origin")
        facts = row["facts"]
        _require(isinstance(facts, dict) and 1 <= len(facts) <= 32
                 and all(_text(k, 128) and (_text(v, 2048) or type(v) is int
                         or (type(v) is float and math.isfinite(v))) for k, v in facts.items()),
                 "invalid fact metadata")
        _require(_text(row["hypothesis"], 2048), "missing hypothesis")
        categories[category] += 1
        assets.update(instruments)
    return {"schema": 1, "status": "STRUCTURAL_AUDIT_ONLY", "seed_sha256": sha256(raw).hexdigest(),
            "record_count": len(rows), "missing_publication_date_count": missing_publication,
            "category_counts": dict(sorted(categories.items())),
            "asset_counts": dict(sorted(assets.items())),
            "quarantined_count": len(rows), "causal_replay_eligible_count": 0,
            "source_claims_verified": False, "historical_coverage_verified": False,
            "training_authorized": False, "new_order_authorized": False}


def main():
    path = Path(__file__).resolve().parents[1] / "docs/research/GTX_FUNDAMENTAL_SEED_2026H2.json"
    with path.open("rb") as handle:
        report = audit_seed(handle.read(MAX_BYTES + 1))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
