"""An advisory is revised when a field changes, not when the page around it does.

On 2026-09-21 all 28 cached TWCERT advisories had a different whole-page hash
from the day before and byte-identical fields: the site's template had
changed. The page hash sat inside the cached value, the value comparison set
`revision`, and the event fingerprint hashed the whole value, so one template
change would have marked every advisory as revised and revoked every override.
"""
import copy
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_events
import enrich_feed as enrichment

URL = "https://www.twcert.org.tw/tw/cp-132-1-1-1.html"


def page(chrome="<nav>menu</nav>", remediation="更新至 2.0(含)以後版本"):
    return f"""<html><body>{chrome}<table>
    <tr><th>TVN ID</th><td>TVN-202609999</td></tr>
    <tr><th>CVE ID</th><td>CVE-2026-12345</td></tr>
    <tr><th>影響產品</th><td>Product 1.0(含)以前版本</td></tr>
    <tr><th>解決方法</th><td>{remediation}</td></tr>
    <tr><th>公開日期</th><td>2026-09-18</td></tr>
    </table><footer>{chrome}</footer></body></html>""".encode("utf-8")


NOW = datetime(2026, 9, 21, 6, 0, tzinfo=timezone.utc)


class ContentHashTests(unittest.TestCase):
    def test_template_change_keeps_content_hash_and_changes_page_hash(self):
        before = enrichment.parse_advisory(page(), URL)
        after = enrichment.parse_advisory(page(chrome="<nav>new template</nav>"), URL)
        self.assertEqual(before["content_hash"], after["content_hash"])
        self.assertNotEqual(before["page_hash"], after["page_hash"])
        self.assertEqual(enrichment.advisory_content(before), enrichment.advisory_content(after))
        self.assertNotIn("body_hash", before)

    def test_field_change_changes_content_hash(self):
        before = enrichment.parse_advisory(page(), URL)
        after = enrichment.parse_advisory(page(remediation="更新至 3.0(含)以後版本"), URL)
        self.assertNotEqual(before["content_hash"], after["content_hash"])

    def test_refresh_revises_on_fields_only(self):
        old = {"value": enrichment.parse_advisory(page(), URL), "checked_at": (NOW - timedelta(days=2)).isoformat(), "revision": 1}
        same = enrichment.refresh_record(old, lambda: enrichment.advisory_update(page(chrome="<nav>x</nav>"), URL, old), NOW,
                                         content=enrichment.advisory_content)
        self.assertEqual(same["revision"], 1)
        self.assertIsNone(same["previous_hash"])
        self.assertEqual(same["status"], "ok")
        self.assertNotEqual(same["value"]["page_hash"], old["value"]["page_hash"])
        changed = enrichment.refresh_record(old, lambda: enrichment.advisory_update(page(remediation="更新至 3.0(含)以後版本"), URL, old), NOW,
                                            content=enrichment.advisory_content)
        self.assertEqual(changed["revision"], 2)
        self.assertTrue(changed["previous_hash"])

    def test_cache_written_by_the_old_parser_is_not_revised_by_the_new_one(self):
        """The live cache carries body_hash and no content_hash. Re-parsing the
        same fields must not count the new keys as a revision."""
        legacy_value = enrichment.parse_advisory(page(), URL)
        legacy_value.pop("content_hash"); legacy_value.pop("page_hash")
        legacy_value["body_hash"] = "0" * 64
        old = {"value": legacy_value, "checked_at": (NOW - timedelta(days=2)).isoformat(), "revision": 1}
        result = enrichment.refresh_record(old, lambda: enrichment.advisory_update(page(), URL, old), NOW, content=enrichment.advisory_content)
        self.assertEqual(result["revision"], 1)
        self.assertIn("content_hash", result["value"])

    def test_whole_value_comparison_is_still_the_default(self):
        """KEV and EPSS keep comparing everything; only advisories project."""
        old = {"value": {"a": 1}, "revision": 1}
        self.assertEqual(enrichment.refresh_record(old, lambda: {"a": 2}, NOW)["revision"], 2)


class EventSignatureTests(unittest.TestCase):
    def post(self, body):
        value = enrichment.parse_advisory(body, URL)
        return {"id": "1", "handle": "twcertcc", "text": "advisory", "created_at": "2026-09-18T00:00:00Z", "url": URL,
                "evidence_status": "needs_verification", "source_item": {"source_item_id": "twcertcc:1"},
                "enrichment": {"advisory": {"value": value}, "cves": []}}

    def test_signature_ignores_page_hash_but_not_fields(self):
        base = build_events.material_signature([self.post(page())])
        self.assertEqual(base, build_events.material_signature([self.post(page(chrome="<nav>x</nav>"))]))
        self.assertNotEqual(base, build_events.material_signature([self.post(page(remediation="更新至 3.0(含)以後版本"))]))

    def test_signatures_from_another_formula_do_not_bump_versions(self):
        feed = {"rules_version": "r", "posts": [self.post(page())]}
        first = build_events.build(feed)
        self.assertEqual(first["signature_version"], build_events.SIGNATURE_VERSION)
        event = first["events"][0]
        self.assertEqual(event["version"], 1)
        # A previous file from the old formula: same event, a signature this
        # formula would never produce, and no signature_version.
        legacy = copy.deepcopy(first)
        legacy.pop("signature_version")
        legacy["events"][0]["content_signature"] = "f" * 64
        migrated = build_events.build(feed, legacy)
        self.assertEqual(migrated["events"][0]["version"], 1)
        self.assertEqual(migrated["events"][0]["content_signature"], event["content_signature"])
        # Under the same formula a real field change still bumps and revokes.
        changed_feed = {"rules_version": "r", "posts": [self.post(page(remediation="更新至 3.0(含)以後版本"))]}
        bumped = build_events.build(changed_feed, migrated)
        self.assertEqual(bumped["events"][0]["version"], 2)
        self.assertEqual(bumped["events"][0]["history"][-1]["action"], "content_changed")
        # And a template-only change under the same formula does not.
        chrome_feed = {"rules_version": "r", "posts": [self.post(page(chrome="<nav>x</nav>", remediation="更新至 3.0(含)以後版本"))]}
        self.assertEqual(build_events.build(chrome_feed, bumped)["events"][0]["version"], 2)


if __name__ == "__main__":
    unittest.main()
