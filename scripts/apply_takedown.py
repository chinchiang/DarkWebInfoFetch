"""Apply a verified request locally. Never commit, publish or accept issue text."""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone

if __package__:
    from . import fetch_feed as feed
else:
    import fetch_feed as feed


def register(post_key, reason):
    key = post_key.lower()
    blocked = feed.load_takedowns()
    if key in blocked[0]:
        return  # A failed rebuild can be retried.
    matches = [p for p in feed.load_existing()["posts"] if feed.post_key(p).lower() == key]
    if len(matches) != 1:
        raise ValueError("Expected one current post. Verify the public key before applying.")
    doc = json.loads(feed.TAKEDOWN_FILE.read_text(encoding="utf-8"))
    doc["takedowns"].append({"post_key": key, "reason": reason,
                             "requested_at": datetime.now(timezone.utc).date().isoformat()})
    errors = feed.validate_takedowns(doc)
    if errors:
        raise ValueError("; ".join(errors))
    feed.write_atomic(feed.TAKEDOWN_FILE, json.dumps(doc, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("post_key")
    parser.add_argument("--reason", choices=feed.TAKEDOWN_REASONS, required=True)
    args = parser.parse_args()
    register(args.post_key, args.reason)
    for command in (["fetch_feed.py", "--rebuild-only"], ["enrich_feed.py"],
                    ["build_events.py"], ["validate_data.py"]):
        subprocess.run([sys.executable, "scripts/" + command[0], *command[1:]],
                       cwd=feed.ROOT, check=True)
    print("Local removal validated. Review the diff and deploy through the publication workflow.")


if __name__ == "__main__":
    main()
