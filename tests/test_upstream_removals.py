"""A post its publisher removed should leave the site too, without a feed
hiccup being mistaken for a deletion."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import fetch_feed as feed  # noqa: E402

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
URL = "https://example.social/@author.rss"


def post(number, days_old, handle="campuscodi", url=URL):
    return {"id": f"p{number}", "handle": handle, "ingest_url": url, "text": f"post {number}",
            "created_at": feed.iso(NOW - timedelta(days=days_old))}


def run(existing, fetched, previous=None, status="ok_mastodon", now=NOW, handle="campuscodi"):
    return feed.upstream_removals(existing, fetched, {handle: status}, previous or {}, now)


class DetectionTests(unittest.TestCase):
    def setUp(self):
        # Held: five posts, 1 to 5 days old. The feed still serves 1, 2, 4, 5.
        self.held = [post(n, n) for n in range(1, 6)]
        self.served = [post(n, n) for n in (1, 2, 4, 5)]

    def test_a_post_missing_inside_the_window_is_noted_not_removed(self):
        watch, gone = run(self.held, self.served)
        self.assertEqual(gone, set())
        self.assertEqual(watch, {"campuscodi:p3": {"since": feed.iso(NOW), "runs": 1}})

    def test_it_is_removed_after_three_reads_and_a_day(self):
        watch, gone = {}, set()
        for step in range(3):
            watch, gone = run(self.held, self.served, watch, now=NOW + timedelta(hours=12 * step))
        self.assertEqual(gone, {"campuscodi:p3"})
        self.assertEqual(watch, {}, "a removed post is no longer waited on")

    def test_three_reads_within_a_day_are_not_enough(self):
        """Manual re-runs must not shorten the wait: it counts hours as well."""
        watch = {}
        for step in range(5):
            watch, gone = run(self.held, self.served, watch, now=NOW + timedelta(hours=step))
        self.assertEqual(gone, set())
        self.assertEqual(watch["campuscodi:p3"]["runs"], 5)

    def test_a_day_with_only_two_reads_is_not_enough(self):
        watch, _ = run(self.held, self.served)
        watch, gone = run(self.held, self.served, watch, now=NOW + timedelta(days=3))
        self.assertEqual(gone, set())

    def test_a_post_that_comes_back_is_forgotten(self):
        watch, _ = run(self.held, self.served)
        watch, gone = run(self.held, self.held, watch, now=NOW + timedelta(hours=12))
        self.assertEqual((watch, gone), ({}, set()))

    def test_the_newest_post_being_deleted_is_caught(self):
        watch, _ = run(self.held, [post(n, n) for n in (2, 3, 4, 5)])
        self.assertEqual(list(watch), ["campuscodi:p1"])


class NoEvidenceTests(unittest.TestCase):
    """The cases where absence says nothing."""

    def setUp(self):
        self.held = [post(n, n) for n in range(1, 6)]

    def test_posts_older_than_the_window_have_only_scrolled_out(self):
        watch, gone = run(self.held, [post(1, 1), post(2, 2)])
        self.assertEqual((watch, gone), ({}, set()))

    def test_the_oldest_served_item_itself_is_the_boundary(self):
        # p3 is exactly as old as the oldest item served; a feed cut at that
        # second could have dropped either.
        twin = dict(post(9, 3))
        watch, _ = run(self.held, [post(1, 1), post(2, 2), twin])
        self.assertEqual(watch, {})

    def test_a_source_that_failed_or_answered_empty_changes_nothing(self):
        earlier = {"campuscodi:p3": {"since": "2026-12-20T00:00:00Z", "runs": 9}}
        for status in ("error", "http_503", "empty", "stale_feed", "policy_hold"):
            with self.subTest(status=status):
                watch, gone = run(self.held, [], earlier, status=status)
                self.assertEqual(gone, set())
                self.assertEqual(watch, earlier, "the earlier note must survive an outage untouched")

    def test_a_post_read_through_another_feed_url_is_left_alone(self):
        served = [post(n, n, url="https://mirror.example/feed") for n in (1, 2, 4, 5)]
        watch, gone = run(self.held, served)
        self.assertEqual((watch, gone), ({}, set()))

    def test_another_sources_feed_says_nothing_about_this_one(self):
        other = [post(n, n, handle="GossiTheDog") for n in (1, 5)]
        watch, gone = feed.upstream_removals(self.held, other,
                                             {"GossiTheDog": "ok_mastodon", "campuscodi": "error"}, {}, NOW)
        self.assertEqual((watch, gone), ({}, set()))

    def test_sample_posts_are_never_considered(self):
        sample = dict(post(3, 3), sample=True)
        watch, _ = run([sample], [post(1, 1), post(5, 5)])
        self.assertEqual(watch, {})

    def test_an_unreadable_date_is_not_a_deletion(self):
        broken = dict(post(3, 3), created_at="not a date")
        watch, _ = run([broken], [post(1, 1), post(5, 5)])
        self.assertEqual(watch, {})


class MassDisappearanceTests(unittest.TestCase):
    """A publisher serving an old copy of its feed looks like many posts
    vanishing at once. That is believed only after a week."""

    def setUp(self):
        self.held = [post(n, n) for n in range(1, 11)]
        self.served = [post(n, n) for n in (1, 2, 10)]   # seven of nine in-window posts gone

    def read(self, days):
        watch = {}
        for step in range(days * 2 + 1):
            watch, gone = run(self.held, self.served, watch, now=NOW + timedelta(hours=12 * step))
        return watch, gone

    def test_it_waits_a_week(self):
        watch, gone = self.read(days=3)
        self.assertEqual(gone, set())
        self.assertEqual(len(watch), 7)

    def test_and_then_believes_it(self):
        _, gone = self.read(days=7)
        self.assertEqual(len(gone), 7)

    def test_two_posts_are_never_called_a_mass(self):
        held = [post(n, n) for n in (1, 2, 3, 4)]
        watch = {}
        for step in range(3):
            watch, gone = run(held, [post(1, 1), post(4, 4)], watch, now=NOW + timedelta(hours=12 * step))
        self.assertEqual(gone, {"campuscodi:p2", "campuscodi:p3"})


class RunFetchTests(unittest.TestCase):
    def fetch(self, existing, served):
        written = {}
        with patch.object(feed, "fetch_via_feeds", return_value=(served, {"campuscodi": "ok"})), \
             patch.object(feed, "load_existing", return_value=existing), \
             patch.object(feed, "add_translations"), patch.object(feed, "append_metrics") as metrics, \
             patch.object(feed, "write_feed", side_effect=lambda doc: written.update(doc)):
            feed.run_fetch()
        return written, metrics.call_args.args[0]

    def test_a_removed_post_leaves_the_feed_and_is_counted(self):
        now = datetime.now(timezone.utc)

        def item(number, hours):
            return {"id": f"p{number}", "handle": "campuscodi", "name": "campuscodi", "ingest_url": URL,
                    "ingest_source": "mastodon", "url": f"https://example.social/@author/{number}",
                    "text": f"Ransomware group claims breach of hospital number {number}",
                    "created_at": feed.iso(now - timedelta(hours=hours)), "tags": ["ransomware"]}
        held = [item(n, n * 10) for n in (1, 2, 3)]
        long_ago = {"since": feed.iso(now - timedelta(days=2)), "runs": 2}
        written, metrics = self.fetch({"posts": held, "upstream_missing": {"campuscodi:p2": long_ago}},
                                      [item(1, 10), item(3, 30)])
        self.assertEqual(sorted(p["id"] for p in written["posts"]), ["p1", "p3"])
        self.assertEqual(written["upstream_missing"], {})
        self.assertEqual(metrics["dropped"].get("upstream_removed"), 1)

    def test_the_note_is_carried_in_the_feed_between_runs(self):
        now = datetime.now(timezone.utc)

        def item(number, hours):
            return {"id": f"p{number}", "handle": "campuscodi", "name": "campuscodi", "ingest_url": URL,
                    "ingest_source": "mastodon", "url": f"https://example.social/@author/{number}",
                    "text": f"Ransomware group claims breach of hospital number {number}",
                    "created_at": feed.iso(now - timedelta(hours=hours)), "tags": ["ransomware"]}
        written, _ = self.fetch({"posts": [item(n, n * 10) for n in (1, 2, 3)]}, [item(1, 10), item(3, 30)])
        self.assertEqual(sorted(p["id"] for p in written["posts"]), ["p1", "p2", "p3"])
        self.assertEqual(written["upstream_missing"]["campuscodi:p2"]["runs"], 1)


if __name__ == "__main__":
    unittest.main()
