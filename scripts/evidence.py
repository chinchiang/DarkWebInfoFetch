"""Versioned provenance and source freshness. No network or scoring decisions."""
import hashlib
from datetime import datetime, timezone

PARSER_VERSION = "2026-09-20.1"
EVIDENCE_SCHEMA = 1


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return result if result.tzinfo else None
    except (AttributeError, ValueError, TypeError):
        return None


def source_registry(accounts, retired, rules_version):
    records = []
    for account in accounts + retired:
        handle = account["handle"]
        records.append({
            "source_id": handle, "publisher_url": account["profile"],
            "channels": [{"kind": kind, "url": url} for kind, url in account.get("feeds", [])],
            "category": account["category"], "topics": account.get("topics", []),
            "region": account.get("country", "unknown"),
            "status": "held" if account.get("publication_hold") else "retired" if account in retired else "active",
            # Operational expectations, not a claim about the publisher's SLA.
            "poll_interval_hours": 12, "endpoint_stale_after_hours": 26,
            "content_stale_after_hours": 168 if account["category"] == "zhtw" else 72,
            "cadence_basis": "operator hypothesis; no publisher SLA",
            # Carried on the roster entry, reviewed per source (see
            # docs/review-2026-09-20/source-terms-worksheet.json). Until this
            # was data it was a chain of handle checks here, and the second
            # source ever put on hold would have inherited the first one's
            # terms URL. "unknown" means nobody has reviewed it, not "free".
            "data_license": account.get("data_license", "unknown"),
            "license_url": account.get("license_url"),
            "reviewed_at": account.get("reviewed_at"),
            "attribution": account.get("attribution", handle), "reliability": account.get("reliability", "not_assessed"),
        })
    return {"schema_version": EVIDENCE_SCHEMA, "parser_version": PARSER_VERSION,
            "rules_version": rules_version, "sources": records,
            "enrichment_sources": [
                {"source_id": "cisa_kev", "publisher_url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog",
                 "documentation_url": "https://github.com/cisagov/kev-data", "data_license": "CC0-1.0", "cache_hours": 24,
                 "meaning": "catalog membership; not organisation-specific exposure"},
                {"source_id": "first_epss", "publisher_url": "https://www.first.org/epss/",
                 "documentation_url": "https://api.first.org/epss/",
                 # FIRST EPSS FAQ: "EPSS scores are published freely via CSV download
                 # and API with no registration required. Attribution is requested".
                 "data_license": "free_with_attribution", "license_url": "https://www.first.org/epss/faq",
                 "reviewed_at": "2026-09-21", "cache_hours": 24,
                 "meaning": "30-day exploitation probability; not incident confirmation"}
            ]}


def freshness(record, source, now):
    def age(field):
        at = timestamp(record.get(field))
        return max(0, (now - at).total_seconds() / 3600) if at else None
    endpoint, content = age("last_success_at"), age("last_content_at")
    return {
        "endpoint": "held" if source["status"] == "held" else "retired" if source["status"] == "retired" else "unknown" if endpoint is None else "stale" if endpoint > source["endpoint_stale_after_hours"] else "fresh",
        "content": "unknown" if content is None else "stale" if content > source["content_stale_after_hours"] else "fresh",
        "endpoint_age_hours": round(endpoint, 2) if endpoint is not None else None,
        "content_age_hours": round(content, 2) if content is not None else None,
    }


