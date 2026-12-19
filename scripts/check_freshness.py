"""Independent read-only stale-pipeline probe, usable from any external scheduler."""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .fetch_feed import polled_accounts
    from .evidence import timestamp
    from .record_publication import PUBLICATION_FILE, load as load_publication
else:
    from fetch_feed import polled_accounts
    from evidence import timestamp
    from record_publication import PUBLICATION_FILE, load as load_publication


def check(feed, now=None, max_hours=26):
    now = now or datetime.now(timezone.utc)
    if not isinstance(feed, dict):
        return ["Invalid feed"]
    stamp = timestamp(feed.get("last_successful_fetch_at", feed.get("fetched_at")))
    failures = []
    if stamp is None or (stamp - now).total_seconds() > 300:
        failures.append("Missing or invalid fetch timestamp")
    elif (now - stamp).total_seconds() > max_hours * 3600:
        failures.append("Fetch pipeline is stale; a rebuild does not refresh it")
    if feed.get("source_health") != "ok":
        failures.append(f"Source collection is {feed.get('source_health', 'unknown')}")

    # A truncated snapshot cannot define its own set of required checks.
    expected = {account["handle"] for account in polled_accounts()}
    registry = feed.get("source_registry")
    sources = registry.get("sources") if isinstance(registry, dict) else None
    if not isinstance(sources, list) or not all(
        isinstance(s, dict) and isinstance(s.get("source_id"), str) for s in sources
    ):
        return failures + ["Missing or invalid source registry"]
    active = {s["source_id"] for s in sources if s.get("status") == "active"}
    if not expected or active != expected or len({s["source_id"] for s in sources}) != len(sources):
        failures.append("Source registry does not match active roster")
    records = feed.get("source_freshness")
    if not isinstance(records, dict):
        return failures + ["Missing or invalid source freshness records"]
    for source in sources:
        handle = source["source_id"]
        if handle not in expected:
            continue
        record = records.get(handle)
        at = timestamp(record.get("last_success_at")) if isinstance(record, dict) else None
        limit = source.get("endpoint_stale_after_hours", max_hours)
        if type(limit) not in (int, float) or not 0 < limit <= max_hours:
            failures.append(handle + ": invalid freshness threshold")
        elif at is None or (at - now).total_seconds() > 300:
            failures.append(handle + ": missing or invalid last_success_at")
        elif (now - at).total_seconds() > limit * 3600:
            failures.append(handle + ": endpoint stale")
    return failures


def check_publication(record, now=None, max_hours=26):
    """Errors when the last recorded deploy is too old to trust the site.

    Separate from check() on purpose: the release gate calls check() on the
    candidate feed and must not refuse to build because the previous publish
    is stale -- that would make a broken publish impossible to recover from.
    This is for the watchdog, which asks the other question: whatever the
    repo holds, did any of it actually go live recently?
    """
    if record is None:
        return ["Missing publication record"]
    now = now or datetime.now(timezone.utc)
    published = timestamp(record["latest"]["published_at"])
    if published is None or (published - now).total_seconds() > 300:
        return ["Publication record carries an invalid timestamp"]
    if (now - published).total_seconds() > max_hours * 3600:
        return [f"No successful publication recorded in the last {max_hours} hours; "
                "the site may be serving stale data even though fetches succeed"]
    return []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Public HTTPS feed URL for an external monitor")
    parser.add_argument("--file", type=Path, default=Path(__file__).resolve().parents[1] / "data/feed.json")
    parser.add_argument("--publication", type=Path, default=PUBLICATION_FILE,
                        help="Deploy write-back to check in file mode; required in file mode")
    args = parser.parse_args()
    if args.url:
        if not args.url.startswith("https://"):
            raise SystemExit("Probe URL must use HTTPS")
        with urllib.request.urlopen(args.url, timeout=20) as response:
            # urlopen follows redirects, so the HTTPS check above only
            # covers the first hop; a probe that ends on plain HTTP is not
            # evidence about the HTTPS site.
            if not response.geturl().startswith("https://"):
                raise SystemExit(f"Probe was redirected off HTTPS: {response.geturl()}")
            body = response.read(16 * 1024 * 1024 + 1)
            if len(body) > 16 * 1024 * 1024:
                raise ValueError("Feed too large")
            feed = json.loads(body)
    else:
        feed = json.loads(args.file.read_text(encoding="utf-8"))
    errors = check(feed)
    if not args.url:
        try:
            errors += check_publication(load_publication(args.publication))
        except ValueError as exc:
            errors.append("Publication record is malformed: " + str(exc))
    print("\n".join(errors) if errors else "Freshness probe passed")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
