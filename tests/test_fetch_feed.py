import unittest
from datetime import datetime, timezone

from scripts import fetch_feed as feed


class ScoringTests(unittest.TestCase):
    def test_crypto_drain_is_visible(self):
        self.assertGreater(feed.score_post("Coinsbuy wallet drained in crypto theft"), 0)
        self.assertIn("crypto", feed.classify("Coinsbuy wallet drained in crypto theft"))

    def test_victim_data_sale_is_critical(self):
        score = feed.score_post("Database with 30 million customer records for sale")
        self.assertEqual(feed.tier_for_score(score), "critical")

    def test_critical_phrase_is_sufficient_without_other_signal(self):
        self.assertEqual(feed.tier_for_score(feed.score_post("Customer database exposed")), "critical")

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


if __name__ == "__main__":
    unittest.main()
