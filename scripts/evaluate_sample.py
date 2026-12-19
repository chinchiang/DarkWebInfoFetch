#!/usr/bin/env python3
"""Create and score the monthly 30-post human ground-truth sample."""

import argparse
import unicodedata
from collections import Counter
import json
import sys
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_freshness import check as check_freshness  # noqa: E402
import fetch_feed as rules  # noqa: E402  -- scoring rules live in the fetcher

ROOT = Path(__file__).resolve().parent.parent
FEED_FILE = ROOT / "data" / "feed.json"
SAMPLE_FILE = ROOT / "data" / "evaluation-sample.json"
RESULT_FILE = ROOT / "data" / "evaluation-results.json"
CORPUS_FILE = ROOT / "data" / "evaluation-corpus.json"
WORKSHEET_FILE = ROOT / "data" / "labelling-worksheet.json"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default if default is not None else {}



# A simple random sample cannot measure rare classes: with country alerts
# at ~0.3% of the feed, 90% of 30-post samples contain zero positives, so
# alert precision/recall would never be computable. Sample each decision
# stratum instead, and record the weights so estimates stay interpretable.
#
# taiwan_alert is its own stratum, ahead of country_alert, because grouping the
# two was enough to make the metric permanently null. Taiwan is 20 of the 78
# posts carrying any country, so six draws from a shared country stratum yield
# 1.5 Taiwan posts on average -- the 2026-08 sample drew zero and reported
# precision/recall as null over 30 items that were all true negatives. Watched
# countries other than the alert country cannot answer the alert question.
STRATA = [
    ("taiwan_alert", lambda p: "taiwan" in (p.get("countries") or [])),
    ("critical", lambda p: p.get("tier") == "critical"),
    ("country_alert", lambda p: bool(p.get("countries"))),
    ("high", lambda p: p.get("tier") == "high"),
    ("noise", lambda p: p.get("tier") == "noise"),
    ("normal", lambda p: p.get("tier") == "normal"),
]

# Written down before any labelling, and shared by the sample and the blind
# worksheet so the two can never state different standards. "Taiwan-related"
# was the vague one: TeamT5 publishing research about a Russian gang is a
# Taiwanese company in the post without being a Taiwanese victim.
#
# Left as written even though the 2026-08 census showed should_show is now the
# loosest of the three. 37 of the 430 censused posts already carried a
# should_show from an earlier blind pass by the same labeller, and 36 of the 37
# came back the same -- 97% intra-rater agreement, so roughly one label in
# thirty is noise rather than signal, which is the right scale to read the
# precision figure against. The single flip was a vendor thought-leadership
# post with a product link, exactly where "belongs in the analyst feed" stops
# deciding anything. Sharpening the wording now would silently regrade 430
# labels; the honest move is to publish the disagreement rate instead.
LABEL_RUBRIC = {
    "should_show": "true if the post belongs in the analyst feed; false if it should be hidden as noise",
    # Made explicit on 2026-09-24 after the September labels answered it: the
    # rubric above never said whether a claim counts, and ten older labels
    # answered yes. They are superseded in the corpus, not erased.
    "should_pin": (
        "true only if the post deserves CRITICAL pinning: one act-today event "
        "that is not in dispute -- a flaw exploited in the wild, or an incident "
        "disclosed or confirmed by the affected party or an authority. false for "
        "an unverified claim however large -- a forum listing, a leak-site entry, "
        "a sale advertised or a breach alleged by the actor; those are shown, "
        "not pinned."),
    "should_taiwan_alert": (
        "true only when a Taiwanese organisation, product or person is the "
        "affected party or named subject of a concrete security event: a named "
        "Taiwanese victim, a leak or sale of a Taiwanese entity's data, an "
        "unpatched flaw in a product built by a Taiwanese vendor, or a campaign "
        "stated to target Taiwan. false when Taiwan appears only as one country "
        "in a list, as geopolitical background, or as the home of the *reporting* "
        "vendor rather than the victim; false for event and marketing copy."),
}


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


