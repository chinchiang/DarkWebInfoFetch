import ast
import collections
import itertools
import json
import os
import pathlib
import random
import re
import sys
import tempfile
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from scripts import fetch_feed as feed
from scripts import notify_health as health
from freshness_fixture import fresh_snapshot

LIVE_FEED = pathlib.Path(__file__).resolve().parents[1] / "data" / "feed.json"


def live_feed_posts():
    """Every post the site is currently serving, minus the placeholder samples.

    An invariant asserted over three fixtures is an invariant about three
    fixtures. The corpus tests already grade the rules against the real data on
    disk; anything that must be true of every row belongs here for the same
    reason.
    """
    posts = json.loads(LIVE_FEED.read_text(encoding="utf-8")).get("posts", [])
    live = [p for p in posts if not p.get("sample")]
    assert live, f"{LIVE_FEED} has no real posts; this would vacuously pass"
    return live


class ScoringTests(unittest.TestCase):
    def test_crypto_drain_is_visible(self):
        self.assertGreater(feed.score_post("Coinsbuy wallet drained in crypto theft"), 0)
        self.assertIn("crypto", feed.classify("Coinsbuy wallet drained in crypto theft"))

    def test_victim_data_sale_is_critical(self):
        text = "Database with 30 million customer records for sale"
        self.assertTrue(feed.is_critical_incident(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_critical_phrase_is_sufficient_without_other_signal(self):
        text = "Customer database exposed"
        self.assertTrue(feed.is_critical_incident(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_an_unverified_claim_is_not_pinned_but_stays_high(self):
        # The 2026-09 labels: a forum listing is a lead to verify, not a pin.
        cases = [
            ("MonThreat", "🚨 Threat Actor Offers 1.6 Million U.S. Loan Provider Records for Sale"),
            ("DarkWebInformer", "🚨🇭🇷 Croatian Pension Insurance Institute allegedly breached, 105K records leaked on a cybercrime forum"),
            ("MonThreat", "🚨 ZoomInfo B2B Data Listing Allegedly Exposes 185M Records"),
            ("DarkWebInformer", "YouFid Loyalty Profiles on 1.9 Million French Customers Offered for 1,000 Euros"),
            ("ransomlook", "Database with 30 million customer records exposed"),
        ]
        for handle, text in cases:
            with self.subTest(text=text):
                self.assertTrue(feed.is_critical_incident(text))
                self.assertEqual(feed.evidence_status(text, handle), "unverified_claim")
                self.assertFalse(feed.is_critical(text, handle))
                score = feed.score_post(text, handle)
                self.assertEqual(feed.tier_for_score(score, feed.is_critical(text, handle)), "high")

    def test_what_is_not_in_dispute_is_still_pinned(self):
        for text in ["A critical vulnerability is being actively exploited, update now",
                     "CISA Adds Four Actively Exploited Vulnerabilities to KEV Catalog",
                     "Customer database exposed"]:
            with self.subTest(text=text):
                self.assertTrue(feed.is_critical(text, "campuscodi"))

    def test_dense_vocabulary_alone_is_not_critical(self):
        text = "CVE-2026-12345 ransomware malware exploit patch security alert"
        self.assertGreaterEqual(feed.score_post(text), 3)
        self.assertFalse(feed.is_critical_incident(text))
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
                self.assertFalse(feed.is_critical_incident(text))

    def test_real_vendor_research_remains_visible(self):
        text = "Our investigation into CVE-2026-34197 shows a critical RCE vulnerability weaponized by threat actors"
        self.assertGreaterEqual(feed.score_post(text), 3)
        self.assertFalse(feed.is_critical_incident(text))

    def test_registration_data_field_is_not_marketing(self):
        text = "Database with 30 million customer records for sale, including registration information"
        self.assertTrue(feed.is_critical_incident(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), True), "critical")

    def test_patch_tuesday_is_not_critical(self):
        text = "Microsoft Patch Tuesday 例行更新修補 34 個資安漏洞，內含 1 個 0-day 漏洞"
        self.assertGreater(feed.score_post(text), 0)
        self.assertFalse(feed.is_critical_incident(text))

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


class CampaignSignalTests(unittest.TestCase):
    """A campaign is coordinated activity, and the word was worth exactly weight 1."""

    def test_a_report_of_a_campaign_is_visible(self):
        text = ("On January 13th 2026, SilentPush released an article about a # MageCart "
                "campaign. Curious, I submitted a @ThinkstCanary CreditCard Token. 4 days "
                "ago, it triggered for the first time. Dwelltime: 4 months!")
        self.assertGreater(feed.score_post(text, "Gi7w0rm"), 0)

    def test_observed_activity_ranks_below_a_named_event(self):
        # The whole argument for weight 1: "researchers describe a campaign" is a
        # report, and "ransomware" or "data breach" is an event. If the campaign
        # word ever reaches 3 on its own it starts outranking the disclosures.
        self.assertEqual(feed.score_post("Researchers detailed an ongoing campaign"), 1)
        self.assertEqual(feed.tier_for_score(
            feed.score_post("Researchers detailed an ongoing campaign"), False), "normal")

    def test_a_blog_announcement_about_a_campaign_is_still_not_intel(self):
        # Scored 0 not because "campaign" is weak but because the gate runs first.
        # This is the post that makes a word appearing in 28 of 469 posts safe to
        # add, so it is the one that has to keep failing.
        text = ("\U0001f914 What happens when cloud credentials become the target? A recent "
                "campaign involving alleged theft of Microsoft Azure credentials has put "
                "cloud identity security back in focus. In our latest blog, we break down "
                "the campaign, what's known so far, and what organizations should watch "
                "for. \U0001f517Read the full analysis: http://threatmon.io/azure #ThreatMon")
        self.assertEqual(feed.scoring_gate(feed.scoreable_text(text)),
                         "marketing without an incident")
        self.assertEqual(feed.score_post(text, "MonThreat"), 0)


class ThreatActorNameTests(unittest.TestCase):
    """The rejected lexicon, pinned so it is re-argued rather than re-added.

    The long comment above SIGNAL_RULES records the measurement: a 79-name list
    of actors and malware families recovers three posts, and deleting the three
    names that earn them returns every figure to baseline, because the rest of
    the list never fires. These tests hold the consequence in place -- one post
    stays invisible, and no rule in this file knows a proper noun.
    """

    def test_a_headline_that_is_only_a_name_stays_hidden(self):
        self.assertEqual(feed.score_post("RedHook Returns with a Dangerous Upgrade",
                                         "GroupIB_TI"), 0)

    def test_the_same_headline_with_one_real_word_is_visible(self):
        # Not a limitation of the engine: the moment the post says what RedHook
        # is, the rules that already exist see it. That is the reason a name list
        # buys so little -- almost every such headline says it.
        #
        # "banking trojan" was the phrase this test was first written with, and it
        # scores 0: SIGNAL_RULES weights 木馬 and has no English "trojan". Left
        # alone on purpose. Both corpus posts containing the word already score 3
        # and 6 from other rules, so it recovers nothing, and unlike 木馬 the
        # English word has senses -- a university's teams, a brand -- that would
        # put a post on the page at weight 2 for nothing.
        self.assertGreater(feed.score_post("RedHook malware returns with a "
                                           "dangerous upgrade", "GroupIB_TI"), 0)

    def test_no_scoring_rule_hardcodes_an_actor_or_malware_name(self):
        source = (pathlib.Path(__file__).resolve().parents[1]
                  / "scripts" / "fetch_feed.py").read_text(encoding="utf-8")
        block = source[source.index("SIGNAL_RULES = ["):source.index("CRITICAL_LEAD_CHARS")]
        rules_only = "\n".join(line for line in block.splitlines()
                               if not line.lstrip().startswith("#"))
        # Names sampled across the families the rejected list covered. Any of them
        # appearing in a pattern means the list came back a name at a time.
        for name in ("lockbit", "alphv", "blackcat", "qilin", "akira", "lazarus",
                     "sandworm", "typhoon", "magecart", "redhook", "tortoiseshell",
                     "emotet", "qakbot", "lumma", "redline", "cobalt strike",
                     "scattered spider", "clop", "cl0p", "pegasus"):
            with self.subTest(name=name):
                self.assertNotIn(name, rules_only.lower())


class VendorContentMarketingTests(unittest.TestCase):
    """A vendor blog sells without ever mentioning a webinar.

    Everything MARKETING_RX carried before this sells attendance -- register
    now, book a demo, visit our booth -- which is TeamT5's register and not
    @GroupIB_TI's. All five of that source's visibility false positives were
    content marketing on a blog that never says any of those words: two
    listicles, two "How <our product> <verb>s ..." explainers and one piece of
    thought leadership. The two shapes added score 0 now; the fifth is left
    visible, because the phrase that would catch it ("is quietly becoming") is
    one headline spelled at greater length.
    """

    def test_a_listicle_is_a_sales_shape_not_an_incident(self):
        for text in ("10 Cybersecurity Priorities for E-Commerce Teams This Year",
                     "Brace Before The Impact: 7 Signals Your Organization Needs "
                     "A Cybersecurity Services Retainer",
                     "8 Questions to Ask Before Choosing an Incident Response Retainer"):
            with self.subTest(text=text[:40]):
                self.assertEqual(feed.scoring_gate(feed.scoreable_text(text)),
                                 "marketing without an incident")
                self.assertEqual(feed.score_post(text, "GroupIB_TI"), 0)

    def test_a_product_doing_something_in_the_present_tense_is_a_sales_shape(self):
        for text in ("No Room For Compromise: How Business Email Protection "
                     "Predicts BEC Before It Starts",
                     "Inside the Matching Engine: How Distributed Tokenization "
                     "Identifies Compromised Cards Without Exposing Them"):
            with self.subTest(text=text[:40]):
                self.assertEqual(feed.score_post(text, "GroupIB_TI"), 0)

    def test_a_victim_whose_name_starts_with_a_number_is_not_a_listicle(self):
        """The rejected wider form was "^\\d{1,2}\\s+[A-Z]", a headline opening
        with a count. It matches this, a real leak listing -- and because
        MARKETING_RX also vetoes is_critical(), the cost would not have been a
        demotion but removal from the pin set."""
        text = ("77 Diamonds Customer File Offered With Home Addresses "
                "and Appointment Budgets")
        self.assertFalse(feed.MARKETING_RX.search(feed.scoreable_text(text)))
        self.assertGreater(feed.score_post(text, "DarkWebInformer"), 0)

    def test_an_attack_on_a_platform_is_not_a_claim_about_a_platform(self):
        """The product noun has to come *before* the verb, because that is the
        difference between a vendor writing about what its own thing does and a
        reporter writing about what was done to someone else's. Deliberately a
        sentence with no incident phrase and no weight-3 word in it: those would
        exempt it from the gate on their own and the word order would never be
        tested."""
        text = "How attackers abused the payments platform to reach cardholder data"
        self.assertFalse(feed.has_incident_phrase(text))
        self.assertEqual(feed.scoring_gate(feed.scoreable_text(text)), "")
        self.assertGreater(feed.score_post(text, "campuscodi"), 0)

    def test_research_into_what_malware_does_is_not_a_sales_shape(self):
        """The bare "how ... <verb>s" form was measured and rejected partly for
        this sentence: five of its eight verbs matched nothing in 469 posts, and
        it would have zeroed a stealer writeup."""
        text = "How LummaStealer detects sandboxes before it runs"
        self.assertGreater(feed.score_post(text, "Gi7w0rm"), 0)

    def test_a_real_report_written_as_a_listicle_is_capped_not_hidden(self):
        """The accepted cost, stated rather than discovered later. A roundup
        written in listicle form is caught by the shape, and what saves it is
        the weight-3 exemption in scoring_gate(): with "ransomware" in the text
        it scores the marketing cap and stays visible at normal; the same
        sentence with no weight-3 word ("3 ways attackers got in this month:
        exposed RDP and weak passwords") scores 0 and is hidden. No source in
        the 469-post corpus has written that post, which is why this ships, and
        this is where to look first if one does.
        """
        text = "3 ways ransomware crews got in this month: exposed RDP and stolen VPN creds"
        self.assertEqual(feed.score_post(text, "campuscodi"), 2)
        self.assertEqual(feed.tier_for_score(2, False), "normal")


class IndustryCommentaryTests(unittest.TestCase):
    """An opinion about ransomware is not a report of a ransomware attack.

    Nine of the 46 visibility false positives were @GossiTheDog writing about the
    field he works in, and three of them scored HIGH because "ransomware" is a
    weight-3 word. What separates those posts from his intel is not vocabulary and
    not the source -- it is that an incident report names something. Both halves of
    the gate are held out below, because each on its own is worse than nothing:
    first person alone breaks 14 real posts, names-nothing alone breaks 23.
    """

    OPINION = ("The biggest problem I’ve had with fighting ransomware over the past "
               "5 years is private cyber companies basically lobbying for nothing to "
               "change. A lot of companies have made a lot of money, so putting them "
               "in charge of stopping it seems optimistic.")

    def test_an_opinion_about_the_industry_is_not_an_incident(self):
        for text in (self.OPINION,
                     "There’s definitely merit in the idea of hacking ransomware "
                     "groups and it does already in fact happen (don’t ask me how I "
                     "know). But the correct incentives have gotta be there.",
                     "In October I've been doing cybersecurity for 27 years. I "
                     "haven't had a break between companies or career break."):
            with self.subTest(text=text[:40]):
                self.assertEqual(feed.scoring_gate(text),
                                 "commentary without an incident")
                self.assertEqual(feed.score_post(text, "GossiTheDog"), 0)

    def test_a_first_person_report_that_names_its_target_still_scores(self):
        """The same author, the same pronoun, and these are the posts the feed
        exists for. Every one of them is why "I" alone cannot be the rule."""
        for text in ("CVE-2026-8452 in Netscaler is under active pray and spray "
                     "exploitation - somebody popped my honeypot with it today.",
                     "I wrote some detections for CVE-2026-66804 exploitation",
                     "Prior thread for the TeamPCP LiteLLM dump, which impacted over "
                     "2000 companies including some of the world’s biggest. For "
                     "transparency I’ve reported to them."):
            with self.subTest(text=text[:40]):
                self.assertEqual(feed.scoring_gate(text), "")
                self.assertGreater(feed.score_post(text, "GossiTheDog"), 0)

    def test_a_first_person_report_with_no_name_in_it_survives_on_the_phrase(self):
        """The incident-phrase guard, which measures zero on the corpus and ships
        anyway: it is a restraint rather than another way to fire, and it is what
        makes this gate provably unable to unpin a post -- is_critical() needs the
        same phrases, so anything gated here was never CRITICAL."""
        text = "I can confirm this is being exploited in the wild against my honeypot."
        self.assertFalse(feed.names_something(text))
        self.assertEqual(feed.scoring_gate(text), "")
        self.assertTrue(feed.is_critical_incident(text))
        self.assertGreaterEqual(feed.score_post(text, "GossiTheDog"), feed.HIGH_SCORE)

    def test_the_word_that_opens_a_sentence_is_not_a_name(self):
        """Worth half the gate: without this exemption 4 of its 8 wins are lost,
        this post among them, because English capitalises "The"."""
        self.assertFalse(feed.names_something(self.OPINION))
        self.assertEqual(feed.score_post(self.OPINION, "GossiTheDog"), 0)

    def test_a_date_is_not_the_name_of_a_victim(self):
        """The whole CALENDAR_WORDS list earns this one post today. It ships where
        the 79 threat-actor names did not because twelve months and seven weekdays
        is the entire list, forever."""
        text = "In October I've been doing cybersecurity for 27 years."
        self.assertFalse(feed.names_something(text))
        self.assertTrue(feed.names_something("In October Netscaler was exploited"))

    def test_a_leak_site_row_is_kept_visible_by_the_first_person_half(self):
        """names_something() is False for these rows -- "Dotlines" opens the
        sentence and "qilin" is lower case -- which is exactly why names-nothing
        alone created 23 false negatives. Nothing in the row is first person, and
        that is the only reason it survives."""
        text = "Dotlines By qilin"
        self.assertFalse(feed.names_something(text))
        self.assertFalse(feed.FIRST_PERSON_RX.search(text))
        self.assertEqual(feed.scoring_gate(text), "")
        self.assertGreaterEqual(feed.score_post(text, "ransomlook"), feed.HIGH_SCORE)

    def test_chinese_commentary_is_out_of_this_gates_reach_entirely(self):
        """Stated rather than left to be discovered later: both halves are English,
        so a Chinese-language post is neither caught nor protected by them. This
        sentence is commentary by exactly the standard above and it still scores as
        content -- no source on the roster writes it, and adding 我 to
        FIRST_PERSON_RX without giving names_something() a Chinese answer would gate
        every Chinese-language post that names its victim in characters."""
        commentary = "我覺得整個資安產業的問題就是沒有人願意改變"
        self.assertFalse(feed.FIRST_PERSON_RX.search(commentary))
        self.assertFalse(feed.names_something(commentary))
        self.assertEqual(feed.scoring_gate(commentary), "")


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

    def test_a_national_certs_advisory_feed_carries_its_own_country(self):
        """Real TWCERT/CC advisories. Each names a Taiwanese vendor and nothing
        else -- no 台灣, no city, no company on the watch list -- so all 20 in
        the corpus scored 2, cleared the stricter zhtw threshold, and still
        produced no Taiwan alert. The country is knowable from the feed."""
        for text in ["綠色運算｜NUMail - OS Command Injection",
                     "網韻資訊｜NewSiteServer (NSS) 新式校園網站系統 - Missing Authentication",
                     "逐鹿數位｜HCM - SQL Injection",
                     "英華達｜全家寶 Cloud - Insecure Direct Object Reference",
                     "技嘉科技｜Gigabyte Control Center  - Improper Access Control"]:
            with self.subTest(text=text):
                self.assertNotIn("taiwan", feed.classify_countries(text, 2, "DarkWebInformer"),
                                 "nothing in the words of this advisory names Taiwan")
                self.assertIn("taiwan", feed.classify_countries(text, 2, "twcertcc"))

    def test_the_source_country_still_obeys_the_score_gate(self):
        """The alert bar is the loudest element on the site; a CERT's event
        announcements must not light it. score_post zeroes promo copy, which
        is what keeps the source rule from becoming decoration."""
        promo = "【活動報名】TWCERT/CC 資安研討會,歡迎參加,立即報名"
        self.assertEqual(feed.score_post(promo, "twcertcc"), 0)
        self.assertEqual(feed.classify_countries(promo, 0, "twcertcc"), [])

    def test_the_source_country_does_not_leak_to_other_handles(self):
        advisory = "鎧應科技｜CAYIN CMS-WS/CMS-SE - Missing Authentication"
        self.assertEqual(feed.classify_countries(advisory, 3, "GossiTheDog"), [])

    def test_the_source_country_is_unioned_with_the_text_not_substituted(self):
        """An advisory that does name another country reports both, in
        COUNTRY_RULES order regardless of which one came from the source."""
        text = "技嘉科技｜Gigabyte Control Center - Improper Access Control 中國製元件"
        self.assertEqual(feed.classify_countries(text, 2, "twcertcc"), ["taiwan", "china"])

    def test_every_source_country_is_one_the_site_can_render(self):
        """A typo here would invent a country with no flag and no label."""
        self.assertTrue(feed.SOURCE_COUNTRY, "the roster no longer declares any country")
        for handle, country in feed.SOURCE_COUNTRY.items():
            with self.subTest(handle=handle):
                self.assertIn(country, feed.COUNTRY_RULES)

    def test_ordinary_words_containing_a_city_name_do_not_alert(self):
        """平台中 is "in the platform" and 舞台南 is "south of the stage".
        This is how the corpus's only Taiwan alert before the source rule
        came to be a leak of Panamanian car-dealership CRM records."""
        self.assertNotIn("taiwan", feed.classify_countries(
            "该行为者声称公司的 CRM 系统已整合到一个通用平台中", 3, "DailyDarkWeb"))
        self.assertNotIn("taiwan", feed.classify_countries("後台中的管理介面", 3, "DailyDarkWeb"))
        for real in ["台中市政府遭攻擊", "臺中榮總", "受害者位於台中", "臺南", "新竹科學園區"]:
            with self.subTest(text=real):
                self.assertIn("taiwan", feed.classify_countries(real, 3, "DailyDarkWeb"))

    def test_country_comes_from_the_original_text_not_the_translation(self):
        """text_zh is machine-translated *from* text, so it cannot name a
        country the original does not -- over the whole corpus it added
        exactly one country match and that match was wrong. Asserted with a
        translation that contradicts its own source so the property is tested
        rather than the single artefact that revealed it."""
        post = {"handle": "DailyDarkWeb", "created_at": "2026-08-20T00:00:00Z",
                "text": "Panama automotive CRM data allegedly leaked, 5.8 million records",
                "text_zh": "巴拿馬汽車 CRM 資料外洩,約 580 萬筆,台灣台北"}
        self.assertEqual(feed.derive_post(post, include_countries=True)["countries"], [])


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
        capped, dropped = feed.clean_and_cap(posts, self.NOW + timedelta(hours=1))
        self.assertLessEqual(sum(feed.is_self_reply(p) for p in capped), feed.MAX_SELF_REPLIES_PER_ACCOUNT)
        self.assertLessEqual(len(capped), feed.MAX_RECENT_PER_ACCOUNT)
        self.assertGreater(dropped.get("thread_cap", 0), 0)

    def test_recent_window_keeps_more_than_the_archive_cap(self):
        """A leak-site tracker publishes one post per victim; ransomlook alone
        runs at ~79/day, so a flat 40-per-source cap retained under a day of
        history and a victim listed yesterday was evicted before the country
        alert could ever match it. The window the site promises is the
        guarantee, so inside it the source keeps far more than the archive cap."""
        posts = [{"id": str(i), "handle": "ransomlook",
                  "text": f"Victim {i} listed on a ransomware leak site",
                  "created_at": f"2026-08-{9 - i // 80:02d}T{i % 24:02d}:{i % 60:02d}:00Z"}
                 for i in range(240)]
        capped, dropped = feed.clean_and_cap(posts, self.NOW)
        self.assertGreater(len(capped), feed.MAX_PER_ACCOUNT)
        self.assertEqual(len(capped), 240)
        self.assertNotIn("recent_cap", dropped)
        self.assertNotIn("account_cap", dropped)

    def test_archive_cap_still_bounds_posts_beyond_the_window(self):
        """Beyond the promised window the flat cap governs archive depth, so a
        source cannot grow without limit once its posts stop being recent."""
        posts = [{"id": str(i), "handle": "ransomlook",
                  "text": f"Victim {i} listed on a ransomware leak site",
                  "created_at": f"2026-07-{10 + i % 20:02d}T{i % 24:02d}:{i % 60:02d}:00Z"}
                 for i in range(120)]
        capped, dropped = feed.clean_and_cap(posts, self.NOW)
        self.assertEqual(len(capped), feed.MAX_PER_ACCOUNT)
        self.assertEqual(dropped.get("account_cap"), 120 - feed.MAX_PER_ACCOUNT)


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
                b'<link>https://example.test/a/1</link></item></channel></rss>')
        with self.assertRaises(ValueError):
            feed.parse_feed(bomb, "acct")

    def test_ordinary_rss_still_parses(self):
        ok = (b'<rss><channel><item><title>ransomware victim database leaked</title>'
              b'<link>https://example.test/a/9</link>'
              b'<pubDate>Mon, 10 Aug 2026 00:00:00 GMT</pubDate></item></channel></rss>')
        self.assertEqual(len(feed.parse_feed(ok, "acct")), 1)

    def test_indented_document_is_not_treated_as_broken(self):
        """A feed indented under the declaration is legal over HTTP and
        illegal as XML; one live mirror does it, and the parse error was
        indistinguishable from a dead source."""
        ok = (b'  <?xml version="1.0" encoding="UTF-8"?>\n'
              b'  <rss><channel><item><title>ransomware victim data leaked</title>'
              b'<link>https://example.test/a/9</link></item></channel></rss>')
        self.assertEqual(len(feed.parse_feed(ok, "acct")), 1)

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
        self.assertTrue(feed.is_critical_incident("Paris DB leak exposes 320K resident records for sale"))
        self.assertTrue(feed.is_critical_incident("dumping over 250 terabytes from the contractor"))

    def test_sold_access_and_active_exploitation_reach_critical(self):
        self.assertTrue(feed.is_critical_incident("A threat actor is offering persistent access to a government ecosystem"))
        self.assertTrue(feed.is_critical_incident("A critical vulnerability is being actively exploited, update now"))

    def test_hunting_guidance_and_crypto_theft_are_visible(self):
        self.assertGreater(feed.score_post(
            "Check your N-central server for traffic to Cloudflare Tunnels, persistence after patching"), 0)
        self.assertGreater(feed.score_post(
            "customers were told their cryptocurrency may have been stolen"), 0)

    def test_a_legal_demand_is_visible_but_naming_a_mirror_is_not(self):
        # Legal action against the front-ends this feed reads through is
        # operational news; SIGNAL_RULES scores the demand itself, and the
        # boundary is the rule that was measured and rejected in its place --
        # a post that merely names a mirror is a post that mentions a mirror.
        self.assertGreater(feed.score_post(
            "Both Xcancel and Nitter have had cease and desist letter from Twitter"), 0)
        self.assertEqual(feed.score_post(
            "My mastodon server is a UK sausage fest, we need more people"), 0)
        self.assertEqual(feed.score_post(
            "Nitter is back up again, use the xcancel mirror if it is slow"), 0)

    def test_contentless_marketing_is_noise_but_advisories_survive(self):
        self.assertEqual(feed.score_post("Join our upcoming live session. Grab your spot! #ThreatVision"), 0)
        self.assertGreater(feed.score_post("【軟硬體漏洞資訊】Apple 緊急修復 2 個 0-day 漏洞 訂閱電子報"), 0)

    def test_a_citation_is_read_for_what_it_says_not_for_who_published_it(self):
        # The two posts the citation rule moves, and they move in opposite
        # directions -- which is the point: the path is a claim, the host is a
        # masthead.
        #
        # A remark on someone else's link, whose only security words were the
        # publisher's domain and a 30-character slice of a Mastodon status id.
        self.assertEqual(feed.score_post(
            "RE: https://infosec.exchange/@BleepingComputer/117121120169040130 "
            "Focus on cyber resilience, not AI marketing."), 0)
        # A post whose prose says "hacked" once and whose citation says what was
        # used to do it. Reads HIGH, and carries the tag its link earns.
        encrochat = ("Interesting research into #EncroChat and how French authorities apparently "
                     "hacked the service. https://www.computerweekly.com/news/366649396/"
                     "Revealed-Cyber-spies-used-malware-from-GitHub-to-hack-EncroChat-cryptophone-network")
        self.assertGreaterEqual(feed.score_post(encrochat), feed.HIGH_SCORE)
        self.assertIn("malware", feed.classify(encrochat))
        # And the host stays out: databreaches.net had been tagging a post about
        # ShinyHunters "breach" on the strength of its own name.
        self.assertNotIn("breach", feed.classify(
            "The ShinyHunters group claimed they hacked security firm ReliaQuest. No proof yet. "
            "https://databreaches.net/2026/08/23/shinyhunters-claims-hack-of-reliaquest/"))


class CriticalPinningTests(unittest.TestCase):
    """The pin was tuned on prose and broke on headlines.

    Measured on the 60 hand-labelled posts, priority precision was 0.6923: a
    142,653-user data sale graded HIGH while a 2,589-record leak, a US reward
    announcement and a daily digest were all pinned. Every case below is a real
    post, and each one names the specific rule it exercises.
    """

    def test_december_followups_and_audience_statistics_are_not_pins(self):
        cases = [
            ("AT&T pays $59M to settle lawsuits over data breaches after hackers took "
             "39M Social Security numbers and call logs", "databreaches", "high"),
            ("British tax agency was hacked and never told 8.5 million people their data was stolen",
             "therecord", "normal"),
            ("Mastodon has about 8k moderators, almost all unpaid, for about 670k monthly active users.",
             "GossiTheDog", "noise"),
        ]
        for text, handle, tier in cases:
            with self.subTest(text=text):
                self.assertFalse(feed.is_critical_incident(text))
                self.assertFalse(feed.is_critical(text, handle))
                self.assertEqual(feed.tier_for_score(feed.score_post(text, handle)), tier)

    def test_financial_amounts_are_not_exposure_counts(self):
        for amount in ("$59M", "USD 12 million", "620 billion won", "€6.3 billion", "£120,000"):
            with self.subTest(amount=amount):
                text = f"Company pays {amount} fine over data breach"
                self.assertFalse(feed.has_incident_phrase(text))
                self.assertEqual(feed.stated_magnitudes(text), [])
                self.assertFalse(feed.is_critical_incident(text + ". Only 2,589 records leaked."))
        self.assertEqual(feed.stated_magnitudes("$59M for 120,000 users"), [120000])

    def test_statistics_do_not_borrow_an_incident_from_a_different_sentence(self):
        for text in ("Report published for 670k monthly active users.",
                     "Data breach investigation completed. Platform has 200,000 users.",
                     "The agency failed to notify 2 million customers about a breach."):
            with self.subTest(text=text):
                self.assertFalse(feed.is_critical_incident(text))

    def test_a_separate_live_incident_still_pins(self):
        for text in ("Company pays $59M fine. New breach affects 120,000 users.",
                     "Company confirms theft of 8.5 million customer records",
                     "Hackers stole 670k active users' files",
                     "The firm never told 2 million users. A bug is exploited in the wild.",
                     "Attackers stole 600 GB of company data"):
            with self.subTest(text=text):
                self.assertTrue(feed.is_critical(text))
                self.assertGreaterEqual(feed.score_post(text), feed.HIGH_SCORE)

    def test_the_event_must_appear_in_the_lead_not_the_body(self):
        # A campuscodi bulletin is eleven unrelated headlines joined by dashes;
        # one of them said "exploited in the wild" at character 461 and the whole
        # digest was pinned as if it were one act-today event.
        digest = ("-Meta takes down accounts linked to surveillance vendors "
                  "-Most investigations require cross-border data requests "
                  "-Australia's new cyber rules take effect next quarter "
                  "-EU funds a bug bounty for open-source maintainers "
                  "-Two TeamPCP members arrested in Australia "
                  "-Gitea bug exploited in the wild")
        self.assertGreater(digest.index("exploited in the wild"), feed.CRITICAL_LEAD_CHARS)
        self.assertTrue(feed.has_incident_phrase(digest), "the phrase is there, just not in the lead")
        self.assertFalse(feed.is_critical_incident(digest))
        self.assertTrue(feed.is_critical_incident("Gitea bug exploited in the wild"))

    def test_headline_phrasing_reaches_critical(self):
        # DarkWebInformer writes victim headlines with the noun and the verb
        # several words apart, which "records for sale" could never match.
        for text in ("Agence Vauban Client Accounts and Property Files Shared Free on a Forum",
                     "MyNewTerm Applicant Data on 142,653 Users Offered as a One Time Sale",
                     "French Real Estate Platform Bien'ici Database Allegedly Offered for Sale",
                     "Panama Automotive Businesses — CRM Data Allegedly Leaked",
                     "Alleged Sale of 5TB Lucid Motors Engineering Data Archive"):
            with self.subTest(text=text):
                self.assertTrue(feed.is_critical_incident(text))

    def test_a_grouped_count_reaches_critical(self):
        # "142,653 Users" carries no unit, so every unit-based rule missed it.
        self.assertTrue(feed.is_critical_incident("Roomer Travel Account Data on More Than 200,000 Users "
                                         "Shared on a Forum"))

    def test_a_small_stated_count_is_not_pinned(self):
        # Real, worth reading, but pinning it above a 142,653-user sale makes the
        # pin meaningless. It stays visible -- only the pin is withdrawn.
        text = ("ZSTORE: Firebase Database Containing 2,589 Records Leaked Online "
                "A threat actor has published a database dump on a cybercrime forum.")
        self.assertTrue(feed.has_incident_phrase(text))
        self.assertFalse(feed.is_critical_incident(text))
        self.assertEqual(feed.tier_for_score(feed.score_post(text), False), "high")

    def test_an_unstated_scale_is_not_a_small_one(self):
        self.assertEqual(feed.stated_magnitudes("Customer database exposed"), [])
        self.assertTrue(feed.is_critical_incident("Customer database exposed"))

    def test_scale_is_read_from_the_whole_post_not_the_lead(self):
        # The headline claims a database dump; the body sizes it at 4,000 records.
        # Scoping the veto to the lead too made the outcome depend on where the
        # 240-character window happened to fall.
        text = ("Iran: Garage724 Database Allegedly Leaked on Underground Forum A threat actor "
                "has published what they claim is a database dump associated with Garage724.ir, "
                "an Iranian automotive-related platform. According to the underground forum "
                "listing: * Approximately 4,000 user records are allegedly included * Around "
                "1,000 vehicle records are reportedly exposed")
        self.assertGreater(text.index("4,000"), feed.CRITICAL_LEAD_CHARS)
        self.assertEqual(max(feed.stated_magnitudes(text)), 4000)
        self.assertFalse(feed.is_critical_incident(text))

    def test_an_itemised_haul_is_sized_by_its_largest_line(self):
        # Reading only the noun "records" here sizes a 25,150-person breach at
        # 2,755 and withdraws the pin from a genuine mass leak.
        text = ("Indian Fintech Mihuru Allegedly Breached — KYC Documents, Financial Data and "
                "Credentials Exposed. According to the actor, the exposure includes: "
                "* 25,150 unique email addresses * 25,101 phone numbers * 8,450 PAN numbers "
                "* 2,755 KYC/travel-document records * 32 employees")
        self.assertEqual(max(feed.stated_magnitudes(text)), 25150)
        self.assertTrue(feed.is_critical_incident(text))

    def test_a_joke_about_1k_users_is_not_an_incident(self):
        # Pinned in production at score 0: "1k ... users" satisfied the unit rule.
        text = "we need to get 1k mastodon users to log in"
        self.assertEqual(feed.score_post(text), 0)
        self.assertFalse(feed.is_critical_incident(text))

    def test_claimed_access_is_pinned_only_when_it_is_qualified(self):
        # Two posts one word apart. An actor offering persistent administrative
        # access holds a live foothold; a reporter writing that an actor "claims
        # access to" a dataset is describing a claim about data.
        self.assertFalse(feed.is_critical_incident(
            "Threat Actor Claims Access to Full UAE Citizen PII Database "
            "A post on an underground forum alleges a lookup service exists."))
        self.assertTrue(feed.is_critical_incident(
            "Threat Actor Claims Persistent Access to Saudi Government Ecosystem "
            "A darkweb forum post reveals that a threat actor is offering "
            "persistent administrative access to a government ecosystem."))

    def test_a_named_breach_target_is_pinned_and_a_figurative_one_is_not(self):
        # The capital letter carries this rule, so it is the one pattern that
        # must not be case-insensitive.
        self.assertTrue(feed.is_critical_incident(
            "Threat Actor Claims Massive Breach of Defense Contractor IMCO Group"))
        self.assertTrue(feed.is_critical_incident(
            "Threat Actor Claims Breach of 3.1M Spanish Pensioner Records from INSS"))
        for text in ("the vendor was accused of a breach of contract",
                     "this was a breach of the agreement signed last year"):
            with self.subTest(text=text):
                self.assertFalse(feed.is_critical_incident(text))

    def test_the_marketing_cap_still_sees_incidents_it_cannot_pin(self):
        # has_incident_phrase and is_critical answer different questions, and
        # collapsing them would either un-cap marketing or re-pin digests.
        padding = "Our platform delivers actionable intelligence. " * 5
        text = padding + "Customer database leaked in the incident we analysed."
        self.assertTrue(feed.has_incident_phrase(text))
        self.assertFalse(feed.is_critical_incident(text), "marketing can never be pinned")
        # Capped, not zeroed. The cap has two outcomes and only one of them is a
        # cap: promo copy with nothing behind it returns 0 and disappears, promo
        # copy reporting a real breach is held at 2 and stays visible. Asserting
        # only "<= 2" cannot tell those apart, so it passed with either helper
        # wired in here.
        self.assertGreater(feed.score_post(text), 0)
        self.assertLessEqual(feed.score_post(text), 2)


class HashtagGateTests(unittest.TestCase):
    """A hashtag may reinforce a signal; it may never be the only source of one.

    A hashtag is a label the author picked for reach, not a statement about an
    event, and it was being scored as content: "#DarkWeb" on a post asking
    whether combat robots are the future of warfare was worth 2 points, which
    was enough to keep it in the feed. The human labelling loop marked exactly
    that post as one that should have been hidden.

    The distinction this class exists to hold is gate vs strip. Stripping
    hashtags before scoring was measured first and rejected: it fixed three
    labelled disagreements but demoted a real Argentine municipal
    access-for-sale listing and a MilleniumRAT writeup out of HIGH, because
    those posts carry their threat words half in prose and half in tags. Every
    text below is a real post from data/feed.json.
    """

    # #TechNews #DarkWeb #AI #Robotics #MilitaryTech #FutureOfWarfare, and
    # nothing in the prose. Labelled should_show: False.
    ROBOTS = ("Are these autonomous combat robots the future of military defense "
              "or a terrifying step toward autonomous warfare? As the US and China "
              "race to test armed humanoid and dog prototypes, the battlefield is "
              "changing forever. Safe or concerned? \U0001f916\U0001f4a5 #TechNews "
              "#DarkWeb #AI #Robotics #MilitaryTech #FutureOfWarfare")

    # Tagged #DarkWeb #DataBreach #Government, but the event is spelled out in
    # the prose: unauthorized access advertised for sale, with a record count.
    ARGENTINA = ("\U0001f1e6\U0001f1f7 ARGENTINA: Access to Municipal Government "
                 "System Allegedly Offered for Sale A threat actor is advertising "
                 "alleged unauthorized access to an Argentine municipal government "
                 "environment associated with a *.gob.ar domain. According to the "
                 "listing, the access allegedly includes: * Administrative panel "
                 "access * Government Gmail/SMTP access * AWS storage keys * MySQL "
                 "database access * More than 2,000 records * Contracts and PDF "
                 "documents The actor claims the exposed information includes DNI "
                 "numbers, CUIT/CUIL identifiers, dates of birth, phone numbers, "
                 "government email addresses, physical addresses, postal codes and "
                 "professional information. \U0001f50e Analyst Note: If authentic, "
                 "the combination of administrative access, cloud credentials and "
                 "database access could represent a broader infrastructure compromise "
                 "rather than a standalone database leak. The specific municipality is "
                 "not identified in the visible listing. The claims remain unverified, "
                 "and no independent confirmation of the access or exposed data has "
                 "been established. #DDW #Argentina #DarkWeb #CyberSecurity "
                 "#ThreatIntelligence #DataBreach #Government")

    # The one that makes "strip" the wrong verb: the subject of the sentence is
    # "#MilleniumRAT" and the noun is "#malware", so a strip leaves prose that
    # names no threat at all.
    MILLENIUM = ("#MilleniumRAT (v4.x) marks a significant evolution in the threat "
                 "landscape. The #malware has been completely rewritten from .NET to "
                 "a native C++ application, removing .NET dependencies. This "
                 "architectural shift enables greater stealth and resilience, making "
                 "detection more challenging. The #Telegram Bot API remains the core "
                 "C2 mechanism.")

    def test_a_post_whose_only_signal_is_a_hashtag_scores_nothing(self):
        self.assertEqual(feed.score_post(self.ROBOTS), 0)
        self.assertEqual(feed.tier_for_score(feed.score_post(self.ROBOTS),
                                             feed.is_critical_incident(self.ROBOTS)), "noise")

    def test_the_gate_fires_on_a_post_that_would_otherwise_have_been_visible(self):
        # Without this the test above would pass for a post that scored 0
        # anyway, and the gate could be deleted with no test failing. The
        # hashtags really are the whole score: with them spelled out as prose
        # the same words are worth keeping.
        self.assertGreater(feed.score_post(self.ROBOTS.replace("#", "")), 0)

    def test_hashtags_still_reinforce_a_signal_the_prose_also_carries(self):
        for name, text in (("argentina", self.ARGENTINA), ("milleniumrat", self.MILLENIUM)):
            with self.subTest(post=name):
                score = feed.score_post(text)
                self.assertEqual(score, 3)
                self.assertEqual(feed.tier_for_score(score, feed.is_critical_incident(text)), "high")

    def test_the_reinforcing_posts_would_lose_their_tier_to_a_strip(self):
        # The measurement that chose the gate over the strip, kept as a test so
        # a later "simplification" to HASHTAG_RX.sub("", text) fails loudly
        # instead of quietly demoting two real intel posts.
        for name, text in (("argentina", self.ARGENTINA), ("milleniumrat", self.MILLENIUM)):
            with self.subTest(post=name):
                stripped = feed.HASHTAG_RX.sub(" ", text)
                self.assertLess(feed.score_post(stripped), feed.score_post(text))

    def test_a_hashtag_cannot_carry_a_critical_pin_either(self):
        # is_critical runs on its own vocabulary, so the gate on score_post does
        # not reach it. A tag-only post must not be pinned by that path.
        self.assertFalse(feed.is_critical_incident(self.ROBOTS))


class TagAndScoreAgreementTests(unittest.TestCase):
    """classify() and score_post() must read the same text and honour the same gate.

    They used to be two independent passes over the raw string, and the
    disagreement went both ways. Feed-wide, 20 of 430 posts carried a tag that
    existed nowhere but inside a link or a mention -- 17 of them the string
    "darkwebinformer.com" being read as the topic "darkweb" -- and 12 hidden
    posts carried a tag asserting a topic their own score had already rejected as
    ad copy. This is the repository's recurring defect: one rule with two
    definitions, one of which is a lie. The browser's duplicate scoring engine
    and the shadowed URL_RX were the same shape.
    """

    # A real feed post. The only occurrence of any topic word is the publisher's
    # own domain in the link.
    LINK_ONLY = ("Tails 7.11 has been released... update if you haven't already "
                 "done so. https://darkwebinformer.com/tails-7-11/")

    # Marketing with no incident behind it: scoring_gate() zeroes the score, so
    # the tags must go too or the post is labelled "malware" and hidden at once.
    PROMO = ("Register now for our webinar series! Our platform delivers "
             "actionable malware intelligence for your SOC. "
             "Limited seats -- sign up today.")

    def test_a_topic_that_exists_only_in_a_url_is_not_a_topic(self):
        self.assertNotIn("darkweb", feed.classify(self.LINK_ONLY, "DarkWebInformer"))

    def test_the_url_really_was_the_only_source_of_that_tag(self):
        # Without this the test above passes for a post that was never going to
        # be tagged darkweb, and the scoreable_text() call in classify() could be
        # deleted with nothing failing.
        spelled_out = self.LINK_ONLY.replace("https://darkwebinformer.com/tails-7-11/",
                                             "seen on a dark web mirror")
        self.assertIn("darkweb", feed.classify(spelled_out, "DarkWebInformer"))

    def test_a_gated_post_is_not_tagged_with_the_topic_it_was_denied(self):
        self.assertEqual(feed.score_post(self.PROMO), 0)
        self.assertEqual(feed.classify(self.PROMO), ["other"])

    def test_the_promo_post_would_otherwise_have_been_tagged(self):
        # Same words, without the marketing frame the gate reads.
        real = "Emotet malware campaign delivers ransomware to SOC-monitored hosts."
        self.assertGreater(feed.score_post(real), 0)
        self.assertIn("malware", feed.classify(real))

    def test_source_topics_survive_the_gate(self):
        # A roster topic is a fact about the feed the row came from, not a reading
        # of its words, so it is not the kind of claim the gate can refute.
        tags = feed.classify(self.PROMO, "ransomlook")
        self.assertIn("ransomware", tags)
        self.assertNotIn("other", tags)

    def test_a_listing_that_names_its_forum_is_tagged_market(self):
        # What the URL fix exposed rather than caused: 7 real listings were left
        # with neither market nor darkweb, because the tag they had been getting
        # came from "darkwebinformer.com" in their own link and never from the
        # phrase every one of them ends with.
        text = ("Permis Plus Sherbrooke database allegedly leaked on a cybercrime "
                "forum, 1,292 records claimed")
        self.assertIn("market", feed.classify(text, "DarkWebInformer"))

    def test_a_protocol_access_sale_is_tagged_access(self):
        # The one post the URL fix left with no tag at all while still ranking it
        # HIGH: a tier without a topic is a row a reader cannot filter.
        text = ("A forum actor advertises the sale of RDP and VPN access, "
                "offering to use a guarantor (escrow)")
        self.assertIn("access", feed.classify(text, "DarkWebInformer"))

    def test_a_tagged_post_is_never_silently_scored_to_zero(self):
        # The defect LAW_ENFORCEMENT_SRC was written to end, asserted directly:
        # every word these tag rules recognise must also be worth something to
        # the scorer, or the post is labelled and hidden at the same time.
        cases = {
            "malware": "Millenium: A RAT Rewritten, A Threat Multiplied",
            "breach": "Prior thread for the TeamPCP LiteLLM dump, which hit 2000 companies",
            "lawenforcement": "US charges 17 members of the Mabna Institute",
        }
        for tag, text in cases.items():
            with self.subTest(tag=tag):
                self.assertIn(tag, feed.classify(text))
                self.assertGreater(feed.score_post(text), 0)


class SourceAlertFormatTests(unittest.TestCase):
    """A publisher's own alert marker is evidence the keyword lexicon cannot see.

    Both texts below are real feed posts the labelling census marked as
    should_show and the rules were hiding: neither contains a single security
    keyword. What they do contain is the source's own convention for "this row
    is an alert" -- a newsletter prefix and a U+203C marker.
    """

    BULLETIN = "Risky Bulletin: Russia starts blocking DoH and DoT"
    MARKED = ("‼\U0001f1e6\U0001f1f7 Argentine Hardware Wallet Retailer "
              "Allegedly Exposed, Linking Named Buyers to Home Addresses")

    def test_the_marker_lifts_a_post_out_of_noise(self):
        for handle, text in (("campuscodi", self.BULLETIN),
                             ("DarkWebInformer", self.MARKED)):
            with self.subTest(handle=handle):
                score = feed.score_post(text, handle)
                self.assertEqual(feed.tier_for_score(score, feed.is_critical_incident(text)),
                                 "normal")

    def test_the_marker_is_the_only_thing_keeping_them_visible(self):
        # Without this the test above would pass for posts that scored on their
        # words, and SOURCE_ALERT could be deleted with nothing failing.
        self.assertEqual(feed.score_post(self.BULLETIN, "GossiTheDog"), 0)
        self.assertEqual(feed.score_post(self.MARKED, "GossiTheDog"), 0)

    def test_visibility_is_all_it_buys(self):
        # Floor 1, not SOURCE_FLOOR's 3: "the author flagged it" earns a place in
        # the feed, never a place above a CVE advisory.
        self.assertEqual(feed.score_post(self.BULLETIN, "campuscodi"), 1)

    def test_the_marketing_gate_still_beats_the_marker(self):
        # If a source ever marks its own product announcements, the marker must
        # not launder them. This is why the floor is applied after scoring_gate()
        # rather than inside it.
        promo = ("‼ Register now for our webinar: our platform delivers "
                 "actionable intelligence. Limited seats -- sign up today.")
        self.assertEqual(feed.score_post(promo, "DarkWebInformer"), 0)

    def test_the_marker_does_not_leak_to_other_sources(self):
        self.assertEqual(feed.score_post(self.MARKED, "campuscodi"), 0)

    def test_every_alert_pattern_belongs_to_a_declared_source(self):
        handles = {a["handle"] for a in feed.ALL_ACCOUNTS}
        self.assertTrue(set(feed.SOURCE_ALERT) <= handles)
        self.assertTrue(feed.SOURCE_ALERT, "the table must not be silently empty")


class CriticalScoreAgreementTests(unittest.TestCase):
    """A post pinned as CRITICAL may not also be scored as noise.

    is_critical() and SIGNAL_RULES were two independent readings of "is this an
    incident", and where they disagreed the site published both answers side by
    side: a red CRITICAL badge on the first row, and a score of 0 underneath it.
    All three texts below are real feed posts that were in that state.

    This is the last of the four same-shaped defects in this repo -- the browser's
    duplicate scoring engine, the shadowed URL_RX, classify()'s duplicate gate,
    and this. See the critical floor in score_post().
    """

    # score 0, and the labelling census says it should be shown. The worst of the
    # three: nothing in it scores except "data", and "stole" is deliberately not
    # in SIGNAL_RULES (see the comment there).
    STOLE = "TeamPCP lists what appears to be Alation on their portal, saying they’ve stole 73gb of data."
    # score 2, from "data ... advertised"; the magnitude is what makes it CRITICAL.
    ROLL = "Electoral Roll Data on 13.7 Million Chileans Advertised as a Complete Database"

    def test_a_pinned_post_is_never_scored_as_noise(self):
        # Since 2026-09-24.0 this post is an unverified claim and is no longer
        # pinned, but the floor still holds it at HIGH: losing the pin must not
        # send a real incident back to noise.
        self.assertTrue(feed.is_critical_incident(self.STOLE))
        self.assertFalse(feed.is_critical(self.STOLE, "GossiTheDog"))
        self.assertEqual(feed.tier_for_score(feed.score_post(self.STOLE, "GossiTheDog"),
                                             feed.is_critical(self.STOLE, "GossiTheDog")), "high")
        self.assertGreaterEqual(feed.score_post(self.STOLE, "GossiTheDog"), feed.HIGH_SCORE)

    def test_the_floor_is_what_is_holding_it_up(self):
        # Without this the test above would pass on a post that scored on its own
        # words, and the floor could be deleted with nothing failing.
        self.assertEqual(sum(w for w, rx in feed.SIGNAL_RULES
                             if rx.search(feed.scoreable_text(self.STOLE))), 0)

    def test_the_floor_lifts_a_partial_score_too(self):
        # 2 is worse than 0 in one way: it is close enough to HIGH_SCORE to look
        # like a considered judgement rather than an obvious contradiction.
        self.assertEqual(feed.score_post(self.ROLL, "DarkWebInformer"), feed.HIGH_SCORE)

    def test_the_floor_does_not_reach_posts_that_are_not_critical(self):
        # The same sentence with the scale taken out of it. The scale is part of
        # the incident phrase itself here, not of stated_magnitudes() -- "13.7
        # Million" is not a count MAGNITUDE_RX parses -- so has_incident_phrase()
        # stops matching, is_critical() declines, and the score is left exactly as
        # SIGNAL_RULES scored it.
        small = "Electoral Roll Data on 12 Chileans Advertised as a Complete Database"
        self.assertFalse(feed.has_incident_phrase(small))
        self.assertFalse(feed.is_critical_incident(small))
        self.assertLess(feed.score_post(small, "DarkWebInformer"), feed.HIGH_SCORE)

    def test_marketing_still_beats_the_floor(self):
        # is_critical() refuses MARKETING_RX on its own, so this asserts the two
        # agree rather than that the ordering saves us. If is_critical() ever stops
        # checking, this fails instead of the site pinning a webinar invitation.
        #
        # Both halves of the marketing rule are here because the floor could undo
        # either one. The second is the sharper case: promo copy that cites a real
        # breach at real scale is not gated to 0, it is capped at 2, and the cap
        # exists so a vendor writeup never outranks the incident it is selling
        # against. A floor of 3 applied above the cap would silently outrank it.
        gated = ("Register now for our webinar series! Our platform delivers "
                 "actionable intelligence for your SOC. Limited seats.")
        capped = ("Register now for our webinar: our platform delivers actionable "
                  "intelligence on the breach of 13,700,000 customer records. "
                  "Limited seats -- sign up today.")
        for promo, expected in ((gated, 0), (capped, 2)):
            with self.subTest(promo=promo[:30]):
                self.assertFalse(feed.is_critical_incident(promo))
                self.assertEqual(feed.score_post(promo, "DarkWebInformer"), expected)

    def test_one_threshold_not_two(self):
        # The floor and the tier boundary must be the same number; two literal 3s
        # is how they drift apart again.
        self.assertEqual(feed.tier_for_score(feed.HIGH_SCORE), "high")
        self.assertEqual(feed.tier_for_score(feed.HIGH_SCORE - 1), "normal")

    def test_the_whole_feed_agrees_with_itself(self):
        # The invariant, over every post on disk rather than over three fixtures.
        for post in live_feed_posts():
            score = feed.score_post(post["text"], post["handle"])
            if feed.is_critical_incident(post["text"]):
                self.assertGreaterEqual(score, feed.HIGH_SCORE,
                                        f"pinned CRITICAL, scored {score}: {post['text'][:60]}")

    def test_no_critical_post_has_a_scoring_gate_fired(self):
        # The floor is applied below scoring_gate() on the SOURCE_ALERT precedent,
        # and this records that the ordering is currently untested by real data:
        # 0 of the 47 CRITICAL posts have any gate fired. If this ever fails, the
        # ordering has become load-bearing and deserves its own measurement.
        gated = [p for p in live_feed_posts()
                 if feed.is_critical_incident(p["text"]) and feed.scoring_gate(p["text"])]
        self.assertEqual(gated, [])


class MirrorFailureIsolationTests(unittest.TestCase):
    """A bad feed must cost that feed, never the whole run.

    Regression: the DOCTYPE guard raised a bare ValueError, which the
    fetch loop did not catch, so a mirror serving an HTML error page
    aborted every scheduled run for three days.
    """

    HTML_ERROR = b"<!DOCTYPE html>\n<html><body>502 Bad Gateway</body></html>"
    EMPTY_RSS = b"<rss><channel><title>nothing here</title></channel></rss>"

    @staticmethod
    def _rss(days_old):
        """Dates are relative to now on purpose: a hardcoded pubDate makes the
        fixture silently cross the retention window one day and start
        exercising the opposite branch."""
        stamp = format_datetime(datetime.now(timezone.utc) - timedelta(days=days_old))
        return ("<rss><channel><item><title>ransomware victim database leaked</title>"
                "<link>https://example.test/a/1</link>"
                f"<pubDate>{stamp}</pubDate></item></channel></rss>").encode()

    @property
    def GOOD_RSS(self):
        return self._rss(1)

    ACCOUNT = {"handle": "acct", "category": "core", "profile": "https://example.test/",
               "feeds": [("site", "https://broken.test/rss"),
                         ("site", "https://working.test/rss")]}

    def _fetch(self, responder, account=None):
        original = (feed.http_get, feed.ACCOUNTS)
        feed.http_get = responder
        feed.ACCOUNTS = [account or self.ACCOUNT]
        try:
            return feed.fetch_via_feeds()
        finally:
            feed.http_get, feed.ACCOUNTS = original

    def test_html_error_page_is_a_recoverable_rejection(self):
        with self.assertRaises(feed.UpstreamRejected):
            feed.parse_feed(self.HTML_ERROR, "acct")

    def test_fetch_falls_through_to_the_next_feed(self):
        def fake_get(url, headers=None, timeout=25):
            return 200, (self.HTML_ERROR if "broken.test" in url else self.GOOD_RSS)
        posts, status = self._fetch(fake_get)
        self.assertEqual(status["acct"], "ok")
        self.assertEqual(len(posts), 1)

    def test_a_reachable_but_silent_feed_is_not_reported_as_ok(self):
        """"empty" and "error" are different diagnoses, and a source that
        counts as ok while contributing nothing is how the page came to
        claim full health on two live accounts."""
        posts, status = self._fetch(lambda url, headers=None, timeout=25:
                                    (200, self.EMPTY_RSS))
        self.assertEqual(status["acct"], "empty")
        self.assertEqual(feed.count_ok(status), 0)
        self.assertEqual(posts, [])

    def test_a_feed_whose_newest_item_is_past_retention_is_not_ok(self):
        """dailydarkweb.net answers 200 with well-formed items it last
        published in April 2026. Every one is dropped by the retention
        window, so the source contributes nothing while reporting ok --
        which is exactly the false health signal P0-2 set out to remove."""
        stale = self._rss(feed.MAX_POST_AGE_DAYS + 5)
        posts, status = self._fetch(lambda url, headers=None, timeout=25: (200, stale))
        self.assertEqual(status["acct"], "stale_feed")
        self.assertEqual(feed.count_ok(status), 0)
        self.assertEqual(posts, [])

    def test_every_feed_failing_leaves_the_account_in_error(self):
        def always_broken(url, headers=None, timeout=25):
            raise TimeoutError("upstream is gone")
        posts, status = self._fetch(always_broken)
        self.assertEqual(status["acct"], "error")
        self.assertEqual(posts, [])


class RosterTests(unittest.TestCase):
    """The roster is the one part of this repo that rots without any code
    changing, so what can be checked mechanically is checked here."""

    def test_every_source_declares_a_feed_it_can_be_read_from(self):
        for account in feed.ACCOUNTS:
            with self.subTest(handle=account["handle"]):
                self.assertTrue(account["feeds"], "a source with no feed is not a source")
                for kind, url in account["feeds"]:
                    self.assertIn(kind, {"site", "mastodon"})
                    self.assertTrue(url.startswith("https://"))
                self.assertTrue(account["profile"].startswith("https://"))
                self.assertIn(account["category"], {"core", "strong", "extra", "zhtw"})

    def test_retired_sources_are_not_also_live(self):
        live = {a["handle"] for a in feed.ACCOUNTS}
        self.assertEqual(live & feed.RETIRED_HANDLES, set())

    def test_every_source_says_where_a_reader_can_check_it(self):
        """Including the retired ones: their posts stay on the site for the rest
        of the 120-day window, and the card links the handle to this URL. These
        six lived only in assets/app.js until the roster started publishing
        them."""
        for account in feed.ALL_ACCOUNTS:
            with self.subTest(handle=account["handle"]):
                self.assertTrue(account["profile"].startswith("https://"))

    def test_retired_sources_keep_a_category_for_their_retained_posts(self):
        # TeamT5's posts stay on the stricter zhtw country threshold.
        for account in feed.RETIRED_ACCOUNTS:
            with self.subTest(handle=account["handle"]):
                self.assertEqual(feed.ACCOUNT_CATEGORY.get(account["handle"]),
                                 account["category"])
        self.assertEqual(feed.ACCOUNT_CATEGORY.get("TeamT5_Official"), "zhtw")

    def test_nothing_reads_x(self):
        """The X API path was removed in 2026-12: the configured token had
        been answered with HTTP 402 on every run since August, so each fetch
        sent a credential to a host that gave nothing back."""
        source = (LIVE_FEED.parents[1] / "scripts" / "fetch_feed.py").read_text(encoding="utf-8")
        for needle in ("X_BEARER_TOKEN", "api.x.com", "api.twitter.com", "Bearer "):
            self.assertNotIn(needle, source)
        workflow = (LIVE_FEED.parents[1] / ".github" / "workflows" / "fetch.yml").read_text(encoding="utf-8")
        self.assertNotIn("X_BEARER_TOKEN", workflow)
        fetch_job = workflow[workflow.index("\n  fetch:"):workflow.index("\n  commit:")]
        self.assertNotIn("secrets.", fetch_job, "the job that reads the internet holds a secret again")
        for account in feed.ACCOUNTS:
            with self.subTest(handle=account["handle"]):
                self.assertTrue(account.get("feeds"), "a source with no feed has no fetch path")

    def test_our_own_feed_hosts_are_not_published_as_observables(self):
        """The extractor would otherwise offer the site's own plumbing as
        an indicator every time a source cites itself."""
        import urllib.parse
        for account in feed.ACCOUNTS:
            for _, url in account["feeds"]:
                host = urllib.parse.urlsplit(url).hostname
                with self.subTest(host=host):
                    self.assertFalse(feed.is_indicator_domain(host))


class FeedParsingTests(unittest.TestCase):
    MASTODON = (b'<rss><channel><item>'
                b'<title>truncated copy of the body...</title>'
                b'<description>&lt;p&gt;ransomware victim database leaked&lt;/p&gt;</description>'
                b'<link>https://infosec.exchange/@a/114600000000000001</link>'
                b'<pubDate>Fri, 14 Aug 2026 00:00:00 GMT</pubDate>'
                b'</item></channel></rss>')
    SITE = (b'<rss><channel><item>'
            b'<title>Roomer Travel account data shared on a forum</title>'
            b'<description>Read the full analysis on our blog, subscribe now</description>'
            b'<link>https://example.test/roomer-travel/</link>'
            b'<guid>https://example.test/?p=1234</guid>'
            b'<pubDate>Fri, 14 Aug 2026 00:00:00 GMT</pubDate>'
            b'</item></channel></rss>')

    def test_mastodon_posts_come_from_the_body_not_the_truncated_title(self):
        post = feed.parse_feed(self.MASTODON, "a", "mastodon")[0]
        self.assertEqual(post["text"], "ransomware victim database leaked")
        self.assertEqual(post["id"], "md-114600000000000001")
        self.assertEqual(post["ingest_source"], "mastodon")

    def test_site_posts_come_from_the_headline_not_the_sales_summary(self):
        post = feed.parse_feed(self.SITE, "a", "site")[0]
        self.assertEqual(post["text"], "Roomer Travel account data shared on a forum")
        self.assertNotIn("subscribe", post["text"])
        # guid is RSS's stable identifier; merge() dedupes on it
        self.assertEqual(post["id"], "https://example.test/?p=1234")
        self.assertEqual(post["url"], "https://example.test/roomer-travel/")

    def test_a_missing_guid_falls_back_to_the_link(self):
        no_guid = self.SITE.replace(b"<guid>https://example.test/?p=1234</guid>", b"")
        self.assertEqual(feed.parse_feed(no_guid, "a", "site")[0]["id"],
                         "https://example.test/roomer-travel/")

    def test_atom_entries_are_read_too(self):
        atom = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                b'<title>ransomware victim database leaked</title>'
                b'<link href="https://example.test/x"/>'
                b'<updated>2026-08-14T00:00:00Z</updated>'
                b'</entry></feed>')
        post = feed.parse_feed(atom, "a", "site")[0]
        self.assertEqual(post["url"], "https://example.test/x")
        self.assertEqual(post["created_at"], "2026-08-14T00:00:00Z")


class SplitTokenTests(unittest.TestCase):
    """A <span> boundary is not a word break.

    Mastodon writes a link as three spans so a browser can shorten it, a hashtag
    as `#<span>tag</span>` and a mention as `@<span>name</span>`. strip_html()
    turned every tag into a space, so it invented word breaks inside single
    tokens and every rule that reads a token read the wrong one. 24 of the
    feed's 75 Mastodon posts carried a split URL, 4 a split hashtag and 2 a
    split mention.

    Asserted through parse_feed() and not strip_html() alone, because the escape
    and the tag stripping happen in that order and only the parser does both.
    """

    @staticmethod
    def mastodon(html):
        body = html.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return ('<rss><channel><item>'
                f'<description>{body}</description>'
                '<link>https://infosec.exchange/@a/114600000000000001</link>'
                '<pubDate>Fri, 14 Aug 2026 00:00:00 GMT</pubDate>'
                '</item></channel></rss>').encode()

    def text_of(self, html):
        return feed.parse_feed(self.mastodon(html), "a", "mastodon")[0]["text"]

    def test_a_shortened_link_comes_back_as_one_url(self):
        # The exact shape Mastodon publishes: an invisible scheme, 30 visible
        # characters, then an invisible tail.
        text = self.text_of(
            '<p>Focus on cyber resilience, not AI marketing. '
            '<a href="https://infosec.exchange/@BleepingComputer/117121120169040130">'
            '<span class="invisible">https://</span>'
            '<span class="ellipsis">infosec.exchange/@BleepingComp</span>'
            '<span class="invisible">uter/117121120169040130</span></a></p>')
        self.assertIn("https://infosec.exchange/@BleepingComputer/117121120169040130", text)
        # And the payoff: a whole URL is a citation the scorer can account for,
        # where a split one left the host and a 30-character slice of the slug
        # sitting in the prose.
        self.assertNotIn("infosec.exchange", feed.scoreable_text(text))

    def test_a_hashtag_comes_back_as_a_hashtag(self):
        # HASHTAG_RX is `#\w+`, so `# threatintel` matched nothing and the
        # "signal only in hashtags" gate had never fired on a Mastodon source.
        text = self.text_of(
            '<p>Statement from Xploitrs ransomware group on TeamPCP arrests '
            '<a href="https://infosec.exchange/tags/threatintel" class="mention hashtag"'
            ' rel="tag">#<span>threatintel</span></a></p>')
        self.assertIn("#threatintel", text)
        self.assertRegex(text, feed.HASHTAG_RX)

    def test_a_mention_comes_back_as_a_mention(self):
        # Same for MENTION_RX, which is what keeps a credit from being scored
        # as prose.
        text = self.text_of(
            '<p>ShieldBreak appears to be CVE-2026-69414 ht '
            '<span class="h-card" translate="no">'
            '<a href="https://infosec.exchange/@wdormann" class="u-url mention">'
            '@<span>wdormann</span></a></span></p>')
        self.assertIn("@wdormann", text)
        self.assertNotIn("wdormann", feed.scoreable_text(text))

    def test_a_paragraph_break_is_still_a_word_break(self):
        # The other half of the rule: only <span> is inside a token.
        self.assertEqual(self.text_of("<p>first</p><p>second</p>"), "first second")
        self.assertEqual(self.text_of("one<br>two"), "one two")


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

    def _reported(self, feed_payload):
        """Run main() against a payload and report whether anyone would see it."""
        sent = []
        with unittest.mock.patch.object(self.health, "load_feed",
                                        return_value=feed_payload), \
             unittest.mock.patch.object(self.health, "create_or_update_issue",
                                        lambda *a: sent.append(a) or True), \
             unittest.mock.patch.object(self.health, "resolve_health_issue", return_value=True), \
             unittest.mock.patch.dict(os.environ, {"GITHUB_TOKEN": "test-token"}):
            self.assertEqual(self.health.main(), 0)
        return sent

    def test_a_stale_feed_is_reported_even_when_every_account_is_healthy(self):
        """The gap this closes: build_report set the alert, main() gated on the
        per-account list, and that list is empty in exactly the case the stale
        check was written for -- a file nobody has updated for three days
        records the accounts as healthy, because they were healthy when it was
        written. The alert was built and dropped on the floor. The unit test
        above passed throughout; nothing tested the caller."""
        sent = self._reported(self._feed(89))
        self.assertTrue(sent, "a three-day-old feed produced no notification")
        self.assertIn("not updated for", sent[0][1])
        self.assertTrue(sent[0][2], "a dead pipeline is not a low-priority issue")

    def test_a_healthy_feed_is_not_reported(self):
        """The other half: an alert that fires when nothing is wrong is an
        alert that gets filtered to a folder nobody opens."""
        self.assertEqual(self._reported(self._feed(6)), [])


class SeverityIsSplitByRemedyTests(unittest.TestCase):
    """A source that answers and publishes nothing and a source that cannot be
    reached at all shared one table whose advice was "check the URL, then
    retry". For stale_feed that advice is wrong in both halves: the URL is fine
    and retrying it will keep being fine, twice a day, for ever."""

    def setUp(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
        import notify_health
        self.health = notify_health

    def _report(self, statuses):
        fresh = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self.health.build_report({
            "generated_at": fresh, "source": "feeds",
            "account_status": statuses,
            "account_failures": {h: self.health.WARN_THRESHOLD for h in statuses},
        })[0]

    def test_a_frozen_publisher_is_not_filed_under_cannot_be_fetched(self):
        body = self._report({"quiet": "stale_feed"})
        self.assertIn("publishing nothing", body)
        self.assertNotIn("Cannot be fetched", body)
        self.assertIn("a retry will not fix them", body)

    def test_an_unreachable_source_is_not_told_to_retire(self):
        body = self._report({"gone": "http_404"})
        self.assertIn("Cannot be fetched", body)
        self.assertNotIn("publishing nothing", body)
        self.assertNotIn("a retry will not fix them", body)

    def test_both_kinds_at_once_get_their_own_section_and_advice(self):
        body = self._report({"quiet": "stale_feed", "gone": "error", "silent": "empty"})
        self.assertIn("Cannot be fetched", body)
        self.assertIn("publishing nothing", body)
        # Each handle is named once, in its own table, not repeated in both.
        for handle in ("quiet", "gone", "silent"):
            with self.subTest(handle=handle):
                self.assertEqual(body.count(f"`@{handle}`"), 1)
        self.assertLess(body.index("gone"), body.index("quiet"),
                        "the section with something to fix should come first")

    def test_the_split_covers_every_status_the_fetcher_can_write(self):
        """PUBLISHER_QUIET is a hardcoded set, so a status added to the fetcher
        lands in the outage table by default. That default is the safe one --
        it says "go and look" -- but it should be a decision, not a surprise,
        so the failure vocabulary is pinned to the file that produces it."""
        source = (pathlib.Path(__file__).resolve().parents[1]
                  / "scripts" / "fetch_feed.py").read_text(encoding="utf-8")
        written = set(re.findall(r'status\[handle\] = f?"(\w+)', source))
        written |= set(re.findall(r'"handle"\]: "(\w+)"', source))
        failures = {name for name in written if not name.startswith("ok")}
        self.assertTrue(failures, "found no failure statuses; the regex has rotted")
        self.assertEqual(failures & self.health.PUBLISHER_QUIET, {"stale_feed", "empty"})
        self.assertTrue(failures - self.health.PUBLISHER_QUIET,
                        "every failure counts as publisher-quiet; the split does nothing")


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
        original = feed.ACCOUNTS
        feed.ACCOUNTS = [{"handle": h, "category": "core"} for h in "abcd"]
        try:
            self.assertEqual(feed.count_ok(
                {"a": "ok", "b": "ok_mastodon", "c": "error", "d": "not_found"}), 2)
            self.assertEqual(feed.count_ok(None), 0)
        finally:
            feed.ACCOUNTS = original

    def test_retired_handles_are_not_counted_as_working_sources(self):
        """A rebuild reads an account_status written before a source was
        retired; counting those would put accounts_ok above accounts_total."""
        stale_status = {a["handle"]: "ok" for a in feed.RETIRED_ACCOUNTS}
        self.assertEqual(feed.count_ok(stale_status), 0)
        # The first roster entry is on publication hold since 2026-09-21 and
        # is never polled, so "a live source" has to be one that is.
        stale_status[feed.polled_accounts()[0]["handle"]] = "ok"
        self.assertEqual(feed.count_ok(stale_status), 1)


class FailingSourceHistoryTests(unittest.TestCase):
    """accounts_ok answers "how many", and for the nine days in August when ten
    of twelve sources were dead that is every word the history has to offer.
    Which ten is not recoverable from any file in the repo, so the snapshot
    records it from now on."""

    def setUp(self):
        self.original = feed.ACCOUNTS
        feed.ACCOUNTS = [{"handle": h, "category": "core"} for h in "abcd"]

    def tearDown(self):
        feed.ACCOUNTS = self.original

    def test_a_failing_source_is_named_with_its_reason(self):
        self.assertEqual(
            feed.failing_sources({"a": "ok", "b": "http_404", "c": "ok_mastodon",
                                  "d": "stale_feed"}),
            {"b": "http_404", "d": "stale_feed"})

    def test_a_healthy_run_records_an_empty_map_not_a_missing_one(self):
        """`{}` says "this run checked and found nothing wrong". A missing key
        says "this run did not record it", which is what all fifty-two earlier
        snapshots say, and the renderer has to be able to tell those apart or
        it will paint the August outage green."""
        self.assertEqual(feed.failing_sources({h: "ok" for h in "abcd"}), {})

    def test_a_handle_the_run_never_reached_is_unknown_not_invented(self):
        """A fetch always writes a status, even "error", so an absent handle
        means this is a rebuild of a file written before that source joined
        the roster. It has no failure to report and is not claimed to."""
        self.assertEqual(feed.failing_sources({"a": "ok"}),
                         {"b": "unknown", "c": "unknown", "d": "unknown"})
        self.assertEqual(feed.failing_sources(None),
                         {h: "unknown" for h in "abcd"})

    def test_a_retired_source_is_not_recorded_as_failing(self):
        """The same reason count_ok ignores them: a source dropped from the
        roster would otherwise be reported broken in every future snapshot."""
        feed.ACCOUNTS = [{"handle": "a", "category": "core"}]
        self.assertEqual(feed.failing_sources({"a": "ok", "gone": "error"}), {})

    def test_the_count_and_the_names_cannot_disagree(self):
        """The invariant validate_data.py enforces on every snapshot: two
        answers to "which sources are down" would be worse than one."""
        for status in ({h: "ok" for h in "abcd"},
                       {"a": "ok", "b": "error", "c": "empty", "d": "ok_x"},
                       {"a": "error", "b": "error", "c": "error", "d": "error"},
                       {}):
            with self.subTest(status=status):
                self.assertEqual(len(feed.failing_sources(status)),
                                 len(feed.polled_accounts()) - feed.count_ok(status))

    def test_the_snapshot_carries_the_names_the_page_will_plot(self):
        payload = {"generated_at": "2026-08-30T00:00:00Z", "posts": [],
                   "account_status": {"a": "ok", "b": "stale_feed"}}
        metrics = feed.build_metrics(payload)
        self.assertEqual(metrics["failing"],
                         {"b": "stale_feed", "c": "unknown", "d": "unknown"})
        self.assertEqual(len(metrics["failing"]),
                         metrics["accounts_total"] - metrics["accounts_ok"])

    def test_a_healthy_run_is_still_written_down_as_a_run(self):
        """The empty map has to survive as far as the file. Dropped or nulled
        on the way out it becomes indistinguishable from a snapshot that never
        recorded anything, and the page would stop plotting every run that
        worked -- leaving a history made only of outages."""
        payload = {"generated_at": "2026-08-30T00:00:00Z", "posts": [],
                   "account_status": {h: "ok" for h in "abcd"}}
        metrics = feed.build_metrics(payload)
        self.assertIn("failing", metrics)
        self.assertEqual(metrics["failing"], {})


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

    def test_the_evaluator_applies_the_source_score_floor(self):
        """Same failure as the docstring above, one function call over: the
        floor lives in score_post, so calling it without the handle graded
        every leak-site row as hidden noise while the site showed it as HIGH."""
        text = "Alter Consultores Legales By qilin"
        self.assertEqual(feed.score_post(text, "ransomlook"), 3)
        predicted = self.evaluator.predict_now(text, "ransomlook")
        self.assertEqual(predicted["score"], 3)
        self.assertTrue(predicted["show"])
        self.assertEqual(self.evaluator.predict_now(text, "GossiTheDog")["score"], 0)

    def test_the_evaluator_applies_the_source_country(self):
        text = "綠色運算｜NUMail - OS Command Injection"
        self.assertTrue(self.evaluator.predict_now(text, "twcertcc")["taiwan_alert"])
        self.assertFalse(self.evaluator.predict_now(text, "DarkWebInformer")["taiwan_alert"])

    def test_results_are_labelled_with_the_rules_that_graded_them(self):
        """The sample carries the rules version it was drawn under, but
        predict_now grades against the rules as they stand now, so reporting
        the sample's version put today's precision on the trend page under a
        rules version from three weeks earlier."""
        import json, tempfile, unittest.mock
        sample = {"schema_version": 1, "period": "2026-08", "rules_version": "1999-01-01.1",
                  "items": [{"post_key": "GossiTheDog:1", "handle": "GossiTheDog",
                             "text": "Victim data leaked, 5M records",
                             "human": {"should_show": True, "should_pin": False,
                                       "should_taiwan_alert": False}}]}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "SAMPLE_FILE", tmp / "sample.json"), \
                 unittest.mock.patch.object(self.evaluator, "CORPUS_FILE", tmp / "corpus.json"), \
                 unittest.mock.patch.object(self.evaluator, "RESULT_FILE", tmp / "results.json"):
                results = self.evaluator.score()
        self.assertEqual(results["rules_version"], feed.RULES_VERSION)
        self.assertEqual(results["sampled_under_rules_version"], "1999-01-01.1")


class LabellingLoopTests(unittest.TestCase):
    """The human loop is only worth running if it can measure the rare class.

    Regression: the 2026-08 sample drew 30 posts and every one of them was a
    true negative for the Taiwan alert, so precision and recall were reported
    as null -- the one metric the roster change existed to move was the one
    metric the loop had never once produced a number for.
    """

    def setUp(self):
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
        import evaluate_sample
        self.evaluator = evaluate_sample

    @staticmethod
    def _post(n, **kw):
        post = {"id": str(n), "handle": "DarkWebInformer", "text": f"post {n}",
                "created_at": "2026-08-01T00:00:00Z", "url": "https://example.com/",
                "tier": "normal", "score": 1, "countries": []}
        post.update(kw)
        return post

    def test_taiwan_alert_is_sampled_separately_from_the_other_countries(self):
        """Taiwan is 20 of the 78 country-carrying posts, so six draws from a
        shared country stratum average 1.5 Taiwan posts and routinely draw
        none. A stratum the metric depends on cannot be left to chance."""
        posts = [self._post(n, countries=["usa"], tier="high") for n in range(60)]
        posts += [self._post(900 + n, countries=["taiwan"], tier="normal") for n in range(3)]
        picked = self.evaluator.stratified_sample(posts, 30, random.Random(0))
        taiwan = [p for p in picked if "taiwan" in p["countries"]]
        self.assertTrue(taiwan, "stratified sample drew no Taiwan post")
        self.assertEqual(self.evaluator.stratum_of(taiwan[0]), "taiwan_alert")

    def test_a_critical_taiwan_post_is_counted_as_taiwan_first(self):
        """Order matters: put critical first and every Taiwan alert that also
        happens to be critical leaves the Taiwan stratum empty again."""
        self.assertEqual(
            self.evaluator.stratum_of(self._post(1, tier="critical", countries=["taiwan"])),
            "taiwan_alert")

    def test_the_worksheet_withholds_every_prediction(self):
        """The labeller is currently also the person who wrote the rules, so a
        worksheet showing tier/score/countries collects agreement, not
        judgement."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "feed.json").write_text(json.dumps({"posts": [
                self._post(1, tier="critical", score=9, countries=["taiwan"])]}), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "FEED_FILE", tmp / "feed.json"), \
                 unittest.mock.patch.object(self.evaluator, "WORKSHEET_FILE", tmp / "ws.json"):
                sheet = self.evaluator.worksheet(cover_all=True)
        item = sheet["items"][0]
        for leak in ("tier", "score", "countries", "prediction", "stratum"):
            self.assertNotIn(leak, item)
        self.assertEqual(item["text"], "post 1")
        self.assertEqual(sheet["label_instructions"], self.evaluator.LABEL_RUBRIC)

    def test_the_sample_and_the_worksheet_state_the_same_rubric(self):
        """Two copies of the standard is two standards; the sample's labels and
        the census labels are pooled into one corpus metric."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            stamp = datetime.now(timezone.utc).isoformat()
            feed_data = {**fresh_snapshot(stamp), "last_successful_fetch_at": stamp,
                         "posts": [self._post(1, created_at=stamp)]}
            (tmp / "feed.json").write_text(json.dumps(feed_data), encoding="utf-8")
            with unittest.mock.patch.multiple(self.evaluator, FEED_FILE=tmp / "feed.json",
                                            CORPUS_FILE=tmp / "corpus.json", SAMPLE_FILE=tmp / "sample.json"):
                sample = self.evaluator.generate(period="2026-08", force=True, sample_size=1)
        self.assertEqual(sample["label_instructions"], self.evaluator.LABEL_RUBRIC)

    def test_applying_labels_does_not_blank_the_unanswered_questions(self):
        """The census answers one question over 430 posts. Copying its nulls
        over the sample would destroy show/pin labels that cost real effort."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "ws.json").write_text(json.dumps({"scope": "all posts", "items": [
                {"post_key": "darkwebinformer:1", "handle": "DarkWebInformer", "text": "post 1",
                 "labels": {"should_show": None, "should_pin": None,
                            "should_taiwan_alert": True, "notes": ""}}]}), encoding="utf-8")
            (tmp / "sample.json").write_text(json.dumps({"period": "2026-08", "items": [
                {"post_key": "darkwebinformer:1", "handle": "DarkWebInformer", "text": "post 1",
                 "human": {"should_show": True, "should_pin": False,
                           "should_taiwan_alert": None}}]}), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "WORKSHEET_FILE", tmp / "ws.json"), \
                 unittest.mock.patch.object(self.evaluator, "SAMPLE_FILE", tmp / "sample.json"), \
                 unittest.mock.patch.object(self.evaluator, "CORPUS_FILE", tmp / "corpus.json"):
                self.evaluator.apply_labels("test")
                sample = json.loads((tmp / "sample.json").read_text(encoding="utf-8"))
                corpus = json.loads((tmp / "corpus.json").read_text(encoding="utf-8"))
        human = sample["items"][0]["human"]
        self.assertEqual((human["should_show"], human["should_pin"]), (True, False))
        self.assertTrue(human["should_taiwan_alert"])
        # apply_labels copies what the worksheet answered and nothing else; the
        # sample's own show/pin reach the corpus through merge_corpus at --score.
        self.assertTrue(corpus["items"][0]["human"]["should_taiwan_alert"])
        self.assertNotIn("should_show", corpus["items"][0]["human"])

    def test_a_pass_that_missed_the_sample_does_not_sign_it(self):
        """The sample file is the only record of what the reader saw that month,
        and labeled_by is who answered those 30 posts. Extending the census over
        the 87 posts that arrived after it was taken reached none of them and
        still renamed the labeller, so the stamp is now conditional on having
        actually read something in there."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "ws.json").write_text(json.dumps({"scope": "all posts", "items": [
                {"post_key": "ransomlook:new", "handle": "ransomlook", "text": "Acme By qilin",
                 "labels": {"should_show": True, "should_pin": None,
                            "should_taiwan_alert": False, "notes": ""}}]}), encoding="utf-8")
            (tmp / "sample.json").write_text(json.dumps({
                "period": "2026-08", "labeled_by": "whoever read these thirty",
                "items": [{"post_key": "darkwebinformer:1", "handle": "DarkWebInformer",
                           "text": "post 1", "human": {"should_show": True}}]}), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "WORKSHEET_FILE", tmp / "ws.json"), \
                 unittest.mock.patch.object(self.evaluator, "SAMPLE_FILE", tmp / "sample.json"), \
                 unittest.mock.patch.object(self.evaluator, "CORPUS_FILE", tmp / "corpus.json"):
                self.evaluator.apply_labels("a pass over posts the sample never held")
                sample = json.loads((tmp / "sample.json").read_text(encoding="utf-8"))
                corpus = json.loads((tmp / "corpus.json").read_text(encoding="utf-8"))
        self.assertEqual(sample["labeled_by"], "whoever read these thirty")
        # The corpus is where a pass that missed the sample belongs, and it does
        # land there -- this is about which file gets to claim the credit.
        self.assertEqual(corpus["items"][0]["labelled_by"],
                         "a pass over posts the sample never held")

    def test_merging_the_sample_does_not_blank_the_census_answer(self):
        """merge_corpus assigned the sample's human dict wholesale, so scoring
        right after a census wiped should_taiwan_alert off exactly the 30 posts
        the sample also covered -- the metric erasing itself on write."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "corpus.json").write_text(json.dumps({"schema_version": 1, "items": [
                {"post_key": "darkwebinformer:1", "handle": "DarkWebInformer", "text": "post 1",
                 "human": {"should_taiwan_alert": True}}]}), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "CORPUS_FILE", tmp / "corpus.json"):
                corpus = self.evaluator.merge_corpus({"period": "2026-08", "items": [
                    {"post_key": "darkwebinformer:1", "handle": "DarkWebInformer",
                     "text": "post 1", "human": {"should_show": True, "should_pin": False,
                                                 "should_taiwan_alert": None}}]})
        self.assertTrue(corpus["items"][0]["human"]["should_taiwan_alert"])
        self.assertTrue(corpus["items"][0]["human"]["should_show"])

    def test_the_taiwan_alert_metric_is_no_longer_null(self):
        """A guard on the shipped ground truth: the census is what turns recall
        for a rare class from an estimate into a count, and a redraw that
        silently loses it would put the metric back to null without failing
        anything else."""
        corpus = json.loads((pathlib.Path(__file__).resolve().parent.parent
                             / "data" / "evaluation-corpus.json").read_text(encoding="utf-8"))
        answered = [r for r in corpus["items"]
                    if isinstance(r.get("human", {}).get("should_taiwan_alert"), bool)]
        positives = [r for r in answered if r["human"]["should_taiwan_alert"]]
        self.assertGreater(len(answered), 400, "the Taiwan question is no longer a census")
        self.assertTrue(positives, "no labelled Taiwan alert left; precision/recall go null")

    def test_the_sample_block_is_graded_against_todays_rules(self):
        """Both scopes must be recomputed, not read from the file.

        The sample carries a prediction frozen at draw time, and scoring against
        it made the sample block permanently reflect the rules of whatever month
        it was drawn in -- a fix that removed every pin disagreement in the
        corpus left the sample block reporting the old precision.
        """
        sample = {"period": "2026-08", "items": [{
            "post_key": "monthreat:1", "handle": "MonThreat", "stratum": "critical",
            "text": "A critical vulnerability is being actively exploited, update now",
            # what the reader saw the month this was drawn, and deliberately wrong now
            "prediction": {"show": True, "pin": False, "taiwan_alert": False},
            "human": {"should_show": True, "should_pin": True, "should_taiwan_alert": False}}]}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "sample.json").write_text(json.dumps(sample), encoding="utf-8")
            (tmp / "corpus.json").write_text(json.dumps({"schema_version": 1, "items": []}),
                                             encoding="utf-8")
            with unittest.mock.patch.multiple(
                    self.evaluator, SAMPLE_FILE=tmp / "sample.json",
                    CORPUS_FILE=tmp / "corpus.json", RESULT_FILE=tmp / "results.json"):
                results = self.evaluator.score()
        self.assertEqual(results["tasks"]["priority"]["precision"], 1.0,
                         "the sample block is still reading the frozen prediction")
        self.assertEqual(results["tasks"]["priority"]["fn"], 0)

    def test_the_corpus_is_used_as_a_regression_gate(self):
        """The point of paying for 556 labels is that the next rule change is
        graded against them before it ships, not a month afterwards.

        Asserted as "no worse than the shipped numbers" rather than "equal to
        1.0": a future change may legitimately trade a little pin precision for
        recall, and this test should force that trade to be deliberate. It runs
        predict_now, so it grades the rules as they stand in this working tree,
        not the tiers stored in data/feed.json by the last scheduled fetch.
        """
        scored = self.evaluator.score_corpus()
        # Both scopes are gated. Only flooring the full corpus would let a change
        # that hurts the active sources hide behind 155 retired posts, and only
        # flooring the active scope would stop watching the posts a reader can
        # still see for the next four months.
        # Both visibility floors fell hard in 2026-08 -- full precision 0.973 ->
        # 0.857, active precision 1.0 -> 0.921, active recall 0.967 -> 0.933 --
        # and no rule changed. What changed is that every one of the 430 feed
        # posts got a should_show label instead of only the ones a sample or an
        # earlier worksheet had happened to draw. The old floors were measured
        # over 60 labels, only 37 of which were posts still in the feed; these
        # are measured over 453.
        # A floor that moves down is only allowed to move for a reason, and the
        # reason here is that the previous one was flattering: the labelled set
        # was biased toward posts the rules already showed, so the 50 shown posts
        # a reader would call noise and the 16 hidden posts that are real intel
        # were both outside the denominator. Nothing got worse; it got counted.
        #
        # Precision is now the weaker half, which reverses the standing story
        # that this feed's problem was burying intel. Do not "fix" it by raising
        # the score threshold: all 99 hidden posts score exactly 0, so the tier
        # boundary has no resolution left to trade, and 31 of the 50 false
        # positives are retired handles that will age out on their own.
        #
        # The recall floors then moved up, which is the direction a floor is
        # supposed to move. SOURCE_ALERT and two words of signal vocabulary took
        # the feed's false negatives from 16 to 8 and cost nothing measurable:
        # full recall 0.9495 -> 0.9748 with precision *up* from 0.8575 to 0.8607,
        # active recall 0.9328 -> 0.9664 with precision up from 0.9212 to 0.9237.
        # Precision rose because the 8 posts recovered are all posts the census
        # says should be shown, so they land in tp with no new fp beside them.
        # Floored at the measured values, not a round number below them: the
        # eight remaining false negatives are all vendor-report headlines and
        # thread replies with no security vocabulary at all, so the next honest
        # gain there will not come from another word.
        #
        # The critical floor in score_post() then moved none of these six numbers,
        # which is recorded here rather than nowhere: it was a coherence fix, and
        # a coherence fix that moved a metric would have meant it was really a
        # threshold change wearing a coherence fix's clothes.
        #
        # "the next honest gain there will not come from another word" was wrong,
        # and the active recall floor moves 0.96 -> 0.97 because of it: adding
        # "campaigns?" at weight 1 took full recall to 0.9779 and active recall to
        # 0.9706 with precision up in both scopes. What the prediction got right is
        # that the word did not come from the false-negative list -- the list asks
        # for threat-actor names, which SIGNAL_RULES records as measured and
        # rejected. Seven remain, and one of them is now unreachable on purpose.
        #
        # Both precision floors then moved up for the first time, 0.86 -> 0.87 and
        # 0.92 -> 0.93, from two shapes added to MARKETING_RX rather than any
        # change to the score threshold: a listicle count and a product noun as
        # the subject of a present-tense verb. Full precision 0.8611 -> 0.8708,
        # active 0.9240 -> 0.9390, recall identical in both scopes because all
        # five posts they match are posts the census says to hide. The claim above
        # that the tier boundary "has no resolution left to trade" still holds --
        # this gain came from the marketing gate, which is the other end of the
        # same pipeline and the only end with room left in it.
        #
        # Both precision floors move again, 0.87 -> 0.89 and 0.93 -> 0.95, from the
        # commentary reason in scoring_gate(): first-person prose that names nothing
        # and carries no incident phrase. Full precision 0.8708 -> 0.8908, active
        # 0.9390 -> 0.9506, recall identical in both scopes again. Read the active
        # floor as the real one here -- 5 of the 8 posts it recovers are
        # @vxunderground, retired, so the live gain is 3 posts on @GossiTheDog,
        # who is also the source carrying 3 of the 7 remaining false negatives.
        #
        # The full recall floor moves 0.97 -> 0.98 from one of those three: "cease
        # and desist" at weight 1 in SIGNAL_RULES takes full recall 0.9779 ->
        # 0.9811 and active 0.9706 -> 0.9748, precision up a hair in both scopes,
        # and the only post it newly shows in 899 rows is the one post the census
        # wanted shown. The active recall floor stays at 0.97 because 0.9748 does
        # not reach 0.98; six false negatives remain. This one was declined twice
        # before, because every candidate that generalised it -- the names of the
        # platforms this feed reads through, the names of the mirrors alone --
        # bought this post by showing posts that merely mention a mirror, and
        # SIGNAL_RULES records those measurements. What shipped is narrower than
        # the post and wider than its name: the legal demand, not the target.
        #
        # Nothing moves for the citation reader (CITATION_RX, and strip_html no
        # longer splitting a Mastodon link across three <span>s), and that is the
        # honest entry: full precision 0.8908 -> 0.8937 and active 0.9506 ->
        # 0.9547, recall identical in both scopes, so both precision floors stay
        # where they are because neither number reaches the next hundredth. The
        # floors are the guarantee, not the score, and rounding a 0.29-point gain
        # up to a new one would make the next real regression invisible.
        #
        # They do not move for the census extension either, and that one is worth
        # refusing out loud: labelling the 87 posts that arrived after the census
        # took full precision to 0.9142 and active to 0.9663 while leaving every
        # false positive and false negative exactly where it was, because 80 of
        # the 87 were leak-site victim rows the census had already answered the
        # same way 81 times. Floors set on that number would be met by labelling
        # more easy posts, which is the one way of passing this test that improves
        # nothing. See score_corpus() in scripts/evaluate_sample.py.
        #
        # Both priority floors move down, and no rule changed. The 2026-09 sample
        # (#62) was the first human answer to "does an unverified claim of scale
        # deserve a pin": the maintainer pinned none of the five posts the rules
        # pinned on record counts alone (1.6M SSN records, 105K pension records,
        # TeamPCP's 73GB, Ele.me 400M, ZoomInfo 185M) and pinned one post the
        # rules did not. Full precision 1.0 -> 0.6875 (fp 0 -> 5), recall
        # 1.0 -> 0.9167 (the one fn); active precision 1.0 -> 0.6667, recall 1.0.
        # The 1.0 floors were measured over 55 priority labels that never put
        # that question; they were flattering in the same way the 2026-08
        # visibility floors were. Floored at the measured values, truncated to the
        # hundredth, so any rule change that pins one more unverified claim still
        # fails here. The way back up is the rule the labels ask for -- evidence
        # status in the CRITICAL condition, not another record-count threshold --
        # and that change should raise these floors when it ships.
        #
        # It shipped in 2026-09-24.0: is_critical() now vetoes an unverified claim,
        # and the maintainer made the policy explicit in the should_pin rubric. Ten
        # older corpus labels pinned exactly such claims (eight MonThreat, two
        # DarkWebInformer headlines) under a rubric that never asked; they are
        # relabelled should_pin=false with the old answer kept in
        # superseded_labels. Full precision 0.6875 -> 1.0, recall 0.9167 -> 0.5;
        # active precision 0.6667 -> 1.0, recall 1.0 -> 1.0. The full recall is
        # one hit and one miss, the miss being Moondancer's affiliate recruitment
        # on a retired source, and the rule is not bent toward it. Two positive
        # labels is a thin floor: the next samples should add pins that are not
        # claims -- exploited-in-the-wild advisories, disclosures by the victim.
        # The full-corpus priority recall floor returns to 1.0 (RULES_VERSION
        # 2026-09-25.0). Its one false negative was the Moondancer affiliate
        # launch, and the maintainer then pinned the second report of it too
        # (2026-09-25), which would have made two. The affiliate-recruitment
        # phrase in CRITICAL_RULES now pins both: full 3/3, active 2/2, nothing
        # else in the corpus or the live feed matches it. Three positives is a
        # thin floor; the monthly labels are what thicken it.
        floors = {
            "": {"priority": (1.0, 1.0), "visibility": (0.89, 0.98), "taiwan_alert": (1.0, 1.0)},
            "active_sources": {"priority": (1.0, 1.0), "visibility": (0.95, 0.97),
                               "taiwan_alert": (1.0, 1.0)},
        }
        for scope, tasks in floors.items():
            block = scored[scope] if scope else scored
            for task, (min_p, min_r) in tasks.items():
                with self.subTest(scope=scope or "full corpus", task=task):
                    got = block[task]
                    self.assertGreaterEqual(got["precision"], min_p, f"precision regressed: {got}")
                    self.assertGreaterEqual(got["recall"], min_r, f"recall regressed: {got}")

    def test_the_corpus_is_scored_again_over_active_sources_only(self):
        """A third of the labelled corpus can never be fetched again.

        155 of the 556 posts come from four of the six handles in RETIRED_HANDLES
        (the other two retired before they were ever labelled), and the census
        sharpened what the split is worth: those four carry 26 of the 37
        visibility false positives and none of the 6 remaining false negatives.
        The junk on the site is disproportionately
        posted by sources that cannot post again; the intel this feed still
        buries is entirely the live roster's. Both scopes are
        reported, because a retired source's posts are still on the site and
        still wrong there; what the split prevents is tuning a threshold to move
        a number that only a dead source produces.
        """
        retired = sorted(feed.RETIRED_HANDLES)[0]
        wrong = {"post_key": f"{retired.lower()}:1", "handle": retired,
                 # scores 0 and hides, and the label says it should have shown
                 "text": "Anno 1503 had the best soundtrack of any strategy game",
                 "human": {"should_show": True}}
        right = {"post_key": "darkwebinformer:1", "handle": "DarkWebInformer",
                 "text": "Customer database leaked after a breach of ACME Corp",
                 "human": {"should_show": True}}
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "corpus.json"
            path.write_text(json.dumps({"items": [wrong, right]}), encoding="utf-8")
            with unittest.mock.patch.object(self.evaluator, "CORPUS_FILE", path):
                scored = self.evaluator.score_corpus()
        active = scored["active_sources"]
        self.assertEqual(scored["corpus_size"], 2)
        self.assertEqual(active["corpus_size"], 1)
        self.assertEqual(active["retired_excluded"], 1)
        self.assertIn(retired, active["retired_handles"])
        # The retired post is the only disagreement, so the split has to move the
        # metric. Asserting only that the sizes differ would pass while both
        # scopes reported the same recall, which is the whole point of the split.
        self.assertEqual(scored["visibility"]["fn"], 1)
        self.assertEqual(active["visibility"]["fn"], 0)
        self.assertEqual(active["visibility"]["recall"], 1.0)


class ClassificationCoverageTests(unittest.TestCase):
    """Every string here is a real post text taken from data/feed.json while
    45% of the corpus was coming out tagged "other" -- and 131 of those 195
    posts were scoring 0, which on this site means hidden from the reader.
    The tag metric was the visible symptom; the buried intel was the bug.

    The rate then went the other way once classify() stopped reading URLs:
    83 of 430 posts were "other"-only, and 99 are now. Sixteen of the seventeen
    posts that lost their last tag had been tagged by the string
    "darkwebinformer.com" inside their own link, and fifteen of those sixteen
    are posts the labelling census says should be hidden anyway. A coverage
    rate that rises because a lie stopped counting is the rate improving. See
    TagAndScoreAgreementTests for the mechanism and the one HIGH post the fix
    exposed as genuinely untagged.
    """

    def tags(self, text, handle=""):
        return feed.classify(text, handle)

    def tier(self, text, handle=""):
        return feed.tier_for_score(feed.score_post(text, handle),
                                   feed.is_critical_incident(text))

    # -- structural: the source is the topic ---------------------------------

    def test_the_two_leak_trackers_agree_on_the_same_victim_event(self):
        """ransomware.live and ransomlook.io publish the same leak-site
        postings in different words. One was 40/40 HIGH, the other 36/40
        hidden as noise."""
        prose = "Qilin has just published a new victim : Alter Consultores Legales"
        terse = "Alter Consultores Legales By qilin"
        self.assertEqual(self.tier(prose, "ransomwarelive"),
                         self.tier(terse, "ransomlook"))
        self.assertNotEqual(self.tier(terse, "ransomlook"), "noise")
        for handle, text in (("ransomwarelive", prose), ("ransomlook", terse)):
            with self.subTest(handle=handle):
                self.assertIn("ransomware", self.tags(text, handle))

    def test_source_topics_do_not_leak_to_other_handles(self):
        """The floor and the implied topics are properties of two specific
        machine-generated feeds, not of the words in them."""
        terse = "Alter Consultores Legales By qilin"
        self.assertEqual(self.tags(terse, "GossiTheDog"), ["other"])
        self.assertEqual(feed.score_post(terse, "GossiTheDog"), 0)
        self.assertEqual(feed.score_post(terse), 0)

    def test_source_topics_are_unioned_with_what_the_text_says(self):
        text = "Acme Corp By akira, exploiting CVE-2026-1234"
        tags = self.tags(text, "ransomlook")
        self.assertIn("ransomware", tags)
        self.assertIn("vuln", tags)
        # TAG_RULES order, so the leading tag (which colours the card) does
        # not depend on whether a tag came from the text or the source
        self.assertEqual(tags, [t for t in feed.TAG_ORDER if t in set(tags)])

    def test_the_floor_never_lowers_a_score(self):
        text = "Qilin published a new victim, 300 GB of customer records for sale"
        self.assertGreaterEqual(feed.score_post(text, "ransomlook"),
                                feed.score_post(text))

    # -- vocabulary the rules simply did not have ---------------------------

    def test_twcert_advisories_name_a_flaw_class_not_the_word_vulnerability(self):
        """TWCERT/CC writes every advisory this way. None of them matched
        `vulnerab|exploit|漏洞`, so all 20 were untagged and 14 were noise --
        on a dashboard whose whole point is Taiwanese threat intel."""
        for text in [
            "綠色運算｜NUMail - OS Command Injection",
            "鎧應科技｜CAYIN CMS-WS/CMS-SE - Missing Authentication",
            "Hepta Platforms｜Heptabase - Stored Cross-Site Scripting",
            "美麗島安全科技｜4MOSAn 管理中心 - Arbitrary File Read",
            "威茗國際｜旅行社管理系統 - SQL Injection",
            "英華達｜全家寶 Cloud - Insecure Direct Object Reference",
            "技嘉科技｜Gigabyte Control Center - Improper Access Control",
        ]:
            with self.subTest(text=text):
                self.assertIn("vuln", self.tags(text, "twcertcc"))
                self.assertNotEqual(self.tier(text, "twcertcc"), "noise")

    def test_named_flaw_classes_rank_alike(self):
        """A missing-authentication advisory is not more urgent than a SQL
        injection advisory; listing one class in two weight tiers made it so."""
        scores = {c: feed.score_post(f"Vendor｜Product - {c}") for c in
                  ("SQL Injection", "Missing Authentication", "Arbitrary File Upload",
                   "Stored Cross-Site Scripting", "Improper Access Control")}
        self.assertEqual(len(set(scores.values())), 1, scores)

    def test_data_offered_on_a_forum_is_a_breach_not_chatter(self):
        """DarkWebInformer's entire headline style. "Shared on a Forum" and
        "Offered" are how a data sale is worded when nobody writes "leak"."""
        for text in [
            "Roomer Travel Account Data on More Than 200,000 Users Shared on a Forum",
            "77 Diamonds Customer File Offered With Home Addresses and Appointment Budgets",
            "MyNewTerm Applicant Data on 142,653 Users Offered as a One Time Sale",
            "A French GDPR Compliance Provider's Client Records Shared on a Forum",
            "Docurba User Tables Shared, Exposing French Planning Officials and Admin Flags",
            "JCE Records on 7.1 Million Dominicans Advertised With 5.76 Million ID Photographs",
            "Agence Vauban Client Accounts and Property Files Shared Free on a Forum",
            "YouFid Loyalty Profiles on 1.9 Million French Customers Offered for 1,000 Euros",
        ]:
            with self.subTest(text=text):
                self.assertIn("breach", self.tags(text, "DarkWebInformer"))
                self.assertNotEqual(self.tier(text, "DarkWebInformer"), "noise")

    def test_a_price_makes_it_a_market_listing(self):
        text = "Loyalty profiles on 1.9 million customers offered for 1,000 Euros"
        self.assertIn("market", self.tags(text))
        self.assertNotIn("market", self.tags("Support is available for 30 days"))

    def test_stole_as_well_as_stolen(self):
        text = "TeamPCP lists Alation on their portal, saying they've stole 73gb of data."
        self.assertIn("breach", self.tags(text, "GossiTheDog"))

    def test_law_enforcement_action_is_its_own_category(self):
        """Arrests, takedowns and sanctions were a category the tag set did
        not have, so they came out as "other" with a score of 0."""
        for text in [
            "Risky Bulletin: Two TeamPCP members arrested in Australia",
            "US charges 17 members of the Mabna Institute, an Iranian cyber contractor",
            "New season of #OperationEndgame just dropped. 106 servers and domains taken down",
            "Stark Industries Solutions is under financial sanctions in France and Belgium",
        ]:
            with self.subTest(text=text):
                self.assertIn("lawenforcement", self.tags(text, "campuscodi"))
                self.assertNotEqual(self.tier(text, "campuscodi"), "noise")

    def test_research_shorthand_carries_the_headline(self):
        cases = {
            "Balonx Sistema: The Face Behind the PhaaS Affecting Mexican Banking": "phishing",
            "XMRig Covert Ops: The Cryptomining Campaign That Abuses Trusted Access": "crypto",
            "HOLLOWGRAPH: Turning Microsoft 365 Calendars into Covert "
            "Command-and-Control Channels": "malware",
            "Connecting Scattered Spider: A Cybercrime Collective Through Shared TTPs": "apt",
            "JadeProx: Tracing a China-nexus Operation Through an OPSEC Mistake": "apt",
            "ToxC2 Sells a Cross Platform Agent That Runs Its Command Channel Over Tox": "malware",
        }
        for text, tag in cases.items():
            with self.subTest(text=text[:40]):
                self.assertIn(tag, self.tags(text, "GroupIB_TI"))
                self.assertNotEqual(self.tier(text, "GroupIB_TI"), "noise")

    # -- the half of "other" that is supposed to stay there -----------------

    def test_off_topic_chatter_stays_untagged_and_hidden(self):
        """The point is not to drive other_tag to zero. These are real posts
        from the same corpus, and tagging them to move a number would make
        the metric a lie and the site worse. This test is the reason the rate
        should be read as "about a fifth", not "still 19% broken"."""
        for text in [
            "kevin discovers how mastodon DMs work",
            "It's taken me 13 years but I finally finished GTA 5. My original save from 2013",
            "One of the first games i played on my own PC was Anno 1503. Just put on a "
            "playlist of the ingame soundtracks on YouTube during work.",
            "We need a mastodon bot that toots the 'we're just normal men' clip once a day",
            "Can't wait to get my cheque from China!",
            "The one and only time somebody asked me for a selfie",
            "I regret to inform you Elon Musk has made a 6 minute AI video of himself",
            "Somehow Twitter returned",
            "My mastodon server is a UK sausage fest. We need more women and furries.",
        ]:
            with self.subTest(text=text[:40]):
                self.assertEqual(self.tags(text, "GossiTheDog"), ["other"])
                self.assertEqual(self.tier(text, "GossiTheDog"), "noise")

    def test_vendor_marketing_is_still_not_intel(self):
        for text in [
            "One Adversary, Two Outcomes: The 0.027% Proof",
            "8 Questions to Ask Before Choosing an Incident Response Retainer",
            "Building Scalable Bridges Between Systems Using The Latest Release of "
            "Our Ciaops Library",
        ]:
            with self.subTest(text=text[:40]):
                self.assertEqual(self.tier(text, "GroupIB_TI"), "noise")

    def test_an_outage_is_not_a_data_leak(self):
        """The looser "<data noun> ... shared/offered" pattern must not fire
        on ordinary prose that happens to contain both halves."""
        text = ("Two days ago there was an outage of Alation Cloud Service "
                "listed on their status page.")
        self.assertNotIn("breach", self.tags(text, "GossiTheDog"))

    def test_ai_video_is_not_ai_security(self):
        self.assertNotIn("ai", self.tags("Musk made a 6 minute AI video of himself"))

    def test_https_does_not_look_like_ttps(self):
        self.assertNotIn("apt", self.tags("Some background reading: https://example.org/x"))


class DashboardLabelTests(unittest.TestCase):
    """The fetcher decides what the dashboard has to name.

    Both halves of this repo have drifted apart before -- the scoring rules
    did, and the degradation threshold nearly did. Here the failure would be
    quiet: Python starts emitting a new drop reason or watches a new country,
    and metrics.html prints the raw key (`stale_pinned`, `hongkong`) at a
    reader. Nothing crashes, so nobody notices.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]

    @classmethod
    def setUpClass(cls):
        cls.js = (cls.ROOT / "assets" / "metrics.js").read_text(encoding="utf-8")
        cls.py = (cls.ROOT / "scripts" / "fetch_feed.py").read_text(encoding="utf-8")
        cls.app = (cls.ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        cls.label = (cls.ROOT / "assets" / "label.js").read_text(encoding="utf-8")

    @staticmethod
    def js_object_keys(source, opener):
        """Keys of every `opener` object literal in the file, one set each.

        Depth-aware, because TAGS maps each tag to a nested `{color, chip}`:
        stopping at the first `}` reported the *inner* object's keys, and a
        test asserting `"ransomware" in {"color", "chip"}` fails for reasons
        that have nothing to do with the tag set.
        """
        found = []
        for part in source.split(opener)[1:]:
            depth, keys, buf = 1, set(), []
            for char in part:
                if char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        break
                if depth == 1:
                    buf.append(char)
            for key in re.findall(r"(\w+)\s*:", "".join(buf)):
                keys.add(key)
            found.append(keys)
        return found

    def drop_reasons(self):
        junk = self.py.split("def junk_reason")[1].split("\ndef ")[0]
        reasons = set(re.findall(r'return "(\w+)"', junk))
        reasons |= set(re.findall(r'dropped\["(\w+)"\]', self.py))
        # If this ever comes back empty the test would pass by vacuously
        # checking nothing, which is worse than failing.
        self.assertGreaterEqual(len(reasons), 8, reasons)
        return reasons

    def test_every_drop_reason_has_a_label_in_both_languages(self):
        maps = self.js_object_keys(self.js, "reasons: {")
        self.assertEqual(len(maps), 2, "expected a zh and an en reasons map")
        for reason in sorted(self.drop_reasons()):
            for index, keys in enumerate(maps):
                with self.subTest(reason=reason, map=index):
                    self.assertIn(reason, keys)

    def test_every_sampling_stratum_has_a_label_in_the_workbench(self):
        """Adding taiwan_alert to STRATA silently made label.html print the raw
        key as the stratum of every Taiwan post -- the same quiet drift as a
        drop reason, on the page whose whole job is human labelling."""
        sys.path.insert(0, str(self.ROOT / "scripts"))
        import evaluate_sample
        maps = self.js_object_keys(self.label, "strata: {")
        self.assertEqual(len(maps), 2, "expected a zh and an en strata map")
        for name, _predicate in evaluate_sample.STRATA:
            for index, keys in enumerate(maps):
                with self.subTest(stratum=name, map=index):
                    self.assertIn(name, keys)

    def test_the_workbench_does_not_prime_the_labeller(self):
        """The prediction and the tier used to sit beside the buttons before the
        question was answered, so the workbench collected agreement. The blind
        CLI worksheet exists for the same reason; both paths must agree."""
        meta = self.label.split("const meta =")[1].split(";")[0]
        self.assertIn("answered(item.post_key)", meta,
                      "the card header no longer gates the tier on being answered")
        self.assertIn("created_at", meta, "the unanswered header should show the date")
        pred = self.label.split('class="label-pred"')[1].split("</span>")[0]
        self.assertIn('answered(item.post_key)', pred,
                      "the prediction is rendered before the question is answered")

    def test_every_watched_country_has_a_name_and_a_flag(self):
        names = self.js_object_keys(self.js, "countryNames: {")
        flags = self.js_object_keys(self.js, "const FLAGS = {")
        self.assertEqual(len(names), 2, "expected a zh and an en countryNames map")
        self.assertEqual(len(flags), 1)
        for country in feed.COUNTRY_RULES:
            for keys in names + flags:
                with self.subTest(country=country):
                    self.assertIn(country, keys)

    def test_every_topic_tag_is_nameable_and_filterable_on_the_site(self):
        """A tag Python emits but app.js does not know is not a crash: the
        filter bar iterates its own TAGS map, so the chip simply never
        appears, and a card that carries the tag prints the raw key in the
        "other" colour. Adding `lawenforcement` needed three edits in two
        files, which is exactly the kind of thing that gets done twice."""
        names = self.js_object_keys(self.app, "tagNames: {")
        colours = self.js_object_keys(self.app, "const TAGS = {")
        self.assertEqual(len(names), 2, "expected a zh and an en tagNames map")
        self.assertEqual(len(colours), 1)
        self.assertGreaterEqual(len(feed.TAG_RULES), 16, "tag set looks truncated")
        for tag in [name for name, _ in feed.TAG_RULES] + ["other"]:
            for keys in names + colours:
                with self.subTest(tag=tag):
                    self.assertIn(tag, keys)

    def account_meta(self):
        """ACCOUNT_META parsed out of app.js, one dict per handle.

        Parsed rather than executed: app.js touches `document` at the top level,
        so it cannot be imported, and running node from the test suite would make
        a Python test depend on a toolchain this repo otherwise does not need.
        """
        block = self.app.split("const ACCOUNT_META = {", 1)[1].split("\n};", 1)[0]
        parts = re.split(r"\n  (\w+): \{", "\n" + block)
        meta = {}
        for handle, body in zip(parts[1::2], parts[2::2]):
            name = re.search(r'name:\s*"([^"]*)"', body)
            profile = re.search(r'profile:\s*"([^"]*)"', body)
            category = re.search(r'category:\s*"(\w+)"', body)
            meta[handle] = {
                "name": name.group(1) if name else None,
                "profile": profile.group(1) if profile else None,
                "category": category.group(1) if category else None,
                "retired": bool(re.search(r"retired:\s*true", body)),
                "langs": set(re.findall(r"\b(zh|en):\s*\"", body)),
            }
        # A formatting change that defeats the regex would otherwise turn every
        # assertion below into a loop over nothing.
        self.assertEqual(len(meta), len(feed.ALL_ACCOUNTS),
                         f"parsed {sorted(meta)} out of app.js")
        return meta

    def test_every_roster_source_is_nameable_on_the_site(self):
        """A source in the fetcher's roster and not in ACCOUNT_META used to be
        invisible twice over: absent from the source list, which iterated the JS
        literal, and dropped by every category filter, which read its category
        from the same place. Neither is a crash, so neither would be noticed."""
        meta = self.account_meta()
        self.assertEqual(set(meta), {a["handle"] for a in feed.ALL_ACCOUNTS})
        for handle, entry in sorted(meta.items()):
            with self.subTest(handle=handle):
                self.assertTrue(entry["name"], "a source needs a display name")
                self.assertEqual(entry["langs"], {"zh", "en"},
                                 "a source needs a description in both languages")

    def test_the_site_keeps_no_second_answer_to_a_roster_question(self):
        """Which category a source is in, whether it is still ingested, and where
        to check it by hand are the fetcher's answers. app.js keeps a copy for the
        offline SEED render, so the copy has to agree -- @DailyDarkWeb's
        `retired: true` was missing here for a week and only looked right because
        the retired check unioned both copies."""
        roster = {a["handle"]: a for a in feed.ALL_ACCOUNTS}
        for handle, entry in sorted(self.account_meta().items()):
            with self.subTest(handle=handle):
                self.assertEqual(entry["category"], roster[handle]["category"])
                self.assertEqual(entry["profile"], roster[handle]["profile"])
                self.assertEqual(entry["retired"], handle in feed.RETIRED_HANDLES)

    def test_the_roster_facts_are_published_for_the_browser_to_read(self):
        payload = feed.roster_payload()
        handles = {a["handle"] for a in feed.ALL_ACCOUNTS}
        self.assertEqual(set(payload["categories"]), handles)
        self.assertEqual(set(payload["profiles"]), handles)
        self.assertEqual(payload["retired"], sorted(feed.RETIRED_HANDLES))
        # Published every run and read by nobody is this project's other standing
        # failure mode, so assert the page actually reads all three.
        #
        # Anchored to each field's own assignment rather than to the mere presence
        # of the string: `known` mentions data.categories too, so deleting the
        # read that actually decides the category left a substring check passing.
        resolver = self.app.split("function accountMeta(", 1)[1].split("\n}", 1)[0]
        reads = (
            ("categories", r"const category = \(data\.categories \|\| \{\}\)\[handle\]"),
            ("profiles", r"profile: \(data\.profiles \|\| \{\}\)\[handle\]"),
            ("retired", r"retired: Array\.isArray\(data\.retired\)"),
        )
        for field, pattern in reads:
            with self.subTest(field=field):
                self.assertRegex(resolver, pattern,
                                 f"accountMeta() no longer resolves {field} from the feed")

    def test_only_the_resolver_reads_the_literal(self):
        """The point of accountMeta() is that there is one place where the
        fetcher's answer wins over the local copy. Five call sites read the
        literal directly before this, and each was a chance to forget."""
        self.assertEqual(self.app.count("ACCOUNT_META["), 1,
                         "a consumer is indexing ACCOUNT_META instead of calling accountMeta()")

    def test_the_dashboard_lists_the_countries_the_fetcher_scores(self):
        """COUNTRY_KEYS drives the rendering order, so a country present in
        the labels but missing from that list still would not be shown."""
        listed = re.search(r"const COUNTRY_KEYS = \[(.*?)\];", self.js, re.S).group(1)
        listed = set(re.findall(r'"(\w+)"', listed))
        self.assertEqual(listed, set(feed.COUNTRY_RULES))


class SeedFallbackTests(unittest.TestCase):
    """SEED in assets/app.js is a promise, and it was breaking it.

    Every placeholder says the source's posts "will appear here after the first
    scheduled fetch", so a handle in there that the fetcher no longer reads is
    the first paint of a cold visit telling a reader to wait for something that
    is never coming. Three of the seven did that -- @DailyDarkWeb,
    @vxunderground and @MonThreat, all retired -- and two sent the reader to
    x.com for sources that publish on a Mastodon instance. Four active sources
    had no placeholder at all, including both leak-site trackers, which are the
    two that carry the feed.

    It is the third copy of the roster and the only one that was unchecked. It
    also cannot rot loudly: fetch() replaces it within a second of load, so
    nothing a reader does gets near it and no amount of use would have reported
    any of this. Hence a test per field.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]

    @classmethod
    def setUpClass(cls):
        source = (cls.ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        cls.block = source[source.index("const SEED = {"):
                           source.index("/* ===== seed data end ===== */")]
        # Every post literal opens with `{ id: "sN"`, which no comment or string
        # inside the block repeats, so splitting there gives one chunk per post
        # and nothing for the object around them.
        cls.posts = [cls.parse_post(chunk) for chunk in cls.block.split('{ id: "')[1:]]
        assert cls.posts, "no SEED post parsed; every assertion here would pass vacuously"
        meta = source[source.index("const ACCOUNT_META"):source.index("const SEED = {")]
        cls.display_names = dict(re.findall(r'^  (\w+): \{\n\s*name: "([^"]+)"', meta, re.M))

    @staticmethod
    def parse_post(chunk):
        def field(pattern, default=""):
            found = re.search(pattern, chunk)
            return found.group(1) if found else default

        return {
            "id": field(r'^([^"]+)'),
            "handle": field(r'handle: "([^"]*)"'),
            "name": field(r'name: "([^"]*)"'),
            "sample": field(r"sample: (\w+)"),
            "tier": field(r'tier: "([^"]*)"'),
            "score": int(field(r"score: (-?\d+)", "-1")),
            "countries": re.findall(r'"([^"]+)"', field(r"countries: \[([^\]]*)\]")),
            "text": field(r'text: "((?:[^"\\]|\\.)*)"'),
            "url": field(r'url: "([^"]*)"'),
            "tags": re.findall(r'"([^"]+)"', field(r"tags: \[([^\]]*)\]")),
        }

    def test_the_fallback_covers_the_active_roster_exactly(self):
        """Sorted lists, not sets: a duplicated handle is as wrong as a missing
        one, and a source added to the Python roster has to show up here too."""
        # A source on publication hold is not fetched, so its placeholder
        # promised a first fetch that policy rules out (three did until
        # 2026-10-07: DarkWebInformer, ransomwarelive, Gi7w0rm).
        self.assertEqual(sorted(p["handle"] for p in self.posts),
                         sorted(a["handle"] for a in feed.ACCOUNTS
                                if not a.get("publication_hold")))

    def test_no_retired_source_is_promised_a_first_fetch(self):
        """The specific rot this class was written for. Implied by the test
        above only for as long as RosterTests keeps the two lists disjoint."""
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertNotIn(post["handle"], feed.RETIRED_HANDLES)

    def test_each_placeholder_links_to_where_that_source_publishes(self):
        profiles = {a["handle"]: a["profile"] for a in feed.ACCOUNTS}
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertEqual(post["url"], profiles.get(post["handle"]))

    def test_each_placeholder_names_the_source_it_stands_in_for(self):
        """The @handle in the text is what makes it a promise rather than
        filler, so a card whose byline and body disagree is the same lie in
        one post."""
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertIn("@" + post["handle"], post["text"])

    def test_the_display_name_is_the_one_the_account_panel_uses(self):
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertEqual(post["name"], self.display_names.get(post["handle"]))

    def test_the_score_and_tier_are_what_the_fetcher_would_return(self):
        """Moved here from BrowserDecidesNothingTests, which asserted exactly
        this and passed. What it could not see is the reason the class exists:
        it opened with `assertEqual(len(posts), 7)`, so it graded whichever
        seven handles the literal happened to contain. Three of them had been
        retired for months. The count comes from the roster now."""
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                score = feed.score_post(post["text"], post["handle"])
                self.assertEqual(post["score"], score,
                                 f"paste {score} in for {post['id']}")
                self.assertEqual(post["tier"],
                                 feed.tier_for_score(score, feed.is_critical_incident(post["text"])))

    def test_the_tags_are_the_ones_the_fetcher_would_derive(self):
        """Same argument as the score, for the field nothing was checking. Five
        of the seven old placeholders carried chips picked by hand: @campuscodi
        showed one where classify() gives three, and @MonThreat showed "other"
        -- the tag that means the classifier found nothing -- for text the
        classifier tags "darkweb". The chips are the most visible thing on a
        card, and they were the least true part of the demo."""
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertEqual(post["tags"], feed.classify(post["text"]))

    def test_no_placeholder_manufactures_a_country_alert(self):
        """The one field deliberately not pasted from the fetcher:
        classify_countries() returns ["taiwan"] for the twcertcc placeholder,
        because the roster pins that source to a country regardless of what the
        text says. A wrong score is a wrong label on a placeholder; a Taiwan
        counter reading 1 on a cold visit is an alert for a post that does not
        exist. If this ever needs changing, change the panel first."""
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertEqual(post["countries"], [])

    def test_the_fallback_says_it_is_a_sample(self):
        """`source: "sample"` is what raises the banner over these cards, and
        `sample: true` is what keeps them out of live_feed_posts() and out of
        the corpus."""
        self.assertIn('source: "sample"', self.block)
        for post in self.posts:
            with self.subTest(handle=post["handle"]):
                self.assertEqual(post["sample"], "true")


class BrowserDecidesNothingTests(unittest.TestCase):
    """app.js renders the fetcher's decisions and must not make any of its own.

    It used to carry a full second copy of the engine -- SIGNAL_RULES,
    CRITICAL_RULES, MARKETING_RX, postScore, tierForScore and the ten country
    regexes -- wired in as `p.tier || tierForScore(postScore(p))`. Calling that a
    fallback is what let it rot: it held the pre-2026-08-29.3 CRITICAL rules (the
    ones the labelling loop measured at 0.6923 pin precision), promoted any score
    >= 5 to CRITICAL, which the Python tier function has never done at any
    version, and matched Taiwan without the 平台中 guard.

    No test can assert "the browser does not decide" in general, so each one here
    names a specific way the copy could come back.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]

    @classmethod
    def setUpClass(cls):
        cls.source = (cls.ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        # The header comment in app.js names every deleted symbol on purpose, so
        # a test searching the raw file would fail on the tombstone. Block
        # comments go entirely; line comments only when `//` opens the line,
        # because "https://x.com/..." appears in a dozen string literals and
        # cutting at those would delete real code from the end of those lines.
        code = re.sub(r"/\*.*?\*/", "", cls.source, flags=re.S)
        cls.code = re.sub(r"(?m)^\s*//.*$", "", code)
        # A stripper that ate the file would make every assertion below pass.
        assert "function renderFeed" in cls.code, "comment stripping removed real code"
        assert len(cls.code) > 0.6 * len(cls.source), "comment stripping removed too much"

    def function_body(self, name):
        after = self.code.split(f"function {name}(", 1)
        self.assertEqual(len(after), 2, f"{name}() is gone from app.js")
        depth, body = 0, []
        for char in after[1]:
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    break
            body.append(char)
        return "".join(body)

    def test_no_scoring_engine_is_defined_in_the_browser(self):
        for symbol in ("SIGNAL_RULES", "CRITICAL_RULES", "MARKETING_RX",
                       "postScore", "tierForScore", "scoreableText"):
            with self.subTest(symbol=symbol):
                self.assertNotIn(symbol, self.code,
                                 f"{symbol} is back in app.js; policy belongs in fetch_feed.py")

    def test_no_tier_is_derived_from_a_number(self):
        """The exact shape of the drift: `score >= 5 ? "critical" : ...`. Any
        statement mentioning a tier name and comparing a number is either that
        rule again or something close enough to read as it."""
        examined = 0
        for statement in re.split(r"[;\n]", self.code):
            if not re.search(r'"(?:critical|high|normal|noise)"', statement):
                continue
            examined += 1
            with self.subTest(statement=statement.strip()[:90]):
                self.assertIsNone(re.search(r"[<>]=?\s*\d", statement),
                                  "a tier is being computed from a threshold")
        # Without this the test passes by finding nothing to look at, which is
        # exactly what a renamed tier vocabulary would do.
        self.assertGreaterEqual(examined, 5, "found no tier names to check")

    def test_the_tier_helpers_only_read_the_field(self):
        """Asserted as a whole-definition match rather than "contains p.tier",
        because the bug was an *added* `|| something(p)`, which every
        substring check still passes."""
        expected = {
            "isCritical": 'const isCritical = p => p.tier === "critical";',
            "isNoise": 'const isNoise = p => p.tier === "noise";',
            "isPriority": 'const isPriority = p => p.tier === "critical" || p.tier === "high";',
        }
        for name, line in expected.items():
            with self.subTest(helper=name):
                self.assertIn(line, self.code)

    def test_country_matching_only_reads_the_field(self):
        body = self.function_body("matchCountry")
        self.assertIn("p.countries", body)
        self.assertNotIn("/", body, "a country regex is back in the browser")
        self.assertNotIn("state.lang", body, "country matching must not read the translation")

    def test_the_watch_selector_lists_exactly_what_the_fetcher_classifies(self):
        """COUNTRIES is now purely labels, and labels are the kind of thing that
        gets left behind: an entry the fetcher never emits is a dropdown option
        that can never match anything, and a missing entry is a country tagged in
        the data that no reader can select."""
        block = self.source.split("const COUNTRIES = {", 1)[1].split("\n};", 1)[0]
        entries = re.findall(r'(\w+):\s*\{ zh: "[^"]+", en: "[^"]+" \}', block)
        self.assertEqual(set(entries), set(feed.COUNTRY_RULES))
        self.assertNotIn("rx", block, "the country regexes are back in app.js")

    def test_the_report_and_the_csv_quote_the_stored_decision(self):
        """Both of these print a tier at a human. Deriving one means the report
        can name a tier the reader was never shown, which sends the maintainer
        looking for a rule that never fired."""
        for name in ("reportUrl", "exportCsv"):
            body = self.function_body(name)
            with self.subTest(function=name):
                self.assertIn('p.tier || "unrated"', body)
                self.assertIn("scoreOf(p)", body)

    # The bundled placeholder feed used to be scored in the browser, and four of
    # the seven showed as CRITICAL because of the `>= 5` rule. That the pasted
    # values are still the fetcher's answer is asserted in SeedFallbackTests,
    # over a post list taken from the Python roster rather than a hardcoded 7 --
    # two definitions of "what the seed must satisfy" is the defect this repo
    # keeps finding, and a second copy in here would be one.


class ShadowedConstantTests(unittest.TestCase):
    """One rule, one definition -- checked structurally, not per-name.

    `URL_RX` was declared twice in fetch_feed.py, 60 lines apart. Python does
    not complain: the second definition simply won, so scoreable_text(), which
    reads the module global at call time, had been stripping URLs with the
    observable-extraction pattern rather than its own. Nothing failed, and
    nothing would have: measured across the 430-post feed the two patterns
    disagreed on 2 texts and changed 0 scores. That is what makes it worth a
    structural test -- a latent second definition produces no symptom until the
    day the two patterns stop agreeing, and by then the code reads as though the
    first one is in force.

    Asserted over every script rather than over URL_RX, because naming the one
    that already bit us is the assertion that cannot catch the next one.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]

    def module_level_names(self, path):
        """Every name bound once at module level, with how many times."""
        counts = collections.Counter()
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                counts[node.name] += 1
                continue
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name):
                    counts[target.id] += 1
        return counts

    def test_no_script_declares_a_module_level_name_twice(self):
        scripts = sorted((self.ROOT / "scripts").glob("*.py"))
        # An empty glob would make this pass while checking nothing.
        self.assertGreaterEqual(len(scripts), 4, "scripts/ did not resolve")
        for path in scripts:
            with self.subTest(script=path.name):
                counts = self.module_level_names(path)
                # And a parser returning nothing would too.
                self.assertGreater(len(counts), 0, f"{path.name} parsed to nothing")
                self.assertEqual({name: n for name, n in counts.items() if n > 1}, {},
                                 "declared twice; the later definition silently wins")

    def test_no_script_restates_a_retention_bound_as_a_literal(self):
        """The same failure as a shadowed name, spread across two files.

        `validate_data.py` carried its own `> 40` and `> 800` rather than
        importing the fetcher's caps, and the copies outlasted the originals by
        exactly one run: retention was widened, the scheduled fetch backfilled
        correctly, and the validator rejected its own project's data and threw
        the run away. Nothing was mis-typed -- the numbers were simply written
        down twice, and only one copy got edited.

        Compared against the values rather than the names, because a copy is by
        definition not spelled with the name.
        """
        bounds = {feed.MAX_PER_ACCOUNT, feed.MAX_RECENT_PER_ACCOUNT,
                  feed.MAX_TOTAL_POSTS, feed.MAX_SELF_REPLIES_PER_ACCOUNT,
                  feed.RECENT_WINDOW_DAYS, feed.MAX_POST_AGE_DAYS}
        scripts = sorted(p for p in (self.ROOT / "scripts").glob("*.py")
                         if p.name != "fetch_feed.py")
        self.assertGreaterEqual(len(scripts), 3, "scripts/ did not resolve")
        for path in scripts:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Compare):
                    continue
                for operand in [node.left, *node.comparators]:
                    if isinstance(operand, ast.Constant) and operand.value in bounds:
                        self.fail(
                            f"{path.name}:{operand.lineno} compares against "
                            f"{operand.value!r}, a retention bound fetch_feed "
                            f"already defines; import it instead of copying it")

    def test_the_two_url_patterns_are_named_for_the_job_they_do(self):
        # The split is real and not a rename: these two must not be the same
        # object, because collapsing them is how the bug comes back.
        self.assertIsNot(feed.CITATION_RX, feed.IOC_URL_RX)

    def test_the_scoring_reader_keeps_a_citations_path_and_drops_its_host(self):
        # A URL ending in a quote is where the two patterns part company, and a
        # partial consume is the failure that matters: whatever CITATION_RX
        # leaves behind is read as prose, so it has to leave behind the whole
        # path and none of the host.
        text = 'Analysis here: https://example.com/ransomware-"leak"-report?utm_campaign=x and that is all'
        body = feed.scoreable_text(text)
        for word in ("ransomware", "leak"):
            with self.subTest(kept=word):
                self.assertIn(word, body, "the path is what the publisher said")
        for word in ("example.com", "utm_campaign"):
            with self.subTest(dropped=word):
                self.assertNotIn(word, body)
        self.assertIn("Analysis here", body, "the reader ate the prose too")
        self.assertIn("and that is all", body, "the reader ran past the URL")

    def test_a_slug_keeps_the_hyphens_two_weight_three_rules_are_spelled_with(self):
        # `/` and `.` are separators in a path; `-` is how a slug spells a
        # phrase, and erasing it would stop these two rules reading their own
        # vocabulary out of a citation.
        body = feed.scoreable_text(
            "fix: https://msrc.example.com/guide/vulnerability/CVE-2026-69414-zero-day/")
        self.assertRegex(body, r"CVE-2026-69414")
        for weight, rx in feed.SIGNAL_RULES:
            if weight == 3:
                self.assertRegex(body, rx, "a weight-3 rule stopped reading the slug")

    def test_only_countries_refuse_to_read_a_citation(self):
        # The one documented axis of scoreable_text, and the "about-us" case
        # that decided it: `\bUSA?\b` would file an Australian leak under the
        # United States off the back of a privacy-policy link.
        text = "Australia: DFAT database offered for sale https://www.dfat.gov.au/about-us/corporate/privacy"
        self.assertIn("about-us", feed.scoreable_text(text))
        self.assertNotIn("about-us", feed.scoreable_text(text, citations=False))
        self.assertEqual(feed.classify_countries(text, 3, "acct"), ["australia"])

    def test_the_observable_extractor_stops_at_markup_and_quoting(self):
        # The opposite requirement: this pattern publishes what it matched, so a
        # trailing quote or bracket would be handed to the reader as part of the
        # URL. Asserted through extract_iocs, not the regex, because that is the
        # caller whose output reaches the page.
        urls = feed.extract_iocs('see <a href="https://evil.example.com/panel">here</a>')["urls"]
        self.assertEqual(urls, ["https://evil.example.com/panel"])


class DeadAlternativeTests(unittest.TestCase):
    """`ShadowedConstantTests` one level down: inside a pattern.

    An alternation is a list of rules in one string, and `a|ab` is two
    definitions of one of them -- `ab` can never match, because `a` matched
    first. Nineteen of these had accumulated:

    * `germany?|german`, where the optional y already covered both spellings.
    * `stealer|...|infostealer` in two patterns, `compromis|...|indicators? of
      compromise` and `exploit|...|actively exploited` in a third.
    * `釣魚|網路釣魚|簡訊釣魚|語音釣魚`, `阻斷服務|分散式阻斷服務`,
      `密碼|帳號密碼`, `語言模型|大型語言模型` -- a compound listed beside the
      word it contains.
    * `逮捕|起訴|查扣|制裁` written by hand at the end of the weight-1 signal
      pattern, two lines after LAW_ENFORCEMENT_SRC is composed into the same
      pattern and brings all four in. The shared string was the newer half.
    * `MARKETING_RX`'s `立即報名`/`會議報名`/`報名連結` against the bare `報名`,
      and `our latest (podcast|blog)` against `our (latest|new) (podcast|
      episode|report)` -- only "blog" earned its place there, so it moved.

    Deleting them changed nothing: score, gate, is_critical, tags and countries
    compared post by post over all 430 feed posts and all 469 corpus posts, 0
    differences. That is the point rather than a reassurance -- dead pattern
    text costs nothing today and misleads permanently, because it reads as the
    rule that is catching those words when something else is.

    Not asserted about MARKETING_RX, or about any list by name: over every
    compiled pattern reachable from the module, because the next one will be
    somewhere else. Alternatives that do not reduce to literals (`.{0,30}`,
    `\\w`, a character class) are skipped and counted -- so `indicators? of
    compromise` was invisible until the expansion learned `?`, and the number
    below is how much of the module this can actually see.
    """

    CAP = 128

    @staticmethod
    def top_level(pattern):
        """Split on | that is not inside a group."""
        parts, depth, buf, i = [], 0, "", 0
        while i < len(pattern):
            ch = pattern[i]
            if ch == "\\":
                buf += pattern[i:i + 2]
                i += 2
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            if ch == "|" and depth == 0:
                parts.append(buf)
                buf = ""
            else:
                buf += ch
            i += 1
        parts.append(buf)
        return parts

    @staticmethod
    def group_end(pattern, start):
        depth, i = 0, start
        while i < len(pattern):
            if pattern[i] == "\\":
                i += 2
                continue
            if pattern[i] == "(":
                depth += 1
            elif pattern[i] == ")":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        raise ValueError(f"unbalanced group in {pattern!r}")

    @classmethod
    def choices(cls, alt):
        """Choice lists whose product is every string `alt` matches, or None if
        it uses anything that does not reduce to literals."""
        out, i = [], 0
        while i < len(alt):
            ch = alt[i]
            if ch == "\\":
                nxt = alt[i + 1]
                if nxt in "bB":            # a boundary matches the empty string
                    i += 2
                    continue
                if nxt.isalnum():          # \w \s \d \1: not a literal
                    return None
                out.append([nxt])          # an escaped punctuation character
                i += 2
                continue
            if ch == "(":
                end = cls.group_end(alt, i)
                inner = alt[i + 1:end]
                inner = inner[2:] if inner.startswith("?:") else inner
                if inner.startswith("?"):  # lookaround, named group, inline flags
                    return None
                branches = []
                for branch in cls.top_level(inner):
                    sub = cls.choices(branch)
                    if sub is None:
                        return None
                    branches.extend("".join(c) for c in itertools.product(*sub))
                i = end + 1
                if i < len(alt) and alt[i] == "?":
                    branches.append("")
                    i += 1
                elif i < len(alt) and alt[i] in "*+{":
                    return None
                out.append(branches)
                continue
            if ch in ".[{*+":
                return None
            if i + 1 < len(alt) and alt[i + 1] == "?":
                out.append([ch, ""])       # an optional single character
                i += 2
                continue
            out.append([ch])
            i += 1
        return out

    @classmethod
    def samples(cls, alt):
        sets = cls.choices(alt)
        if sets is None:
            return None
        total = 1
        for choices in sets:
            total *= len(choices)
            if total > cls.CAP:
                return None
        return ["".join(c) for c in itertools.product(*sets)]

    @classmethod
    def patterns(cls):
        """Every compiled pattern reachable from the module, however it is held:
        a global, an element of a rule tuple, a value in a country dict."""
        found = []

        def walk(value, label):
            if isinstance(value, re.Pattern) and isinstance(value.pattern, str):
                found.append((label, value))
            elif isinstance(value, (list, tuple)):
                for index, item in enumerate(value):
                    walk(item, f"{label}[{index}]")
            elif isinstance(value, dict):
                for key, item in value.items():
                    walk(item, f"{label}[{key!r}]")

        for name in sorted(dir(feed)):
            if not name.startswith("__"):
                walk(getattr(feed, name), name)
        return found

    def test_no_alternative_only_matches_what_its_neighbours_match(self):
        found = self.patterns()
        self.assertGreaterEqual(len(found), 40, "found almost no patterns to check")
        checked = skipped = 0
        for label, rx in found:
            alts = self.top_level(rx.pattern)
            if len(alts) < 2:
                continue
            for index, alt in enumerate(alts):
                got = self.samples(alt)
                if not got:
                    skipped += 1
                    continue
                checked += 1
                others = re.compile(
                    "|".join(a for j, a in enumerate(alts) if j != index), rx.flags)
                covered = {s: others.search(s) for s in got}
                if all(covered.values()):
                    self.fail(
                        f"{label}: the alternative {alt!r} matches nothing the rest of "
                        f"the pattern misses -- " +
                        ", ".join(f"{s!r} is already caught as {m.group(0)!r}"
                                  for s, m in covered.items()))
        # The expansion is the part that can quietly stop working: every
        # alternative becoming unexpandable would make this pass while reading
        # nothing. 380 reduce to literals today.
        self.assertGreaterEqual(checked, 300,
                                f"only {checked} alternatives reduced to literals")
        self.assertLess(skipped, checked, "most of the module is now invisible here")

    def test_the_expansion_reads_the_constructs_this_module_actually_uses(self):
        """A self-probe, because the assertion above is only as good as this.
        Each case is a shape that exists in fetch_feed.py, and the last two are
        the ones it must refuse rather than guess at."""
        cases = [
            ("leak(ed|s|age)?\\b", {"leak", "leaked", "leaks", "leakage"}),
            ("germany?", {"german", "germany"}),
            ("crypto ?(mining|jacking)",
             {"crypto mining", "cryptomining", "crypto jacking", "cryptojacking"}),
            ("跨站(腳本|指令碼|請求偽造)", {"跨站腳本", "跨站指令碼", "跨站請求偽造"}),
            ("\\bc2\\b", {"c2"}),
            ("indicators? of compromise", {"indicator of compromise",
                                           "indicators of compromise"}),
            ("charge[sd]?", None),                        # a character class
            ("crypto\\w*.{0,30}(theft|stolen|heist)", None),
        ]
        for pattern, expected in cases:
            with self.subTest(pattern=pattern):
                got = self.samples(pattern)
                if expected is None:
                    self.assertIsNone(got, "reduced to literals a construct it "
                                           f"cannot read, and got {got}")
                    continue
                self.assertEqual(set(got), expected)
                for sample in got:
                    self.assertRegex(sample, f"^(?:{pattern})$",
                                     "the expansion produced a string the "
                                     "pattern itself does not match")


class ThirdPartyCodeTests(unittest.TestCase):
    """The two halves of an action pin live in different files.

    Every `uses:` in this repository is pinned to a commit SHA with the release
    as a trailing comment, which is the supply-chain-correct way to depend on
    someone else's workflow code. On its own it is also a pin that never moves:
    a SHA does not get security fixes. `.github/dependabot.yml` is the other
    half -- it bumps the SHA and rewrites the comment together -- and the
    comment is only there because Dependabot reads it.

    Either half alone reads as finished work. So both are asserted here, and
    the second is asserted over *whatever* third-party code the repository
    turns out to contain rather than over the one ecosystem it contains today:
    the day a requirements.txt or a package.json appears, nobody will remember
    that this file is where it also has to be declared.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]
    # owner/repo@<40 hex> # vX.Y.Z -- both halves, in that order.
    PINNED_RX = re.compile(r"^[\w.-]+/[\w.-]+(?:/[\w.-]+)*@[0-9a-f]{40}\s+#\s*v?\d+(\.\d+)*$")
    # A manifest the ecosystem is named for. This is the whole list of things
    # Dependabot could possibly have to watch here; the repo has none of the
    # last four, which is the reason dependabot.yml lists one ecosystem.
    MANIFESTS = {
        "package.json": "npm",
        "requirements.txt": "pip",
        "pyproject.toml": "pip",
        "Pipfile": "pip",
        "Dockerfile": "docker",
    }

    def workflows(self):
        paths = sorted((self.ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertGreaterEqual(len(paths), 3, "no workflows found; nothing was checked")
        return paths

    def test_every_action_is_pinned_to_a_sha_and_says_which_release(self):
        checked = 0
        for path in self.workflows():
            for line in path.read_text(encoding="utf-8").splitlines():
                match = re.search(r"\buses:\s*(.+?)\s*$", line)
                if not match or match.group(1).startswith("./"):
                    continue
                checked += 1
                with self.subTest(workflow=path.name, uses=match.group(1)):
                    self.assertRegex(
                        match.group(1), self.PINNED_RX,
                        "expected owner/repo@<40-char sha> # vX.Y.Z -- a tag is mutable, "
                        "and a SHA with no comment is one Dependabot cannot label")
        self.assertGreaterEqual(checked, 3, "found no actions to check")

    def test_every_kind_of_third_party_code_here_is_declared_to_dependabot(self):
        config = self.ROOT / ".github" / "dependabot.yml"
        self.assertTrue(config.is_file(), "no dependabot.yml: every pin is frozen")
        # Read with a regex, not a YAML parser, because adding PyYAML to run
        # the tests would create the first real dependency in a repository
        # whose whole point here is that it has none.
        declared = set(re.findall(r"package-ecosystem:\s*[\"']?([\w-]+)",
                                  config.read_text(encoding="utf-8")))
        self.assertIn("github-actions", declared,
                      "the workflows use third-party actions and nothing updates them")

        needed = {eco for name, eco in self.MANIFESTS.items()
                  if (self.ROOT / name).is_file()}
        self.assertEqual(needed - declared, set(),
                         "a dependency manifest was added without telling Dependabot")
        # And the mirror image: an ecosystem declared for code that is not here
        # is a config that will silently never run.
        self.assertEqual(declared - needed - {"github-actions"}, set(),
                         "declared an ecosystem this repository has no manifest for")


class ContentSecurityPolicyTests(unittest.TestCase):
    """One policy, four copies of it, and a directive that quietly dropped
    `'self'`.

    `font-src https://fonts.gstatic.com` was on all four pages. It is not a
    typo you can see: the page renders, the fonts load, nothing is logged. What
    it does is override `default-src 'self'` for fonts *without* carrying the
    default forward, so the first same-origin font this project ever ships --
    the obvious move if Google Fonts is ever dropped for privacy -- is blocked
    by a policy nobody remembers editing, in four files at once.

    So the assertion here is not "font-src contains 'self'". That is the bug's
    name spelled at greater length, and it would pass while the next directive
    makes the same mistake. It is: any directive that narrows the default must
    still allow the origin the default allowed, unless it shuts the door
    completely with 'none'.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]
    PAGES = ("index.html", "archive.html", "metrics.html", "label.html")
    CSP_RX = re.compile(
        r'<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]*)"', re.I)
    # Fetch directives only. base-uri and form-action are navigation
    # directives: they do not fall back to default-src, so 'self' is not
    # implied for them and its absence would mean nothing.
    FETCH_DIRECTIVES = frozenset("""default-src script-src style-src font-src
    img-src connect-src object-src media-src frame-src worker-src""".split())

    @classmethod
    def setUpClass(cls):
        cls.policies, cls.sources = {}, {}
        for name in cls.PAGES:
            text = (cls.ROOT / name).read_text(encoding="utf-8")
            match = cls.CSP_RX.search(text)
            assert match, f"{name} has no Content-Security-Policy meta tag"
            cls.policies[name], cls.sources[name] = match.group(1), text

    def directives(self, policy):
        out = {}
        for clause in policy.split(";"):
            parts = clause.split()
            if parts:
                out[parts[0].lower()] = parts[1:]
        return out

    def test_the_four_pages_carry_one_policy_and_not_four(self):
        """A policy copied four times drifts. Asserted as equality between the
        pages rather than against a literal, so tightening it stays a one-line
        job on every page instead of a five-line job that fails here."""
        distinct = set(self.policies.values())
        self.assertEqual(len(distinct), 1,
                         "the pages disagree about the policy:\n" +
                         "\n".join(f"  {n}: {p}" for n, p in sorted(self.policies.items())))

    def test_a_directive_that_narrows_the_default_still_allows_the_default(self):
        policy = next(iter(self.policies.values()))
        directives = self.directives(policy)
        self.assertIn("'self'", directives.get("default-src", []),
                      "default-src no longer allows 'self'; this test's premise is gone")
        checked = 0
        for name, values in directives.items():
            if name == "default-src" or name not in self.FETCH_DIRECTIVES:
                continue
            if "'none'" in values:
                continue
            checked += 1
            with self.subTest(directive=name):
                self.assertIn("'self'", values,
                              f"{name} overrides default-src 'self' and forgets to carry it")
        # A renamed directive vocabulary would leave nothing to look at, and an
        # empty loop is the assertion passing for the wrong reason.
        self.assertGreaterEqual(checked, 4, "found almost no fetch directives to check")

    def test_no_page_asks_a_third_party_for_a_font(self):
        """The fonts came from Google Fonts until 2026-12, which told Google
        the address of every visitor. They are files in assets/ now, so the
        policy names no remote host for styles or fonts and no page, script or
        stylesheet mentions one."""
        for name in self.PAGES + ("events.html",):
            source = (self.ROOT / name).read_text(encoding="utf-8")
            directives = self.directives(self.CSP_RX.search(source).group(1))
            with self.subTest(page=name):
                self.assertEqual(directives.get("font-src"), ["'self'"])
                self.assertEqual(directives.get("style-src"), ["'self'", "'unsafe-inline'"])
                self.assertNotRegex(source, r"fonts\.googleapis|gstatic|preconnect")
        for asset in sorted((self.ROOT / "assets").glob("*.*s")):
            with self.subTest(asset=asset.name):
                self.assertNotRegex(asset.read_text(encoding="utf-8"),
                                    r"fonts\.googleapis|gstatic|@import")

    def test_every_font_the_stylesheet_names_is_a_file_the_release_ships(self):
        import importlib
        release = importlib.import_module("build_release")
        css = (self.ROOT / "assets" / "style.css").read_text(encoding="utf-8")
        faces = re.findall(r"@font-face\{[^}]*\}", css)
        self.assertGreaterEqual(len(faces), 6, "the font-face rules are gone")
        named = set()
        for face in faces:
            urls = re.findall(r"url\(([^)]+)\)", face)
            self.assertEqual(len(urls), 1, face)
            self.assertRegex(urls[0], r"^[a-z0-9-]+\.woff2$", "fonts must be same-directory files")
            self.assertIn("font-display:swap", face)
            named.add(urls[0])
        shipped = {name for name in release.PUBLIC_ASSETS if name.endswith(".woff2")}
        self.assertEqual(named, shipped, "the stylesheet and the release allowlist disagree")
        for name in sorted(named):
            data = (self.ROOT / "assets" / name).read_bytes()
            self.assertEqual(data[:4], b"wOF2", f"{name} is not a WOFF2 file")
        # The OFL requires its text to travel with the fonts.
        for family in ("chakra-petch", "ibm-plex-mono"):
            licence = f"OFL-{family}.txt"
            self.assertIn(licence, release.PUBLIC_ASSETS)
            self.assertIn("SIL Open Font License", (self.ROOT / "assets" / licence).read_text(encoding="utf-8"))

    def test_every_remote_subresource_the_pages_request_is_allowed(self):
        """preconnect and dns-prefetch are deliberately not checked: they are
        hints, governed by no fetch directive, and a policy listing a host only
        because a preconnect names it would be wider than the page needs."""
        wanted = re.compile(r'<(?:link|script)\b[^>]*>', re.I)
        checked = 0
        for name, source in self.sources.items():
            directives = self.directives(self.policies[name])
            for tag in wanted.findall(source):
                url = re.search(r'(?:href|src)="(https?://[^"]+)"', tag)
                if not url:
                    continue
                rel = (re.search(r'rel="([^"]*)"', tag) or [None, ""])[1].lower()
                if "preconnect" in rel or "dns-prefetch" in rel:
                    continue
                directive = "script-src" if tag.lower().startswith("<script") else "style-src"
                origin = "/".join(url.group(1).split("/")[:3])
                checked += 1
                with self.subTest(page=name, origin=origin):
                    self.assertIn(origin, directives.get(directive, []),
                                  f"{origin} is fetched but {directive} does not allow it")
        # Nothing remote is left since the fonts moved into assets/; the loop
        # stays so that a remote script or stylesheet added later is checked.
        self.assertEqual(checked, 0, "a page loads a remote script or stylesheet again")


class PageResourceTests(unittest.TestCase):
    """`rel="icon"` was an inline data: URI on index.html and archive.html and
    simply absent from metrics.html and label.html.

    Nothing about those two pages looked wrong: a page with no icon does not
    fail, it silently asks for /favicon.ico and takes the 404. The reason it
    happened is that the icon was a 500-character payload pasted into the page,
    so adding a page meant remembering to paste it again -- the same shape as
    the CSP above, which is why the assertions here are shaped like those: the
    resource every page shares is stored once and every page names it.

    The existence check is the other half. Once the payload becomes a path, a
    typo in that path is the 404 coming back by another route, and it is
    invisible in every browser too.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]
    PAGES = ("index.html", "archive.html", "metrics.html", "label.html")
    REF_RX = re.compile(r'<(?:link|script|img|source)\b[^>]*\b(?:href|src)="([^"]+)"', re.I)

    @classmethod
    def setUpClass(cls):
        cls.sources = {n: (cls.ROOT / n).read_text(encoding="utf-8") for n in cls.PAGES}

    def test_every_local_file_the_pages_reference_exists(self):
        checked = 0
        for name, source in self.sources.items():
            for ref in self.REF_RX.findall(source):
                if re.match(r"(?:[a-z]+:|//|#)", ref, re.I):
                    continue
                checked += 1
                target = ref.split("?")[0].split("#")[0]
                with self.subTest(page=name, ref=target):
                    self.assertTrue((self.ROOT / target).is_file(),
                                    f"{name} references {target}, which is not in the repository")
        self.assertGreaterEqual(checked, 8, "found almost no local references to check")

    def test_every_page_names_the_same_icon_and_stores_it_once(self):
        """A page without this line is not broken in any way a person or a test
        run can see -- it just costs a 404 on every first visit."""
        icons = {}
        for name, source in self.sources.items():
            found = re.findall(r'<link\b[^>]*\brel="icon"[^>]*>', source, re.I)
            self.assertEqual(len(found), 1, f"{name} declares {len(found)} icons, expected 1")
            icons[name] = re.search(r'href="([^"]+)"', found[0]).group(1)
        self.assertEqual(len(set(icons.values())), 1,
                         "the pages point at different icons:\n" +
                         "\n".join(f"  {n}: {h[:60]}" for n, h in sorted(icons.items())))
        href = next(iter(icons.values()))
        # A payload pasted into four pages satisfies "the same icon" and is
        # still four copies, which is how two of them came to be missing it.
        self.assertNotIn(":", href,
                         "the icon is inlined into every page instead of living in one file")


class DataWriteBackTests(unittest.TestCase):
    """Two workflows are the only things that write generated data back to the
    branch, and both did it with a bare `git push`.

    That push fails if anything landed since checkout, and the failure throws
    the run's work away: the feed waits twelve hours for the next schedule, the
    evaluation sample waits a month. The `darkwatch-data-writes` concurrency
    group is often mistaken for the fix -- it serialises this repository's own
    workflows against each other, and cannot see a push from somebody's
    laptop. In a hundred runs it had not happened yet, which is the useful
    thing to know about it: this is not a bug report, it is the difference
    between losing a day's data and retrying.

    The assertions are about the shape of any write-back, not about these two
    files: a third workflow that pushes will be held to the same rules.
    """

    WORKFLOWS = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows"

    @staticmethod
    def commands(path):
        """The workflow with its comment lines removed. Both directions matter:
        a comment saying "no --force" must not fail the check that nothing
        forces a push, and a comment mentioning a retry must not satisfy the
        check that one exists."""
        return "\n".join(line for line in path.read_text(encoding="utf-8").splitlines()
                         if not line.lstrip().startswith("#"))

    def pushers(self):
        for path in sorted(self.WORKFLOWS.glob("*.yml")):
            text = self.commands(path)
            if re.search(r"^\s*(?:if )?git push\b", text, re.M):
                yield path.name, text

    def test_every_workflow_that_pushes_can_survive_losing_the_race(self):
        checked = 0
        for name, text in self.pushers():
            checked += 1
            with self.subTest(workflow=name):
                self.assertRegex(text, r"git pull --rebase",
                                 "a rejected push is not retried, so the run's "
                                 "data is thrown away")
                self.assertRegex(text, r"for attempt in",
                                 "an unbounded retry is a job that hangs until "
                                 "the timeout instead of failing")
                # A retry that gives up quietly is worse than no retry: the run
                # goes green and the data is gone.
                self.assertIn("::error::", text, "giving up says nothing")
                self.assertRegex(text, r"exit 1", "giving up exits successfully")
        self.assertGreaterEqual(checked, 2, "found almost no write-back to check")

    def test_no_workflow_ever_forces_a_push(self):
        """The whole point of the retry is that somebody else's commit is
        already there. `--force` and `--force-with-lease` both turn a survivable
        collision into someone's work disappearing."""
        for path in sorted(self.WORKFLOWS.glob("*.yml")):
            with self.subTest(workflow=path.name):
                self.assertNotIn("--force", self.commands(path))

    def test_every_workflow_that_writes_data_takes_the_same_lock(self):
        """Two workflows rebasing onto each other is a race they can both lose;
        the group is what makes them take turns. It is only worth anything if
        every writer names the same one."""
        # A workflow may hold more than one lock -- publish.yml serialises its
        # deploys under one group at the workflow level and its write-back job
        # under the data lock -- so what has to hold is that every writer's set
        # of locks shares the one lock, not that each writer names only one.
        shared = None
        for name, text in self.pushers():
            groups = set(re.findall(r"concurrency:\s*\n\s*group:\s*(\S+)", text))
            with self.subTest(workflow=name):
                self.assertTrue(groups, "a data writer with no concurrency group")
            shared = groups if shared is None else shared & groups
        self.assertEqual(len(shared or ()), 1,
                         "the data writers take no single common lock: %s" % sorted(shared or ()))


class AccessibleNameTests(unittest.TestCase):
    """What a control is called, and which way a toggle is set.

    Neither is visible on a rendered page, which is why both rotted quietly.
    The theme toggle is the clearest case: three copies of one control, and on
    two of the three pages it was a button whose entire content was "◐" and
    whose state -- the thing it exists to change -- was recorded nowhere but
    the colour of the page. Same shape as the rest of this file: one rule with
    N definitions, and some of them lies.

    Nothing here asserts "label.html sets aria-pressed". That is the bug's
    name at greater length and it would pass while the next page repeats it.
    The rules are: a control has a route to a name; a toggle that declares a
    state has code that changes it; copies of one control agree; and a region
    that announces itself is not a list the page rewrites.
    """

    ROOT = pathlib.Path(__file__).resolve().parents[1]
    PAGES = ("index.html", "archive.html", "metrics.html", "label.html")
    SCRIPT_RX = re.compile(r'<script\b[^>]*\ssrc="(assets/[^"]+)"')
    CONTROL_RX = re.compile(r"<(button|select|textarea|input|a)\b([^>]*?)>", re.I)
    ATTR_RX = re.compile(r'([\w:-]+)(?:\s*=\s*"([^"]*)")?')
    # A name has to reach the accessibility tree. `placeholder` is not on this
    # list on purpose: it is a hint that disappears the moment there is a
    # value in the field, so it is the one attribute that cannot be a name.
    NAMING = frozenset({"textContent", "aria-label", "aria-labelledby", "title"})

    @classmethod
    def setUpClass(cls):
        cls.html, cls.js = {}, {}
        for page in cls.PAGES:
            text = (cls.ROOT / page).read_text(encoding="utf-8")
            scripts = cls.SCRIPT_RX.findall(text)
            assert scripts, f"{page} loads no script; this class reads the pair"
            cls.html[page] = text
            cls.js[page] = "\n".join(
                (cls.ROOT / src).read_text(encoding="utf-8") for src in scripts)

    @classmethod
    def attrs(cls, blob):
        return {m.group(1).lower(): (m.group(2) or "")
                for m in cls.ATTR_RX.finditer(blob)}

    @classmethod
    def js_operations(cls, js, el_id):
        """Every property and attribute the page's script writes on one
        element, following one level of aliasing.

        `const btn = $("alert-view"); btn.textContent = ...` is how these
        scripts are written, so a check that only understands
        `$("id").textContent` reads a named control as unnamed. The alias is
        followed for 25 lines -- the length of the longest render function
        here -- because the same short name gets rebound in the next one.
        """
        lines = js.split("\n")
        scopes = [(js, re.escape('$("%s")' % el_id))]
        binding = re.compile(r'(?:const|let|var)\s+(\w+)\s*=\s*\$\("%s"\)' % re.escape(el_id))
        for index, line in enumerate(lines):
            for alias in binding.findall(line):
                scopes.append(("\n".join(lines[index:index + 25]),
                               r"\b%s\b" % re.escape(alias)))
        ops = set()
        for text, holder in scopes:
            for match in re.finditer(holder + r"\s*\.\s*(\w+)", text):
                prop = match.group(1)
                if prop != "setAttribute":
                    ops.add(prop)
                    continue
                attr = re.match(r'\s*\(\s*"([^"]+)"', text[match.end():])
                if attr:
                    ops.add(attr.group(1))
        return ops

    def controls(self, page):
        """Interactive elements in a page's own markup, with what names them."""
        text = self.html[page]
        for match in self.CONTROL_RX.finditer(text):
            tag, attrs = match.group(1).lower(), self.attrs(match.group(2))
            if attrs.get("aria-hidden") == "true" or attrs.get("type") == "hidden":
                continue
            if tag == "a" and "href" not in attrs:
                continue
            inner = ""
            if tag not in ("input",):
                end = text.find("</%s>" % tag, match.end())
                inner = text[match.end():end] if end != -1 else ""
            yield tag, attrs, inner, match.start()

    def wrapping_label(self, page, position):
        """A <label> around a control names it without naming its id, which is
        how the country selector is named and why a check that only looks at
        attributes would report it as anonymous."""
        head = self.html[page][:position]
        opened = head.rfind("<label")
        if opened == -1 or "</label>" in head[opened:]:
            return False
        closed = self.html[page].find("</label>", position)
        label = self.html[page][opened:closed if closed != -1 else position]
        return "data-i18n" in label or bool(re.sub(r"<[^>]*>", "", label).strip())

    def test_every_control_on_every_page_can_be_announced_by_name(self):
        checked = 0
        for page in self.PAGES:
            for tag, attrs, inner, position in self.controls(page):
                el_id = attrs.get("id", "")
                routes = {
                    "text in the markup": bool(re.sub(r"<[^>]*>", "", inner).strip()),
                    "aria-label": bool(attrs.get("aria-label")),
                    "aria-labelledby": bool(attrs.get("aria-labelledby")),
                    "title": bool(attrs.get("title")),
                    # The pages' own convention for "a translation goes here".
                    "data-i18n": "data-i18n" in attrs or "data-i18n" in inner,
                    "a wrapping <label>": self.wrapping_label(page, position),
                    "the page script": bool(
                        el_id and self.NAMING & self.js_operations(self.js[page], el_id)),
                }
                checked += 1
                with self.subTest(page=page, control=el_id or tag):
                    self.assertTrue(
                        any(routes.values()),
                        "<%s id=%r> has no accessible name by any route (%s)"
                        % (tag, el_id, ", ".join(sorted(routes))))
        # Four pages of controls. A markup change that hides them from this
        # regex would otherwise leave nothing to check and pass.
        self.assertGreaterEqual(checked, 30, "found almost no controls to check")

    LITERAL_TEXT_RX = re.compile(
        r'(?:\$\("([^"]+)"\)|\b(\w+))\s*\.\s*textContent\s*=\s*(["\'])([^"\']*)\3\s*;')

    def test_a_symbol_is_not_a_name(self):
        """"◐" satisfies every check that asks whether a control has text in
        it, and tells a reader nothing. It is also the one kind of label that
        cannot be translated, which is the tell: on a page that exists in two
        languages, a control whose text is a hardcoded string literal was
        never labelled -- it was decorated. Those need a real name beside it.
        """
        # The repo is allowed to contain no symbol-only control at all, so
        # there is no count to assert against. What can go silently vacuous is
        # the detector: rename the property and this test looks at nothing
        # forever. So it is asked to find a name it is holding in its hand.
        self.assertIsNotNone(
            self.LITERAL_TEXT_RX.search('const b = $("x");\nb.textContent = "◐";'),
            "this test can no longer recognise a hardcoded name")
        for page in self.PAGES:
            controls = {attrs.get("id") for _t, attrs, _i, _p in self.controls(page)}
            js = self.js[page]
            for match in self.LITERAL_TEXT_RX.finditer(js):
                el_id, alias, _quote, literal = match.groups()
                if alias:
                    bound = re.findall(
                        r'(?:const|let|var)\s+%s\s*=\s*\$\("([^"]+)"\)' % re.escape(alias),
                        js[:match.start()])
                    el_id = bound[-1] if bound else None
                if el_id not in controls:
                    continue    # decoration on something nobody operates
                if re.search(r"[\w一-鿿]", literal):
                    continue    # words, however untranslated, are a name
                ops = self.js_operations(js, el_id)
                with self.subTest(page=page, control=el_id):
                    self.assertTrue(
                        {"aria-label", "aria-labelledby"} & ops,
                        "the whole name of this control is %r" % literal)

    def test_every_aria_reference_points_at_an_element_that_exists(self):
        """A dangling aria-labelledby is silent: the control keeps working, the
        name is simply gone. Both halves are checked where both halves are
        written -- the pages, and the template strings in the scripts, where
        the id and the reference are built from the same expression and
        renaming one of them is a one-character edit."""
        refs = 0
        wanted = re.compile(r'aria-(?:labelledby|describedby|controls)="([^"]+)"')
        for page in self.PAGES:
            ids = set(re.findall(r'\bid="([^"]+)"', self.html[page]))
            for ref in wanted.findall(self.html[page]):
                for token in ref.split():
                    refs += 1
                    with self.subTest(page=page, ref=token):
                        self.assertIn(token, ids,
                                      "nothing on the page has this id")
        for page in self.PAGES:
            script_ids = set(re.findall(r'\bid="([^"]*)"', self.js[page]))
            for ref in wanted.findall(self.js[page]):
                refs += 1
                with self.subTest(script_for=page, ref=ref):
                    self.assertIn(ref, script_ids,
                                  "the script points at an id it never writes")
        self.assertGreaterEqual(refs, 6, "found almost no aria references to check")

    def test_a_region_that_announces_itself_is_not_a_list_the_page_rewrites(self):
        """`aria-live` on the feed and on the metric card grid meant a filter
        click, a sort change, a Load more, a language switch and the ten-minute
        auto-refresh each read the whole list out loud. A live region has to be
        the sentence worth interrupting for, so: anything that announces cannot
        be an element the script replaces wholesale."""
        live = re.compile(r'<[^>]*\bid="([^"]+)"[^>]*'
                          r'(?:aria-live="(?:polite|assertive)"|role="(?:status|alert)")')
        also = re.compile(r'<[^>]*(?:aria-live="(?:polite|assertive)"|role="(?:status|alert)")'
                          r'[^>]*\bid="([^"]+)"')
        found = 0
        for page in self.PAGES:
            for el_id in set(live.findall(self.html[page])) | set(also.findall(self.html[page])):
                found += 1
                with self.subTest(page=page, region=el_id):
                    self.assertNotIn("innerHTML", self.js_operations(self.js[page], el_id),
                                     "this region announces itself and is rebuilt "
                                     "as markup, so it announces all of it")
        self.assertGreaterEqual(found, 3, "found almost no live regions to check")

    def test_a_toggle_that_declares_a_state_has_code_that_changes_it(self):
        """`aria-pressed="false"` written in the markup and never touched again
        is worse than nothing: it promises a state and then reports the same
        one forever."""
        checked = 0
        for page in self.PAGES:
            for tag, attrs, _inner, _position in self.controls(page):
                if "aria-pressed" not in attrs:
                    continue
                el_id = attrs.get("id", "")
                checked += 1
                with self.subTest(page=page, control=el_id or tag):
                    self.assertTrue(el_id, "a stateful control needs an id to be updated")
                    self.assertIn("aria-pressed", self.js_operations(self.js[page], el_id),
                                  "the markup declares a pressed state that "
                                  "nothing ever updates")
        self.assertGreaterEqual(checked, 6, "found almost no toggles to check")

    def test_the_same_control_on_more_than_one_page_exposes_the_same_state(self):
        """The theme toggle, the language pair and the page tabs are each one
        control written out three or four times. Grouping by class and
        comparing the set of aria-* attribute *names* -- not their values --
        is what makes a copy that forgot one of them fail, without this test
        having to know which attribute the next control will need."""
        families = {}
        for page in self.PAGES:
            for tag, attrs, _inner, _position in self.controls(page):
                classes = " ".join(sorted(attrs.get("class", "").split()))
                if not classes:
                    continue
                key = (tag, classes)
                aria = frozenset(a for a in attrs if a.startswith("aria-"))
                families.setdefault(key, {})[page] = aria
        compared = 0
        for (tag, classes), by_page in sorted(families.items()):
            if len(by_page) < 2:
                continue
            compared += 1
            with self.subTest(control="%s.%s" % (tag, classes.replace(" ", "."))):
                self.assertEqual(
                    len(set(by_page.values())), 1,
                    "copies of one control disagree about what they expose:\n" +
                    "\n".join("  %s: %s" % (p, sorted(a) or "nothing")
                              for p, a in sorted(by_page.items())))
        self.assertGreaterEqual(compared, 3, "found almost no shared controls to compare")

    TITLE_RX = re.compile(r"<title>([^<]*)</title>")

    def test_the_two_feed_pages_do_not_drift_apart(self):
        """index.html and archive.html are one page with the mode changed, and
        every accessibility edit in this pass had to land on both. Asserting
        the identity is cheaper than remembering it.

        Two things are allowed to differ, and both are checked rather than
        skipped: the mode, and the <title> -- the one sentence that has to be
        right in a bookmark and a tab before any script has run."""
        pages, titles = {}, {}
        for name, mode in (("index.html", "recent"), ("archive.html", "archive")):
            text = self.html[name].replace('data-mode="%s"' % mode, 'data-mode="MODE"')
            title = self.TITLE_RX.search(text)
            self.assertIsNotNone(title, "%s has no title" % name)
            titles[name] = title.group(1)
            pages[name] = self.TITLE_RX.sub("<title>TITLE</title>", text)
        self.assertEqual(pages["index.html"], pages["archive.html"],
                         "the two feed pages differ by more than their mode and title")
        self.assertNotEqual(titles["index.html"], titles["archive.html"],
                            "both pages call themselves the same thing")

    def test_the_skip_link_comes_first_and_lands_somewhere_focusable(self):
        """A skip link that is not the first focusable thing on the page skips
        nothing, and one pointing at a plain <div> moves focus nowhere: the
        reader jumps visually and the next Tab goes back to the top bar."""
        checked = 0
        for page in self.PAGES:
            if "assets/app.js" not in self.SCRIPT_RX.findall(self.html[page]):
                continue    # the feed pages are the ones with a long way to tab
            first = next(self.controls(page))
            _tag, attrs, _inner, _position = first
            checked += 1
            with self.subTest(page=page):
                self.assertIn("skip-link", attrs.get("class", ""),
                              "the first focusable element is not the skip link")
                target = attrs.get("href", "")
                self.assertTrue(target.startswith("#"), "the skip link leaves the page")
                anchor = re.search(r'<[^>]*\bid="%s"[^>]*>' % re.escape(target[1:]),
                                   self.html[page])
                self.assertIsNotNone(anchor, "the skip link points at nothing")
                self.assertIn("tabindex", anchor.group(0),
                              "the skip link's target cannot take focus")
        self.assertEqual(checked, 2, "expected both feed pages to carry a skip link")

    def test_a_placeholder_is_never_the_only_name_an_input_has(self):
        """Grey text inside a field is not a label: it is gone as soon as
        there is anything in the field, and it was the only thing naming the
        search box, the keyword box and thirty notes fields."""
        checked = 0
        for page in self.PAGES:
            for match in re.finditer(r"<(?:input|textarea)\b[^>]*>", self.js[page]):
                tag = match.group(0)
                if "placeholder=" not in tag:
                    continue
                checked += 1
                with self.subTest(script_for=page, tag=tag[:60]):
                    self.assertTrue("aria-label=" in tag or "aria-labelledby=" in tag,
                                    "a template field with a placeholder and no name")
            for el_id in set(re.findall(r'\$\("([^"]+)"\)\.placeholder', self.js[page])):
                checked += 1
                with self.subTest(script_for=page, control=el_id):
                    self.assertTrue(self.NAMING & self.js_operations(self.js[page], el_id),
                                    "the script gives this field a placeholder "
                                    "and no name")
        self.assertGreaterEqual(checked, 3, "found almost no placeholders to check")

    def test_text_hidden_from_the_eye_is_not_hidden_from_the_reader(self):
        """The feed's count and the card grid's heading are both written for
        screen readers only. `display:none` or `visibility:hidden` would take
        them out of the accessibility tree as well, and the page would look
        exactly the same, which is the whole problem."""
        css = (self.ROOT / "assets" / "style.css").read_text(encoding="utf-8")
        rule = re.search(r"\.visually-hidden\s*\{([^}]*)\}", css)
        self.assertIsNotNone(rule, "the class the pages rely on is not defined")
        body = rule.group(1).replace(" ", "")
        for killer in ("display:none", "visibility:hidden", "content-visibility:hidden"):
            self.assertNotIn(killer, body,
                             "visually-hidden text is hidden from readers too")
        users = [p for p in self.PAGES if "visually-hidden" in self.html[p]]
        self.assertGreaterEqual(len(users), 2,
                                "no page uses the class, so this rule guards nothing")

    def test_hidden_text_is_either_a_name_or_an_announcement(self):
        """Text written for readers only is unreachable unless something
        reaches it. There are exactly two ways: it names another element, or it
        announces itself. The card grid's heading is the first -- delete the
        `aria-labelledby` that points at it and it becomes an invisible
        paragraph, filled in on every render, that nothing ever reads. The
        feed's count is the second."""
        checked = 0
        for page in self.PAGES:
            html = self.html[page]
            referenced = set()
            for ref in re.findall(r'aria-(?:labelledby|describedby)="([^"]+)"', html):
                referenced.update(ref.split())
            for tag in re.findall(r'<[^>]*class="[^"]*visually-hidden[^"]*"[^>]*>', html):
                el_id = (re.search(r'\bid="([^"]+)"', tag) or [None, ""])[1]
                checked += 1
                with self.subTest(page=page, element=el_id or tag[:40]):
                    announces = bool(re.search(
                        r'aria-live="(?:polite|assertive)"|role="(?:status|alert)"', tag))
                    self.assertTrue(announces or (el_id and el_id in referenced),
                                    "hidden text that nothing names and nothing "
                                    "announces is text nobody can reach")
        self.assertGreaterEqual(checked, 3, "found almost no hidden text to check")


class HealthIssueLifecycleTests(unittest.TestCase):
    """The health issue has to be able to close, not just to open.

    Nothing covered notify_health's main() before, and both times it went wrong
    it went wrong on the branch that decides whether a human ever sees the
    report -- once by never publishing it, once by never retracting it.
    """

    FRESH = {
        "generated_at": None,  # filled per test
        "source": "feeds",
        "account_failures": {"DarkWebInformer": 0, "twcertcc": 0},
        "account_status": {"DarkWebInformer": "ok", "twcertcc": "ok"},
    }

    def feed_now(self, **overrides):
        payload = dict(self.FRESH)
        payload["generated_at"] = health.iso_now()
        payload.update(overrides)
        return payload

    def run_main(self, payload, existing_issue, status="success", run_url=""):
        """Run main() against a stubbed API, returning the calls it made."""
        calls = []

        def fake_request(method, path, token, body=None):
            calls.append({"method": method, "path": path, "body": body})
            if method == "GET":
                return [existing_issue] if existing_issue else []
            return {"number": 32}

        env = {"GITHUB_TOKEN": "t", "PIPELINE_STATUS": status, "RUN_URL": run_url}
        with unittest.mock.patch.object(health, "load_feed", return_value=payload), \
             unittest.mock.patch.object(health, "github_request", side_effect=fake_request), \
             unittest.mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(health.main(), 0)
        return calls

    def open_issue(self):
        return {"number": 32, "title": health.ISSUE_TITLE, "body": "19 failures",
                "user": {"login": "github-actions[bot]"}}

    def test_a_lookalike_issue_from_someone_else_is_left_alone(self):
        """The title is public knowledge; only the workflow's own issue counts."""
        imposter = {**self.open_issue(), "number": 99, "user": {"login": "someone-else"}}
        calls = self.run_main(self.feed_now(), imposter)
        self.assertEqual([c["method"] for c in calls], ["GET"])

    def test_recovery_closes_the_open_issue(self):
        calls = self.run_main(self.feed_now(), self.open_issue())
        patches = [c for c in calls if c["method"] == "PATCH"]
        self.assertEqual(len(patches), 1, "recovery must write to the issue exactly once")
        self.assertEqual(patches[0]["path"], "/issues/32")
        self.assertEqual(patches[0]["body"]["state"], "closed",
                         "an alert that never clears is one nobody reads")
        self.assertIn("all clear", patches[0]["body"]["body"].lower())

    def test_recovery_opens_nothing_when_no_issue_exists(self):
        calls = self.run_main(self.feed_now(), None)
        self.assertEqual([c["method"] for c in calls], ["GET"],
                         "recovery is not news; it must not create an issue")

    def test_unhealthy_account_still_opens_and_keeps_the_issue_open(self):
        payload = self.feed_now(
            account_failures={"DarkWebInformer": health.ALERT_THRESHOLD},
            account_status={"DarkWebInformer": "stale_feed"},
        )
        calls = self.run_main(payload, self.open_issue())
        patches = [c for c in calls if c["method"] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["body"]["state"], "open")

    def test_stale_feed_keeps_the_issue_open_even_with_healthy_accounts(self):
        old = datetime.now(timezone.utc) - timedelta(hours=health.STALE_AFTER_HOURS + 2)
        payload = self.feed_now(generated_at=old.strftime("%Y-%m-%dT%H:%M:%SZ"))
        calls = self.run_main(payload, self.open_issue())
        patches = [c for c in calls if c["method"] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["body"]["state"], "open",
                         "a pipeline that stopped writing is not a recovery")

    def test_a_failed_run_never_closes_the_issue(self):
        """2026-09-23: two fetch runs failed a test before committing, and this
        step, reading a feed file that looked fresh, called it a recovery."""
        calls = self.run_main(self.feed_now(), self.open_issue(), status="failure")
        patches = [c for c in calls if c["method"] == "PATCH"]
        self.assertEqual(len(patches), 1)
        self.assertEqual(patches[0]["body"]["state"], "open",
                         "a run that published nothing is not a recovery")
        self.assertNotIn("all clear", patches[0]["body"]["body"].lower())

    def test_a_failed_run_opens_an_issue_with_a_link_to_itself(self):
        url = "https://github.com/o/r/actions/runs/123"
        calls = self.run_main(self.feed_now(), None, status="failure", run_url=url)
        posts = [c for c in calls if c["method"] == "POST"]
        self.assertEqual(len(posts), 1, "a failed fetch must reach a human")
        body = posts[0]["body"]
        self.assertIn("priority", body["labels"])
        self.assertIn("`failure`", body["body"])
        self.assertIn(url, body["body"])

    def test_a_cancelled_run_is_reported_too(self):
        calls = self.run_main(self.feed_now(), None, status="cancelled")
        self.assertEqual([c["method"] for c in calls], ["GET", "POST"])

    def test_a_failed_run_is_reported_even_without_a_feed_file(self):
        calls = self.run_main({}, None, status="failure")
        self.assertEqual([c["method"] for c in calls], ["GET", "POST"])

    def test_unset_status_means_success(self):
        """A local run, or a workflow that does not pass the status, keeps the
        old behaviour instead of alarming on every run."""
        with unittest.mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PIPELINE_STATUS", None)
            self.assertIsNone(health.pipeline_failure())

    def test_fetch_workflow_passes_its_job_status_to_the_notifier(self):
        """The notifier can only see a failed run if the workflow tells it."""
        workflow = (LIVE_FEED.parents[1] / ".github" / "workflows" / "fetch.yml").read_text(encoding="utf-8")
        step = workflow[workflow.index("- name: Notify source health"):]
        self.assertIn("if: always()", step)
        # The notifier is its own job now, so it reads the results of the two
        # jobs before it; a failed fetch skips the commit and must win.
        self.assertIn("PIPELINE_STATUS: ${{ needs.fetch.result != 'success' "
                      "&& needs.fetch.result || needs.commit.result }}", step)
        job = workflow[workflow.index("\n  notify:"):]
        self.assertIn("needs: [fetch, commit]", job)
        self.assertIn("if: always()", job[:job.index("steps:")])
        self.assertIn("RUN_URL:", step)

    def test_retired_handles_carry_no_failure_counter(self):
        """A retired source must not be able to hold the alert open for ever.

        Retirement only silences the alert because fetch_feed stops counting the
        handle. If a retired handle ever kept a counter, it would sit above the
        threshold permanently and no recovery could close the issue.
        """
        counted = set(json.loads(LIVE_FEED.read_text(encoding="utf-8"))
                      .get("account_failures", {}))
        self.assertTrue(counted, "the live feed records no failure counters at all")
        self.assertEqual(counted & feed.RETIRED_HANDLES, set(),
                         "a retired handle is still being counted as a live source")



class CorpusGateWiringTests(unittest.TestCase):
    """A labelling change must meet the regression gate before it reaches fetch.

    #62 merged new labels, evaluate.yml rebuilt the corpus after the merge, and
    the next two scheduled fetches failed the gate: the PR had been tested
    against the old corpus. These tests pin down the two checks that stop that.
    """

    WORKFLOWS = LIVE_FEED.parents[1] / ".github" / "workflows"

    def test_pull_requests_are_tested_against_the_rescored_corpus(self):
        text = (self.WORKFLOWS / "validate.yml").read_text(encoding="utf-8")
        rescore = text.find("python scripts/evaluate_sample.py --score")
        # The suite runs through scripts/ci_check.sh, the one shared list.
        tests = text.find("scripts/ci_check.sh")
        self.assertIn("unittest discover -s tests",
                      (LIVE_FEED.parents[1] / "scripts" / "ci_check.sh").read_text(encoding="utf-8"))
        self.assertNotEqual(rescore, -1, "validate.yml no longer rebuilds the corpus")
        self.assertNotEqual(tests, -1)
        self.assertLess(rescore, tests, "the rescore must run before the tests that read it")

    def test_the_rescore_is_tested_before_it_is_committed(self):
        text = (self.WORKFLOWS / "evaluate.yml").read_text(encoding="utf-8")
        tests = text.find("python -m unittest discover -s tests")
        commit = text.find("git commit")
        self.assertNotEqual(tests, -1, "evaluate.yml commits a corpus nothing has tested")
        self.assertLess(tests, commit, "the suite must run before the corpus is committed")

if __name__ == "__main__":
    unittest.main()
