#!/usr/bin/env python3
"""Create and score the monthly 30-post human ground-truth sample."""

import argparse
import json
import sys
import random
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_feed as rules  # noqa: E402  -- scoring rules live in the fetcher

ROOT = Path(__file__).resolve().parent.parent
FEED_FILE = ROOT / "data" / "feed.json"
SAMPLE_FILE = ROOT / "data" / "evaluation-sample.json"
RESULT_FILE = ROOT / "data" / "evaluation-results.json"
CORPUS_FILE = ROOT / "data" / "evaluation-corpus.json"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default if default is not None else {}



# A simple random sample cannot measure rare classes: with country alerts
# at ~0.3% of the feed, 90% of 30-post samples contain zero positives, so
# alert precision/recall would never be computable. Sample each decision
# stratum instead, and record the weights so estimates stay interpretable.
STRATA = [
    ("critical", lambda p: p.get("tier") == "critical"),
    ("country_alert", lambda p: bool(p.get("countries"))),
    ("high", lambda p: p.get("tier") == "high"),
    ("noise", lambda p: p.get("tier") == "noise"),
    ("normal", lambda p: p.get("tier") == "normal"),
]


def stratified_sample(posts, sample_size, rng):
    """Take an even slice of each stratum, then top up at random."""
    per_stratum = max(1, sample_size // len(STRATA))
    picked, seen = [], set()
    for _name, predicate in STRATA:
        pool = [p for p in posts if predicate(p) and id(p) not in seen]
        for post in rng.sample(pool, min(per_stratum, len(pool))):
            picked.append(post)
            seen.add(id(post))
    remainder = [p for p in posts if id(p) not in seen]
    if len(picked) < sample_size and remainder:
        picked.extend(rng.sample(remainder, min(sample_size - len(picked), len(remainder))))
    rng.shuffle(picked)
    return picked[:sample_size]


def stratum_of(post):
    for name, predicate in STRATA:
        if predicate(post):
            return name
    return "normal"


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
    selected = stratified_sample(posts, sample_size, rng)
    sample = {
        "schema_version": 1,
        "period": period,
        "generated_at": now_iso(),
        "rules_version": feed.get("rules_version", "legacy"),
        "sample_method": "deterministic stratified sample (critical/country_alert/high/noise/normal)",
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
            "stratum": stratum_of(post),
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


def merge_corpus(sample):
    """Labels are expensive, so they are never thrown away: each month's
    labelled items are folded into a permanent corpus that every future
    rule change is re-scored against."""
    corpus = load_json(CORPUS_FILE, {"schema_version": 1, "items": []})
    by_key = {item["post_key"]: item for item in corpus.get("items", [])}
    for item in sample.get("items", []):
        human = item.get("human", {})
        if not any(isinstance(human.get(f), bool) for f in
                   ("should_show", "should_pin", "should_taiwan_alert")):
            continue  # unlabelled, nothing to keep yet
        record = by_key.setdefault(item["post_key"], {
            "post_key": item["post_key"], "handle": item.get("handle"),
            "text": item.get("text"), "first_seen_period": sample.get("period"),
        })
        record["human"] = human
        record["stratum"] = item.get("stratum")
        record["labelled_period"] = sample.get("period")
    corpus["items"] = sorted(by_key.values(), key=lambda r: r["post_key"])
    corpus["updated_at"] = now_iso()
    corpus["size"] = len(corpus["items"])
    CORPUS_FILE.write_text(json.dumps(corpus, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return corpus


def predict_now(text, handle=""):
    """Predictions are recomputed from the rules as they stand today, so a
    rule change is graded immediately instead of a month later."""
    # The handle is not optional context in any of these three calls, and
    # every one of them was wrong at some point for the same reason -- the
    # evaluator was updated a commit later than the rules:
    #   score_post          applies SOURCE_FLOOR, so without it the two
    #                       leak-site trackers graded as score 0 / hidden
    #                       while production showed them at 3.
    #   classify_countries  holds Chinese-language sources to a stricter
    #                       score threshold, and reads SOURCE_COUNTRY.
    score_value = rules.score_post(text, handle)
    critical = rules.is_critical(text)
    tier = rules.tier_for_score(score_value, critical)
    countries = rules.classify_countries(text, score_value, handle)
    return {
        "show": tier != "noise",
        "pin": tier == "critical",
        "taiwan_alert": "taiwan" in countries,
        "tier": tier, "score": score_value,
    }


def score_corpus():
    corpus = load_json(CORPUS_FILE, {"items": []})
    items = [{"human": r.get("human", {}),
              "prediction": predict_now(r.get("text") or "", r.get("handle") or "")}
             for r in corpus.get("items", [])]
    if not items:
        return None
    return {
        "corpus_size": len(items),
        "visibility": task_metrics(items, "should_show", "show"),
        "priority": task_metrics(items, "should_pin", "pin"),
        "taiwan_alert": task_metrics(items, "should_taiwan_alert", "taiwan_alert"),
    }


def score():
    sample = load_json(SAMPLE_FILE)
    items = sample.get("items", [])
    corpus = merge_corpus(sample)
    full_labels = sum(1 for item in items if all(isinstance(item.get("human", {}).get(field), bool)
                      for field in ("should_show", "should_pin", "should_taiwan_alert")))
    results = {
        "schema_version": 1,
        "period": sample.get("period"),
        "scored_at": now_iso(),
        # Two different versions, and conflating them mislabels every score on
        # the trend page: the sample was drawn under one set of rules, but
        # predict_now deliberately grades against the rules as they stand now.
        "rules_version": rules.RULES_VERSION,
        "sampled_under_rules_version": sample.get("rules_version"),
        "sample_size": len(items),
        "labeled": full_labels,
        "coverage": round(full_labels / len(items), 4) if items else 0,
        "tasks": {
            "visibility": task_metrics(items, "should_show", "show"),
            "priority": task_metrics(items, "should_pin", "pin"),
            "taiwan_alert": task_metrics(items, "should_taiwan_alert", "taiwan_alert"),
        },
        "corpus": score_corpus(),
        "corpus_size": corpus.get("size", 0),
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
