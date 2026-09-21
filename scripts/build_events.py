"""Conservative event candidates and reviewable assessments. No automatic merges.

Public outputs contain no private watchlists, reviewer identities or free-text
review notes. Explicit decisions are retained in the operator's private file.
"""
import argparse
import copy
import itertools
import json
import re
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .evidence import digest, timestamp, PARSER_VERSION
    from .enrich_feed import advisory_content
else:
    from evidence import digest, timestamp, PARSER_VERSION
    from enrich_feed import advisory_content

ROOT = Path(__file__).resolve().parents[1]
EVENT_VERSION = "2026-09-20.2"
# Bumped whenever material_signature changes what it hashes. Signatures from
# another formula are not comparable, so a build reading them must not read
# "different" as "the content changed": that would bump every event's version
# and revoke every override for a change in this file, not in any source.
SIGNATURE_VERSION = 2
PRIORITIES = {"immediate", "today_verify", "track", "reference"}
EVIDENCE_STATES = {"needs_verification", "unverified_claim", "disputed", "historical", "withdrawn", "corroborated", "confirmed"}
MAX_CANDIDATES = 5000


def item_id(post):
    return post.get("source_item", {}).get("source_item_id") or f"{post['handle'].lower()}:{post['id']}"


def canonical(url):
    try:
        p = urllib.parse.urlsplit(url)
        if p.scheme not in {"http", "https"} or not p.hostname or p.username or p.password:
            return None
        path = re.sub(r"/+", "/", p.path).rstrip("/")
        # Landing pages, actor directories and feeds are not event identities.
        if not path or re.search(r"/(?:group|groups|tag|tags|category|pricing|subscribe|subscription|login|signup|about|contact|privacy|terms)(?:/|$)", path, re.I) or path.endswith(("rss", "rss.xml", "feed")):
            return None
        query = urllib.parse.urlencode(sorted((k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith("utm_") and k not in {"fbclid", "gclid"}))
        return urllib.parse.urlunsplit(("https", p.netloc.lower(), path, query, ""))
    except (ValueError, AttributeError):
        return None


def roles(post):
    key = item_id(post)
    result = []
    text = post.get("text", "")
    if post.get("handle", "").lower() in {"ransomlook", "ransomwarelive"}:
        match = re.fullmatch(r"(.{2,180}?)\s+By\s+(.{2,80})", text.strip(), re.I)
        if match:
            for name, role in zip(match.groups(), ("claimed_victim", "reported_actor")):
                result.append({"entity_id": digest(name.casefold().strip())[:20], "name": name.strip(), "role": role,
                               "source_item_id": key, "basis": "publisher_listing_syntax", "excerpt": text})
    if post.get("handle") == "twcertcc":
        product = ((post.get("enrichment", {}).get("advisory") or {}).get("value") or {}).get("affected_products")
        if product:
            result.append({"entity_id": digest(product.casefold())[:20], "name": product, "role": "affected_product",
                           "source_item_id": key, "basis": "official_advisory_field", "excerpt": product})
    countries = [{"country": name, "role": "publisher_context" if post.get("handle") == "twcertcc" and name == "taiwan" else "mention_only",
                  "source_item_id": key, "basis": "source_context" if post.get("handle") == "twcertcc" else "legacy_country_match; subject_role_unknown"}
                 for name in post.get("countries", [])]
    return result, countries


def candidates(posts):
    index, pairs = {}, {}
    by_id = {item_id(p): p for p in posts}
    for post in posts:
        key = item_id(post)
        urls = {canonical(post.get("url")), *(canonical(u) for u in post.get("source_item", {}).get("reference_urls", []))} - {None}
        tokens = [("canonical_url", url) for url in urls]
        tokens += [("shared_cve", r["cve"]) for r in post.get("enrichment", {}).get("cves", [])]
        entities, _ = roles(post)
        victim = next((e["entity_id"] for e in entities if e["role"] == "claimed_victim"), None)
        actor = next((e["entity_id"] for e in entities if e["role"] == "reported_actor"), None)
        if victim and actor:
            tokens.append(("entity_actor_time", victim + ":" + actor))
        if post.get("text"):
            tokens.append(("same_content", digest(post["text"])))
        for token in set(tokens):
            index.setdefault(token, set()).add(key)
    for (reason, token), members in sorted(index.items()):
        for left, right in itertools.combinations(sorted(members), 2):
            a, b = timestamp(by_id[left].get("created_at")), timestamp(by_id[right].get("created_at"))
            if not a or not b or a.strftime("%Y-%m") != b.strftime("%Y-%m") or abs((a - b).total_seconds()) > 7 * 86400:
                continue
            pair = (left, right)
            pairs.setdefault(pair, []).append({"code": reason, "value": token})
    rows = [{"pair_id": digest(a + "\n" + b)[:24], "source_item_ids": [a, b], "reasons": reasons,
             "recommendation": "related_only" if all(r["code"] == "shared_cve" for r in reasons) else "review_merge",
             "auto_merged": False} for (a, b), reasons in sorted(pairs.items())]
    return rows[:MAX_CANDIDATES], len(rows)


def assess(posts):
    statuses = {p.get("evidence_status", "needs_verification") for p in posts}
    status = "disputed" if "disputed" in statuses else "withdrawn" if statuses == {"withdrawn"} else "historical" if statuses == {"historical"} else "unverified_claim" if "unverified_claim" in statuses else "needs_verification"
    refs = [item_id(p) for p in posts]
    signals = []
    for p in posts:
        for code, pattern in (("reported_operational_disruption", r"\b(?:outage|suspended emergency care|operations halted)\b|營運中斷|服務中斷"),
                              ("reported_sensitive_data", r"\b(?:medical records|patient records|passwords|credentials)\b|病歷|身分證|密碼")):
            match = re.search(pattern, p.get("text", ""), re.I)
            negated = match and re.search(r"\b(?:no|not|without|denied)\b|未發現|沒有|並無", p.get("text", "")[max(0, match.start() - 45):match.start()], re.I)
            noncyber = re.search(r"nothing to do with cybersecurity|非資安事件", p.get("text", ""), re.I)
            if match and not negated and not noncyber:
                signals.append({"code": code, "source_item_id": item_id(p), "excerpt": match.group(0)})
    kev = [r["cve"] for p in posts for r in p.get("enrichment", {}).get("cves", []) if r.get("kev", {}).get("listed") is True and not r["kev"].get("stale")]
    has_advisory = any((p.get("enrichment", {}).get("advisory") or {}).get("value") for p in posts)
    priority = "reference" if status in {"historical", "withdrawn"} else "today_verify" if status in {"disputed", "unverified_claim"} or signals or kev else "track" if has_advisory else "reference"
    reasons = ["ENTERPRISE_APPLICABILITY_UNKNOWN", "NO_INDEPENDENT_CONFIRMATION"]
    if kev:
        reasons.append("KEV_ASSET_CHECK_REQUIRED")
    if has_advisory:
        reasons.append("OFFICIAL_ADVISORY_NOT_INCIDENT_CONFIRMATION")
    if status in {"disputed", "historical", "unverified_claim"}:
        reasons.append(status.upper())
    reasons += [s["code"].upper() for s in signals]
    return {"assessment_version": EVENT_VERSION, "relevance": {"level": "unknown", "enterprise_affected": None, "basis": "no_private_asset_or_supplier_context"},
            "evidence_status": status, "impact": {"level": "unknown", "reported_signals": signals},
            "urgency": {"level": "asset_check" if kev else "unknown", "kev_cves": sorted(set(kev)), "active_enterprise_incident": None},
            "priority": priority, "reason_codes": sorted(set(reasons)), "source_item_ids": refs,
            "source_assessment": "not_assessed", "human_override": False, "independent_confirmation_count": 0}


def material_signature(posts):
    """What a reader would call a substantive change to the event's sources.

    The advisory enters as its extracted fields only (advisory_content): the
    page hash that used to ride along changed for all 28 TWCERT advisories on
    2026-09-21 without a single field changing, and would have re-versioned
    every advisory event and revoked their overrides.
    """
    def advisory(p):
        value = (p.get("enrichment", {}).get("advisory") or {}).get("value")
        return advisory_content(value) if value else None
    return digest(json.dumps([{
        "id": item_id(p), "text": p.get("text"), "status": p.get("evidence_status"),
        "published": p.get("created_at"), "url": p.get("url"),
        "advisory": advisory(p),
        "kev": [(r["cve"], r.get("kev", {}).get("listed"), r.get("kev", {}).get("stale")) for r in p.get("enrichment", {}).get("cves", [])]
    } for p in sorted(posts, key=item_id)], sort_keys=True, ensure_ascii=False))


def require_review(decision, events):
    if not all(isinstance(decision.get(k), str) and decision[k].strip() for k in ("id", "reviewer", "reason", "at")) or not timestamp(decision["at"]):
        raise ValueError("Decisions require id, reviewer, reason and timezone-aware at")
    targets = decision.get("event_ids", [])
    if not targets or len(set(targets)) != len(targets):
        raise ValueError("Unique event_ids required")
    for key in targets:
        if key not in events or decision.get("expected_versions", {}).get(key) != events[key]["version"]:
            raise ValueError("Missing event or stale review version: " + key)
    return targets


def apply_decision(decision, events):
    targets = require_review(decision, events)
    action = decision.get("action")
    decision_hash = digest(json.dumps(decision, sort_keys=True, ensure_ascii=False))
    affected = []
    if action == "merge":
        if len(targets) < 2:
            raise ValueError("Merge requires at least two events")
        target = decision.get("target_event_id", targets[0])
        if target not in targets:
            raise ValueError("Merge target must be a reviewed event")
        event = events[target]
        event["source_item_ids"] = sorted({p for key in targets for p in events[key]["source_item_ids"]})
        event["supersedes"] = sorted(({old for key in targets for old in events[key].get("supersedes", [])} | set(targets)) - {target})
        event["history"] = [h for key in targets for h in events[key].get("history", [])]
        for key in targets:
            if key != target:
                del events[key]
        affected = [target]
    elif action == "split":
        if len(targets) != 1:
            raise ValueError("Split requires one event")
        target = targets[0]
        parts = decision.get("partitions", [])
        flat = [item for group in parts for item in group]
        if len(parts) < 2 or any(not part for part in parts) or len(flat) != len(set(flat)) or set(flat) != set(events[target]["source_item_ids"]):
            raise ValueError("Split must partition every member exactly once")
        original = copy.deepcopy(events[target])
        for index, group in enumerate(parts):
            key = target if index == 0 else "evt-" + digest(target + decision_hash + str(index))[:24]
            events[key] = {**copy.deepcopy(original), "event_id": key, "source_item_ids": sorted(group), "split_from": target}
            if index:
                events[key].pop("supersedes", None)
            affected.append(key)
    elif action == "assess":
        if len(targets) != 1:
            raise ValueError("Assessment requires one event")
        event = events[targets[0]]
        override = decision.get("assessment", {})
        if set(override) - {"priority", "evidence_status", "relevance", "impact", "urgency", "independent_groups", "confirmation_scope"}:
            raise ValueError("Unknown assessment field")
        if override.get("priority", "track") not in PRIORITIES or override.get("evidence_status", "needs_verification") not in EVIDENCE_STATES:
            raise ValueError("Unsupported priority or evidence state")
        refs = decision.get("evidence_refs", [])
        if not refs or not set(refs) <= set(event["source_item_ids"]):
            raise ValueError("Assessment needs supporting source item references")
        if override.get("evidence_status") in {"confirmed", "corroborated"} and not override.get("confirmation_scope"):
            raise ValueError("Confirmation must be scoped to a specific claim")
        groups = override.get("independent_groups", [])
        members = [m for group in groups for m in group]
        if any(not g for g in groups) or len(set(members)) != len(members) or not set(members) <= set(refs):
            raise ValueError("Independence groups must be disjoint supported references")
        if override.get("evidence_status") == "corroborated" and len(groups) < 2:
            raise ValueError("Corroboration requires independently reviewed groups")
        if override.get("priority") == "immediate" and not (override.get("relevance", {}).get("enterprise_affected") is True and (override.get("evidence_status") == "confirmed" or override.get("urgency", {}).get("active_enterprise_incident") is True)):
            raise ValueError("Immediate triage needs reviewed enterprise applicability and active/confirmed evidence")
        if decision.get("publish_assessment") is not True:
            raise ValueError("Public assessment requires explicit publish_assessment=true; keep private enterprise analysis outside this feed")
        public = {k: override[k] for k in ("priority", "evidence_status", "independent_groups") if k in override}
        for field, levels in (("relevance", {"unknown", "relevant", "not_relevant"}), ("impact", {"unknown", "low", "moderate", "high"}), ("urgency", {"unknown", "asset_check", "active", "monitor"})):
            if field in override:
                value = override[field]
                if not isinstance(value, dict) or value.get("level") not in levels:
                    raise ValueError("Invalid assessment dimension: " + field)
                public[field] = {"level": value["level"]}
                flag = {"relevance": "enterprise_affected", "urgency": "active_enterprise_incident"}.get(field)
                if flag and flag in value:
                    if value[flag] is not None and type(value[flag]) is not bool:
                        raise ValueError("Assessment flags must be boolean or null")
                    public[field][flag] = value[flag]
        if "confirmation_scope" in override:
            scope = override["confirmation_scope"]
            # Only exact, already public source excerpts may be published as scope.
            if not isinstance(scope, dict) or set(scope) != {"source_item_id", "excerpt"} or scope["source_item_id"] not in refs or not isinstance(scope["excerpt"], str) or not scope["excerpt"].strip():
                raise ValueError("Confirmation scope needs a public source item and exact excerpt")
            public["confirmation_scope"] = scope
        public["review_evidence_refs"] = refs
        event["reviewed_assessment"] = public
        affected = targets
    else:
        raise ValueError("Unknown decision action")
    for key in affected:
        event = events[key]
        event["version"] += 1
        event.setdefault("history", []).append({"action": action, "decision_hash": decision_hash, "at": decision["at"], "version": event["version"], "reason_code": "HUMAN_REVIEW_PRIVATE_REASON_RETAINED"})
        if action != "assess":
            event.pop("reviewed_assessment", None)  # membership changes invalidate old scope


def build(feed, previous=None, decisions=None):
    previous = previous or {}
    posts = {item_id(p): p for p in feed["posts"]}
    events = {}
    assigned = set()
    for old in previous.get("events", []):
        retained = [key for key in old["source_item_ids"] if key in posts]
        if retained:
            event = copy.deepcopy(old)
            event["source_item_ids"] = retained
            if retained != old["source_item_ids"]:
                event.pop("reviewed_assessment", None)
            events[event["event_id"]] = event
            assigned.update(retained)
    for key in sorted(set(posts) - assigned):
        eid = "evt-" + digest(key)[:24]
        events[eid] = {"event_id": eid, "version": 1, "source_item_ids": [key], "history": []}
    # Only signatures written by this formula can say whether content changed.
    comparable = previous.get("signature_version") == SIGNATURE_VERSION
    for event in events.values():
        signature = material_signature([posts[k] for k in event["source_item_ids"]])
        if comparable and event.get("content_signature") and event["content_signature"] != signature:
            event["version"] += 1
            event.pop("reviewed_assessment", None)
            event["history"].append({"action": "content_changed", "at": datetime.now(timezone.utc).isoformat(), "version": event["version"], "reason_code": "REASSESSMENT_REQUIRED"})
        event["content_signature"] = signature
    applied = dict(previous.get("applied_decisions", {}))
    for decision in decisions or []:
        fingerprint = digest(json.dumps(decision, sort_keys=True, ensure_ascii=False))
        token = digest(decision.get("id", ""))
        if token in applied:
            if applied[token] != fingerprint:
                raise ValueError("Applied decision was edited; append a new decision instead")
            continue
        apply_decision(decision, events)
        applied[token] = fingerprint
    for event in events.values():
        items = [posts[k] for k in event["source_item_ids"]]
        event["content_signature"] = material_signature(items)
        assessment = assess(items)
        if event.get("reviewed_assessment"):
            override = event["reviewed_assessment"]
            assessment.update({k: v for k, v in override.items() if k not in {"independent_groups"}})
            assessment.update(human_override=True, independent_confirmation_count=len(override.get("independent_groups", [])))
            assessment["reason_codes"] = ["MANUAL_OVERRIDE", "REVIEW_EVIDENCE_SCOPED"]
            scope = override.get("confirmation_scope")
            if scope and scope["excerpt"] not in posts[scope["source_item_id"]].get("text", ""):
                raise ValueError("Confirmation scope must quote an exact public source excerpt")
        entities, countries = [], []
        for post in items:
            e, c = roles(post)
            entities.extend(e)
            countries.extend(c)
        event.update(title=items[0].get("text", "")[:200], assessment=assessment, entities=entities, country_roles=countries,
                     source_count=len({p["handle"] for p in items}), observation_count=len(items),
                     event_type="vulnerability_advisory" if any(p.get("enrichment", {}).get("advisory") for p in items) else "reported_security_event",
                     timeline=[{"source_item_id": item_id(p), "published_at": p.get("created_at"), "observed_at": p.get("source_item", {}).get("first_seen_at"), "status": p.get("evidence_status")} for p in sorted(items, key=lambda p: p.get("created_at", ""))],
                     event_time=None, event_time_basis="publication_time_is_not_incident_time")
        event["cves"] = sorted({r["cve"] for p in items for r in p.get("enrichment", {}).get("cves", [])})
    pairs, total = candidates(list(posts.values()))
    return {"schema_version": 1, "parser_version": PARSER_VERSION, "rules_version": feed["rules_version"], "assessment_version": EVENT_VERSION,
            "signature_version": SIGNATURE_VERSION,
            "feed_hash": digest(json.dumps(feed, sort_keys=True, ensure_ascii=False)), "generated_at": datetime.now(timezone.utc).isoformat(),
            "mode": "shadow_candidates_manual_merge_only", "automatic_merge_enabled": False,
            "events": sorted(events.values(), key=lambda e: e["event_id"]), "candidates": pairs, "candidate_total": total,
            "candidates_truncated": total > MAX_CANDIDATES, "applied_decisions": applied,
            "evaluation": {"human_reviewed_pairs": 0, "precision": None, "recall": None, "auto_merge_gate": "not_evaluated"}}


def evaluate(result, labels):
    """Sample metrics only; labels must include both candidate and noncandidate pairs."""
    proposed = {tuple(sorted(p["source_item_ids"])) for p in result["candidates"] if p["recommendation"] == "review_merge"}
    known = {k for e in result["events"] for k in e["source_item_ids"]}
    seen, tp, fp, fn = set(), 0, 0, 0
    for row in labels:
        pair = tuple(sorted(row.get("source_item_ids", [])))
        if len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= known or pair in seen:
            raise ValueError("Review pairs must be unique current source items")
        if type(row.get("same_event")) is not bool or not row.get("reviewer") or not row.get("reason") or not timestamp(row.get("at")):
            raise ValueError("Pair labels require human reviewer, reason, at and boolean same_event")
        seen.add(pair)
        predicted, actual = pair in proposed, row["same_event"]
        tp += int(predicted and actual)
        fp += int(predicted and not actual)
        fn += int(not predicted and actual)
    return {"human_reviewed_pairs": len(seen), "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None, "true_positive": tp, "false_positive": fp,
            "false_negative": fn, "scope": "reviewed_sample_only; recall_requires_noncandidate_pairs",
            "auto_merge_gate": "manual_only_pending_representative_review", "candidate_truncation": result["candidates_truncated"]}


def validate(result, feed):
    if result.get("feed_hash") != digest(json.dumps(feed, sort_keys=True, ensure_ascii=False)):
        raise ValueError("Events are stale: rebuild after updating feed")
    if result.get("automatic_merge_enabled") is not False or result.get("assessment_version") != EVENT_VERSION:
        raise ValueError("Unsupported event policy")
    members = [k for event in result["events"] for k in event["source_item_ids"]]
    if len(members) != len(set(members)) or set(members) != {item_id(p) for p in feed["posts"]}:
        raise ValueError("Every source item must belong to exactly one event")
    ids = [e["event_id"] for e in result["events"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate event identity")
    for event in result["events"]:
        a = event["assessment"]
        if event["version"] < 1 or a["priority"] not in PRIORITIES or a["evidence_status"] not in EVIDENCE_STATES:
            raise ValueError("Invalid assessment")
        if not a["human_override"] and a["independent_confirmation_count"] != 0:
            raise ValueError("Independence requires human evidence review")
        if set(a["source_item_ids"]) != set(event["source_item_ids"]) or event["observation_count"] != len(event["source_item_ids"]):
            raise ValueError("Assessment references differ from event membership")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--decisions", type=Path, help="Private append-only review decisions; not included in public releases")
    parser.add_argument("--labels", type=Path, help="Private human pair reviews, including noncandidate pairs")
    parser.add_argument("--worksheet", type=Path, help="Write an unlabelled candidate review worksheet (never overwrites)")
    args = parser.parse_args()
    feed = json.loads((ROOT / "data/feed.json").read_text(encoding="utf-8"))
    target = ROOT / "data/events.json"
    old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    decisions = json.loads(args.decisions.read_text(encoding="utf-8")) if args.decisions else []
    result = build(feed, old, decisions)
    result["feed_file_hash"] = digest((ROOT / "data/feed.json").read_text(encoding="utf-8"))
    if args.labels:
        result["evaluation"] = evaluate(result, json.loads(args.labels.read_text(encoding="utf-8")))
    if args.worksheet:
        with args.worksheet.open("x", encoding="utf-8") as handle:
            json.dump([{**p, "same_event": None, "reviewer": "", "reason": "", "at": ""} for p in result["candidates"]], handle, ensure_ascii=False, indent=2)
    validate(result, feed)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(target)
    if __package__:
        from .build_reader import write as write_reader
    else:
        from build_reader import write as write_reader
    write_reader(feed, result)
    print(f"Events: {len(result['events'])}; candidate pairs: {result['candidate_total']}; automatic merging disabled")


if __name__ == "__main__":
    main()
