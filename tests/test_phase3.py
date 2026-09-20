import copy
import json
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
from scripts import build_reader as reader
from scripts import build_events
from tests.test_phase2 import feed, post


class ReaderTests(unittest.TestCase):
    def test_snapshot_chunks_and_latest_rss(self):
        f = feed(*(post(str(i), str(i)) for i in range(60)))
        events = build_events.build(f)
        index, files = reader.create(f, events)
        self.assertEqual(len(index["rows"]), 60)
        self.assertEqual(len([k for k in files if k.startswith("detail-")]), 3)
        for row in index["rows"]:
            chunk = json.loads(files[row["detail"]])
            self.assertEqual(chunk["snapshot"], index["snapshot"])
            self.assertTrue(any(e["event_id"] == row["event_id"] for e in chunk["events"]))
        rss = ET.fromstring(files["latest.xml"])
        self.assertIn(index["snapshot"], rss.findtext("channel/generator"))
        self.assertEqual(len(rss.findall("channel/item")), 60)
        self.assertTrue(all("snapshot" in e.findtext("description") for e in rss.findall("channel/item")))

    def test_retired_event_identity_and_stale_index(self):
        f = feed(post("a"), post("b"))
        first = build_events.build(f)
        index, _ = reader.create(f, first)
        f2 = feed(post("a"))
        second = build_events.build(f2, first)
        current, _ = reader.create(f2, second, index)
        self.assertEqual(len(current["retired_ids"]), 1)
        self.assertNotIn("title", str(current["retired_ids"]))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader.write(f, first, root)
            reader.validate(root, f, first)
            path = root / "data/reader/index.json"
            changed = json.loads(path.read_text(encoding="utf-8"))
            changed["rows"][0]["title"] = "corruption"
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaises(ValueError):
                reader.validate(root, f, first)

    def test_translation_changes_snapshot_not_event_version(self):
        f = feed(post("a"))
        first = build_events.build(f)
        a, _ = reader.create(f, first)
        translated = copy.deepcopy(f)
        translated["posts"][0]["text_zh"] = "translated"
        second = build_events.build(translated, first)
        b, _ = reader.create(translated, second)
        self.assertNotEqual(a["snapshot"], b["snapshot"])
        self.assertEqual(a["rows"][0]["version"], b["rows"][0]["version"])


if __name__ == "__main__":
    unittest.main()
