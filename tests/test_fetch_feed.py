import pathlib
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from scripts import fetch_feed as feed


class ScoringTests(unittest.TestCase):
    def test_crypto_drain_is_visible(self):
        self.assertGreater(feed.score_post("Coinsbuy wallet drained in crypto theft"), 0)
        self.assertIn("crypto", feed.classify("Coinsbuy wallet drained in crypto theft"))

    def test_victim_data_sale_is_critical(self):
        text = "Database with 30 million customer records for sale"
        self.assertTrue(feed.is_critical(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_critical_phrase_is_sufficient_without_other_signal(self):
        text = "Customer database exposed"
        self.assertTrue(feed.is_critical(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_dense_vocabulary_alone_is_not_critical(self):
        text = "CVE-2026-12345 ransomware malware exploit patch security alert"
        self.assertGreaterEqual(feed.score_post(text), 3)
        self.assertFalse(feed.is_critical(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), False), "high")

    def test_marketing_is_capped_and_never_critical(self):
        cases = [
            "立即報名研討會：our platform analyzes customer database exposed incidents and ransomware",
            "Reminder: CFP submissions are open for APT malware and cyber threats. Submit now.",
            "Threat Hunting Forum 2026: Register Start. Participation Fee: Free. CyberAttack session.",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertLessEqual(feed.score_post(text), 2)
                self.assertFalse(feed.is_critical(text))

    def test_real_vendor_research_remains_visible(self):
        text = "Our investigation into CVE-2026-34197 shows a critical RCE vulnerability weaponized by threat actors"
        self.assertGreaterEqual(feed.score_post(text), 3)
        self.assertFalse(feed.is_critical(text))

    def test_registration_data_field_is_not_marketing(self):
        text = "Database with 30 million customer records for sale, including registration information"
        self.assertTrue(feed.is_critical(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_patch_tuesday_is_not_critical(self):
        text = "Microsoft Patch Tuesday 例行更新修補 34 個資安漏洞，內含 1 個 0-day 漏洞"
        self.assertGreater(feed.score_post(text), 0)
        self.assertFalse(feed.is_critical(text))

    def test_chinese_advisories_are_visible(self):
        cases = [
            "【資安趨勢】Lazarus、Kimsuki、Andariel 等駭侵團體竊取加密貨幣超過 30 億美元",
            "【國際政府組織資安資訊】CISA 要求科技製造廠停止提供預設密碼",
            "【社群媒體資安近況】WordPress 外掛程式含有嚴重 RCE 漏洞，下載次數超過 9 萬次",
            "【軟硬體漏洞資訊】Microsoft Patch Tuesday 例行更新修補 34 個資安漏洞，內含 1 個 0-day 漏洞",
            "【軟硬體漏洞資訊】Apple 緊急為較舊產品修復 2 個 0-day 漏洞",
            "【資安趨勢】現今仍有 38% Log4J 應用程式使用有漏洞舊版程式庫",
            "【行動裝置資安訊息】AutoSpill 攻擊可自 Android 密碼管理工具中竊取密碼",
            "【軟硬體漏洞資訊】全新 SLAM 攻擊，可自 AMD、Intel 處理器竊取機敏資訊",
            "【國際政府組織資安資訊】駭侵者利用 Adobe ColdFusion 漏洞攻擊美國政府包商",
            "【新興應用資安】Web3 泛用開源程式庫漏洞，可能造成多個 NFT 收藏集遭攻擊",
            "【軟體系統資安議題】基因測試公司 23andMe 共 690 萬使用者資料遭竊",
            "【社群媒體資安近況】假冒 WordPress 資安更新，內含惡意後門外掛程式",
            "【行動裝置資安訊息】Android 更新修復 85 個漏洞，內含一個嚴重 RCE 漏洞",
            "【資安趨勢】超過 20,000 台含漏洞舊版 MS Exchange Server 暴露於攻擊風險之下",
            "【行動裝置資安訊息】Apple 緊急修復 2 個 iOS 0-day 漏洞",
            "【軟硬體漏洞資訊】BLUFFS 攻擊可挾持藍牙連線並竊聽通訊內容",
            "【國際政府組織資安資訊】多國檢警合作破獲大型勒贖集團，受害者遍及全球 71 國",
            "【軟硬體漏洞資訊】Google Chrome 緊急推出 0-day 漏洞更新",
            "【軟體系統資安議題】斯洛維尼亞最大電力公司 HSE 遭勒贖攻擊",
            "【軟體系統資安議題】勒贖攻擊導致獨立遊戲 17,000 位玩家資料全遭刪除",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertGreater(feed.score_post(text), 0)

    def test_chinese_topics_are_classified(self):
        cases = {
            "網路釣魚竊取帳號密碼": {"phishing", "credential"},
            "國家支持 APT 駭客組織發動攻擊": {"apt", "incident"},
            "供應鏈惡意套件事件": {"supplychain"},
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertTrue(expected <= set(feed.classify(text)))

    def test_extended_tags_reduce_other_bucket(self):
        cases = {
            "APT29 state-sponsored campaign": "apt",
            "DDoS attack disrupted the service": "ddos",
            "credential harvesting phishing page": "phishing",
            "initial access broker selling access": "access",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertIn(expected, feed.classify(text))

    def test_incident_terms_are_not_hidden(self):
        for text in ("website defaced", "network compromised", "confirmed intrusion"):
            with self.subTest(text=text):
                self.assertGreater(feed.score_post(text), 0)


class CountryTests(unittest.TestCase):
    def test_flag_is_high_value_country_signal(self):
        self.assertIn("taiwan", feed.classify_countries("🇹🇼 victim data leak", 3, "DarkWebInformer"))

    def test_urls_do_not_trigger_taiwan(self):
        self.assertNotIn("taiwan", feed.classify_countries(
            "Routine update https://www.twcert.org.tw/news", 2, "DailyDarkWeb"))

    def test_chinese_sources_use_stricter_threshold(self):
        self.assertNotIn("taiwan", feed.classify_countries("台灣 security event", 1, "twcertcc"))
        self.assertIn("taiwan", feed.classify_countries("台灣 breach event", 2, "twcertcc"))

    def test_all_supported_country_flags_match(self):
        flags = {
            "taiwan": "🇹🇼", "japan": "🇯🇵", "korea": "🇰🇷", "china": "🇨🇳",
            "hongkong": "🇭🇰", "singapore": "🇸🇬", "usa": "🇺🇸", "uk": "🇬🇧",
            "germany": "🇩🇪", "australia": "🇦🇺",
        }
        for country, flag in flags.items():
            with self.subTest(country=country):
                self.assertIn(country, feed.classify_countries(f"{flag} victim breach", 3))


class QualityTests(unittest.TestCase):
    NOW = datetime(2026, 8, 10, tzinfo=timezone.utc)

    def test_junk_filters(self):
        self.assertEqual(feed.junk_reason({"handle": "a", "text": "Image", "created_at": "2026-08-10T00:00:00Z"}, self.NOW), "media_stub")
        self.assertEqual(feed.junk_reason({"handle": "a", "text": "R to @other: unrelated thread", "created_at": "2026-08-10T00:00:00Z"}, self.NOW), "external_reply")
        self.assertEqual(feed.junk_reason({"handle": "a", "text": "Old historical security post", "created_at": "2022-08-10T00:00:00Z"}, self.NOW), "stale_history")

    def test_self_threads_are_retained_but_capped(self):
        posts = []
        for i in range(12):
            posts.append({"id": str(i), "handle": "GroupIB_TI", "text": "R to @GroupIB_TI: thread detail long enough", "created_at": f"2026-08-10T00:{59-i:02d}:00Z"})
        for i in range(12, 45):
            posts.append({"id": str(i), "handle": "GroupIB_TI", "text": "Standalone security threat report long enough", "created_at": f"2026-08-09T{i%24:02d}:00:00Z"})
        capped, dropped = feed.clean_and_cap(posts, self.NOW)
        self.assertLessEqual(sum(feed.is_self_reply(p) for p in capped), feed.MAX_SELF_REPLIES_PER_ACCOUNT)
        self.assertLessEqual(len(capped), feed.MAX_PER_ACCOUNT)
        self.assertGreater(dropped.get("thread_cap", 0), 0)


class IocTests(unittest.TestCase):
    def test_extracts_copy_ready_observables(self):
        text = "CVE-2026-12345 at evil.example and 203.0.113.9 hash " + "a" * 64
        iocs = feed.extract_iocs(text)
        self.assertEqual(iocs["cves"], ["CVE-2026-12345"])
        self.assertIn("evil.example", iocs["domains"])
        self.assertIn("203.0.113.9", iocs["ips"])
        self.assertEqual(len(iocs["hashes"]), 1)

    def test_filename_is_not_a_domain(self):
        self.assertNotIn("clients.jsonl", feed.extract_iocs("See clients.jsonl")['domains'])

    def test_unknown_suffixes_are_not_published_as_domains(self):
        """A blocklist of extensions kept missing new ones -- 260818.pdf,
        x.php, linux.git and cve-2026-66804.kql all shipped as domains."""
        text = "report 260818.pdf via x.php, see linux.git and cve-2026-66804.kql"
        domains = feed.extract_iocs(text)["domains"]
        self.assertEqual(domains, [])

    def test_reporting_infrastructure_is_not_an_indicator(self):
        """The extractor's top hits were the sources' own sites and the
        outlets they cite; blocklisting those breaks the analyst's tooling."""
        for domain in ("darkwebinformer.com", "news.risky.biz", "tas.teamt5.org",
                       "www.bleepingcomputer.com", "youtu.be", "forms.gle",
                       "www.justice.gov", "hacienda.gob.mx", "dfat.gov.au",
                       "unit42.paloaltonetworks.com"):
            with self.subTest(domain=domain):
                self.assertFalse(feed.is_indicator_domain(domain))

    def test_genuine_indicators_survive_the_exclusions(self):
        """Over-exclusion is its own failure mode: these are adversary
        infrastructure and named victims from the same month of posts."""
        for domain in ("xforums.st", "biteblob.com", "lumma-labs.com",
                       "track-wanted.live", "anonfilesnew.com", "bc.monster",
                       "zstore.site", "status.alationcloud.com", "zigzag.kr",
                       "garage724.ir", "evil.example"):
            with self.subTest(domain=domain):
                self.assertTrue(feed.is_indicator_domain(domain))

    def test_source_urls_are_still_retained_verbatim(self):
        """Excluding a domain must not lose the link -- it only stops
        claiming the domain is an indicator."""
        iocs = feed.extract_iocs("via https://darkwebinformer.com/some-post")
        self.assertEqual(iocs["domains"], [])
        self.assertIn("https://darkwebinformer.com/some-post", iocs["urls"])


class HostileUpstreamTests(unittest.TestCase):
    """A tracked account or mirror is untrusted input, not a trusted peer."""

    def test_doctype_is_refused(self):
        bomb = (b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]>'
                b'<rss><channel><item><title>&lol;</title>'
                b'<link>https://x.com/a/status/1</link></item></channel></rss>')
        with self.assertRaises(ValueError):
            feed.parse_rss(bomb, "acct")

    def test_ordinary_rss_still_parses(self):
        ok = (b'<rss><channel><item><title>ransomware victim database leaked</title>'
              b'<link>https://x.com/a/status/9</link>'
              b'<pubDate>Mon, 10 Aug 2026 00:00:00 GMT</pubDate></item></channel></rss>')
        self.assertEqual(len(feed.parse_rss(ok, "acct")), 1)

    def test_control_characters_are_stripped(self):
        self.assertEqual(feed.clean_text("a\x0bb\x08c"), "a b c")

    def test_rss_output_stays_well_formed_and_drops_bad_schemes(self):
        payload = {"generated_at": "2026-08-10T00:00:00Z", "posts": [{
            "id": "1", "handle": "acct", "text": "bad\x0bchar leaked database",
            "url": "javascript:alert(1)", "created_at": "2026-08-10T00:00:00Z",
            "tier": "critical"}]}
        original = feed.RSS_FILE
        with tempfile.TemporaryDirectory() as tmp:
            feed.RSS_FILE = pathlib.Path(tmp) / "feed.xml"
            try:
                feed.write_rss(payload)
                root = ET.fromstring(feed.RSS_FILE.read_bytes())
            finally:
                feed.RSS_FILE = original
        self.assertFalse(root.find(".//item/link").text.startswith("javascript:"))


class LabelledSampleRegressions(unittest.TestCase):
    """Each case is a disagreement the August human labelling found."""

    def test_mention_lists_are_not_intel(self):
        # handles contain "malware"/"underground" without being about them
        self.assertEqual(feed.score_post("R to @x: @vxremalware @vxunderground @0xToxin"), 0)

    def test_thousand_and_spelled_out_units_reach_critical(self):
        self.assertTrue(feed.is_critical("Paris DB leak exposes 320K resident records for sale"))
        self.assertTrue(feed.is_critical("dumping over 250 terabytes from the contractor"))

    def test_sold_access_and_active_exploitation_reach_critical(self):
        self.assertTrue(feed.is_critical("A threat actor is offering persistent access to a government ecosystem"))
        self.assertTrue(feed.is_critical("A critical vulnerability is being actively exploited, update now"))

    def test_hunting_guidance_and_crypto_theft_are_visible(self):
        self.assertGreater(feed.score_post(
            "Check your N-central server for traffic to Cloudflare Tunnels, persistence after patching"), 0)
        self.assertGreater(feed.score_post(
            "customers were told their cryptocurrency may have been stolen"), 0)

    def test_contentless_marketing_is_noise_but_advisories_survive(self):
        self.assertEqual(feed.score_post("Join our upcoming live session. Grab your spot! #ThreatVision"), 0)
        self.assertGreater(feed.score_post("【軟硬體漏洞資訊】Apple 緊急修復 2 個 0-day 漏洞 訂閱電子報"), 0)


class MirrorFailureIsolationTests(unittest.TestCase):
    """A bad mirror must cost that mirror, never the whole run.

    Regression: the DOCTYPE guard raised a bare ValueError, which the
    fetch loop did not catch, so a mirror serving an HTML error page
    aborted every scheduled run for three days.
    """

    HTML_ERROR = b"<!DOCTYPE html>\n<html><body>502 Bad Gateway</body></html>"
    GOOD_RSS = (b"<rss><channel><item><title>ransomware victim database leaked</title>"
                b"<link>https://x.com/a/status/1</link>"
                b"<pubDate>Fri, 14 Aug 2026 00:00:00 GMT</pubDate></item></channel></rss>")

    def test_html_error_page_is_a_recoverable_rejection(self):
        with self.assertRaises(feed.UpstreamRejected):
            feed.parse_rss(self.HTML_ERROR, "acct")

    def test_fetch_falls_through_to_the_next_mirror(self):
        original = (feed.http_get, feed.ACCOUNTS, feed.MASTODON_FEEDS)
        def fake_get(url, headers=None, timeout=25):
            return 200, (self.HTML_ERROR if "nitter.net" in url else self.GOOD_RSS)
        feed.http_get = fake_get
        feed.ACCOUNTS = [{"handle": "acct", "category": "core"}]
        feed.MASTODON_FEEDS = {}
        try:
            posts, status = feed.fetch_via_nitter()
        finally:
            feed.http_get, feed.ACCOUNTS, feed.MASTODON_FEEDS = original
        self.assertEqual(status["acct"], "ok")
        self.assertEqual(len(posts), 1)


class StalenessAlertTests(unittest.TestCase):
    """A pipeline outage is invisible to a report that reads the file the
    pipeline stopped writing, so age is checked explicitly."""

    def setUp(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
        import notify_health
        self.health = notify_health

    def _feed(self, hours_old):
        stamp = datetime.now(timezone.utc) - timedelta(hours=hours_old)
        return {"generated_at": stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "account_failures": {"acct": 0}, "account_status": {"acct": "ok"},
                "source": "nitter"}

    def test_fresh_feed_raises_no_alert(self):
        body, unhealthy, alert = self.health.build_report(self._feed(6))
        self.assertFalse(alert)
        self.assertNotIn("not updated for", body)

    def test_stale_feed_raises_an_alert(self):
        body, unhealthy, alert = self.health.build_report(self._feed(89))
        self.assertTrue(alert)
        self.assertIn("not updated for", body)
        self.assertEqual(unhealthy, [])


class SourceHealthTests(unittest.TestCase):
    """A run that reaches 2 of 12 accounts still writes a fresh generated_at
    and still reports a positive new_count, so the only honest signal that
    the page is showing a handful of sources is an explicit one."""

    def test_partial_reporting_is_degraded(self):
        self.assertEqual(feed.source_health(2, 12), "degraded")

    def test_total_failure_is_down(self):
        self.assertEqual(feed.source_health(0, 12), "down")

    def test_healthy_majority_is_ok(self):
        self.assertEqual(feed.source_health(10, 12), "ok")

    def test_exactly_half_is_ok(self):
        # Documented boundary: the banner fires below half, not at half, so a
        # 6/12 run does not shout at the reader over an ordinary mirror outage.
        self.assertEqual(feed.source_health(6, 12), "ok")

    def test_no_accounts_configured_is_unknown(self):
        self.assertEqual(feed.source_health(0, 0), "unknown")

    def test_count_ok_accepts_the_status_dialect_and_missing_data(self):
        self.assertEqual(feed.count_ok(
            {"a": "ok", "b": "ok_mastodon", "c": "error", "d": "not_found"}), 2)
        self.assertEqual(feed.count_ok(None), 0)


class EvaluationPredictionTests(unittest.TestCase):
    """The evaluator must grade the rules production actually runs.

    Regression: predict_now() called classify_countries() without the
    handle, so Chinese-language sources were graded under the loose score
    threshold instead of the stricter one, and the corpus reported a
    country-alert recall the live feed never achieved.
    """

    def setUp(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
        import evaluate_sample
        self.evaluator = evaluate_sample

    def test_prediction_matches_production_for_chinese_sources(self):
        text = "台灣 security event"
        self.assertNotIn("taiwan", feed.classify_countries(text, 1, "twcertcc"))
        self.assertFalse(self.evaluator.predict_now(text, "twcertcc")["taiwan_alert"])

    def test_handle_still_lets_qualifying_posts_alert(self):
        text = "台灣 breach event"
        self.assertIn("taiwan", feed.classify_countries(text, 2, "twcertcc"))
        self.assertTrue(self.evaluator.predict_now(text, "twcertcc")["taiwan_alert"])

    def test_english_sources_keep_the_looser_threshold(self):
        text = "台灣 security event"
        self.assertTrue(self.evaluator.predict_now(text, "DarkWebInformer")["taiwan_alert"])


if __name__ == "__main__":
    unittest.main()
