"""Version-bound lightweight reader index, lazy detail chunks and latest-event RSS."""
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from email.utils import format_datetime
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
READER_VERSION = "2026-09-20.3"
CHUNK_SIZE = 25
SITE = "https://chinchiang.github.io/DarkWebInfoFetch/"


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def create(feed, events, previous=None):
    posts = {p["source_item"]["source_item_id"]: p for p in feed["posts"]}
    snapshot = hashlib.sha256(encoded([READER_VERSION, events, feed])).hexdigest()[:24]
    rows, files = [], {}
    ordered = sorted(events["events"], key=lambda e: e["event_id"])
    for offset in range(0, len(ordered), CHUNK_SIZE):
        group = ordered[offset:offset + CHUNK_SIZE]
        ids = {k for e in group for k in e["source_item_ids"]}
        payload = {"schema_version": 1, "reader_version": READER_VERSION, "parser_version": events["parser_version"], "rules_version": events["rules_version"], "snapshot": snapshot, "events": group,
                   "posts": [posts[k] for k in sorted(ids)],
                   "candidates": [p for p in events["candidates"] if ids.intersection(p["source_item_ids"])]}
        blob = encoded(payload)
        name = "detail-" + hashlib.sha256(blob).hexdigest()[:24] + ".json"
        files[name] = blob
        for event in group:
            items = [posts[k] for k in event["source_item_ids"]]
            dates = sorted(utc(p["created_at"]) for p in items if p.get("created_at"))
            changes = [utc(h["at"]) for h in event["history"] if h.get("at")]
            rows.append({"event_id": event["event_id"], "version": event["version"], "title": event["title"],
                         "title_zh": (items[0].get("text_zh") or "")[:200], "priority": event["assessment"]["priority"],
                         "evidence_status": event["assessment"]["evidence_status"],
                         "published_at": dates[-1] if dates else None,
                         "updated_at": max(dates + changes) if dates or changes else None,
                         "source_item_ids": event["source_item_ids"], "supersedes": event.get("supersedes", []),
                         "sources": sorted({p["handle"] for p in items}), "cves": event["cves"],
                         "entities": sorted({e["name"] for e in event["entities"]}), "detail": name})
    current = {r["event_id"] for r in rows}
    aliases = {alias: row["event_id"] for row in rows for alias in row["supersedes"] if alias not in current}
    old_ids = {r["event_id"] for r in (previous or {}).get("rows", [])} | set((previous or {}).get("retired_ids", [])) | set((previous or {}).get("aliases", {}))
    index = {"schema_version": 1, "reader_version": READER_VERSION, "source_health": feed.get("source_health"), "snapshot": snapshot, "generated_at": events["generated_at"],
             "fetched_at": feed.get("fetched_at"), "rules_version": events["rules_version"],
             "assessment_version": events["assessment_version"], "parser_version": events["parser_version"],
             "feed_hash": events["feed_hash"], "rows": rows, "aliases": aliases,
             "retired_ids": sorted(old_ids - current - set(aliases)),
             "candidate_total": events["candidate_total"], "evaluation": events["evaluation"],
             "files": {name: hashlib.sha256(blob).hexdigest() for name, blob in files.items()}}
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    for tag, text in (("title", "DARKWATCH latest events"), ("link", SITE + "events.html"),
                      ("description", "Unverified reports are not confirmed incidents. Snapshot " + snapshot),
                      ("generator", "DARKWATCH reader/" + READER_VERSION + " parser/" + events["parser_version"] + " rules/" + events["rules_version"] + " assessment/" + events["assessment_version"] + " snapshot/" + snapshot)):
        ET.SubElement(channel, tag).text = text
    for row in sorted(rows, key=lambda r: (r["updated_at"] or "", r["event_id"]), reverse=True)[:100]:
        item = ET.SubElement(channel, "item")
        ET.SubElement(item, "title").text = row["title"]
        url = SITE + "events.html#event=" + row["event_id"]
        ET.SubElement(item, "link").text = url
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = row["event_id"] + ":v" + str(row["version"])
        ET.SubElement(item, "description").text = "Evidence: " + row["evidence_status"] + "; priority: " + row["priority"] + "; snapshot: " + snapshot + ("; Source: RansomLook / CC BY 4.0" if "ransomlook" in row["sources"] else "")
        if row["updated_at"]:
            ET.SubElement(item, "pubDate").text = format_datetime(datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00")))
    files["latest.xml"] = ET.tostring(rss, encoding="utf-8", xml_declaration=True)
    index["files"]["latest.xml"] = hashlib.sha256(files["latest.xml"]).hexdigest()
    files["index.json"] = encoded(index)
    return index, files


def write(feed, events, root=ROOT):
    directory = Path(root) / "data/reader"
    directory.mkdir(parents=True, exist_ok=True)
    previous = json.loads((directory / "index.json").read_text(encoding="utf-8")) if (directory / "index.json").exists() else {}
    index, files = create(feed, events, previous)
    for name, blob in files.items():
        temp = directory / (name + ".tmp")
        temp.write_bytes(blob)
        temp.replace(directory / name)
    for path in directory.glob("detail-*.json"):
        if re.fullmatch(r"detail-[a-f0-9]{24}\.json", path.name) and path.name not in files and path.resolve().parent == directory.resolve():
            path.unlink()
    return index


def validate(root, feed, events):
    directory = Path(root) / "data/reader"
    current = json.loads((directory / "index.json").read_text(encoding="utf-8"))
    expected, files = create(feed, events, current)
    if any(path.name not in files for path in directory.glob("detail-*.json")):
        raise ValueError("Orphan reader detail, run build_events.py")
    if current != expected:
        raise ValueError("Reader index is stale; run build_events.py")
    for name, blob in files.items():
        if (directory / name).read_bytes() != blob:
            raise ValueError("Reader artifact mismatch: " + name)


if __name__ == "__main__":
    write(json.loads((ROOT / "data/feed.json").read_text(encoding="utf-8")), json.loads((ROOT / "data/events.json").read_text(encoding="utf-8")))