def annotate(feed, previous, registry, fetched=False):
    """Preserve revisions and observed times; an offline rebuild invents no observations."""
    now = datetime.now(timezone.utc)
    stamp = feed.get("fetched_at") or feed.get("generated_at")
    before = {f"{p.get('handle', '').lower()}:{p.get('id', '')}": p for p in previous.get("posts", [])}
    old_health = previous.get("source_freshness", {})
    states = {}
    for source in registry["sources"]:
        handle = source["source_id"]
        record = dict(old_health.get(handle, {}))
        if fetched and source["status"] == "active":
            record["last_attempt_at"] = stamp
            status = feed.get("account_status", {}).get(handle, "unknown")
            record["fetch_status"] = status
            if status.startswith("ok") or status in {"empty", "stale_feed"}:
                record["last_success_at"] = stamp
        current = [p for p in feed.get("posts", []) if p.get("handle") == handle]
        dates = [p["created_at"] for p in current if timestamp(p.get("created_at"))]
        latest = max(dates, key=timestamp) if dates else None
        record["last_content_at"] = max(filter(None, [record.get("last_content_at"), latest]), key=lambda v: timestamp(v) or datetime.min.replace(tzinfo=timezone.utc), default=None)
        record.update(freshness(record, source, now))
        states[handle] = record
    for post in feed.get("posts", []):
        key = f"{post.get('handle', '').lower()}:{post.get('id', '')}"
        old = before.get(key, {}).get("source_item", {})
        content_hash = digest(post.get("text", ""))
        changed = bool(old.get("content_hash") and old["content_hash"] != content_hash)
        history = list(old.get("revisions", []))
        if changed:
            prior_text = before.get(key, {}).get("text", "")
            history.append({"revision": old.get("revision", 1), "content_hash": old["content_hash"], "last_seen_at": old.get("last_seen_at"),
                            "text": prior_text if digest(prior_text) == old["content_hash"] else None})
        post["source_item"] = {
            "schema_version": EVIDENCE_SCHEMA, "parser_version": PARSER_VERSION,
            "rules_version": feed["rules_version"], "source_item_id": key,
            "source_id": post.get("handle"), "source_url": post.get("url"),
            "channel_url": post.get("ingest_url") or old.get("channel_url"),
            "reference_urls": post.get("iocs", {}).get("urls", []),
            "published_at": post.get("created_at"),
            "first_seen_at": old.get("first_seen_at") or (stamp if fetched and post.get("_observed_this_run") else None),
            "last_seen_at": stamp if fetched and post.get("_observed_this_run") else old.get("last_seen_at"),
            "content_hash": content_hash, "revision": old.get("revision", 1) + int(changed),
            "revisions": history,
            "translation": {"text_hash": digest(post["text_zh"]), "source_hash": content_hash,
                            "method": "machine_translation_or_source_text", "translated_at": post.get("translated_at"),
                            "binding": "recorded_at_translation" if post.get("translation_source_hash") == content_hash else "legacy_association; generation_time_unknown"} if post.get("text_zh") else None,
        }
        post.pop("_observed_this_run", None)
        post["claim"] = {"schema_version": EVIDENCE_SCHEMA, "parser_version": PARSER_VERSION,
                         "rules_version": feed["rules_version"], "claim_id": digest(key)[:24],
                         "source_item_ids": [key], "status": post.get("evidence_status", "needs_verification"),
                         "independent_confirmation": "unknown", "subject": None,
                         "basis": "single_source_observation; no cross-source independence inferred"}
    feed["parser_version"] = PARSER_VERSION
    feed["evidence_schema_version"] = EVIDENCE_SCHEMA
    feed["source_registry"] = registry
    feed["source_freshness"] = states
    return feed


def validate(feed):
    errors = []
    registry = feed.get("source_registry", {})
    if feed.get("parser_version") != PARSER_VERSION or registry.get("parser_version") != PARSER_VERSION:
        errors.append("Feed/registry parser version mismatch")
    for post in feed.get("posts", []):
        item, claim = post.get("source_item", {}), post.get("claim", {})
        key = f"{post.get('handle', '').lower()}:{post.get('id', '')}"
        if item.get("source_item_id") != key or item.get("source_id") != post.get("handle") or item.get("content_hash") != digest(post.get("text", "")):
            errors.append(f"{key}: source identity/content hash mismatch")
        if item.get("source_url") != post.get("url") or claim.get("source_item_ids") != [key] or claim.get("independent_confirmation") != "unknown":
            errors.append(f"{key}: unsupported claim provenance")
        if claim.get("claim_id") != digest(key)[:24] or claim.get("status") != post.get("evidence_status", "needs_verification"):
            errors.append(f"{key}: claim identity/status mismatch")
        for record in (item, claim):
            if record.get("schema_version") != EVIDENCE_SCHEMA or record.get("parser_version") != PARSER_VERSION or record.get("rules_version") != feed.get("rules_version"):
                errors.append(f"{key}: evidence version mismatch")
        translated = item.get("translation")
        if post.get("text_zh") and (not translated or translated.get("text_hash") != digest(post["text_zh"]) or translated.get("source_hash") != item.get("content_hash")):
            errors.append(f"{key}: translation binding mismatch")
        if not isinstance(item.get("revision"), int) or item.get("revision", 0) < 1:
            errors.append(f"{key}: invalid revision")
        for field in ("first_seen_at", "last_seen_at", "published_at"):
            if item.get(field) is not None and not timestamp(item[field]):
                errors.append(f"{key}: invalid {field}")
    return errors
