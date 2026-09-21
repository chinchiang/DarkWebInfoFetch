"""Record a successful public deployment in data/publication.json.

The release artifact is built before anything is deployed, so the feed and
manifest inside it carry `published_at: null`: at build time nobody knows
whether the deploy will succeed, and stamping a time then would be the exact
"validation failed but it still counts as published" mistake the release
gate exists to prevent. This script runs after `actions/deploy-pages` has
returned success and writes what is now known: which release went live, the
fetch it carried, and when. Nothing here touches the feed, events or reader
files, whose hashes chain together and must not change after the fact.

`fetch_feed.py` reads the record back on a rebuild and fills the feed's
`published_at` only when the record names that exact fetch; the freshness
watchdog fails when no publication has been recorded for too long, which is
the signal that was missing when publish.yml sat red for a day unnoticed.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .evidence import timestamp
else:
    from evidence import timestamp

ROOT = Path(__file__).resolve().parents[1]
PUBLICATION_FILE = ROOT / "data" / "publication.json"
SCHEMA_VERSION = 1
HISTORY_LIMIT = 30
FIELDS = ("published_at", "release_id", "feed_fetched_at", "head_sha", "page_url", "run_url")


def validate_record(doc):
    """Errors for a publication document; empty when it is well formed."""
    errors = []
    if not isinstance(doc, dict) or doc.get("schema_version") != SCHEMA_VERSION:
        return ["publication schema_version must be " + str(SCHEMA_VERSION)]
    latest = doc.get("latest")
    history = doc.get("history")
    if not isinstance(latest, dict) or not isinstance(history, list) or not history:
        return ["publication must carry a latest entry and a non-empty history"]
    if history[0] != latest:
        errors.append("publication latest must equal the newest history entry")
    if len(history) > HISTORY_LIMIT:
        errors.append(f"publication history exceeds {HISTORY_LIMIT} entries")
    previous = None
    for index, entry in enumerate(history):
        if not isinstance(entry, dict) or set(entry) != set(FIELDS):
            errors.append(f"publication history[{index}] must carry exactly {', '.join(FIELDS)}")
            continue
        published = timestamp(entry["published_at"])
        fetched = timestamp(entry["feed_fetched_at"])
        if published is None or fetched is None:
            errors.append(f"publication history[{index}] timestamps must be timezone-aware")
            continue
        if published < fetched:
            errors.append(f"publication history[{index}] was published before its feed was fetched")
        if previous is not None and published > previous:
            errors.append("publication history must be newest first")
        previous = published
        for field in ("release_id", "head_sha"):
            if not isinstance(entry[field], str) or not entry[field].isalnum():
                errors.append(f"publication history[{index}] {field} must be alphanumeric")
        for field in ("page_url", "run_url"):
            if not isinstance(entry[field], str) or not entry[field].startswith("https://"):
                errors.append(f"publication history[{index}] {field} must be an HTTPS URL")
    return errors


def load(path=None):
    """The record, or None when nothing has been published since it was introduced."""
    path = Path(path or PUBLICATION_FILE)
    if not path.exists():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_record(doc)
    if errors:
        raise ValueError("; ".join(errors))
    return doc


def publications_of(doc, fetched_at):
    """Every recorded deploy of the fetch made at `fetched_at`, newest first.

    One fetch can go live more than once: a rebuild (a rules change, a
    source put on hold) republishes the same fetched_at under a new release
    id. The first attempt to validate that case demanded the feed's
    published_at equal the *latest* record and failed the record job the
    moment a fetch was published a second time.
    """
    if not doc or not fetched_at:
        return []
    return [e for e in doc["history"] if e["feed_fetched_at"] == fetched_at]


def published_at_for(fetched_at, path=None):
    """When the feed fetched at `fetched_at` first went live, or None.

    A record for a different fetch is not evidence about this one: a rebuild
    of newer data has not been deployed just because older data was. Of
    several deploys of the same fetch the earliest is the answer to "when
    was this content published"; later ones are re-releases of it.
    """
    try:
        doc = load(path)
    except (ValueError, OSError):
        return None
    matches = publications_of(doc, fetched_at)
    return matches[-1]["published_at"] if matches else None


def feed_publication_errors(feed, doc):
    """Why the feed's published_at disagrees with the record, if it does.

    A feed may claim published_at only for a deploy the record actually
    holds for that exact fetch -- any of them, not just the newest.
    """
    claimed = feed.get("published_at")
    if claimed is None:
        return []
    if doc is None:
        return ["feed claims published_at but no publication record exists"]
    if claimed not in {e["published_at"] for e in publications_of(doc, feed.get("fetched_at"))}:
        return ["feed published_at does not match any recorded publication of this fetch"]
    return []


def record(entry, path=None, now=None):
    """Prepend `entry` to the record at `path`, validating before writing."""
    entry = {field: entry[field] for field in FIELDS}
    published = timestamp(entry["published_at"])
    now = now or datetime.now(timezone.utc)
    if published is None or (published - now).total_seconds() > 300:
        raise ValueError("published_at must be a timezone-aware timestamp that is not in the future")
    path = Path(path or PUBLICATION_FILE)
    existing = load(path) or {"schema_version": SCHEMA_VERSION, "latest": None, "history": []}
    history = [e for e in existing["history"] if e["release_id"] != entry["release_id"] or e["published_at"] != entry["published_at"]]
    doc = {"schema_version": SCHEMA_VERSION, "latest": entry, "history": [entry, *history][:HISTORY_LIMIT]}
    errors = validate_record(doc)
    if errors:
        raise ValueError("; ".join(errors))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return doc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for field in FIELDS:
        parser.add_argument("--" + field.replace("_", "-"), required=True)
    parser.add_argument("--file", type=Path, default=PUBLICATION_FILE)
    args = parser.parse_args(argv)
    doc = record({field: getattr(args, field) for field in FIELDS}, path=args.file)
    latest = doc["latest"]
    print(f"[publication] release {latest['release_id']} (fetch {latest['feed_fetched_at']}) "
          f"recorded as published at {latest['published_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
