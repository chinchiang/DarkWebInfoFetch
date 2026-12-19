#!/usr/bin/env python3
"""Fail CI when DARK//WATCH data and generated artifacts drift."""

import json
import hashlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from fetch_feed import (COUNTRY_RULES, MAX_PER_ACCOUNT,
                        MAX_RECENT_PER_ACCOUNT, MAX_SELF_REPLIES_PER_ACCOUNT,
                        MAX_TOTAL_POSTS, RULES_VERSION, TAG_RULES, count_ok,
                        is_critical, is_indicator_domain, junk_reason,
                        post_key, source_health, tier_for_score, derive_post, parse_iso)
from fetch_feed import (ACCOUNTS, RETIRED_HANDLES, TAKEDOWN_FILE, load_takedowns,
                        scraped_from_x, takedown_errors, rss_bytes, source_registry, RETIRED_ACCOUNTS)
from evidence import validate as validate_evidence
from evaluate_sample import verify_sample
from enrich_feed import validate_enrichment
from build_events import validate as validate_events
from build_reader import validate as validate_reader
from record_publication import PUBLICATION_FILE, feed_publication_errors, validate_record

ROOT = Path(__file__).resolve().parent.parent
errors = []


def fail(message):
    errors.append(message)


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"{path.relative_to(ROOT)}: {exc}")
        return {}


feed = load_json(ROOT / "data" / "feed.json")
posts = feed.get("posts", [])
registry = source_registry(ACCOUNTS, RETIRED_ACCOUNTS, RULES_VERSION)
if feed.get("source_registry") != registry or load_json(ROOT / "data/source-registry.json") != registry:
    fail("Source licensing registry is stale, run enrich_feed.py")
try:
    event_data = load_json(ROOT / "data/events.json")
    validate_events(event_data, feed)
    validate_reader(ROOT, feed, event_data)
    if event_data.get("feed_file_hash") != hashlib.sha256((ROOT / "data/feed.json").read_text(encoding="utf-8").encode("utf-8")).hexdigest():
        fail("event feed_file_hash differs from feed bytes")
except (OSError, ValueError, KeyError, TypeError) as exc:
    fail("event validation: " + str(exc))
if feed.get("schema_version") != 2:
    fail("feed schema_version must be 2")
if feed.get("rules_version") != RULES_VERSION:
    fail("feed rules_version differs from fetcher")
if not posts:
    fail("feed has no posts")
for error in validate_evidence(feed):
    fail(error)
for error in validate_enrichment(feed):
    fail(error)
for field in ("generated_at", "fetched_at", "last_successful_fetch_at", "rebuilt_at", "published_at"):
    if field == "generated_at" or feed.get(field) is not None:
        if not parse_iso(feed.get(field)):
            fail(f"feed {field} must be a timezone-aware timestamp")

# The deploy job's write-back. Absent until the first successful publish
# after it was introduced; once present, the feed may claim published_at
# only for the exact fetch the record says went live.
if PUBLICATION_FILE.exists():
    try:
        publication = json.loads(PUBLICATION_FILE.read_text(encoding="utf-8"))
    except ValueError as exc:
        publication = None
        fail(f"publication.json is not valid JSON: {exc}")
    if publication is not None:
        record_errors = validate_record(publication)
        for error in record_errors:
            fail(error)
        if not record_errors:
            for error in feed_publication_errors(feed, publication):
                fail(error)
else:
    for error in feed_publication_errors(feed, None):
        fail(error)

# The reader-facing degradation banner is driven entirely by these fields,
# so a feed that omits or contradicts them silently reports full health.
accounts_ok = feed.get("accounts_ok")
accounts_total = feed.get("accounts_total")
if not isinstance(accounts_ok, int) or not isinstance(accounts_total, int):
    fail("feed must carry integer accounts_ok and accounts_total")
elif not 0 <= accounts_ok <= accounts_total:
    fail(f"feed accounts_ok {accounts_ok} outside 0..{accounts_total}")
elif accounts_ok != count_ok(feed.get("account_status")):
    fail("feed accounts_ok disagrees with account_status")
elif feed.get("source_health") != source_health(accounts_ok, accounts_total):
    fail(f"feed source_health {feed.get('source_health')!r} is not what the "
         f"threshold gives for {accounts_ok}/{accounts_total}")

allowed_tags = {name for name, _ in TAG_RULES} | {"other"}
allowed_countries = set(COUNTRY_RULES)
keys = set()
account_counts = Counter()
try:
    TAKEDOWNS = load_takedowns(TAKEDOWN_FILE)
except (ValueError, json.JSONDecodeError) as exc:
    fail(f"data/takedowns.json: {exc}")
    TAKEDOWNS = (set(), set())
for message in takedown_errors([p for p in posts if not p.get("sample")], TAKEDOWNS):
    fail(message)
