"""Failure-oriented contracts for provenance, official enrichment and releases."""
import copy
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from freshness_fixture import fresh_snapshot
from scripts import evidence, enrich_feed as enrichment, build_release, check_freshness


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.stamp = self.now.isoformat()
        self.registry = evidence.source_registry([{"handle": "test", "profile": "https://example.com", "category": "core"}], [], "rules")
        self.feed = {"rules_version": "rules", "fetched_at": self.stamp, "account_status": {"test": "ok"}, "posts": [{"id": "1", "handle": "test", "text": "original", "created_at": self.stamp, "url": "https://example.com/post", "_observed_this_run": True}]}

    def test_observation_and_revision_history(self):
        evidence.annotate(self.feed, {}, self.registry, fetched=True)
        old = copy.deepcopy(self.feed)
        post = self.feed["posts"][0]
        post["text"] = "corrected"
        evidence.annotate(self.feed, old, self.registry)
        self.assertEqual(post["source_item"]["revision"], 2)
        self.assertEqual(post["source_item"]["revisions"][0]["content_hash"], evidence.digest("original"))
        self.assertEqual(post["source_item"]["first_seen_at"], self.stamp)
        self.assertEqual(evidence.validate(self.feed), [])

    def test_rebuild_does_not_invent_observation(self):
        evidence.annotate(self.feed, {}, self.registry)
        self.assertIsNone(self.feed["posts"][0]["source_item"]["first_seen_at"])
        self.assertEqual(self.feed["source_freshness"]["test"]["endpoint"], "unknown")

    def test_retained_item_not_observed_in_current_fetch(self):
        self.feed["posts"][0].pop("_observed_this_run")
        evidence.annotate(self.feed, {}, self.registry, fetched=True)
        self.assertIsNone(self.feed["posts"][0]["source_item"]["last_seen_at"])
        self.assertIsNone(self.feed["posts"][0]["source_item"]["first_seen_at"])

    def test_endpoint_and_content_are_independent(self):
        old = (self.now - timedelta(days=10)).isoformat()
        status = evidence.freshness({"last_success_at": self.stamp, "last_content_at": old}, self.registry["sources"][0], self.now)
        self.assertEqual(status["endpoint"], "fresh")
        self.assertEqual(status["content"], "stale")

    def test_tampered_text_and_translation_are_detected(self):
        self.feed["posts"][0]["text_zh"] = "translation"
        evidence.annotate(self.feed, {}, self.registry)
        self.feed["posts"][0]["text_zh"] = "tampered"
        self.assertTrue(any("translation" in e for e in evidence.validate(self.feed)))

    def test_probe_ignores_new_rebuild(self):
        self.feed["fetched_at"] = (self.now - timedelta(days=3)).isoformat()
        self.feed["rebuilt_at"] = self.stamp
        self.assertTrue(check_freshness.check(self.feed, self.now))


