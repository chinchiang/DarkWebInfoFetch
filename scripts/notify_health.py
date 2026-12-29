#!/usr/bin/env python3
"""Notify maintainers when tracked accounts have consecutive fetch failures.

Reads data/feed.json (written by fetch_feed.py) and opens or updates a
single GitHub Issue that summarises source health. Designed to run from
GitHub Actions after every fetch; uses only the Python standard library.

Thresholds (consecutive failed runs, ~2 runs/day):
  WARN  = 5   (~2.5 days)  → appear in the health report
  ALERT = 10  (~5 days)    → treated as high-priority in the report

Behaviour:
  - No account at WARN+ and a fresh feed → close the health issue if one is open,
    otherwise do nothing; an alert that cannot clear itself stops being an alert
  - Any account at WARN+                 → create or update the persistent health issue
  - A feed older than STALE_AFTER_HOURS  → likewise, even with every account healthy:
    the accounts were healthy when the file was written, which is the point
  - A run that failed before committing (PIPELINE_STATUS != success) → likewise,
    and it never closes the issue: the file on disk is either the last commit or
    this run's uncommitted output, so it looks fresh while nothing was published
  - Sources that answer but publish nothing are reported apart from sources that
    cannot be fetched, because only one of the two is fixed by a retry
  - Uses a fixed issue title so the same issue is reused across runs
  - Requires GITHUB_TOKEN with issues:write (provided by Actions)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEED_FILE = ROOT / "data" / "feed.json"

# Thresholds (consecutive failures)
WARN_THRESHOLD = 5
ALERT_THRESHOLD = 10

# The feed is refreshed twice a day. If it has not moved for longer than
# this, the pipeline itself is broken -- an outage the per-account report
# cannot see, because it reads the very file that stopped updating.
STALE_AFTER_HOURS = 26

# A source that answers and publishes nothing needs a different fix from one
# that cannot be reached, so they do not share a table under one remedy. These
# two statuses mean the transport worked: the feed parsed, and either its newest
# item is already past the retention window or it has no items at all. Retrying
# those is free and useless; the answer is retirement, or patience. Every other
# failure -- an HTTP status, a TLS or DNS error, no response at all -- is a fetch
# that never got a body, and there the URL list is the thing to go and check.
PUBLISHER_QUIET = {"stale_feed", "empty"}

# GitHub identity — resolve from GITHUB_REPOSITORY env (set by Actions) so
# forks work without editing; falls back to the canonical repo for local runs.
_GITHUB_REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "").strip()
if _GITHUB_REPOSITORY and "/" in _GITHUB_REPOSITORY:
    OWNER, REPO = _GITHUB_REPOSITORY.split("/", 1)
else:
    OWNER, REPO = "chinchiang", "DarkWebInfoFetch"
ISSUE_TITLE = "DARK//WATCH — Source health status"
API_BASE = f"https://api.github.com/repos/{OWNER}/{REPO}"

# The title alone used to identify the issue. Anyone can open an issue with
# that title on a public repository, and this script would then overwrite and
# close theirs while the real alert went wherever they chose. Only an issue
# this workflow's own identity opened is the health issue. Set
# HEALTH_ISSUE_AUTHOR when running with a personal token.
ISSUE_AUTHOR = os.environ.get("HEALTH_ISSUE_AUTHOR", "").strip() or "github-actions[bot]"

USER_AGENT = "DarkWebInfoFetch-health/1.0 (github.com/chinchiang/DarkWebInfoFetch)"


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pipeline_failure() -> str | None:
    """The failing job status this step was told about, or None.

    fetch.yml runs this step with `if: always()` and passes `job.status`. On a
    failed run the feed on disk says nothing about whether anything shipped: it
    is the last committed file, or this run's output that never got committed,
    and either way it reads as fresh. 2026-09-23 lost two runs to a failing
    test and this step reported "all accounts healthy and the feed is fresh"
    both times -- and on that branch it closes the health issue.
    Unset (a local run, or an older workflow) means success.
    """
    status = os.environ.get("PIPELINE_STATUS", "").strip().lower()
    return status if status and status != "success" else None


def load_feed() -> dict:
    if not FEED_FILE.exists():
        log(f"[health] {FEED_FILE} not found — nothing to check")
        return {}
    try:
        return json.loads(FEED_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        log(f"[health] failed to read feed: {exc}")
        return {}


def github_request(method: str, path: str, token: str, body: dict | None = None) -> dict | list | None:
    """Minimal GitHub REST helper. Returns parsed JSON or None on failure."""
    url = f"{API_BASE}{path}"
    data = None
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
            if not raw:
                return {}
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:400]
        log(f"[health] GitHub API {method} {path} → HTTP {exc.code}: {err_body}")
        return None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        log(f"[health] GitHub API error: {exc}")
        return None


def find_open_health_issue(token: str) -> dict | None:
    """Return the open issue with the fixed title, or None."""
    # Search recent open issues (title match is exact enough for our use)
    result = github_request(
        "GET",
        "/issues?state=open&per_page=30&sort=updated",
        token,
    )
    if not isinstance(result, list):
        return None
    for issue in result:
        author = (issue.get("user") or {}).get("login")
        if (issue.get("title") == ISSUE_TITLE and "pull_request" not in issue
                and author == ISSUE_AUTHOR):
            return issue
    return None


def feed_age_hours(feed: dict) -> float | None:
    stamp = feed.get("last_successful_fetch_at") or feed.get("fetched_at") or feed.get("generated_at")
    try:
        built = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if built.tzinfo is None:
        return None
    return (datetime.now(timezone.utc) - built).total_seconds() / 3600


def build_report(feed: dict, failed: str | None = None,
                 run_url: str | None = None) -> tuple[str, list[tuple[str, int, str]], bool]:
    """
    Build markdown body and return (body, unhealthy_list, has_alert).
    unhealthy_list items are (handle, failures, status). `failed` is the job
    status of a run that did not finish (see pipeline_failure()).
    """
    failures = feed.get("account_failures") or {}
    status = feed.get("account_status") or {}
    generated = feed.get("last_successful_fetch_at") or feed.get("fetched_at") or feed.get("generated_at") or "unknown"
    source = feed.get("source", "unknown")

    unhealthy: list[tuple[str, int, str]] = []
    for handle, count in sorted(failures.items(), key=lambda x: (-x[1], x[0])):
        if count >= WARN_THRESHOLD:
            unhealthy.append((handle, count, str(status.get(handle, "unknown"))))

    has_alert = any(c >= ALERT_THRESHOLD for _, c, _ in unhealthy)
    age = feed_age_hours(feed)
    stale = age is not None and age > STALE_AFTER_HOURS
    if stale or failed:
        has_alert = True

    lines = [
        "## Source health report",
        "",
        f"- **Generated**: `{generated}` (UTC)",
        f"- **Fetch source**: `{source}`",
        f"- **Rules version**: `{feed.get('rules_version', '—')}`",
        "",
    ]

    if failed:
        where = f"[this run]({run_url})" if run_url else "the latest `Fetch threat intel feed` run"
        lines += [
            f"### 🔴 ALERT: the fetch run ended `{failed}` before committing its data",
            "",
            f"See {where}. Nothing from it reached `main`, so nothing was published; the"
            " site keeps serving the previous fetch until a run gets through. The first"
            " failing step in the log is the thing to fix -- a failing test there blocks"
            " every scheduled run until it is fixed, not only this one.",
            "",
            "The account table below comes from the feed file this run left on disk,"
            " which was never committed.",
            "",
        ]

    if stale:
        lines += [
            f"### 🔴 ALERT: the feed has not updated for {age:.0f} hours",
            "",
            f"`data/feed.json` records its last fetch freshness at `{generated}`, more than "
            f"{STALE_AFTER_HOURS}h ago. Scheduled fetches run twice a day, so the "
            "pipeline itself is failing -- check the most recent runs of "
            "`Fetch threat intel feed` in the Actions tab.",
            "",
            "Until this is resolved the site is serving stale intelligence and "
            "the account table below reflects the last successful run, not today.",
            "",
        ]

    if not unhealthy and not stale and not failed:
        lines += [
            "### Status: all clear",
            "",
            f"All {len(failures) or 'tracked'} accounts are within the healthy threshold "
            f"(consecutive failures < {WARN_THRESHOLD}).",
            "",
            "_Resolved: this issue is closed automatically. The next source "
            "that crosses the threshold opens a new one._",
            "",
        ] + _footer()
        return "\n".join(lines), [], False

    if not unhealthy:
        lines += ["_All accounts are within the healthy threshold._", ""]
        lines += _footer()
        return "\n".join(lines), [], has_alert

    quiet = [row for row in unhealthy if row[2] in PUBLISHER_QUIET]
    unreachable = [row for row in unhealthy if row[2] not in PUBLISHER_QUIET]

    if unreachable:
        lines += [
            f"### 🔌 Cannot be fetched (consecutive failures ≥ {WARN_THRESHOLD})",
            "",
            "The fetch never got a usable body from any of the source's mirrors.",
            "",
        ] + _table(unreachable) + [
            "",
            "**What to do**",
            "",
            "1. Open the feed URLs listed for that source in `ACCOUNTS` (`scripts/fetch_feed.py`)"
            " in a browser, and check whether the publisher still offers a feed at all.",
            "2. If it moved, update that source's `feeds` list — sources are tried in order,"
            " so a replacement can be added ahead of the old URL.",
            "3. Common causes: the publisher moved or retired its feed, a TLS/DNS failure on the"
            " runner, rate limiting, or the site serving an HTML error page instead of XML.",
            "",
        ]

    if quiet:
        lines += [
            f"### 🕯 Answering, publishing nothing (consecutive failures ≥ {WARN_THRESHOLD})",
            "",
            "These are not outages. The feed was reached and parsed; there is simply nothing in"
            " it that can reach the page, so **a retry will not fix them** and the failure"
            " counter will keep climbing until someone decides.",
            "",
        ] + _table(quiet) + [
            "",
            "- `stale_feed` — the feed parsed, but its newest item is already older than the"
            " retention window, so every post it offers is dropped. The publisher has stopped."
            " The fix is retirement.",
            "- `empty` — the feed parsed and contained no items at all. For a low-volume source"
            " that can be normal for a few days; past ALERT it is the same conclusion.",
            "",
            "**What to do**",
            "",
            "1. Check the source's own site for a newer post than the feed admits to — some"
            " publishers keep serving a frozen feed long after they move.",
            "2. Otherwise move the entry from `ACCOUNTS` to `RETIRED_ACCOUNTS` with a `reason`."
            " Do not delete it: retired handles stay in `ALL_ACCOUNTS` for the roster, the"
            " source registry and the evaluation corpus. Retirement removes their posts from"
            " the public feed on the next run, and drops them from `accounts_total` so a"
            " permanently dead source cannot hold `source_health` at degraded for ever.",
            "",
        ]

    lines += [
        "### Notes",
        "",
        "- Failures are counted across scheduled runs (normally 2×/day).",
        f"- **WARN** (≥ {WARN_THRESHOLD}) ≈ 2–3 days of continuous failure.",
        f"- **ALERT** (≥ {ALERT_THRESHOLD}) ≈ 5 days — consider temporary removal or investigation.",
        "- Historical posts are retained even when a source is failing.",
        "- After a fix, the next successful fetch resets that source's counter to 0. Which sources"
        " were failing on any past run is recorded per snapshot in `data/metrics.jsonl`"
        " (`failing`), because the counter resets and therefore cannot show a source that"
        " alternates between working and not.",
        "",
    ] + _footer()
    return "\n".join(lines), unhealthy, has_alert


def _table(rows: list[tuple[str, int, str]]) -> list[str]:
    out = [
        "| Account | Failures | Current status | Severity |",
        "|---------|----------|----------------|----------|",
    ]
    for handle, count, st in rows:
        severity = "🔴 ALERT" if count >= ALERT_THRESHOLD else "🟡 WARN"
        out.append(f"| `@{handle}` | **{count}** | `{st}` | {severity} |")
    return out


def _footer() -> list[str]:
    return ["---", f"_Automatically updated by `scripts/notify_health.py` at {iso_now()}_"]


def create_or_update_issue(token: str, body: str, has_alert: bool) -> bool:
    labels = ["source-health"]
    if has_alert:
        labels.append("priority")

    existing = find_open_health_issue(token)
    if existing:
        number = existing["number"]
        log(f"[health] updating existing issue #{number}")
        # Send labels too, so a WARN issue that escalates to ALERT gains
        # (and one that de-escalates loses) the priority label.
        result = github_request(
            "PATCH",
            f"/issues/{number}",
            token,
            {"body": body, "state": "open", "labels": labels},
        )
        return result is not None

    # Create new
    payload = {
        "title": ISSUE_TITLE,
        "body": body,
        "labels": labels,
    }
    log("[health] creating new health issue")
    result = github_request("POST", "/issues", token, payload)
    if result and "number" in result:
        log(f"[health] created issue #{result['number']}")
        return True
    # Fallback: try without labels (in case the label does not exist yet)
    if result is None:
        log("[health] retry create without labels")
        payload.pop("labels", None)
        result = github_request("POST", "/issues", token, payload)
        if result and "number" in result:
            log(f"[health] created issue #{result['number']} (no labels)")
            return True
    return False


def resolve_health_issue(token: str, body: str) -> bool:
    """Write the all-clear report over an open health issue and close it.

    Only ever touches an issue that already exists: recovery is not news, so a
    repository that has never had a health problem stays free of an issue
    announcing that fact.
    """
    existing = find_open_health_issue(token)
    if not existing:
        log("[health] nothing to resolve — no open health issue")
        return True

    number = existing["number"]
    log(f"[health] closing resolved health issue #{number}")
    result = github_request(
        "PATCH",
        f"/issues/{number}",
        token,
        {"body": body, "state": "closed", "state_reason": "completed"},
    )
    return result is not None


def main() -> int:
    failed = pipeline_failure()
    feed = load_feed()
    if not feed:
        # A missing or corrupt feed.json used to return 0 here in silence,
        # which is the one state where every reader is looking at nothing.
        failed = failed or "without a readable data/feed.json"

    body, unhealthy, has_alert = build_report(
        feed, failed=failed, run_url=os.environ.get("RUN_URL", "").strip() or None)

    # `has_alert`, not just `unhealthy`: the stale-feed check exists precisely
    # because a dead pipeline is invisible to the per-account table, and gating
    # on that table threw the alert away. Every account can be healthy in a file
    # that stopped being written three days ago -- the accounts were healthy when
    # it was written. build_report was right and unit-tested; nothing tested the
    # one line that decided whether anyone would ever see what it built.
    if not unhealthy and not has_alert:
        log("[health] all accounts healthy and the feed is fresh")
        # Leaving the issue untouched was the cautious-looking choice and it is
        # the wrong one: the issue is not a log, it is the alert, and an alert
        # that never clears is one nobody reads. #32 sat at "@DailyDarkWeb, 19
        # failures, 🔴 ALERT" from 2026-08-29 onward -- a source retired the day
        # before, so the count could not fall and nothing would ever have
        # rewritten the page. Close it on recovery; the next problem opens a new
        # one, and the closed issue keeps the history.
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            log("[health] GITHUB_TOKEN not set — printing report only (local run)")
            print(body)
            return 0
        if not resolve_health_issue(token, body):
            log("[health] failed to close the resolved health issue")
        return 0

    if failed:
        log(f"[health] the fetch run ended {failed}; reporting it instead of the feed's freshness")
    if unhealthy:
        log(f"[health] {len(unhealthy)} account(s) at or above WARN threshold")
        for handle, count, st in unhealthy:
            level = "ALERT" if count >= ALERT_THRESHOLD else "WARN"
            log(f"  [{level}] @{handle}: {count} consecutive failures (status={st})")
    elif not failed:
        log("[health] accounts are within threshold but the feed itself is stale")

    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        log("[health] GITHUB_TOKEN not set — printing report only (local run)")
        print(body)
        return 0

    ok = create_or_update_issue(token, body, has_alert)
    if not ok:
        log("[health] failed to create/update GitHub issue")
        # Still exit 0 so the workflow does not fail the whole job
        return 0
    log("[health] notification complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
