"""Minimal fresh snapshot for release and monitor tests."""
from scripts.fetch_feed import polled_accounts


def fresh_snapshot(stamp):
    handles = [account["handle"] for account in polled_accounts()]
    return {
        "generated_at": stamp, "fetched_at": stamp, "source_health": "ok",
        "source_registry": {"sources": [{"source_id": h, "status": "active"} for h in handles]},
        "source_freshness": {h: {"last_success_at": stamp} for h in handles},
    }
