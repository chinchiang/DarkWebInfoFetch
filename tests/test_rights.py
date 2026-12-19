import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import apply_takedown, build_release, fetch_feed as feed


class RightsTests(unittest.TestCase):
    def test_pending_review_is_not_permission_or_hold(self):
        registry = feed.source_registry(feed.ACCOUNTS, feed.RETIRED_ACCOUNTS, feed.RULES_VERSION)
        pending = {s["source_id"] for s in registry["sources"]
                   if s["data_license"] == "pending_review" and s["status"] == "active"
                   and s["reviewed_at"] and s["license_url"].startswith("https://")}
        self.assertEqual(pending, {"campuscodi", "twcertcc", "GroupIB_TI", "GossiTheDog"})
        post = {"tier": "high", "text": "Test", "handle": "GroupIB_TI", "id": "1"}
        self.assertIn(b"Source: Group-IB\nReuse rights unconfirmed", feed.rss_bytes({"posts": [post]}))

    def test_public_list_rejects_free_text_and_bad_records(self):
        entry = {"post_key": "campuscodi:1", "reason": "privacy", "requested_at": "2026-12-19"}
        for bad in ({"requested_by": "person"}, {"reason": "personal details"},
                    {"requested_at": "2026-02-30"}, {"post_key": ["key"]},
                    {"url": "https://example.org/?private=1"}):
            with self.subTest(bad=bad):
                self.assertTrue(feed.validate_takedowns({"schema_version": 1, "takedowns": [entry | bad]}))

    def test_verified_key_only_and_repeat_safe(self):
        post = {"handle": "campuscodi", "id": "abc", "text": "private content"}
        with tempfile.TemporaryDirectory() as tmp, patch.object(feed, "TAKEDOWN_FILE", Path(tmp) / "list.json"), \
                patch.object(feed, "load_existing", return_value={"posts": [post]}):
            with self.assertRaises(ValueError):
                feed.load_takedowns()
            feed.TAKEDOWN_FILE.write_text('{"schema_version":1,"takedowns":[]}')
            with self.assertRaises(ValueError):
                apply_takedown.register("campuscodi:absent", "other")
            for _ in range(2):
                apply_takedown.register("CampusCodi:abc", "privacy")
            rows = json.loads(feed.TAKEDOWN_FILE.read_text())["takedowns"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(set(rows[0]), {"post_key", "requested_at", "reason"})
            self.assertTrue(feed.taken_down(post, feed.load_takedowns()))

    def test_policy_is_reachable_and_allowlisted(self):
        self.assertIn("privacy.html", build_release.PUBLIC_FILES)
        for name in ("index", "archive", "events", "metrics"):
            self.assertIn('href="privacy.html"', (feed.ROOT / f"{name}.html").read_text())
        policy = (feed.ROOT / "privacy.html").read_text()
        for form in ("contact.yml", "takedown.yml"):
            self.assertIn("template=" + form, policy)
            self.assertTrue((feed.ROOT / ".github/ISSUE_TEMPLATE" / form).is_file())