WINDOW_DAYS = 30


def fingerprints(item):
    """Group pages can be shared by unrelated posts, so URL alone is not an ID."""
    key = item.get("post_key") or rules.post_key(item)
    text = " ".join(unicodedata.normalize("NFKC", item.get("text") or "").casefold().split())
    return {rules.digest("key:" + key), rules.digest("text:" + text)}


def sample_id(sample):
    # A browser export may change answers and authorship, never the sampled evidence.
    fields = ("post_key", "handle", "created_at", "text", "url", "stratum", "prediction")
    rows = [[item.get(f) for f in fields] for item in sample["items"]]
    identity = [sample["period"], sample["feed_fetched_at"], rows]
    return rules.digest(json.dumps(identity, sort_keys=True, ensure_ascii=False))


def verify_sample(sample, corpus):
    if not sample.get("sample_id") and not corpus.get("current_sample_id"):
        return  # Historical files from before snapshot IDs.
    if not sample.get("sample_id") or sample["sample_id"] != corpus.get("current_sample_id"):
        raise ValueError("Outdated evaluation sample: restore the current draw before importing labels")
    if not isinstance(corpus.get("past_sample_fingerprints"), list):
        raise ValueError("Missing monthly draw history")
    if sample_id(sample) != sample["sample_id"]:
        raise ValueError("Sample evidence changed: only human labels may be edited")


def eligible_posts(feed, corpus, previous):
    reference = rules.parse_iso(feed["fetched_at"])
    history = set(corpus.get("past_sample_fingerprints", []))
    for item in previous.get("items", []):
        history.update(fingerprints(item))
    seen = history.copy()
    for item in corpus["items"]:
        seen.update(fingerprints(item))
    counts = Counter()
    posts = []
    for post in sorted(feed["posts"], key=rules.post_key):
        created = rules.parse_iso(post.get("created_at"))
        if post.get("sample") or not post.get("handle") or not post.get("id") or not (post.get("text") or "").strip():
            counts["invalid"] += 1
        elif not created or not reference - timedelta(days=WINDOW_DAYS) <= created <= reference:
            counts["outside_window"] += 1
        elif seen.intersection(fingerprints(post)):
            counts["duplicate"] += 1
        else:
            posts.append(post)
            seen.update(fingerprints(post))
    return posts, sorted(history), dict(counts)


def generate(period=None, force=False, sample_size=30):
    feed = load_json(FEED_FILE)
    period = period or datetime.now(timezone.utc).strftime("%Y-%m")
    existing = load_json(SAMPLE_FILE)
    corpus = load_json(CORPUS_FILE, {"schema_version": 1, "items": []})
    verify_sample(existing, corpus)
    if existing.get("period") == period and not force:
        print(f"Sample {period} already exists; keeping human labels.")
        return existing
    if existing.get("period", "") > period:
        raise SystemExit("Cannot replace a newer sample with an earlier period")
    errors = check_freshness(feed)
    fetched = rules.parse_iso(feed.get("fetched_at"))
    if not fetched or feed.get("last_successful_fetch_at") != feed.get("fetched_at"):
        errors.append("Latest fetch has no confirmed success")
    if errors:
        raise SystemExit("Monthly draw stopped: " + "; ".join(errors))
    if existing.get("feed_fetched_at") and fetched <= rules.parse_iso(existing["feed_fetched_at"]):
        raise SystemExit("Monthly draw stopped: no newer feed snapshot")
    posts, history, excluded = eligible_posts(feed, corpus, existing)
    if not 1 <= sample_size <= 30 or len(posts) < sample_size:
        raise SystemExit(f"Monthly draw stopped: {len(posts)} eligible posts for {sample_size} slots")
    rng = random.Random(f"darkwatch:{period}:{feed.get('rules_version', 'legacy')}")
    selected = stratified_sample(posts, sample_size, rng)
    sample = {
        "schema_version": 1,
        "parser_version": rules.PARSER_VERSION,
        "period": period,
        "generated_at": now_iso(),
        "rules_version": feed.get("rules_version", "legacy"),
        # Derived from STRATA rather than written out, because the hand-written
        # copy still listed five strata after taiwan_alert became the sixth.
        "sample_method": "deterministic stratified sample ("
                         + "/".join(name for name, _ in STRATA) + ")",
        "feed_fetched_at": feed["fetched_at"],
        "window_days": WINDOW_DAYS,
        "excluded": excluded,
        "source_counts": dict(sorted(Counter(p["handle"] for p in selected).items())),
        "population_size": len(posts),
        "sample_size": len(selected),
        "label_instructions": LABEL_RUBRIC,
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
    sample["sample_id"] = sample_id(sample)
    # Keep unlabelled draws out of the labelled corpus but remember them across months.
    merge_corpus(existing, next_draw=sample["sample_id"], history=history)
    SAMPLE_FILE.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(selected)}-post sample for {period}.")
    return sample


