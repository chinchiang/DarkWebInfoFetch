"""Regression coverage for the 2026-10-07 audit fixes; no network."""
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_feed as feed
import notify_health as health

NOW = datetime(2026, 10, 7, 5, tzinfo=timezone.utc)
BASE = {"handle": "ransomlook", "text": "Four Hands LLC By umbra", "url": "https://example.test/x"}


def rss(pub_date):
    return (f"<rss><channel><item><title>Acme Corp listed by a ransomware group</title>"
            f"<link>https://example.test/a</link><guid>a</guid><pubDate>{pub_date}</pubDate>"
            f"</item></channel></rss>").encode()


class FeedFileSafetyTests(unittest.TestCase):
    def test_corrupt_feed_is_an_error_not_an_empty_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "feed.json"
            path.write_text('{"posts": [', encoding="utf-8")
            with patch.object(feed, "DATA_FILE", path):
                with self.assertRaises(feed.CorruptFeed):
                    feed.load_existing()

    def test_missing_feed_is_a_first_run(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(feed, "DATA_FILE", Path(tmp) / "feed.json"):
            self.assertEqual(feed.load_existing(), {})

    def test_write_atomic_leaves_no_temporary_and_replaces_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "x.json"
            feed.write_atomic(path, "one")
            feed.write_atomic(path, b"two")
            self.assertEqual(path.read_text(), "two")
            self.assertEqual([p.name for p in path.parent.iterdir()], ["x.json"])


class PubDateZoneTests(unittest.TestCase):
    def test_zone_less_pubdate_is_rejected_unless_declared(self):
        self.assertEqual(feed.parse_feed(rss("Tue, 30 Sep 2026 17:43:00"), "acct")[0]["created_at"], "")
        declared = feed.parse_feed(rss("Tue, 30 Sep 2026 17:43:00"), "acct", "site", timezone.utc)
        self.assertEqual(declared[0]["created_at"], "2026-09-30T17:43:00Z")

    def test_result_does_not_depend_on_the_host_zone(self):
        previous = os.environ.get("TZ")
        try:
            results = set()
            for zone in ("UTC", "Asia/Taipei"):
                os.environ["TZ"] = zone
                if hasattr(__import__("time"), "tzset"):
                    __import__("time").tzset()
                results.add(feed.parse_feed(rss("Tue, 30 Sep 2026 17:43:00 -0000"), "acct")[0]["created_at"])
            self.assertEqual(results, {"2026-09-30T17:43:00Z"})
        finally:
            if previous is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = previous
            if hasattr(__import__("time"), "tzset"):
                __import__("time").tzset()

    def test_explicit_offsets_still_convert(self):
        post = feed.parse_feed(rss("Tue, 30 Sep 2026 17:43:00 +0800"), "acct")[0]
        self.assertEqual(post["created_at"], "2026-09-30T09:43:00Z")

    def test_groupib_declares_the_zone_its_feed_omits(self):
        account = next(a for a in feed.ACCOUNTS if a["handle"] == "GroupIB_TI")
        self.assertIn(account["pubdate_zone"], feed.PUBDATE_ZONES)
        with patch.object(feed, "http_get", return_value=(200, rss("Tue, 06 Oct 2026 08:15:29"))):
            posts, status = feed.fetch_via_feeds([account])
        self.assertEqual(posts[0]["created_at"], "2026-10-06T08:15:29Z")
        self.assertEqual(status["GroupIB_TI"], "ok")


class ClockSkewTests(unittest.TestCase):
    def test_small_skew_is_clamped_and_kept(self):
        post = {**BASE, "id": "a", "created_at": feed.iso(NOW + timedelta(minutes=94))}
        kept, dropped = feed.clean_and_cap([post], NOW)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["created_at"], feed.iso(NOW))
        self.assertNotIn("future_timestamp", dropped)

    def test_large_skew_still_drops(self):
        post = {**BASE, "id": "a", "created_at": feed.iso(NOW + timedelta(hours=5))}
        kept, dropped = feed.clean_and_cap([post], NOW)
        self.assertEqual(kept, [])
        self.assertEqual(dropped, {"future_timestamp": 1})

    def test_next_run_takes_the_upstream_time_back(self):
        upstream = feed.iso(NOW + timedelta(minutes=30))
        first, _ = feed.clean_and_cap([{**BASE, "id": "a", "created_at": upstream}], NOW)
        later = NOW + timedelta(hours=8)
        merged = feed.merge(first, [{**BASE, "id": "a", "created_at": upstream}])
        second, _ = feed.clean_and_cap(merged, later)
        self.assertEqual(second[0]["created_at"], upstream)


class CapAccountingTests(unittest.TestCase):
    def test_total_cap_does_not_double_count(self):
        posts = [{"handle": f"h{i % 2}", "id": str(i), "text": "A security report with detail",
                  "created_at": feed.iso(NOW - timedelta(days=30, minutes=i))} for i in range(10)]
        with patch.object(feed, "MAX_TOTAL_POSTS", 3), patch.object(feed, "MAX_PER_ACCOUNT", 1):
            kept, dropped = feed.clean_and_cap(posts, NOW)
        self.assertEqual(len(kept) + sum(dropped.values()), 10)