class EnrichmentTests(unittest.TestCase):
    URL = "https://www.twcert.org.tw/tw/cp-132-11210-11cb0-1.html"
    HTML = '<table><tr><th>TVN ID</th><td>TVN-test</td></tr><tr><th>CVE ID</th><td>CVE-2026-12345</td></tr><tr><th>影響產品</th><td>Product 2.0(不含)以前版本<br>Other 3.0</td></tr><tr><th>解決方法</th><td>更新至2.0(含)以後版本</td></tr></table>'.encode()

    def test_exact_allowlist_and_redirect_boundary(self):
        self.assertTrue(enrichment.allowed(self.URL))
        for url in [self.URL.replace("www.twcert.org.tw", "www.twcert.org.tw.evil.test"), "https://127.0.0.1/tw/cp-132-11210-11cb0-1.html", "http://www.twcert.org.tw/tw/cp-132-11210-11cb0-1.html", "https://user@www.twcert.org.tw/tw/cp-132-11210-11cb0-1.html", "https://www.twcert.org.tw:444/tw/cp-132-11210-11cb0-1.html", "https://www.twcert.org.tw/admin"]:
            self.assertFalse(enrichment.allowed(url))
        with patch.object(enrichment.urllib.request, "build_opener") as opener:
            with self.assertRaises(ValueError):
                enrichment.get("https://evil.test")
            opener.assert_not_called()

    def test_missing_values_are_unknown_not_zero(self):
        parsed = enrichment.parse_advisory(self.HTML, self.URL)
        self.assertEqual(parsed["cves"], ["CVE-2026-12345"])
        self.assertIn("不含", parsed["affected_versions"])
        self.assertIsNone(parsed["cvss"])
        self.assertEqual(parsed["field_status"]["cvss"], "unknown")

    def test_layout_drift_preserves_prior_values_and_timestamp(self):
        now = datetime.now(timezone.utc)
        old = {"value": enrichment.parse_advisory(self.HTML, self.URL), "checked_at": (now - timedelta(days=3)).isoformat(), "revision": 1}
        changed = self.HTML.replace("解決方法".encode(), "新版標題".encode())
        result = enrichment.refresh_record(old, lambda: enrichment.advisory_update(changed, self.URL, old), now)
        self.assertEqual(result["value"], old["value"])
        self.assertEqual(result["checked_at"], old["checked_at"])
        self.assertEqual(result["status"], "stale_cache")

    def test_unrelated_html_is_rejected(self):
        with self.assertRaises(ValueError):
            enrichment.parse_advisory(b"<html>Access denied</html>", self.URL)

    def test_product_without_version_does_not_invent_one(self):
        body = self.HTML.replace('Product 2.0(不含)以前版本<br>Other 3.0'.encode(), b'ProductName')
        parsed = enrichment.parse_advisory(body, self.URL)
        self.assertEqual(parsed["affected_products"], "ProductName")
        self.assertIsNone(parsed["affected_versions"])

    def test_redirect_to_unapproved_host_is_not_followed(self):
        error = enrichment.urllib.error.HTTPError(self.URL, 302, "redirect", {"Location": "https://127.0.0.1/private"}, None)
        with patch.object(enrichment.urllib.request, "build_opener") as factory:
            factory.return_value.open.side_effect = error
            with self.assertRaises(ValueError):
                enrichment.get(self.URL)
            self.assertEqual(factory.return_value.open.call_count, 1)

    def test_missing_epss_row_preserves_previous_observation(self):
        now = datetime.now(timezone.utc)
        old = (now - timedelta(days=3)).isoformat()
        cve = "CVE-2026-12345"
        feed = {"rules_version": "r", "posts": [{"handle": "test", "iocs": {"cves": [cve]}}]}
        cache = {"advisories": {}, "kev": {"checked_at": now.isoformat(), "value": {"entries": {}}}, "epss": {cve: {"checked_at": old, "value": {"probability": 0.9}}}}
        with patch.object(enrichment, "get", return_value=b'{"status":"OK","data":[]}'):
            result, _ = enrichment.enrich(feed, cache, refresh=True, now=now)
        record = result["posts"][0]["enrichment"]["cves"][0]["epss"]
        self.assertEqual(record["value"]["probability"], 0.9)
        self.assertEqual(record["status"], "stale_cache")

    def test_epss_zero_distinct_from_absent_and_invalid(self):
        payload = {"status": "OK", "data": [{"cve": "CVE-2026-12345", "epss": "0", "percentile": "0", "date": "2026-09-20"}]}
        self.assertEqual(enrichment.parse_epss(json.dumps(payload))["CVE-2026-12345"]["probability"], 0)
        payload["data"][0]["epss"] = "NaN"
        with self.assertRaises(ValueError):
            enrichment.parse_epss(json.dumps(payload))

    def test_kev_truncated_catalog_is_not_accepted(self):
        with self.assertRaises(ValueError):
            enrichment.parse_kev(json.dumps({"vulnerabilities": [], "count": 0, "dateReleased": "2026-09-20T00:00:00Z"}))

    def test_network_failure_preserves_epss_and_kev(self):
        now = datetime.now(timezone.utc)
        old = (now - timedelta(days=3)).isoformat()
        cve = "CVE-2026-12345"
        feed = {"rules_version": "r", "posts": [{"handle": "test", "iocs": {"cves": [cve]}}]}
        cache = {"advisories": {}, "kev": {"checked_at": old, "value": {"entries": {cve: {"dateAdded": "2026-01-01"}}}}, "epss": {cve: {"checked_at": old, "value": {"probability": 0.9, "date": "2026-09-17"}}}}
        with patch.object(enrichment, "get", side_effect=OSError("offline")):
            result, updated = enrichment.enrich(feed, cache, refresh=True, now=now)
        entry = result["posts"][0]["enrichment"]["cves"][0]
        self.assertTrue(entry["kev"]["listed"])
        self.assertTrue(entry["kev"]["stale"])
        self.assertEqual(entry["epss"]["value"]["probability"], 0.9)
        self.assertEqual(updated["epss"][cve]["checked_at"], old)

    def test_fresh_cache_avoids_network_requests(self):
        now = datetime.now(timezone.utc)
        feed = {"rules_version": "r", "posts": []}
        cache = {"advisories": {}, "epss": {}, "kev": {"checked_at": now.isoformat(), "value": {"entries": {}}}}
        with patch.object(enrichment, "get") as request:
            enrichment.enrich(feed, cache, refresh=True, now=now)
        request.assert_not_called()


class ReleaseTests(unittest.TestCase):
    def test_failure_keeps_previous_release_and_no_private_files_ship(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in build_release.PUBLIC_FILES:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test", encoding="utf-8")
            (root / "assets").mkdir()
            (root / "data/evaluation-corpus.json").write_text("private text")
            feed_path = root / "data/feed.json"
            fixture = {"parser_version": "p", "rules_version": "r", **fresh_snapshot(datetime.now(timezone.utc).isoformat()), "posts": [{"handle": "test"}]}
            feed_path.write_text(json.dumps(fixture))
            first = build_release.build(root, validate=False)
            pointer = (root / "build/current.json").read_bytes()
            self.assertFalse((first / "data/evaluation-corpus.json").exists())
            self.assertFalse((first / "data/evaluation-sample.json").exists())
            self.assertFalse((first / "data/enrichment-cache.json").exists())
            self.assertIsNone(build_release.verify(first)["published_at"])
            feed_path.write_text('{}')
            with self.assertRaises(ValueError):
                build_release.build(root, validate=False)
            self.assertEqual(pointer, (root / "build/current.json").read_bytes())
            fixture["fetched_at"] = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
            feed_path.write_text(json.dumps(fixture))
            with self.assertRaisesRegex(ValueError, "freshness gate"):
                build_release.build(root, validate=False)
            self.assertEqual(pointer, (root / "build/current.json").read_bytes())
            self.assertTrue(build_release.build(root, validate=False, freshness=False).is_dir())
            (first / "index.html").write_text("tampered")
            with self.assertRaises(ValueError):
                build_release.verify(first)
