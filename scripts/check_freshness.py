"""Independent read-only stale-pipeline probe, usable from any external scheduler."""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .evidence import timestamp
    from .record_publication import PUBLICATION_FILE, load as load_publication
else:
    from evidence import timestamp
    from record_publication import PUBLICATION_FILE, load as load_publication


def check(feed, now=None, max_hours=26):
    now = now or datetime.now(timezone.utc)
    stamp = timestamp(feed.get("last_successful_fetch_at") or feed.get("fetched_at") or feed.get("generated_at"))
    if stamp is None or (stamp - now).total_seconds() > 300:
        return ["Missing or invalid fetch timestamp"]
    failures = []
    if (now - stamp).total_seconds() > max_hours * 3600:
        failures.append("Fetch pipeline is stale; a rebuild does not refresh it")
    if feed.get("source_health") in {"down", "degraded"}:
        failures.append("Source collection is " + feed["source_health"])
    for source in feed.get("source_registry", {}).get("sources", []):
        if source.get("status") != "active":
            continue
        record = feed.get("source_freshness", {}).get(source["source_id"], {})
        at = timestamp(record.get("last_success_at"))
        if at and (now - at).total_seconds() > source.get("endpoint_stale_after_hours", max_hours) * 3600:
            failures.append(source["source_id"] + ": endpoint stale")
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
        return []
    now = now or datetime.now(timezone.utc)
    published = timestamp(record["latest"]["published_at"])
    if published is None:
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
                        help="Deploy write-back to check in file mode; skipped when absent")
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
