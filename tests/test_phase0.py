"""Regression coverage for the phase-0 operational contracts; no network."""
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_feed as feed
import evaluate_sample as evaluation
from freshness_fixture import fresh_snapshot
import notify_health as health


class PhaseZeroTests(unittest.TestCase):
    def test_publication_hold_skips_network_and_public_feed(self):
        account = next(a for a in feed.ACCOUNTS if a["handle"] == "ransomwarelive")
        with patch.object(feed, "http_get") as request:
            posts, status = feed.fetch_via_feeds([account])
        request.assert_not_called()
        self.assertEqual(posts, [])
        self.assertEqual(status["ransomwarelive"], "policy_hold")
        post = {"id": "held", "handle": "ransomwarelive", "text": "A claimed ransomware victim", "created_at": feed.iso(datetime.now(timezone.utc))}
        posts, dropped = feed.prepare_posts([post], [], translate=False)
        self.assertEqual(posts, [])
        self.assertEqual(dropped["policy_hold"], 1)

    def test_retired_sources_are_no_longer_published(self):
        """Since 2026-09-24 a retired handle's posts leave the public feed on the
        next run instead of ageing out: four of them were X accounts read through
        Nitter, republished in full with translations."""
        now = feed.iso(datetime.now(timezone.utc))
        retired = {"id": "r1", "handle": "MonThreat", "text": "Threat actor claims 3M records leaked", "created_at": now}
        live = {"id": "l1", "handle": "GossiTheDog", "text": "Ransomware group claims breach of a hospital", "created_at": now}
        posts, dropped = feed.prepare_posts([retired, live], [], translate=False)
        self.assertEqual([p["handle"] for p in posts], ["GossiTheDog"])
        self.assertEqual(dropped["retired"], 1)
        # The accounts themselves stay known: roster, registry, corpus scope.
        self.assertIn("MonThreat", feed.RETIRED_HANDLES)
        registry = {s["source_id"]: s for s in feed.source_registry(feed.ACCOUNTS, feed.RETIRED_ACCOUNTS, feed.RULES_VERSION)["sources"]}
        self.assertEqual(registry["MonThreat"]["status"], "retired")

    def test_the_committed_feed_carries_no_retired_post(self):
        live = json.loads((Path(__file__).resolve().parents[1] / "data" / "feed.json").read_text(encoding="utf-8"))
        self.assertEqual([p["handle"] for p in live["posts"] if p.get("handle") in feed.RETIRED_HANDLES], [])

    def test_posts_scraped_from_x_are_not_published(self):
        """Gi7w0rm and GroupIB_TI were read through Nitter before they moved to
        Mastodon and a site feed; 34 of those scraped posts were still public."""
        now = feed.iso(datetime.now(timezone.utc))
        # campuscodi rather than Gi7w0rm, whose posts a publication hold now
        # drops before this rule is reached.
        base = {"handle": "campuscodi", "text": "Ransomware group claims breach of a hospital", "created_at": now}
        cases = {
            "nitter": (dict(base, id="n", ingest_source="nitter", url="https://x.com/campuscodi/status/1"), True),
            "legacy, no tag": (dict(base, id="l", url="https://twitter.com/campuscodi/status/2"), True),
            "official api": (dict(base, id="a", ingest_source="x_api", url="https://x.com/campuscodi/status/3"), False),
            "mastodon": (dict(base, id="m", ingest_source="mastodon", url="https://mastodon.social/@campuscodi/4"), False),
            "site": (dict(base, id="s", handle="GroupIB_TI", ingest_source="site", url="https://www.group-ib.com/blog/x"), False),
        }
        for name, (post, scraped) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(feed.scraped_from_x(post), scraped)
        posts, dropped = feed.prepare_posts([post for post, _ in cases.values()], [], translate=False)
        self.assertEqual(sorted(p["id"] for p in posts), ["a", "m", "s"])
        self.assertEqual(dropped["scraped_x"], 2)

    def test_the_committed_feed_carries_no_post_scraped_from_x(self):
        live = json.loads((Path(__file__).resolve().parents[1] / "data" / "feed.json").read_text(encoding="utf-8"))
        self.assertEqual([p["id"] for p in live["posts"] if feed.scraped_from_x(p)], [])

    def test_a_takedown_removes_one_post_and_nothing_else(self):
        """The licence-request emails promise removal on the next run; a hold
        is a whole source, this is a single post, by key or by link."""
        now = feed.iso(datetime.now(timezone.utc))
        keep = {"id": "k", "handle": "campuscodi", "text": "Ransomware group claims breach of a hospital", "created_at": now, "url": "https://news.risky.biz/keep/"}
        by_key = dict(keep, id="gone", url="https://news.risky.biz/gone/")
        by_url = dict(keep, id="also-gone", url="https://news.risky.biz/asked/")
        takedowns = ({"campuscodi:gone"}, {"https://news.risky.biz/asked/"})
        posts, dropped = feed.prepare_posts([keep, by_key, by_url], [], translate=False, takedowns=takedowns)
        self.assertEqual([p["id"] for p in posts], ["k"])
        self.assertEqual(dropped["takedown"], 2)
        self.assertEqual(feed.takedown_errors([keep, by_key], takedowns),
                         ["campuscodi:gone: taken down on request but still published"])

    def test_the_takedown_list_is_checked_and_private(self):
        good = {"schema_version": 1, "takedowns": [
            {"post_key": "campuscodi:1", "requested_at": "2026-09-25", "reason": "author asked"}]}
        self.assertEqual(feed.validate_takedowns(good), [])
        bad = {"schema_version": 1, "takedowns": [{"requested_at": "25/9", "reason": ""}]}
        self.assertEqual(len(feed.validate_takedowns(bad)), 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "takedowns.json"
            self.assertEqual(feed.load_takedowns(path), (set(), set()), "no file means nothing withheld")
            path.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                feed.load_takedowns(path)
        # The committed list is valid, and its reasons never ship.
        self.assertEqual(feed.validate_takedowns(json.loads(feed.TAKEDOWN_FILE.read_text(encoding="utf-8"))), [])
        import build_release
        self.assertNotIn("data/takedowns.json", build_release.PUBLIC_FILES + build_release.OPTIONAL_PUBLIC_FILES)

    def test_a_ransomware_affiliate_launch_is_pinned(self):
        """RULES_VERSION 2026-09-25.0: the maintainer pinned both Moondancer
        reports. A shape, not the group's name, so a different group's launch
        pins too; recruiting for anything else does not."""
        for text in ("🚨 Moondancer ransomware group recruiting affiliates on a cybercrime forum",
                     'NEW RANSOMWARE OPERATION: "Nightjar" Launches Affiliate Recruitment Focused on Europe'):
            with self.subTest(text=text[:40]):
                self.assertTrue(feed.is_critical(text))
                self.assertGreaterEqual(feed.score_post(text), feed.HIGH_SCORE)
        self.assertFalse(feed.is_critical("Our partner programme is recruiting resellers across APAC"))

    def test_every_held_source_is_skipped_and_carries_its_own_terms(self):
        """DarkWebInformer joined ransomwarelive on hold on 2026-09-21. The
        registry used to derive licence fields from handle checks, so a
        second held source would have shown the first one's terms URL."""
        held = [a for a in feed.ACCOUNTS if a.get("publication_hold")]
        self.assertEqual(sorted(a["handle"] for a in held), ["DarkWebInformer", "Gi7w0rm", "ransomwarelive"])
        with patch.object(feed, "http_get") as request:
            posts, status = feed.fetch_via_feeds(held)
        request.assert_not_called()
        self.assertEqual(posts, [])
        self.assertEqual(set(status.values()), {"policy_hold"})
        registry = {s["source_id"]: s for s in feed.source_registry(feed.ACCOUNTS, feed.RETIRED_ACCOUNTS, feed.RULES_VERSION)["sources"]}
        for account in held:
            record = registry[account["handle"]]
            self.assertEqual(record["status"], "held")
            self.assertEqual(record["data_license"], "permission_required")
            self.assertEqual(record["license_url"], account["license_url"])
            self.assertTrue(record["reviewed_at"])
        self.assertEqual(registry["DarkWebInformer"]["license_url"], "https://darkwebinformer.com/terms-of-service/")
        self.assertEqual(registry["ransomlook"]["data_license"], "CC-BY-4.0")
        unreviewed = [s for s in registry.values() if s["status"] == "active" and s["data_license"] == "unknown"]
        self.assertTrue(all(s["reviewed_at"] is None and s["license_url"] is None for s in unreviewed), "unknown must mean unreviewed")
        # A roster entry with no licence data gets "unknown", never a neighbour's URL.
        bare = feed.source_registry([{"handle": "x", "profile": "https://x.example", "category": "core", "publication_hold": True}], [], "r")["sources"][0]
        self.assertEqual((bare["data_license"], bare["license_url"], bare["reviewed_at"]), ("unknown", None, None))

    def test_publication_hold_is_not_a_failing_source(self):
        """A held source is never requested, so it is neither healthy nor
        failing: it leaves accounts_total, the failing map and source_health
        alone. Counting it painted 7/8 and a permanent failure for a licensing
        decision, and the dashboard test that assumed the second roster entry
        was healthy blocked every publish once that entry was the hold."""
        held = [a["handle"] for a in feed.ACCOUNTS if a.get("publication_hold")]
        self.assertTrue(held)
        polled = {a["handle"] for a in feed.polled_accounts()}
        self.assertFalse(polled.intersection(held))
        status = {a["handle"]: ("policy_hold" if a.get("publication_hold") else "ok") for a in feed.ACCOUNTS}
        self.assertEqual(feed.count_ok(status), len(polled))
        self.assertEqual(feed.failing_sources(status), {})
        metrics = feed.build_metrics({"generated_at": "2026-09-21T00:00:00Z", "posts": [], "account_status": status})
        self.assertEqual(metrics["accounts_total"], len(polled))
        self.assertEqual(metrics["accounts_ok"], len(polled))
        self.assertEqual(feed.source_health(metrics["accounts_ok"], metrics["accounts_total"]), "ok")

    def test_month_rollover_preserves_partial_labels(self):
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root = Path(folder)
            for name in ("FEED_FILE", "SAMPLE_FILE", "CORPUS_FILE", "RESULT_FILE"):
                stack.enter_context(patch.object(evaluation, name, root / (name + ".json")))
            stamp = datetime.now(timezone.utc).isoformat()
            evaluation.FEED_FILE.write_text(json.dumps({**fresh_snapshot(stamp), "last_successful_fetch_at": stamp, "posts": [{"created_at": stamp, "id": "new", "handle": "test", "text": "new security report", "tier": "normal"}]}), encoding="utf-8")
            evaluation.SAMPLE_FILE.write_text(json.dumps({"period": "2026-08", "items": [{"post_key": "test:old", "text": "old text", "human": {"should_show": False, "should_pin": None, "notes": "human decision"}}]}), encoding="utf-8")
            evaluation.generate(period="2026-09", sample_size=1)
            corpus = json.loads(evaluation.CORPUS_FILE.read_text(encoding="utf-8"))
            self.assertIs(corpus["items"][0]["human"]["should_show"], False)
            self.assertEqual(corpus["items"][0]["human"]["notes"], "human decision")
            sample = json.loads(evaluation.SAMPLE_FILE.read_text(encoding="utf-8"))
            sample["items"][0]["human"].update(should_show=True, should_pin=False, should_taiwan_alert=False)
            evaluation.SAMPLE_FILE.write_text(json.dumps(sample), encoding="utf-8")
            result = evaluation.score()
            self.assertEqual(result["labeled"], 1)
            self.assertEqual(result["corpus_size"], 2)
            self.assertEqual(json.loads(evaluation.RESULT_FILE.read_text(encoding="utf-8"))["labeled"], 1)

    def test_partial_x_failure_falls_back_only_for_failed_accounts(self):
        successful, failed = [a["handle"] for a in feed.x_accounts()]
        with patch.object(feed, "fetch_via_x_api", return_value=([{"id": "one"}], {successful: "ok", failed: "http_429"})), \
             patch.object(feed, "fetch_via_feeds", return_value=([], {failed: "ok"})) as fallback, \
             patch.object(feed, "load_existing", return_value={}), \
             patch.object(feed, "prepare_posts", return_value=([], {})), \
             patch.object(feed, "write_feed"), patch.object(feed, "append_metrics"), \
             patch.dict(feed.os.environ, {"X_BEARER_TOKEN": "fake"}):
            feed.run_fetch()
        handles = {a["handle"] for a in fallback.call_args.args[0]}
        self.assertIn(failed, handles)
        self.assertNotIn(successful, handles)
        self.assertTrue({a["handle"] for a in feed.feed_only_accounts()} <= handles)

    def test_rebuild_does_not_refresh_three_day_old_feed(self):
        old = feed.iso(datetime.now(timezone.utc) - timedelta(days=3))
        existing = {"generated_at": old, "posts": [{"id": "one"}]}
        with patch.object(feed, "load_existing", return_value=existing), \
             patch.object(feed, "prepare_posts", return_value=([], {})), \
             patch.object(feed, "append_metrics"), patch.object(feed, "write_feed") as write:
            feed.run_rebuild()
        rebuilt = write.call_args.args[0]
        self.assertEqual(rebuilt["generated_at"], old)
        self.assertEqual(rebuilt["fetched_at"], old)
        self.assertIsNone(rebuilt["published_at"])
        self.assertGreater(health.feed_age_hours(rebuilt), 71)

    def test_bad_timestamps_and_timezone_ordering(self):
        now = datetime(2026, 9, 20, 12, tzinfo=timezone.utc)
        base = {"id": "a", "handle": "test", "text": "A security report with sufficient detail"}
        for value in (None, "bad", "2026-09-20", "2026-09-20T00:00:00"):
            self.assertEqual(feed.junk_reason({**base, "created_at": value}, now), "invalid_timestamp")
        self.assertEqual(feed.junk_reason({**base, "created_at": "2026-09-21T00:00:00Z"}, now), "future_timestamp")
        posts, _ = feed.clean_and_cap([{**base, "created_at": "2026-09-20T12:00:00+08:00"}, {**base, "id": "b", "created_at": "2026-09-20T05:00:00Z"}], now)
        self.assertEqual([p["id"] for p in posts], ["b", "a"])
        self.assertEqual(posts[1]["created_at"], "2026-09-20T04:00:00Z")

    def test_denial_history_and_unverified_claim_are_distinct(self):
        for text, expected in (("Company denies data breach of 50000 users", "disputed"), ("Previously leaked database of 50000 users resurfaced", "historical")):
            self.assertEqual(feed.evidence_status(text), expected)
            self.assertFalse(feed.is_critical(text))
        self.assertEqual(feed.evidence_status("Example victim", "ransomlook"), "unverified_claim")
        self.assertEqual(feed.evidence_status("Security advisory"), "needs_verification")

    def test_translation_cache_is_invalidated_when_original_changes(self):
        old = {"id": "one", "handle": "test", "text": "old", "text_zh": "cached"}
        updated = {"id": "one", "handle": "test", "text": "corrected"}
        self.assertNotIn("text_zh", feed.merge([old], [updated])[0])
        self.assertEqual(feed.merge([old], [{"id": "one", "handle": "test", "text": "old"}])[0]["text_zh"], "cached")
