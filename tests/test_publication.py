"""The deploy write-back: data/publication.json and everything that reads it."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from freshness_fixture import fresh_snapshot
import build_release
import check_freshness
import fetch_feed as feed
import record_publication as publication

NOW = datetime(2026, 9, 21, 6, 0, tzinfo=timezone.utc)


def entry(**overrides):
    base = {"published_at": "2026-09-21T05:04:22Z", "release_id": "abc123", "feed_fetched_at": "2026-09-21T04:41:30Z",
            "head_sha": "eaaaa696", "page_url": "https://example.github.io/DarkWebInfoFetch/",
            "run_url": "https://github.com/example/DarkWebInfoFetch/actions/runs/1"}
    base.update(overrides)
    return base


class RecordTests(unittest.TestCase):
    def test_record_creates_then_prepends_and_bounds_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            first = publication.record(entry(), path=path, now=NOW)
            self.assertEqual(first["latest"], entry())
            self.assertEqual(len(first["history"]), 1)
            for i in range(1, publication.HISTORY_LIMIT + 5):
                later = NOW + timedelta(hours=i)
                publication.record(entry(published_at=later.strftime("%Y-%m-%dT%H:%M:%SZ"), release_id=f"r{i}",
                                         feed_fetched_at=(later - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")),
                                   path=path, now=later)
            doc = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(doc["history"]), publication.HISTORY_LIMIT)
            self.assertEqual(doc["latest"], doc["history"][0])
            self.assertEqual(doc["latest"]["release_id"], f"r{publication.HISTORY_LIMIT + 4}")
            self.assertEqual(publication.validate_record(doc), [])

    def test_record_refuses_bad_input_and_leaves_the_file_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            publication.record(entry(), path=path, now=NOW)
            before = path.read_bytes()
            for bad in (entry(published_at="2026-09-21 05:04:22"),                # no timezone
                        entry(published_at="2026-09-22T05:04:22Z"),               # in the future
                        entry(published_at="2026-09-21T04:00:00Z"),               # before its fetch
                        entry(page_url="http://insecure.example/"),
                        entry(release_id="../escape")):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    publication.record(bad, path=path, now=NOW)
            self.assertEqual(path.read_bytes(), before)

    def test_published_at_is_only_claimed_for_the_recorded_fetch(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            self.assertIsNone(publication.published_at_for("2026-09-21T04:41:30Z", path=path))
            publication.record(entry(), path=path, now=NOW)
            self.assertEqual(publication.published_at_for("2026-09-21T04:41:30Z", path=path), "2026-09-21T05:04:22Z")
            self.assertIsNone(publication.published_at_for("2026-09-21T12:30:00Z", path=path))
            self.assertIsNone(publication.published_at_for(None, path=path))
            path.write_text("{not json", encoding="utf-8")
            self.assertIsNone(publication.published_at_for("2026-09-21T04:41:30Z", path=path))

    def test_a_fetch_published_twice_keeps_its_first_publication_and_validates_against_any(self):
        """A rebuild republishes the same fetch under a new release id. The
        feed's published_at is when that content first went live, and the
        validator must accept any recorded deploy of the fetch -- the first
        version compared against the newest and failed the record job."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            first = entry()
            publication.record(first, path=path, now=NOW)
            again = entry(published_at="2026-09-21T14:36:40Z", release_id="d7a7be32", head_sha="8da0661b")
            doc = publication.record(again, path=path, now=NOW + timedelta(hours=9))
            self.assertEqual(doc["latest"], again)
            self.assertEqual(publication.published_at_for("2026-09-21T04:41:30Z", path=path), first["published_at"])
            feed_rebuilt_after_first = {"fetched_at": "2026-09-21T04:41:30Z", "published_at": first["published_at"]}
            feed_rebuilt_after_second = {"fetched_at": "2026-09-21T04:41:30Z", "published_at": again["published_at"]}
            feed_wrong = {"fetched_at": "2026-09-21T04:41:30Z", "published_at": "2026-09-21T09:00:00Z"}
            feed_other_fetch = {"fetched_at": "2026-09-21T12:00:00Z", "published_at": first["published_at"]}
            self.assertEqual(publication.feed_publication_errors(feed_rebuilt_after_first, doc), [])
            self.assertEqual(publication.feed_publication_errors(feed_rebuilt_after_second, doc), [])
            self.assertTrue(publication.feed_publication_errors(feed_wrong, doc))
            self.assertTrue(publication.feed_publication_errors(feed_other_fetch, doc))
            self.assertTrue(publication.feed_publication_errors({"fetched_at": "x", "published_at": "2026-09-21T05:04:22Z"}, None))
            self.assertEqual(publication.feed_publication_errors({"fetched_at": "x", "published_at": None}, None), [])

    def test_cli_writes_the_record(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            e = entry()
            argv = ["--file", str(path)] + [f"--{k.replace('_', '-')}={v}" for k, v in e.items()]
            self.assertEqual(publication.main(argv), 0)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["latest"], e)


