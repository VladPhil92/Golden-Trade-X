"""Bounded, one-shot capture of public official economic RSS announcements.

Publication events only: no numeric macro releases, sentiment, market orders,
calendar approval, broker credentials or automatic scheduler.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import subprocess
import sys
from datetime import datetime
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

try:
    from scripts.agent_memory import strict_json
    from scripts import agent_report_publication as publication
    from scripts.economic_calendar_contract import canonical_calendar_snapshot, canonical_calendar_sha256
    from scripts.agent_perception import build_world, parse_context, MAX_CONTEXT, MAX_CONTEXT_AGE
except ModuleNotFoundError:
    from agent_memory import strict_json
    import agent_report_publication as publication
    from economic_calendar_contract import canonical_calendar_snapshot, canonical_calendar_sha256
    from agent_perception import build_world, parse_context, MAX_CONTEXT, MAX_CONTEXT_AGE

SOURCES = {
    "FED_MONETARY": ("https://www.federalreserve.gov/feeds/press_monetary.xml", "www.federalreserve.gov"),
    "BLS_CPI": ("https://www.bls.gov/feed/cpi.rss", "www.bls.gov"),
    "BLS_EMPLOYMENT": ("https://www.bls.gov/feed/empsit.rss", "www.bls.gov"),
}
MAX_BYTES = 1_000_000
MAX_ITEMS = 256
MAX_SNAPSHOT_AGE = 3600
MODEL = "OFFICIAL_RSS_CONTEXT_V1"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def epoch(value):
    if type(value) is not int or not 0 < value < 253402300800:
        raise ValueError("invalid UTC epoch")
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("RSS redirects are not permitted")


def fetch_feed(source_id):
    url, _ = SOURCES[source_id]
    request = Request(url, headers={"User-Agent": "GoldenTradeX-Research/1.0",
                                    "Accept": "application/rss+xml, application/xml, text/xml",
                                    "Accept-Encoding": "identity"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=10) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError("unexpected RSS response")
            lengths = response.headers.get_all("Content-Length", [])
            encodings = response.headers.get_all("Content-Encoding", [])
            transfers = response.headers.get_all("Transfer-Encoding", [])
            if encodings and [v.strip().lower() for v in encodings] != ["identity"]:
                raise ValueError("unsupported RSS content encoding")
            if transfers and ([v.strip().lower() for v in transfers] != ["chunked"]
                              or lengths):
                raise ValueError("ambiguous or unsupported RSS transfer framing")
            expected = None
            if lengths:
                value = lengths[0].strip()
                if (len(lengths) != 1 or not value.isascii() or not value.isdecimal()
                        or len(value) > 10):
                    raise ValueError("invalid RSS content length")
                expected = int(value)
                if not 0 < expected <= MAX_BYTES:
                    raise ValueError("empty or oversized RSS response")
            raw = response.read(MAX_BYTES + 1)
    except HTTPException as exc:
        raise ValueError("RSS HTTP protocol failure") from exc
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("empty or oversized RSS response")
    if expected is not None and len(raw) != expected:
        raise ValueError("RSS content length mismatch")
    return raw


def official_link(value, host):
    if not isinstance(value, str) or len(value) > 256 or not value:
        raise ValueError("invalid article link")
    if any(ord(c) <= 32 or c == "\\" for c in value):
        raise ValueError("unsafe article link")
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.netloc != host or not parts.path.startswith("/"):
        raise ValueError("article link outside official HTTPS origin")
    return value


def parse_feed(raw, source_id, received_at):
    """Parse metadata only; never execute or retrieve item links/content."""
    epoch(received_at)
    if source_id not in SOURCES or not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("invalid RSS input")
    decoded = raw.decode("utf-8-sig")
    upper = decoded.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper or "\x00" in decoded:
        raise ValueError("unsafe XML")
    root = ET.fromstring(decoded)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("unsupported feed format")
    items = root.findall("./channel/item")
    if len(items) > MAX_ITEMS:
        raise ValueError("too many RSS items")
    articles, rejected = {}, 0
    _, host = SOURCES[source_id]
    for item in items:
        try:
            title = " ".join((item.findtext("title") or "").split())
            if not title or len(title) > 512:
                raise ValueError("invalid title")
            link = official_link((item.findtext("link") or "").strip(), host)
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
            if published.tzinfo is None or published.utcoffset() is None:
                raise ValueError("publication timezone missing")
            stamp = epoch(int(published.timestamp()))
            if stamp > received_at:
                raise ValueError("future publication")
            identity = digest(json.dumps([source_id, link, stamp, title], ensure_ascii=True,
                                         separators=(",", ":")).encode("utf-8"))
            articles[identity] = {"event_id": "rss-" + identity, "source_id": source_id,
                                  "title": title, "url": link, "published_at": stamp,
                                  "received_at": received_at}
        except (ValueError, TypeError, OverflowError, OSError):
            rejected += 1
    return sorted(articles.values(), key=lambda a: (a["published_at"], a["event_id"])), rejected


def save_json(path, value):
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write("\n")


def capture_snapshot(folder, fetch=fetch_feed, clock=time.time):
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=False, exist_ok=False)
    start = epoch(int(clock()))
    last_observed = start
    records = []
    for sid, (url, _) in SOURCES.items():
        try:
            raw = fetch(sid)
        except (ValueError, TypeError, OSError, ET.ParseError, OverflowError) as exc:
            records.append({"source_id": sid, "url": url, "status": "UNAVAILABLE",
                            "error_type": type(exc).__name__})
            continue
        # Clock integrity is a snapshot-wide condition, not a provider error.
        # Include receipts of malformed feeds in the chronology.
        received = epoch(int(clock()))
        if received < last_observed:
            raise ValueError("host clock regressed; snapshot not finalized")
        last_observed = received
        try:
            articles, rejected = parse_feed(raw, sid, received)
        except (ValueError, TypeError, OSError, ET.ParseError, OverflowError) as exc:
            records.append({"source_id": sid, "url": url, "status": "UNAVAILABLE",
                            "error_type": type(exc).__name__})
            continue
        # A local persistence failure is not a provider outage. Leave all
        # retained bytes untouched for review and never finalize this snapshot.
        name = sid + ".rss"
        with (folder / name).open("xb") as handle:
            if handle.write(raw) != len(raw):
                raise OSError("incomplete RSS response write")
            handle.flush()
            os.fsync(handle.fileno())
        records.append({"source_id": sid, "url": url, "status": "CAPTURED",
                        "filename": name, "sha256": digest(raw), "bytes": len(raw),
                        "received_at": received, "parsed_items": len(articles),
                        "rejected_items": rejected})
    end = epoch(int(clock()))
    if end < last_observed:
        raise ValueError("host clock regressed; snapshot not finalized")
    manifest = {"schema": 1, "model": MODEL, "started_at": start, "completed_at": end,
                "sources": records, "new_order_authorized": False}
    manifest_raw = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode("utf-8")
    destination = publication.output_path(folder / "manifest.json", ())
    publication.publish_bytes(destination, manifest_raw, MAX_BYTES)
    return manifest



def capture_snapshot_isolated(folder, *, deadline_utc, timeout_seconds=90, clock=time.time):
    """Explicit one-shot RSS subprocess; parent validates all retained originals.

    No retry, schedule activation or cleanup of incomplete evidence. The
    caller must own the destination parent and retain any failure for review.
    """
    from scripts import agent_official_publication_ledger as ledger

    deadline = epoch(deadline_utc)
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
        raise ValueError("invalid isolated RSS timeout")
    target = Path(folder)
    if target.exists() or target.is_symlink():
        raise FileExistsError("RSS snapshot destination already exists")
    parent = target.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("RSS snapshot parent must be a directory")
    target = parent / target.name
    before = epoch(int(clock()))
    budget = min(timeout_seconds, deadline-before-1)
    if budget < 1:
        raise ValueError("insufficient isolated RSS deadline budget")
    command = [sys.executable, "-m", "scripts.agent_official_context",
               "capture", "--output-dir", str(target)]
    try:
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=budget,
                                check=False, shell=False)
    except subprocess.TimeoutExpired:
        raise ValueError("isolated RSS timeout; preserve attempt for review") from None
    except OSError:
        raise ValueError("isolated RSS launch failed; preserve attempt for review") from None
    after = epoch(int(clock()))
    if not before <= after < deadline:
        raise ValueError("isolated RSS clock or deadline rejected")
    if result.returncode != 0:
        raise ValueError("isolated RSS worker failed; preserve attempt for review")
    if target.is_symlink() or not target.is_dir():
        raise ValueError("isolated RSS output missing or invalid")
    raw = ledger._regular(target / "manifest.json")
    manifest = strict_json(raw.decode("utf-8"))
    if not before <= epoch(manifest["started_at"]) <= epoch(manifest["completed_at"]) <= after:
        raise ValueError("isolated RSS snapshot chronology rejected")
    ledger._snapshot(target, digest(raw), after)
    final = epoch(int(clock()))
    if not after <= final < deadline:
        raise ValueError("isolated RSS verification deadline rejected")
    return manifest


def read_bounded(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("empty or oversized snapshot file")
    return raw


def load_snapshot(folder, as_of):
    """Reparse immutable bytes as of a time at/after snapshot completion."""
    epoch(as_of)
    folder = Path(folder)
    manifest_raw = read_bounded(folder / "manifest.json")
    manifest = strict_json(manifest_raw.decode("utf-8"))
    if (not isinstance(manifest, dict) or type(manifest.get("schema")) is not int
            or manifest["schema"] != 1 or manifest.get("model") != MODEL
            or manifest.get("new_order_authorized") is not False):
        raise ValueError("unsupported snapshot manifest")
    start, end = epoch(manifest["started_at"]), epoch(manifest["completed_at"])
    if not start <= end <= as_of:
        raise ValueError("snapshot unavailable at analysis time")
    records = manifest["sources"]
    if not isinstance(records, list) or len(records) != len(SOURCES):
        raise ValueError("source records incomplete")
    seen, articles, statuses = set(), [], []
    for row in records:
        sid = row["source_id"]
        if sid not in SOURCES or sid in seen or row["url"] != SOURCES[sid][0]:
            raise ValueError("source identity mismatch")
        seen.add(sid)
        if row["status"] == "UNAVAILABLE":
            statuses.append({"source_id": sid, "status": "UNAVAILABLE"})
            continue
        if row["status"] != "CAPTURED" or row["filename"] != sid + ".rss":
            raise ValueError("unexpected source record")
        received = epoch(row["received_at"])
        if not start <= received <= end:
            raise ValueError("invalid source receipt time")
        raw = read_bounded(folder / row["filename"])
        if type(row["bytes"]) is not int or len(raw) != row["bytes"] or digest(raw) != row["sha256"]:
            raise ValueError("source bytes/hash mismatch")
        parsed, rejected = parse_feed(raw, sid, received)
        if len(parsed) != row["parsed_items"] or rejected != row["rejected_items"]:
            raise ValueError("source parse mismatch")
        fresh = as_of - received <= MAX_SNAPSHOT_AGE
        statuses.append({"source_id": sid, "status": ("STALE_SNAPSHOT" if not fresh else
                         "PARTIAL_PARSE" if rejected else "NO_ITEMS" if not parsed else "CAPTURED"),
                         "received_at": received, "parsed_items": len(parsed),
                         "rejected_items": rejected})
        if fresh:
            articles.extend(a for a in parsed if as_of-a["published_at"] < MAX_CONTEXT_AGE)
    articles.sort(key=lambda a: (a["published_at"], a["event_id"]))
    omitted = max(0, len(articles)-MAX_CONTEXT)
    articles = articles[-MAX_CONTEXT:]
    context = []
    for a in articles:
        event = {"event_id": a["event_id"], "kind": "NEWS_EVENT", "source": a["url"],
                 "symbol": "USD", "published_at": a["published_at"], "received_at": a["received_at"],
                 "event_at": a["published_at"], "expires_at": min(a["published_at"]+MAX_CONTEXT_AGE,
                                                                   a["received_at"]+MAX_SNAPSHOT_AGE+1),
                 "value": None, "unit": "publication_event"}
        context.append(parse_context(event, as_of))
    return {"schema": 1, "model": MODEL, "as_of": as_of, "manifest_sha256": digest(manifest_raw),
            "source_status": statuses, "articles": articles, "context": context,
            "omitted_due_to_limit": omitted,
            "all_feeds_parsed_without_error": all(r["status"] == "CAPTURED" for r in statuses),
            "news_coverage_complete": False,
            "publication_metadata_only": True, "absence_of_news_verified": False,
            "historical_vintages_verified": False, "source_authentication_verified": False,
            "sentiment_verified": False, "new_order_authorized": False,
            "resource_acquisition_authorized": False}


def enrich_bundle(bundle, report):
    """Produce a separate research bundle, never mutate an archived MT5 capture."""
    if not isinstance(bundle, dict) or bundle.get("context") != []:
        raise ValueError("expected market-only bundle")
    as_of = report["as_of"]
    if not report["context"]:
        raise ValueError("no fresh publication events available")
    enriched = dict(bundle, context=report["context"])
    world = build_world(enriched, as_of)
    if world["status"] != "DESCRIPTIVE_ONLY" or world["rejected"]:
        raise ValueError("market/context data not valid at analysis time")
    return {"context_report": report, "enriched_bundle": enriched, "world_report": world,
            "new_order_authorized": False}


def calendar_status(document, as_of):
    """Check declared coverage only, never infer a future schedule from old data."""
    epoch(as_of)
    calendar = canonical_calendar_snapshot(document)
    def stamp(value):
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    start = stamp(calendar["coverage"]["start_utc"])
    end = stamp(calendar["coverage"]["end_utc"])
    within = start <= as_of <= end
    return {"schema": 1, "as_of": as_of, "calendar_id": calendar["calendar_id"],
            "canonical_sha256": canonical_calendar_sha256(document),
            "declared_coverage": calendar["coverage"], "contract_marked_approved": calendar["approved"],
            "within_declared_coverage": within,
            "status": "WITHIN_DECLARED_COVERAGE" if within else "OUTSIDE_DECLARED_COVERAGE",
            "current_schedule_verified": False, "new_order_authorized": False}



# CMI-02.2: descriptive inventory, not a fetch allowlist or authority.
REGISTRY_ID = "GTX_EXTERNAL_SOURCE_REGISTRY_V1"
REGISTRY_FIELDS = {
    "id", "provider", "topic", "instruments", "status", "endpoint", "format",
    "access", "proposed_poll_seconds", "quota_per_day", "cost_amount",
    "cost_currency", "retention_rights", "provider_availability",
    "max_response_bytes", "socket_timeout_seconds",
}
REGISTRY_TOPICS = {
    "MONETARY_POLICY", "INFLATION", "EMPLOYMENT", "GROWTH", "YIELDS",
    "REAL_YIELDS", "USD_INDEX", "LIQUIDITY", "NEWS", "REGULATION",
    "NETWORK_METRICS", "CAPITAL_FLOWS",
}
REGISTRY_EXISTING = {
    "FED_MONETARY": "MONETARY_POLICY",
    "BLS_CPI": "INFLATION",
    "BLS_EMPLOYMENT": "EMPLOYMENT",
}


def source_registry_report(document):
    """Validate descriptive source metadata without network access.

    V1 permits only exact legacy endpoints. Candidates have no executable
    endpoint, cost commitment or access configuration. Unknown remains unknown.
    """
    if (not isinstance(document, dict)
            or set(document) != {"schema", "registry_id", "sources"}
            or type(document["schema"]) is not int or document["schema"] != 1
            or document["registry_id"] != REGISTRY_ID):
        raise ValueError("unsupported external source registry")
    rows = document["sources"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
        raise ValueError("invalid source inventory size")
    seen, entries = set(), []
    for row in rows:
        if not isinstance(row, dict) or set(row) != REGISTRY_FIELDS:
            raise ValueError("invalid source metadata fields")
        sid = row["id"]
        if (not isinstance(sid, str) or not 1 <= len(sid) <= 48
                or not sid.isascii() or not sid[0].isalpha()
                or any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_" for c in sid)
                or sid in seen):
            raise ValueError("invalid or duplicate source ID")
        seen.add(sid)
        provider = row["provider"]
        if (not isinstance(provider, str) or not 1 <= len(provider) <= 120
                or provider != provider.strip()
                or any(not c.isprintable() for c in provider)):
            raise ValueError("invalid provider label")
        topic = row["topic"]
        instruments = row["instruments"]
        if (not isinstance(topic, str) or topic not in REGISTRY_TOPICS
                or not isinstance(instruments, list) or not 1 <= len(instruments) <= 2
                or any(type(i) is not str or i not in ("GOLD", "BTCUSD") for i in instruments)
                or len(set(instruments)) != len(instruments)):
            raise ValueError("invalid topic or instrument profile")
        if (row["quota_per_day"] is not None or row["cost_amount"] is not None
                or row["cost_currency"] is not None
                or row["retention_rights"] != "UNREVIEWED"
                or row["provider_availability"] != "NOT_MEASURED"):
            raise ValueError("unsupported quota, cost, rights or availability claim")
        existing = sid in SOURCES
        if existing:
            expected = {
                "status": "EXISTING_ADAPTER", "endpoint": SOURCES[sid][0],
                "format": "RSS_METADATA", "access": "PUBLIC_UNAUTHENTICATED",
                "proposed_poll_seconds": 300, "max_response_bytes": MAX_BYTES,
                "socket_timeout_seconds": 10,
            }
            if topic != REGISTRY_EXISTING[sid] or set(instruments) != {"GOLD", "BTCUSD"}:
                raise ValueError("legacy source identity mismatch")
        else:
            expected = {
                "status": "REVIEW_REQUIRED", "endpoint": None, "format": None,
                "access": "UNDETERMINED", "proposed_poll_seconds": None,
                "max_response_bytes": None, "socket_timeout_seconds": None,
            }
        for key, value in expected.items():
            if type(row[key]) is not type(value) or row[key] != value:
                raise ValueError("source policy mismatch: " + sid + "/" + key)
        entries.append(dict(row, existing_adapter_match=existing,
                            automated_activation_authorized=False,
                            live_availability_verified=False))
    if not set(SOURCES).issubset(seen):
        raise ValueError("legacy source inventory incomplete")
    entries.sort(key=lambda r: r["id"])
    return {
        "schema": 1, "registry_id": REGISTRY_ID,
        "source_count": len(entries),
        "existing_adapter_count": len(SOURCES),
        "review_required_count": len(entries) - len(SOURCES),
        "sources": entries,
        "instrument_inventory": {
            instrument: [r["id"] for r in entries if instrument in r["instruments"]]
            for instrument in ("GOLD", "BTCUSD")
        },
        "network_requests_performed": False,
        "provider_quota_verified": False, "retention_rights_verified": False,
        "paid_resource_authorized": False, "new_order_authorized": False,
        "training_authorized": False, "automatic_schedule_authorized": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("capture")
    capture.add_argument("--output-dir", required=True, type=Path)
    for name in ("report", "enrich"):
        sub = commands.add_parser(name)
        sub.add_argument("--snapshot-dir", required=True, type=Path)
        sub.add_argument("--as-of", required=True, type=int)
        sub.add_argument("--output", required=True, type=Path)
        if name == "enrich":
            sub.add_argument("--market-bundle", required=True, type=Path)
    registry = commands.add_parser("source-registry")
    registry.add_argument("--registry", required=True, type=Path)
    registry.add_argument("--output", required=True, type=Path)
    calendar = commands.add_parser("calendar-status")
    calendar.add_argument("--contract", required=True, type=Path)
    calendar.add_argument("--as-of", required=True, type=int)
    calendar.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            result = capture_snapshot(args.output_dir)
        elif args.command == "source-registry":
            raw = read_bounded(args.registry)
            result = source_registry_report(strict_json(raw.decode("utf-8")))
            result["registry_sha256"] = digest(raw)
            save_json(args.output, result)
            print(json.dumps(result, indent=2))
            return
        elif args.command == "calendar-status":
            result = calendar_status(strict_json(read_bounded(args.contract).decode("utf-8")), args.as_of)
            save_json(args.output, result)
            print(json.dumps(result, indent=2))
            return
        else:
            result = load_snapshot(args.snapshot_dir, args.as_of)
            if args.command == "enrich":
                bundle = strict_json(read_bounded(args.market_bundle).decode("utf-8"))
                result = enrich_bundle(bundle, result)
            save_json(args.output, result)
        print(json.dumps({"status": "LOCAL_RESEARCH_OUTPUT_WRITTEN", "new_order_authorized": False,
                          "source_status": result.get("source_status", result.get("sources",
                              result.get("context_report", {}).get("source_status", [])))}, indent=2))
    except (ValueError, TypeError, KeyError, OSError, ET.ParseError, OverflowError) as exc:
        parser.exit(2, "GTX official context rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
