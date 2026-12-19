"""Monthly draws use a frozen recent population, never a recycled worksheet."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from freshness_fixture import fresh_snapshot
from scripts import evaluate_sample as ev


class MonthlyDrawTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        files = {name: Path(tmp.name) / name for name in
                 ("FEED_FILE", "CORPUS_FILE", "RESULT_FILE", "SAMPLE_FILE", "WORKSHEET_FILE")}
        changes = patch.multiple(ev, **files)
        changes.start()
        self.addCleanup(changes.stop)
        self.now = datetime.now(timezone.utc) - timedelta(hours=1)
        self.feed = fresh_snapshot(self.now.isoformat())
        self.feed["last_successful_fetch_at"] = self.feed["fetched_at"]
        self.feed["posts"] = [self.post(i) for i in range(4)]
        self.save_feed()

    def post(self, i, days=1):
        return {"id": str(i), "handle": "publisher", "text": f"article {i}",
                "created_at": (self.now - timedelta(days=days)).isoformat()}

    def save_feed(self):
        ev.FEED_FILE.write_text(json.dumps(self.feed))

    def test_rejects_stale_missing_failed_and_insufficient_without_writes(self):
        sample = ev.generate("2026-01", sample_size=2)
        original = [p.read_bytes() for p in (ev.SAMPLE_FILE, ev.CORPUS_FILE)]
        for change in ({"last_successful_fetch_at": None}, {"source_freshness": {}},
                       {"source_health": "degraded"}, {"fetched_at": "2020-01-01T00:00:00Z",
                       "last_successful_fetch_at": "2020-01-01T00:00:00Z"}, {}):
            with self.subTest(change=change), patch.dict(self.feed, change):
                self.save_feed()
                with self.assertRaises(SystemExit):
                    ev.generate("2026-02", sample_size=2)
        self.assertEqual(ev.generate("2026-01"), sample)
        self.feed.update(fetched_at=datetime.now(timezone.utc).isoformat())
        self.feed["last_successful_fetch_at"] = self.feed["fetched_at"]
        self.save_feed()
        with self.assertRaisesRegex(SystemExit, "eligible posts"):
            ev.generate("2026-02")
        self.assertEqual(original, [p.read_bytes() for p in (ev.SAMPLE_FILE, ev.CORPUS_FILE)])

    def test_recency_identity_normalized_text_and_previous_labels(self):
        self.feed["posts"] += [self.post(4, 30), self.post(5, 31), self.post(6, -1),
                               dict(self.post(7), created_at="bad"),
                               dict(self.post(8), text="  ARTICLE   1 "), self.post(1)]
        ev.CORPUS_FILE.write_text(json.dumps({"items": [
            {"post_key": "publisher:2", "text": "revised"},
            {"post_key": "other:3", "text": "article 3"}]}))
        self.save_feed()
        draw = ev.generate(sample_size=3)
        self.assertEqual({i["post_key"] for i in draw["items"]}, {"publisher:0", "publisher:1", "publisher:4"})
        self.assertEqual(draw["excluded"], {"outside_window": 3, "duplicate": 4})

    def test_unanswered_history_survives_two_rollovers_and_rejects_old_exports(self):
        first = ev.generate("2026-01", sample_size=1)
        sheet = ev.worksheet()
        sheet["items"][0]["labels"]["should_pin"] = False
        ev.WORKSHEET_FILE.write_text(json.dumps(sheet))
        with self.assertRaisesRegex(SystemExit, "already contains answers"):
            ev.worksheet()
        for month in ("2026-02", "2026-03"):
            self.now += timedelta(minutes=1)
            self.feed["last_successful_fetch_at"] = self.feed["fetched_at"] = self.now.isoformat()
            self.save_feed()
            sample = ev.generate(month, sample_size=1)
            self.assertEqual(sample["population_size"], 5 - int(month[-2:]))
        with self.assertRaisesRegex(SystemExit, "another draw"):
            ev.apply_labels()
        ev.SAMPLE_FILE.write_text(json.dumps(first))
        with self.assertRaisesRegex(ValueError, "Outdated"):
            ev.score()

    def test_blind_sheet_survives_feed_changes_but_rejects_modified_evidence(self):
        sample = ev.generate(sample_size=2)
        self.feed["posts"] = []
        self.save_feed()
        sheet = ev.worksheet()
        self.assertEqual(len(sheet["items"]), 2)
        self.assertNotIn("prediction", sheet["items"][0])
        row = sheet["items"][0]
        row["labels"]["should_show"] = False
        with patch.dict(row, text="altered"):
            ev.WORKSHEET_FILE.write_text(json.dumps(sheet))
            with self.assertRaisesRegex(SystemExit, "evidence"):
                ev.apply_labels()
        ev.WORKSHEET_FILE.write_text(json.dumps(sheet))
        ev.apply_labels()
        self.assertEqual(ev.score()["sample_id"], sample["sample_id"])
        self.assertIs(ev.load_json(ev.SAMPLE_FILE)["items"][0]["human"]["should_show"], False)

    def test_duplicate_answers_and_changed_browser_exports_fail_before_merge(self):
        sample = ev.generate(sample_size=2)
        sheet = ev.worksheet()
        item = sheet["items"][0]
        item["labels"]["should_pin"] = False
        sheet["items"].append(item)
        ev.WORKSHEET_FILE.write_text(json.dumps(sheet))
        before = ev.CORPUS_FILE.read_bytes()
        with self.assertRaisesRegex(SystemExit, "Duplicate"):
            ev.apply_labels()
        sample["items"][0]["text"] = "edited"
        ev.SAMPLE_FILE.write_text(json.dumps(sample))
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            ev.score()
        self.assertEqual(before, ev.CORPUS_FILE.read_bytes())

    def test_redraw_does_not_reuse_local_answers_or_old_snapshot(self):
        first = ev.generate(sample_size=1)
        with self.assertRaisesRegex(SystemExit, "newer feed"):
            ev.generate(force=True, sample_size=1)
        self.now += timedelta(minutes=1)
        self.feed["last_successful_fetch_at"] = self.feed["fetched_at"] = self.now.isoformat()
        self.save_feed()
        second = ev.generate(force=True, sample_size=1)
        self.assertNotEqual(first["sample_id"], second["sample_id"])
        self.assertNotEqual(first["items"][0]["post_key"], second["items"][0]["post_key"])