thread_counts = Counter()
# Age is judged at the moment the feed was cleaned, not when this runs: the
# validator runs again in publish.yml (and on a manual dispatch hours later),
# and a post that crossed the 120-day line in between is not "retained junk".
CLEANED_AT = max((t for t in (parse_iso(feed.get("fetched_at")), parse_iso(feed.get("rebuilt_at"))) if t),
                 default=None)
for index, post in enumerate(posts):
    label = f"post[{index}] {post.get('handle')}:{post.get('id')}"
    key = post_key(post)
    if key in keys:
        fail(f"{label}: duplicate composite ID")
    keys.add(key)
    if post.get("handle") in {a["handle"] for a in ACCOUNTS if a.get("publication_hold")}:
        fail(f"{label}: source is on publication hold")
    if post.get("handle") in RETIRED_HANDLES:
        fail(f"{label}: source is retired and no longer published")
    if scraped_from_x(post):
        fail(f"{label}: collected from X outside the official API")
    if not post.get("sample"):
        expected = derive_post(dict(post), include_countries=True)
        for field in ("score", "critical", "tier", "tags", "countries", "iocs", "self_reply", "evidence_status"):
            if post.get(field) != expected.get(field):
                fail(f"{label}: {field} differs from current derivation")
    account_counts[post.get("handle", "")] += 1
    thread_counts[post.get("handle", "")] += int(bool(post.get("self_reply")))
    if junk_reason(post, CLEANED_AT):
        fail(f"{label}: retained junk ({junk_reason(post, CLEANED_AT)})")
    score = post.get("score")
    if not isinstance(score, int) or score < 0:
        fail(f"{label}: invalid score")
    critical = is_critical(post.get("text", ""), post.get("handle", ""))
    if post.get("critical") is not critical:
        fail(f"{label}: critical flag differs from phrase-gated rule")
    if isinstance(score, int) and post.get("tier") != tier_for_score(score, critical):
        fail(f"{label}: tier does not match score")
    tags = post.get("tags")
    if not isinstance(tags, list) or not tags or not set(tags) <= allowed_tags:
        fail(f"{label}: invalid tags")
    if not set(post.get("countries", [])) <= allowed_countries:
        fail(f"{label}: invalid country match")
    iocs = post.get("iocs")
    if not isinstance(iocs, dict) or not all(isinstance(v, list) for v in iocs.values()):
        fail(f"{label}: invalid IOC structure")
    else:
        # The observables are offered for copy-paste, so the exclusion list
        # has to be an enforced guarantee rather than a fetch-time courtesy:
        # a stale feed.json would otherwise keep serving darkwebinformer.com
        # and 260818.pdf as domains long after the rules dropped them.
        for domain in iocs.get("domains", []):
            if not is_indicator_domain(domain):
                fail(f"{label}: non-indicator domain published as observable ({domain})")
    url = post.get("url", "")
    if urllib.parse.urlsplit(url).scheme not in {"http", "https"}:
        fail(f"{label}: unsafe or missing source URL")

# These bounds are imported, never retyped. A second copy of "40" lived here
# and outlasted the fetcher's own cap by exactly one run: the retention change
# landed, the fetch backfilled correctly, and this file rejected the result and
# threw the whole run away. A guard that has to be edited in two places is a
# guard that will disagree with itself.
if len(posts) > MAX_TOTAL_POSTS:
    fail(f"feed exceeds the {MAX_TOTAL_POSTS}-post rendering cap")
# Retention is two-tier, but a post admitted under the recent quota keeps
# ageing after it is written, so it drifts out of the window between fetches
# without being re-capped. Checking each tier separately would fail on that
# drift alone. The sum is the bound that actually holds at every moment.
per_account_ceiling = MAX_RECENT_PER_ACCOUNT + MAX_PER_ACCOUNT
for handle, count in account_counts.items():
    if count > per_account_ceiling:
        fail(f"{handle}: exceeds the {per_account_ceiling}-post account ceiling")
    if thread_counts[handle] > MAX_SELF_REPLIES_PER_ACCOUNT:
        fail(f"{handle}: exceeds {MAX_SELF_REPLIES_PER_ACCOUNT}-post self-thread cap")