class ResilienceTests(unittest.TestCase):
    def test_translation_never_raises(self):
        import http.client
        for exc in (http.client.IncompleteRead(b""), UnicodeDecodeError("utf-8", b"", 0, 1, "x"), KeyError(0)):
            with patch.object(feed.OPENER, "open", side_effect=exc):
                self.assertIsNone(feed.translate_zh("hello"))

    def test_x_api_skips_held_sources_and_survives_rejection(self):
        with patch.object(feed, "http_get", side_effect=feed.UpstreamRejected("too big")) as request:
            posts, status = feed.fetch_via_x_api("token")
        self.assertEqual(posts, [])
        held = [a["handle"] for a in feed.x_accounts() if a.get("publication_hold")]
        for handle in held:
            self.assertEqual(status[handle], "policy_hold")
        for call in request.call_args_list:
            for handle in held:
                self.assertNotIn(handle, call.args[0])

    def test_http_get_enforces_a_wall_clock_deadline(self):
        class Drip(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, n=-1):
                return super().read(1)

        clock = iter(range(0, 1000, 10))
        with patch.object(feed, "check_destination"), \
                patch.object(feed.OPENER, "open", return_value=Drip(b"x" * 100)), \
                patch.object(feed.time, "monotonic", side_effect=lambda: next(clock)):
            with self.assertRaises(TimeoutError):
                feed.http_get("https://example.test/rss", deadline=30)


class HealthTests(unittest.TestCase):
    def test_unreadable_feed_is_reported(self):
        with patch.object(health, "load_feed", return_value={}), \
                patch.dict(os.environ, {"GITHUB_TOKEN": "", "PIPELINE_STATUS": "success"}), \
                patch("builtins.print") as printed:
            health.main()
        self.assertIn("feed.json", "".join(str(c) for c in printed.call_args_list))


class WorkflowHardeningTests(unittest.TestCase):
    WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

    def test_runner_image_is_pinned(self):
        """ubuntu-latest moves to Ubuntu 26 from 2026-10-19; move on purpose."""
        for path in self.WORKFLOWS.glob("*.yml"):
            with self.subTest(workflow=path.name):
                self.assertNotIn("ubuntu-latest", path.read_text(encoding="utf-8"))

    def test_jobs_that_run_node_install_it(self):
        for path in self.WORKFLOWS.glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            if "ci_check.sh" in text or "node " in text:
                with self.subTest(workflow=path.name):
                    self.assertIn("actions/setup-node@", text)

    def test_writers_keep_no_credentials_in_the_checkout(self):
        """The steps that parse untrusted feeds must not hold a push token."""
        for name in ("fetch.yml", "evaluate.yml"):
            text = (self.WORKFLOWS / name).read_text(encoding="utf-8")
            with self.subTest(workflow=name):
                self.assertIn("persist-credentials: false", text)
                commit = text[text.index("git config --local http.https://github.com/.extraheader"):]
                self.assertIn("git push", commit)
                before = text[:text.index("git config --local http.https://github.com/.extraheader")]
                self.assertEqual(before.count("secrets.GITHUB_TOKEN"), 1,
                                 "only the commit step should receive the token")

    def test_ci_runs_one_shared_check_list(self):
        for name in ("fetch.yml", "publish.yml", "validate.yml"):
            with self.subTest(workflow=name):
                self.assertIn("scripts/ci_check.sh", (self.WORKFLOWS / name).read_text(encoding="utf-8"))


class TeamAndReleaseTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from scripts.team_store import Store, TeamError
        self.TeamError = TeamError
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "team.sqlite3")

    def test_failures_during_a_lockout_do_not_extend_it(self):
        clock = [1_000_000.0]
        with patch("scripts.team_store.time.time", side_effect=lambda: clock[0]):
            for _ in range(5):
                with self.assertRaises(self.TeamError):
                    self.store.login("victim", "wrong-password", "127.0.0.1")
            clock[0] += 290
            with self.assertRaises(self.TeamError) as err:
                self.store.login("victim", "wrong-password", "127.0.0.1")
            self.assertEqual(err.exception.status, 429)
            clock[0] += 20  # 310 s after the first failure: the window is over
            with self.assertRaises(self.TeamError) as err:
                self.store.login("victim", "wrong-password", "127.0.0.1")
            self.assertEqual(err.exception.status, 401)

    def test_malformed_cookie_is_unauthenticated(self):
        import http.client
        import threading
        from scripts.team_server import make_server
        server = make_server(self.store, {})
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        from http.cookies import CookieError, SimpleCookie
        # Which headers SimpleCookie rejects differs by Python version, so
        # make it reject this one and check the server's answer.
        with patch.object(SimpleCookie, "load", side_effect=CookieError("Illegal key")):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            conn.request("GET", "/api/me", headers={"Cookie": "dwteam=x"})
            status = conn.getresponse().status
            conn.close()
        self.assertEqual(status, 401)

    def test_release_refuses_a_symlinked_public_file(self):
        from scripts.build_release import PUBLIC_FILES, build
        root = Path(self.tmp.name) / "public"
        for name in PUBLIC_FILES:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test", encoding="utf-8")
        secret = Path(self.tmp.name) / "secret.json"
        secret.write_text('{"posts": []}', encoding="utf-8")
        (root / "data/feed.json").unlink()
        (root / "data/feed.json").symlink_to(secret)
        with self.assertRaisesRegex(ValueError, "symlink"):
            build(root, validate=False)

    def test_release_scans_rss_for_private_fields(self):
        from scripts.build_release import scan_public
        stage = Path(self.tmp.name) / "stage"
        stage.mkdir()
        (stage / "feed.xml").write_bytes(b"<rss><channel><item><notes>x</notes></item></channel></rss>")
        with self.assertRaisesRegex(ValueError, "Private"):
            scan_public(stage)


if __name__ == "__main__":
    unittest.main()