class RebuildTests(unittest.TestCase):
    def test_rebuild_fills_published_at_only_for_the_deployed_fetch(self):
        """A fresh fetch is never published at build time; a rebuild of the
        exact fetch the deploy job recorded is."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "publication.json"
            publication.record(entry(feed_fetched_at="2026-09-21T04:41:30Z"), path=path, now=NOW)
            with patch.object(publication, "PUBLICATION_FILE", path):
                self.assertEqual(feed.published_at_for("2026-09-21T04:41:30Z"), "2026-09-21T05:04:22Z")
                self.assertIsNone(feed.published_at_for("2026-09-21T12:30:00Z"))


class WatchdogTests(unittest.TestCase):
    def test_watchdog_requires_publication_after_deployment(self):
        self.assertTrue(check_freshness.check_publication(None, now=NOW))

    def test_missing_registry_or_source_cannot_shrink_the_checks(self):
        for field in ("source_registry", "source_freshness"):
            snapshot = fresh_snapshot(NOW.isoformat())
            snapshot.pop(field)
            self.assertTrue(check_freshness.check(snapshot, NOW))
        snapshot = fresh_snapshot(NOW.isoformat())
        snapshot["source_registry"]["sources"].pop()
        self.assertTrue(check_freshness.check(snapshot, NOW))
        snapshot = fresh_snapshot(NOW.isoformat())
        snapshot["source_freshness"].popitem()
        self.assertTrue(check_freshness.check(snapshot, NOW))

    def test_endpoint_times_at_and_outside_limits(self):
        snapshot = fresh_snapshot(NOW.isoformat())
        record = next(iter(snapshot["source_freshness"].values()))
        for seconds, valid in ((-93600, True), (-93601, False), (300, True), (301, False)):
            with self.subTest(seconds=seconds):
                record["last_success_at"] = (NOW + timedelta(seconds=seconds)).isoformat()
                self.assertEqual(not check_freshness.check(snapshot, NOW), valid)
        for bad in ({}, None, {"last_success_at": "invalid"}, {"last_success_at": "2026-09-21"}):
            snapshot["source_freshness"][next(iter(snapshot["source_freshness"]))] = bad
            self.assertTrue(check_freshness.check(snapshot, NOW))

    def test_rebuild_and_invalid_success_do_not_substitute_for_a_fetch(self):
        snapshot = fresh_snapshot(NOW.isoformat())
        snapshot.pop("fetched_at")
        self.assertTrue(check_freshness.check(snapshot, NOW))
        snapshot.update(fetched_at=NOW.isoformat(), last_successful_fetch_at=None)
        self.assertTrue(check_freshness.check(snapshot, NOW))

    def test_a_recent_publication_passes_and_a_stale_one_fails(self):
        doc = {"schema_version": 1, "latest": entry(), "history": [entry()]}
        self.assertEqual(check_freshness.check_publication(doc, now=NOW), [])
        self.assertTrue(check_freshness.check_publication(doc, now=NOW + timedelta(hours=27)))

    def test_the_release_gate_does_not_read_the_publication_record(self):
        """check() must stay indifferent to the last publish, or a red publish
        could never be recovered from: the gate would refuse the fix."""
        fresh = fresh_snapshot(NOW.isoformat())
        self.assertEqual(check_freshness.check(fresh, now=NOW), [])


class ReleaseTests(unittest.TestCase):
    def test_publication_record_ships_when_present_and_build_survives_without_it(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in build_release.PUBLIC_FILES:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test", encoding="utf-8")
            (root / "assets").mkdir()
            fixture = {"parser_version": "p", "rules_version": "r", **fresh_snapshot(datetime.now(timezone.utc).isoformat()), "posts": [{"handle": "test"}]}
            (root / "data/feed.json").write_text(json.dumps(fixture))
            without = build_release.build(root, validate=False)
            self.assertFalse((without / "data/publication.json").exists())
            publication.record(entry(), path=root / "data/publication.json", now=NOW)
            with_record = build_release.build(root, validate=False)
            self.assertTrue((with_record / "data/publication.json").exists())
            self.assertIn("data/publication.json", build_release.verify(with_record)["files"])
            self.assertIsNone(build_release.verify(with_record)["published_at"])

    def test_the_release_gate_refuses_held_and_retired_sources(self):
        """The last line of defence if prepare_posts ever lets one through:
        a held or retired source's post must not reach the public artifact."""
        for field, handle, message in (("publication_holds", "ransomwarelive", "Held source"),
                                       ("retired", "MonThreat", "Retired source")):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                for name in build_release.PUBLIC_FILES:
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("test", encoding="utf-8")
                (root / "assets").mkdir()
                stamp = datetime.now(timezone.utc).isoformat()
                (root / "data/feed.json").write_text(json.dumps({
                    "parser_version": "p", "rules_version": "r", **fresh_snapshot(stamp),
                    field: [handle], "posts": [{"handle": "test"}, {"handle": handle}]}))
                with self.assertRaisesRegex(ValueError, message):
                    build_release.build(root, validate=False)

    def test_github_output_carries_release_id_and_fetched_at(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in build_release.PUBLIC_FILES:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test", encoding="utf-8")
            (root / "assets").mkdir()
            stamp = datetime.now(timezone.utc).isoformat()
            (root / "data/feed.json").write_text(json.dumps({"parser_version": "p", "rules_version": "r", **fresh_snapshot(stamp), "posts": [{"handle": "test"}]}))
            output = root / "github_output"
            original = build_release.build
            with patch.dict(os.environ, {"GITHUB_OUTPUT": str(output)}), \
                    patch.object(sys, "argv", ["build_release.py", "--output", str(root / "build")]), \
                    patch.object(build_release, "build", lambda output=None, freshness=True: original(root, output=output, validate=False, freshness=freshness)):
                build_release.main()
            lines = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
            self.assertEqual(lines["fetched_at"], stamp)
            self.assertRegex(lines["release_id"], r"^[a-f0-9]{24}$")


if __name__ == "__main__":
    unittest.main()