def post_key_of(post):
    return f"{post.get('handle', '').lower()}:{post.get('id', '')}"


def worksheet(cover_all=False, path=None):
    """Emit a labelling worksheet that deliberately withholds the predictions.

    Whoever labels this repo's samples is, so far, also the person who wrote
    the rules, so a worksheet showing tier/score/countries would collect
    agreement rather than judgement. This file carries the post and nothing
    else; apply_labels() puts the answers back where the scorer can find them.

    --all covers every post instead of the sample: recall for a rare class
    cannot be estimated from 30 posts, but the whole feed is 430, so the
    Taiwan question can simply be counted instead.

    should_show was censused the same way in 2026-08, and the reason it had to
    be the whole feed is worth keeping. The question asked was "what is the
    rules' recall inside the 99 posts they hide?", and a worksheet holding only
    those 99 would not have been blind: the selection is itself the prediction,
    so every post in the file arrives pre-argued for "hide". Labelling all 430
    answers the question asked and prices the other half of it -- the 48 posts
    the rules show that a reader would not want -- at no extra cost in
    blindness.
    """
    path = path or WORKSHEET_FILE
    if cover_all:
        feed = load_json(FEED_FILE)
        chosen = [p for p in feed.get("posts", []) if not p.get("sample")]
        scope = "all posts in data/feed.json"
    else:
        sample = load_json(SAMPLE_FILE)
        verify_sample(sample, load_json(CORPUS_FILE))
        chosen = sample["items"]
        scope = "the current monthly sample"
    sheet = {
        "schema_version": 1,
        "generated_at": now_iso(),
        "scope": scope,
        "protocol": [
            "The labeller sees handle, date and post text only.",
            "No tier, score, country or prediction appears in this file, by design.",
            "Leave a field null to skip that question for that post.",
        ],
        "label_instructions": LABEL_RUBRIC,
        "items": [{"post_key": p.get("post_key") or post_key_of(p), "handle": p.get("handle"),
                   "created_at": p.get("created_at"), "text": p.get("text"),
                   "url": p.get("url"),
                   "labels": {"should_show": None, "should_pin": None,
                              "should_taiwan_alert": None, "notes": ""}}
                  for p in chosen],
    }
    if cover_all:
        sheet["feed_fetched_at"] = feed.get("fetched_at")
    else:
        sheet["sample_id"] = sample["sample_id"]
    if any(labelled_fields(row.get("labels", {})) or row.get("labels", {}).get("notes")
           for row in load_json(path).get("items", [])):
        raise SystemExit("Worksheet already contains answers. Choose a new --worksheet-file")
    path.write_text(json.dumps(sheet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote blind worksheet for {len(chosen)} posts ({scope}).")
    return sheet


def labelled_fields(labels):
    return {f: labels[f] for f in ("should_show", "should_pin", "should_taiwan_alert")
            if isinstance(labels.get(f), bool)}


def apply_labels(labelled_by="unspecified", path=None):
    """Merge worksheet answers into the sample and the permanent corpus.

    Only fields that were actually answered are copied, so a worksheet that
    covers one question over the whole feed does not blank out the other two
    on posts the monthly sample already had fully labelled. labelled_by and
    labelled_via therefore describe the most recent pass over a post, not every
    label on it.

    Which is why the sample is only stamped when the pass actually reached it.
    Extending the census over the 87 posts that arrived after 2026-08-29 touched
    none of the 2026-08 sample's 30 posts and still overwrote its labeled_by,
    replacing the record of who answered those 30 with the name of a pass that
    never read them. The sample file's whole job is provenance -- it is the only
    record of what the reader saw that month -- so a pass over zero of its posts
    has nothing to say about it.
    """
    sheet = load_json(path or WORKSHEET_FILE)
    items = [i for i in sheet.get("items", []) if labelled_fields(i.get("labels", {}))]
    if not items:
        raise SystemExit("worksheet has no answered labels")
    sample = load_json(SAMPLE_FILE)
    by_key = {i["post_key"]: i for i in sample.get("items", [])}
    corpus = load_json(CORPUS_FILE, {"schema_version": 1, "items": []})
    verify_sample(sample, corpus)
    if str(sheet.get("scope", "")).startswith("all posts") and not sheet.get("sample_id"):
        if sample.get("sample_id") and not sheet.get("feed_fetched_at"):
            raise SystemExit("Unversioned census worksheet: use a new worksheet")
        targets = {post_key_of(p): p for p in load_json(FEED_FILE).get("posts", [])} if sample.get("sample_id") else None
    else:
        if not sheet.get("sample_id") or sheet["sample_id"] != sample.get("sample_id"):
            raise SystemExit("Worksheet belongs to another draw")
        targets = by_key
    if targets is not None:
        for item in items:
            target = targets.get(item["post_key"])
            if not target or any(target.get(f) != item.get(f) for f in ("handle", "created_at", "text", "url")):
                raise SystemExit("Worksheet evidence differs from the sampled post")
    if len({i["post_key"] for i in items}) != len(items):
        raise SystemExit("Duplicate worksheet answer")
    corpus_by_key = {r["post_key"]: r for r in corpus.get("items", [])}
    in_sample = 0
    for item in items:
        answers = labelled_fields(item["labels"])
        notes = item["labels"].get("notes") or ""
        target = by_key.get(item["post_key"])
        if target is not None:
            target.setdefault("human", {}).update(answers)
            if notes:
                target["human"]["notes"] = notes
            in_sample += 1
        record = corpus_by_key.setdefault(item["post_key"], {
            "post_key": item["post_key"], "handle": item.get("handle"),
            "text": item.get("text"), "first_seen_period": sample.get("period"),
        })
        record.setdefault("human", {}).update(answers)
        if notes:
            record["human"]["notes"] = notes
        record["labelled_by"] = labelled_by
        record["labelled_via"] = sheet.get("scope")
    if in_sample:
        sample["labeled_by"] = labelled_by
        SAMPLE_FILE.write_text(json.dumps(sample, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    corpus["items"] = sorted(corpus_by_key.values(), key=lambda r: r["post_key"])
    corpus["updated_at"] = now_iso()
    corpus["parser_version"] = rules.PARSER_VERSION
    corpus["rules_version"] = rules.RULES_VERSION
    corpus["size"] = len(corpus["items"])
    CORPUS_FILE.write_text(json.dumps(corpus, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Applied {len(items)} labelled posts ({in_sample} of them in the sample); "
          f"corpus is now {corpus['size']}.")
    return corpus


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


def merge_corpus(sample, *, next_draw=None, history=None):
    """Labels are expensive, so they are never thrown away: each month's
    labelled items are folded into a permanent corpus that every future
    rule change is re-scored against."""
    corpus = load_json(CORPUS_FILE, {"schema_version": 1, "items": []})
    verify_sample(sample, corpus)
    if next_draw:
        corpus["past_sample_fingerprints"] = history
        corpus["current_sample_id"] = next_draw
    by_key = {item["post_key"]: item for item in corpus.get("items", [])}
    for item in sample.get("items", []):
        human = item.get("human", {})
        if not labelled_fields(human) and not human.get("notes"):
            continue  # unlabelled, nothing to keep yet
        record = by_key.setdefault(item["post_key"], {
            "post_key": item["post_key"], "handle": item.get("handle"),
            "text": item.get("text"), "first_seen_period": sample.get("period"),
        })
        # Merged field by field, not assigned: a census worksheet can answer one
        # question over the whole feed while the monthly sample answers three on
        # 30 posts, and assigning the sample's dict here would blank the census
        # answer on exactly those 30.
        record.setdefault("human", {}).update(
            {f: v for f, v in human.items() if v is not None and v != ""})
        record["stratum"] = item.get("stratum")
        record["labelled_period"] = sample.get("period")
    corpus["items"] = sorted(by_key.values(), key=lambda r: r["post_key"])
    corpus["updated_at"] = now_iso()
    corpus["parser_version"] = rules.PARSER_VERSION
    corpus["rules_version"] = rules.RULES_VERSION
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
    critical = rules.is_critical(text, handle)
    tier = rules.tier_for_score(score_value, critical)
    countries = rules.classify_countries(text, score_value, handle)
    return {
        "show": tier != "noise",
        "pin": tier == "critical",
        "taiwan_alert": "taiwan" in countries,
        "tier": tier, "score": score_value,
    }


def all_tasks(items):
    return {
        "visibility": task_metrics(items, "should_show", "show"),
        "priority": task_metrics(items, "should_pin", "pin"),
        "taiwan_alert": task_metrics(items, "should_taiwan_alert", "taiwan_alert"),
    }


def score_corpus():
    """Score the whole corpus, and again over active sources only.

    Both numbers are real and they answer different questions. The full corpus
    is what the site is serving today: a retired source's posts stay visible
    until the 120-day window expires, so its mistakes are mistakes a reader can
    still see. The active-sources scope is what the rules will score next month,
    and 155 of the 556 labelled posts come from four handles that will never post
    again (MonThreat 44, vxunderground 43, DailyDarkWeb 42, TeamT5_Official 26 --
    the other two in RETIRED_HANDLES retired before they were ever labelled).
    Once every feed post was labelled the split got sharper, not blurrier: those
    four carry 26 of the 37 visibility false positives and none of the 6 false
    negatives. The junk on the site is mostly posted by sources that cannot post
    again; the intel this feed still buries belongs entirely to the live roster.
    Tuning a threshold against the first number is fitting to a dead source; the
    second number is the one worth working on.

    Retiring a source does not flatter this. DailyDarkWeb's 8 labelled
    visibility posts were all graded correctly, so dropping it took the active
    scope from 44 labels to 36 and recall from 0.9730 to 0.9667 while precision
    stayed at 1.0: a smaller denominator is a weaker measurement, not a better
    score.

    The same sentence read backwards is the trap, and 2026-08-31 walked into it.
    Extending the census over the 87 posts that had arrived since it was taken
    moved full precision 0.8937 -> 0.9142 and active 0.9547 -> 0.9663 with the
    rules untouched and **every false positive and false negative unchanged**
    (37/6 and 11/6): 80 of the 87 were leak-site victim rows from the two
    trackers whose every previous row the census had already answered "show" the
    same way, so the gain is 83 easy true positives in the denominator and no new
    information at all. A bigger denominator of easy posts is a better score
    without being a better measurement, which is why the floors in
    LabelledSampleRegressions did not move for it. The number to watch across a
    corpus that grows is the false positive and false negative count, and the
    ratio only once the corpus is held still.

    Reported side by side rather than replacing one with the other, for the same
    reason the sample and the corpus are both reported: one scope silently
    standing in for the other is how a metric stops meaning anything.
    """
    corpus = load_json(CORPUS_FILE, {"items": []})
    records = corpus.get("items", [])
    if not records:
        return None
    retired = {h.lower() for h in rules.RETIRED_HANDLES}

    def graded(subset):
        return [{"human": r.get("human", {}),
                 "prediction": predict_now(r.get("text") or "", r.get("handle") or "")}
                for r in subset]

    active = [r for r in records if (r.get("handle") or "").lower() not in retired]
    result = {"corpus_size": len(records)}
    result.update(all_tasks(graded(records)))
    result["active_sources"] = {
        "corpus_size": len(active),
        "retired_excluded": len(records) - len(active),
        "retired_handles": sorted(rules.RETIRED_HANDLES),
        **all_tasks(graded(active)),
    }
    return result


def score():
    sample = load_json(SAMPLE_FILE)
    items = sample.get("items", [])
    corpus = merge_corpus(sample)
    full_labels = sum(1 for item in items if all(isinstance(item.get("human", {}).get(field), bool)
                      for field in ("should_show", "should_pin", "should_taiwan_alert")))
    # Graded with predict_now, exactly like the corpus block, instead of against
    # the item["prediction"] frozen into the file when the sample was drawn.
    # Reading the frozen field made the sample block un-improvable: the CRITICAL
    # fix took corpus pin precision from 0.6923 to 1.0 with no disagreement left
    # on any of the 60 labelled posts, while these same 30 posts still reported
    # 0.3333 -- two numbers for one rule set, side by side on the trend page.
    # The stored prediction stays in the sample file as a record of what the
    # reader actually saw that month; it is provenance, not ground truth.
    graded = [{"human": item.get("human", {}),
               "prediction": predict_now(item.get("text") or "", item.get("handle") or "")}
              for item in items]
    results = {
        "schema_version": 1,
        "parser_version": rules.PARSER_VERSION,
        "period": sample.get("period"),
        "scored_at": now_iso(),
        "sample_id": sample.get("sample_id"),
        "feed_fetched_at": sample.get("feed_fetched_at"),
        "window_days": sample.get("window_days"),
        "population_size": sample.get("population_size"),
        "excluded": sample.get("excluded"),
        "source_counts": sample.get("source_counts"),
        # Two different versions, and conflating them mislabels every score on
        # the trend page: the sample was drawn under one set of rules, but
        # predict_now deliberately grades against the rules as they stand now.
        "rules_version": rules.RULES_VERSION,
        "sampled_under_rules_version": sample.get("rules_version"),
        "sample_size": len(items),
        "labeled": full_labels,
        "coverage": round(full_labels / len(items), 4) if items else 0,
        "tasks": all_tasks(graded),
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
    parser.add_argument("--worksheet", action="store_true",
                        help="write a blind labelling worksheet (no predictions)")
    parser.add_argument("--all", action="store_true",
                        help="with --worksheet: cover every post, not just the sample")
    parser.add_argument("--apply-labels", action="store_true",
                        help="merge worksheet answers into the sample and corpus")
    parser.add_argument("--labelled-by", default="unspecified")
    parser.add_argument("--worksheet-file", type=Path, help="separate blind worksheet input/output path")
    parser.add_argument("--period")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if not (args.generate or args.score or args.worksheet or args.apply_labels):
        parser.error("select --generate, --worksheet, --apply-labels and/or --score")
    if args.generate and args.period and args.period != datetime.now(timezone.utc).strftime("%Y-%m"):
        parser.error("--period must match the current UTC month for a live draw")
    if args.generate:
        previous_id = load_json(SAMPLE_FILE).get("sample_id")
        drawn = generate(args.period, args.force)
        if previous_id == drawn.get("sample_id") and not (args.worksheet or args.apply_labels):
            return  # Repeated scheduled runs must not create another reminder.
    if args.worksheet:
        worksheet(cover_all=args.all, path=args.worksheet_file)
    if args.apply_labels:
        apply_labels(args.labelled_by, path=args.worksheet_file)
    if args.score:
        score()


if __name__ == "__main__":
    main()
