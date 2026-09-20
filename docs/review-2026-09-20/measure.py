"""Reproduce the local upgrade-review evidence; no network or production writes.

Run from any directory: python docs/review-2026-09-20/measure.py
Prints JSON to stdout. Synthetic probes describe rule behavior, not real events.
"""
import collections
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_feed as rules


def read(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def visibility(records):
    counts = dict(tp=0, fp=0, fn=0, tn=0)
    for record in records:
        actual = record.get("human", {}).get("should_show")
        if not isinstance(actual, bool):
            continue
        text, handle = record["text"], record["handle"]
        predicted = rules.tier_for_score(rules.score_post(text, handle), rules.is_critical(text)) != "noise"
        counts["tp" if predicted and actual else "fp" if predicted else "fn" if actual else "tn"] += 1
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    return {**counts, "labeled": sum(counts.values()),
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None}


def wilson(successes, trials):
    z = 1.959963984540054
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return [round(center - half, 4), round(center + half, 4)]


def main():
    feed, corpus = read("feed.json"), read("evaluation-corpus.json")["items"]
    posts = feed["posts"]
    anchor = rules.parse_iso(feed["generated_at"])
    active = {account["handle"] for account in rules.ACCOUNTS}
    trackers = {"ransomwarelive", "ransomlook"}
    rows = []
    for account in rules.ALL_ACCOUNTS:
        handle = account["handle"]
        subset = [post for post in posts if post["handle"] == handle]
        newest = max((post["created_at"] for post in subset), default=None)
        rows.append({"handle": handle, "active": handle in active,
                     "transport_status": feed.get("account_status", {}).get(handle),
                     "posts": len(subset), "newest": newest,
                     "newest_age_days_at_feed": round((anchor - rules.parse_iso(newest)).total_seconds() / 86400, 3) if newest else None,
                     "recent7_excluding_future": sum(0 <= (anchor - rules.parse_iso(post["created_at"])).total_seconds() <= 604800 for post in subset),
                     "tiers": dict(collections.Counter(post["tier"] for post in subset)),
                     "visibility": visibility([record for record in corpus if record["handle"] == handle])})
    drift = collections.Counter()
    future = []
    for post in posts:
        derived = rules.derive_post(copy.deepcopy(post), include_countries=True)
        for field in ("score", "tier", "critical", "tags", "countries", "iocs"):
            if post.get(field) != derived.get(field):
                drift[field] += 1
        delta = (rules.parse_iso(post["created_at"]) - anchor).total_seconds()
        if delta > 0:
            future.append({"post_key": rules.post_key(post), "lead_minutes": delta / 60})
    probe_texts = [
        "Acme denies claims that its customer database was leaked.",
        "In 2020, Acme customer database was leaked with 1 million records.",
        "Acme customer database leaked; 500 employee records exposed.",
        "Acme customer database leaked; 500 employee records exposed and 2 GB of files.",
        "A hospital ransomware outage has suspended emergency care.",
    ]
    probes = [{"synthetic_text": text, "score": rules.score_post(text),
               "critical": rules.is_critical(text),
               "tier": rules.tier_for_score(rules.score_post(text), rules.is_critical(text))}
              for text in probe_texts]
    rss = ET.parse(ROOT / "feed.xml").findall("./channel/item")
    sample = read("evaluation-sample.json")
    result = {
        "scope": "Local committed snapshot; not live upstream uptime or independently verified incident truth",
        "revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "feed_generated_at": feed["generated_at"], "rules_version": rules.RULES_VERSION,
        "posts": len(posts), "tiers": dict(collections.Counter(post["tier"] for post in posts)),
        "sources": rows, "derived_field_drift": dict(drift), "future_dated_posts": future,
        "taiwan_by_source": dict(collections.Counter(post["handle"] for post in posts if "taiwan" in post.get("countries", []))),
        "critical_older_than_7d": sum(post["tier"] == "critical" and (anchor - rules.parse_iso(post["created_at"])).total_seconds() > 604800 for post in posts),
        "tracker_posts": sum(post["handle"] in trackers for post in posts),
        "tracker_posts_scoring_zero_without_source_context": sum(post["handle"] in trackers and rules.score_post(post["text"], "") == 0 for post in posts),
        "rss_tiers": dict(collections.Counter(item.findtext("title").split("]")[0] + "]" for item in rss)),
        "visibility_active": visibility([record for record in corpus if record["handle"] in active]),
        "visibility_active_excluding_trackers": visibility([record for record in corpus if record["handle"] in active - trackers]),
        "priority_precision_4_of_4_wilson95": wilson(4, 4),
        "sample_period": sample["period"],
        "sample_fully_labeled": sum(all(isinstance(item.get("human", {}).get(field), bool) for field in ("should_show", "should_pin", "should_taiwan_alert")) for item in sample["items"]),
        "synthetic_probes": probes,
    }
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
