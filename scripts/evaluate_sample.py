#!/usr/bin/env python3
"""Create and score the monthly 30-post human ground-truth sample."""

import argparse
import json
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEED_FILE = ROOT / "data" / "feed.json"
SAMPLE_FILE = ROOT / "data" / "evaluation-sample.json"
RESULT_FILE = ROOT / "data" / "evaluation-results.json"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default if default is not None else {}


def generate(period=None, force=False, sample_size=30):
    feed = load_json(FEED_FILE)
    posts = [p for p in feed.get("posts", []) if not p.get("sample")]
    if not posts:
        raise SystemExit("data/feed.json contains no real posts")
    period = period or datetime.now(timezone.utc).strftime("%Y-%m")
    existing = load_json(SAMPLE_FILE)
    if existing.get("period") == period and not force:
        print(f"Sample {period} already exists; keeping human labels.")
        return existing
    rng = random.Random(f"darkwatch:{period}:{feed.get('rules_version', 'legacy')}")
    selected = rng.sample(posts, min(sample_size, len(posts)))
    sample = {
        "schema_version": 1,
        "period": period,
        "generated_at": now_iso(),
        "rules_version": feed.get("rules_version", "legacy"),
        "sample_method": "deterministic simple random sample",
        "population_size": len(posts),
        "sample_size": len(selected),
        "label_instructions": {
            "should_show": "true if the post belongs in the analyst feed; false if it should be hidden as noise",
            "should_pin": "true only if the post deserves CRITICAL pinning",
            "should_taiwan_alert": "true only if this post is a real Taiwan-related threat event",
        },
        "items": [],
    }
    for post in selected:
        sample["items"].append({
            "post_key": f"{post.get('handle', '').lower()}:{post.get('id', '')}",
            "handle": post.get("handle"),
            "created_at": post.get("created_at"),
            "text": post.get("text"),
            "url": post.get("url"),
            "prediction": {
                "show": post.get("tier") != "noise",
                "pin": post.get("tier") == "critical",
                "taiwan_alert": "taiwan" in post.get("countries", []),
                "tier": post.get("tier"),
                "score": post.get("score"),
            },
            "human": {
                "should_show": None,
                "should_pin": None,
                "should_taiwan_alert": None,
                "notes": "",
            },
        })
    SAMPLE_FILE.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(selected)}-post sample for {period}.")
    return sample


def task_metrics(items, human_field, prediction_field):
    labeled = [item for item in items if isinstance(item.get("human", {}).get(human_field), bool)]
    tp = fp = fn = tn = 0
    for item in labeled:
        actual = item["human"][human_field]
        predicted = bool(item.get("prediction", {}).get(prediction_field))
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
        elif not predicted and actual:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    return {
        "labeled": len(labeled), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4) if recall is not None else None,
    }


def score():
    sample = load_json(SAMPLE_FILE)
    items = sample.get("items", [])
    full_labels = sum(1 for item in items if all(isinstance(item.get("human", {}).get(field), bool)
                      for field in ("should_show", "should_pin", "should_taiwan_alert")))
    results = {
        "schema_version": 1,
        "period": sample.get("period"),
        "scored_at": now_iso(),
        "rules_version": sample.get("rules_version"),
        "sample_size": len(items),
        "labeled": full_labels,
        "coverage": round(full_labels / len(items), 4) if items else 0,
        "tasks": {
            "visibility": task_metrics(items, "should_show", "show"),
            "priority": task_metrics(items, "should_pin", "pin"),
            "taiwan_alert": task_metrics(items, "should_taiwan_alert", "taiwan_alert"),
        },
    }
    RESULT_FILE.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Scored {full_labels}/{len(items)} fully labeled samples.")
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--score", action="store_true")
    parser.add_argument("--period")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not args.generate and not args.score:
        parser.error("select --generate and/or --score")
    if args.generate:
        generate(args.period, args.force)
    if args.score:
        score()


if __name__ == "__main__":
    main()