metric_lines = (ROOT / "data" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
metrics = []
for line_no, line in enumerate(metric_lines, 1):
    try:
        metrics.append(json.loads(line))
    except json.JSONDecodeError as exc:
        fail(f"metrics.jsonl:{line_no}: {exc}")
if not metrics or metrics[-1].get("rules_version") != RULES_VERSION:
    fail("latest metrics snapshot must use current rules_version")
for metric in metrics:
    for field in ("success_rate", "critical_rate", "high_rate", "noise_rate", "other_tag_rate", "translation_rate"):
        if field in metric and not 0 <= metric[field] <= 1:
            fail(f"metrics {metric.get('at')}: {field} outside 0..1")
    # Two answers to "which sources were down" would be worse than one: the
    # snapshot names them and accounts_ok counts them, so they have to agree.
    # Older rows predate the field and are left alone rather than guessed at.
    failing = metric.get("failing")
    if failing is None:
        continue
    expected = metric.get("accounts_total", 0) - metric.get("accounts_ok", 0)
    if not isinstance(failing, dict) or not all(isinstance(v, str) for v in failing.values()):
        fail(f"metrics {metric.get('at')}: failing must map handle to status string")
    elif len(failing) != expected:
        fail(f"metrics {metric.get('at')}: failing names {len(failing)} source(s) but "
             f"accounts_ok implies {expected}")
    elif any(str(status).startswith("ok") for status in failing.values()):
        fail(f"metrics {metric.get('at')}: failing lists a source whose status is ok")
if metrics:
    latest = metrics[-1]
    if latest.get("total") != len(posts):
        fail("latest metrics total differs from feed")
    if sum(latest.get(name, 0) for name in ("critical", "high", "normal", "noise")) != len(posts):
        fail("latest metrics tier counts differ from feed")

try:
    if (ROOT / "feed.xml").read_bytes() != rss_bytes(feed):
        fail("feed.xml is stale or contains removed content")
    rss = ET.parse(ROOT / "feed.xml")
    rss_items = rss.findall("./channel/item")
    if rss.getroot().tag != "rss" or not rss_items:
        fail("feed.xml must contain RSS items")
    if any(not (item.findtext("title") or "").startswith(("[CRITICAL]", "[HIGH]")) for item in rss_items):
        fail("feed.xml contains a non-priority item")
except (OSError, ET.ParseError) as exc:
    fail(f"feed.xml: {exc}")

sample = load_json(ROOT / "data" / "evaluation-sample.json")
result = load_json(ROOT / "data" / "evaluation-results.json")
try:
    verify_sample(sample, load_json(ROOT / "data" / "evaluation-corpus.json"))
except ValueError as exc:
    fail(str(exc))
if result.get("period") != sample.get("period") or result.get("sample_id") != sample.get("sample_id"):
    fail("evaluation results belong to a different sample")
if sample.get("sample_size") != len(sample.get("items", [])):
    fail("evaluation sample_size differs from item count")
if sample.get("sample_size", 0) > 30:
    fail("evaluation sample exceeds 30 items")
if result.get("sample_size") != sample.get("sample_size"):
    fail("evaluation result/sample size mismatch")

required_files = ["index.html", "archive.html", "metrics.html", "assets/app.js", "assets/metrics.js"]
for filename in required_files:
    if not (ROOT / filename).is_file():
        fail(f"missing {filename}")


class HtmlInventory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.local_assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        value = attrs.get("src") or attrs.get("href")
        if value and not urllib.parse.urlsplit(value).scheme and not value.startswith(("#", "data:")):
            self.local_assets.append(value.split("?", 1)[0])


for filename in ("index.html", "archive.html", "metrics.html", "events.html"):
    path = ROOT / filename
    if not path.is_file():
        continue
    inventory = HtmlInventory()
    inventory.feed(path.read_text(encoding="utf-8"))
    duplicate_ids = [value for value, count in Counter(inventory.ids).items() if count > 1]
    if duplicate_ids:
        fail(f"{filename}: duplicate IDs {', '.join(duplicate_ids)}")
    for asset in inventory.local_assets:
        if not (ROOT / asset).is_file():
            fail(f"{filename}: missing local asset {asset}")

def _relative_luminance(hex_colour):
    value = hex_colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a, b):
    la, lb = _relative_luminance(a), _relative_luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


# --deep is painted on every vivid fill (pressed chips, active tabs). A
# palette edit once left it white while the dark-mode accents were light,
# so selected filters rendered at a contrast ratio of 1.11 -- invisible.
_css = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")
for _theme, _pattern in (("light", r":root\{(.*?)\}"),
                         ("dark", r'html\[data-theme="dark"\]\{(.*?)\}')):
    _block = re.search(_pattern, _css, re.S)
    if not _block:
        fail(f"{_theme} theme tokens not found in assets/style.css")
        continue
    _tokens = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", _block.group(1)))
    _deep = _tokens.get("deep")
    if not _deep:
        fail(f"{_theme} theme is missing --deep")
        continue
    for _fill in ("ink", "red", "orange", "purple", "blue", "magenta", "mint"):
        _colour = _tokens.get(_fill)
        if not _colour:
            continue
        _ratio = _contrast(_deep, _colour)
        if _ratio < 4.5:
            fail(f"{_theme} theme: --deep on --{_fill} is {_ratio:.2f}:1 "
                 f"(needs 4.5:1; text on that fill would be unreadable)")

if errors:
    print("DARK//WATCH validation failed:", file=sys.stderr)
    for error in errors:
        print(f"- {error}", file=sys.stderr)
    raise SystemExit(1)

print(f"DARK//WATCH validation passed: {len(posts)} posts, {len(metrics)} metrics snapshots, "
      f"{sample.get('sample_size', 0)} evaluation samples.")
