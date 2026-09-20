"""Independent read-only stale-pipeline probe, usable from any external scheduler."""
import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .evidence import timestamp
else:
    from evidence import timestamp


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", help="Public HTTPS feed URL for an external monitor")
    parser.add_argument("--file", type=Path, default=Path(__file__).resolve().parents[1] / "data/feed.json")
    args = parser.parse_args()
    if args.url:
        if not args.url.startswith("https://"):
            raise SystemExit("Probe URL must use HTTPS")
        with urllib.request.urlopen(args.url, timeout=20) as response:
            body = response.read(16 * 1024 * 1024 + 1)
            if len(body) > 16 * 1024 * 1024:
                raise ValueError("Feed too large")
            feed = json.loads(body)
    else:
        feed = json.loads(args.file.read_text(encoding="utf-8"))
    errors = check(feed)
    print("\n".join(errors) if errors else "Freshness probe passed")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
