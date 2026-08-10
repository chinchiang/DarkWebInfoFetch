#!/usr/bin/env python3
"""Fail CI when DARK//WATCH data and generated artifacts drift."""

import json
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from fetch_feed import (COUNTRY_RULES, RULES_VERSION, TAG_RULES, is_critical,
                        junk_reason, post_key, tier_for_score)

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
if feed.get("schema_version") != 2:
    fail("feed schema_version must be 2")
if feed.get("rules_version") != RULES_VERSION:
    fail("feed rules_version differs from fetcher")
if not posts:
    fail("feed has no posts")

allowed_tags = {name for name, _ in TAG_RULES} | {"other"}
allowed_countries = set(COUNTRY_RULES)
keys = set()
account_counts = Counter()
thread_counts = Counter()
for index, post in enumerate(posts):
    label = f"post[{index}] {post.get('handle')}:{post.get('id')}"
    key = post_key(post)
    if key in keys:
        fail(f"{label}: duplicate composite ID")
    keys.add(key)
    account_counts[post.get("handle", "")] += 1
    thread_counts[post.get("handle", "")] += int(bool(post.get("self_reply")))
    if junk_reason(post):
        fail(f"{label}: retained junk ({junk_reason(post)})")
    score = post.get("score")
    if not isinstance(score, int) or score < 0:
        fail(f"{label}: invalid score")
    critical = is_critical(post.get("text", ""))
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
    url = post.get("url", "")
    if urllib.parse.urlsplit(url).scheme not in {"http", "https"}:
        fail(f"{label}: unsafe or missing source URL")

if len(posts) > 800:
    fail("feed exceeds the 800-post rendering cap")
for handle, count in account_counts.items():
    if count > 40:
        fail(f"{handle}: exceeds 40-post account cap")
    if thread_counts[handle] > 8:
        fail(f"{handle}: exceeds 8-post self-thread cap")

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
if metrics:
    latest = metrics[-1]
    if latest.get("total") != len(posts):
        fail("latest metrics total differs from feed")
    if sum(latest.get(name, 0) for name in ("critical", "high", "normal", "noise")) != len(posts):
        fail("latest metrics tier counts differ from feed")

try:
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


for filename in ("index.html", "archive.html", "metrics.html"):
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

if errors:
    print("DARK//WATCH validation failed:", file=sys.stderr)
    for error in errors:
        print(f"- {error}", file=sys.stderr)
    raise SystemExit(1)

print(f"DARK//WATCH validation passed: {len(posts)} posts, {len(metrics)} metrics snapshots, "
      f"{sample.get('sample_size', 0)} evaluation samples.")
