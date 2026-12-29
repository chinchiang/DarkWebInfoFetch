#!/usr/bin/env python3
"""Fetch latest posts from a curated list of dark-web threat-intel publishers.

Every source is read from its own site or Mastodon feed
(ACCOUNTS[...]["feeds"]). Nothing is read from X: Nitter mirrors went first,
and the X API path was removed in 2026-12 after every run had been answered
with HTTP 402 since August. Posts once collected from X are not published
(see scraped_from_x).

Output: data/feed.json, merged with previously fetched posts so a partial
fetch never loses history. Designed to run from GitHub Actions on a schedule
(twice daily, around 05:00 and 13:00 Taipei time / 21:00 and 05:00 UTC).
Only uses the Python standard library.
"""

import argparse
import http.client
import ipaddress
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from email.utils import format_datetime
from html import unescape
from pathlib import Path

if __package__:
    from .record_publication import published_at_for
else:
    from record_publication import published_at_for
if __package__:
    from .evidence import annotate, source_registry, PARSER_VERSION, digest
else:
    from evidence import annotate, source_registry, PARSER_VERSION, digest

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "feed.json"
# Public Git, excluded from Pages. Never commit requester identities or correspondence.
TAKEDOWN_FILE = ROOT / "data" / "takedowns.json"
TAKEDOWN_REASONS = ("privacy", "copyright", "author asked", "other")
METRICS_FILE = ROOT / "data" / "metrics.jsonl"
RSS_FILE = ROOT / "feed.xml"
RULES_VERSION = "2026-12-19.0"
SCHEMA_VERSION = 2

# Dark-web-focused roster. category: core = 高度推薦(暗網專門),
# strong = 強力推薦(暗網/地下威脅情報), extra = 補充推薦, zhtw = 中文情資
#
# Every source is now read from a feed its author publishes. The roster used
# to be X handles scraped through Nitter, and that is how the site ended up
# serving two working sources out of twelve: as of 2026-08-28 every public
# Nitter instance answers 410, 403 or NXDOMAIN, so nine sources stopped dead
# in mid-August and three had never worked at all. Feeds are tried in order
# and the first one that yields posts wins, so a self-hosted site can fall
# back to the author's Mastodon account.
#
# "kind" decides where the post text comes from: "site" uses the headline,
# "mastodon" uses the body (Mastodon repeats a truncated body in <title>).
# "profile" is where a reader goes to check the source by hand; it is not
# necessarily where the posts came from.
#
# "topics"/"floor"/"country" exist for machine-generated single-purpose feeds,
# where what a post means comes from the source rather than from its words. See
# SOURCE_TOPICS and SOURCE_COUNTRY below. "alert" is the same idea one step
# weaker: see SOURCE_ALERT.
ACCOUNTS = [
    # On hold since 2026-09-21. Its Terms of Service (effective 2026-07-17)
    # §9 prohibit "unauthorized reproduction, redistribution, or commercial
    # use of any content" and §10 list "redistributing, syndicating ... to
    # third parties" as commercial use; this site republished full posts
    # plus a translation. Same position Ransomware.live took. The clause
    # also says licensing agreements are available on request, so the
    # hold lifts on a written permission covering this use, recorded here.
    {"handle": "DarkWebInformer", "category": "core",
     "publication_hold": True,
     "data_license": "permission_required",
     "license_url": "https://darkwebinformer.com/terms-of-service/",
     "reviewed_at": "2026-09-21",
     "profile": "https://x.com/DarkWebInformer",
     "alert": "‼",
     "feeds": [("site", "https://darkwebinformer.com/rss/"),
               ("mastodon", "https://infosec.exchange/@DarkWebInformer.rss")]},
    # Replaces @ransomwatcher, which never produced a post: both of these
    # publish the same thing it promised -- ransomware leak-site victim
    # postings -- and they publish it as RSS.
    {"handle": "ransomwarelive", "category": "core",
     "publication_hold": True,
     "data_license": "permission_required",
     "license_url": "https://ransomware.live/t&c",
     "reviewed_at": "2026-09-20",
     "profile": "https://www.ransomware.live/",
     "topics": ["ransomware", "breach"], "floor": 3,
     "feeds": [("site", "https://www.ransomware.live/rss.xml")]},
    {"handle": "ransomlook", "category": "core",
     "data_license": "CC-BY-4.0",
     "license_url": "https://www.ransomlook.io/about",
     "reviewed_at": "2026-09-20",
     "profile": "https://www.ransomlook.io/",
     "topics": ["ransomware", "breach"], "floor": 3,
     "feeds": [("site", "https://www.ransomlook.io/rss.xml")]},
    # Added 2026-09-24 from docs/review-2026-09-24/new-sources-precheck.zh-TW.md.
    # Site feeds store the headline and a link only, never the article, which
    # is what "headline_link_only" records; each licence_url is the page whose
    # wording that judgement rests on.
    {"handle": "databreaches", "category": "core",
     "data_license": "headline_link_only",
     "license_url": "https://databreaches.net/",
     "reviewed_at": "2026-09-24",
     "profile": "https://databreaches.net/",
     "feeds": [("site", "https://databreaches.net/feed/")]},
    {"handle": "campuscodi", "category": "strong",
     "data_license": "pending_review", "reviewed_at": "2026-12-19",
     "license_url": "https://risky.biz/about/",
     "profile": "https://x.com/campuscodi",
     "alert": r"^\s*Risky Bulletin\b",
     "feeds": [("site", "https://news.risky.biz/rss/"),
               ("mastodon", "https://mastodon.social/@campuscodi.rss")]},
    {"handle": "GossiTheDog", "category": "strong",
     "data_license": "pending_review", "reviewed_at": "2026-12-19",
     "license_url": "https://cyberplace.social/terms-of-service",
     "profile": "https://cyberplace.social/@GossiTheDog",
     "feeds": [("mastodon", "https://cyberplace.social/@GossiTheDog.rss")]},
    {"handle": "GroupIB_TI", "category": "strong",
     "data_license": "pending_review", "reviewed_at": "2026-12-19",
     "license_url": "https://www.group-ib.com/terms-of-use/",
     "attribution": "Group-IB",
     # Its pubDate carries no zone ("Tue, 06 Oct 2026 08:15:29"). Read as
     # UTC, which is what every stored GroupIB_TI post was parsed as on the
     # UTC runner before zone-less dates were rejected (2026-10-07).
     "pubdate_zone": "UTC",
     "profile": "https://www.group-ib.com/blog/",
     "feeds": [("site", "https://www.group-ib.com/blog/rss.xml")]},
    {"handle": "therecord", "category": "strong",
     "data_license": "headline_link_only",
     "license_url": "https://therecord.media/about",
     "reviewed_at": "2026-09-24",
     "profile": "https://therecord.media/",
     "feeds": [("site", "https://therecord.media/feed/")]},
    {"handle": "infostealers", "category": "strong",
     "data_license": "headline_link_only",
     "license_url": "https://www.infostealers.com/about-info-stealers/",
     "reviewed_at": "2026-09-24",
     "profile": "https://www.infostealers.com/",
     "feeds": [("site", "https://www.infostealers.com/feed/")]},
    # On hold since 2026-09-24. Read from infosec.exchange, whose terms
    # (effective 2025-03-14) say "You may not, without our prior written
    # permission, scrape the Instance or incorporate into another website or
    # other service any of our material", and the account itself is set
    # indexable: false. This site republished full posts plus a translation.
    # See docs/review-2026-09-24/new-sources-precheck.zh-TW.md; the hold lifts
    # on written permission from the instance and the author, recorded here.
    {"handle": "Gi7w0rm", "category": "extra",
     "publication_hold": True,
     "data_license": "permission_required",
     "license_url": "https://infosec.exchange/terms-of-service",
     "reviewed_at": "2026-09-24",
     "profile": "https://infosec.exchange/@Gi7w0rm",
     "feeds": [("mastodon", "https://infosec.exchange/@Gi7w0rm.rss")]},
    {"handle": "twcertcc", "category": "zhtw",
     "data_license": "pending_review", "reviewed_at": "2026-12-19",
     "license_url": "https://www.twcert.org.tw/tw/cp-39-470-19dcd-1.html",
     "profile": "https://www.twcert.org.tw/",
     "country": "taiwan",
     "feeds": [("site", "https://www.twcert.org.tw/tw/rss-132-1.xml")]},
]

# Kept for their history only. Posts already collected stay visible until the
# 120-day window expires, but these handles do not count toward
# accounts_total: a permanently dead source dragging source_health down for
# ever would only teach the reader to ignore the degradation banner.
#
# They carry "profile" so the source registry and the evaluation corpus, which
# still hold their labelled posts, can point a reader at the publisher. Their
# posts are no longer published (see prepare_posts). It used to live only in assets/app.js, which made that
# file the sole authority on six of the fourteen sources -- see the roster
# parity test in DashboardLabelTests.
RETIRED_ACCOUNTS = [
    # Retired on evidence, not on a hunch, and the notifier had been saying so
    # for over a week. dailydarkweb.net/feed/ still answers 200 with a
    # well-formed body: 10 items, newest 2026-04-27, four months past the
    # 120-day retention window, so prepare_posts drops every one of them and the
    # source contributes nothing. That is exactly the case stale_feed was added
    # to name, and notify_health.py already documents the remedy -- "the fix is
    # retirement, not a retry". It sat at 19 consecutive failures, nearly twice
    # ALERT_THRESHOLD, which is the part worth noticing: the machinery reported
    # this correctly for a week and nobody acted on it.
    #
    # Its 40 retained posts all carry ingest_source "nitter" and stop at
    # 2026-08-20 -- the last batch captured before the mirrors died. There is no
    # remaining path to this publisher: not the site feed, not Nitter, and the X
    # API answers 402 on the free plan.
    {"handle": "DailyDarkWeb", "category": "core",
     "profile": "https://x.com/DailyDarkWeb",
     "reason": "dailydarkweb.net/feed/ parses but its newest item is 2026-04-27; "
               "no Nitter mirror survives and X API access is not funded"},
    {"handle": "vxunderground", "category": "extra",
     "profile": "https://x.com/vxunderground",
     "reason": "X and Telegram only; the infosec.exchange mirror stopped in 2022"},
    {"handle": "MonThreat", "category": "extra",
     "profile": "https://x.com/MonThreat", "reason": "X only, no feed"},
    {"handle": "TeamT5_Official", "category": "zhtw",
     "profile": "https://teamt5.org/tw/",
     "reason": "teamt5.org publishes no feed"},
    {"handle": "ransomwatcher", "category": "core",
     "profile": "https://x.com/ransomwatcher",
     "reason": "never produced a post; no feed under this or any nearby handle"},
    {"handle": "CTI_Alerts", "category": "strong",
     "profile": "https://x.com/CTI_Alerts",
     "reason": "never produced a post; no feed under this or any nearby handle"},
]
RETIRED_HANDLES = {a["handle"] for a in RETIRED_ACCOUNTS}
ALL_ACCOUNTS = ACCOUNTS + RETIRED_ACCOUNTS


def roster_payload():
    """The roster facts the site renders: what category a source is in, whether
    it is still ingested, and where a reader checks it by hand.

    Published instead of hardcoded in assets/app.js because that file kept its
    own copy of all three and read its copy in preference to these two, so a
    roster edit here reached the scoring rules and not the page -- and six of the
    fourteen profile URLs existed nowhere else at all. Built in one function
    because both writers below had already grown the same comprehension twice.
    Bilingual names and descriptions stay in app.js: those are presentation, and
    nothing in this file decides them.
    """
    return {
        "categories": {a["handle"]: a["category"] for a in ALL_ACCOUNTS},
        "profiles": {a["handle"]: a["profile"] for a in ALL_ACCOUNTS},
        "retired": sorted(RETIRED_HANDLES),
        "publication_holds": [a["handle"] for a in ACCOUNTS if a.get("publication_hold")],
    }



def polled_accounts():
    """The roster entries a fetch actually reaches for.

    A source under publication_hold is neither healthy nor failing: nothing is
    requested from it, by policy, until its redistribution terms are settled.
    Counting it in accounts_total painted 7/8 and a permanent "failing" entry
    on every snapshot for a decision that has nothing to do with the network,
    which is the retired-source mistake with a different label on it. It keeps
    its account_status ("policy_hold") so the reader can see why it is paused.
    """
    return [a for a in ACCOUNTS if not a.get("publication_hold")]


# Some feeds are machine-generated and publish exactly one kind of event, so
# what a post means comes from the source, not from its words. Both ransomware
# leak-site trackers emit one line per victim publication, and the two phrase
# the same event differently:
#
#   ransomware.live  "Qilin has just published a new victim : Alter Consultores"
#   ransomlook.io    "Alter Consultores Legales By qilin"
#
# The first hits "victim" at weight 3 and lands in HIGH. The second matches no
# keyword at all, so it scored 0, was tagged "other" and was hidden from the
# site as noise -- 36 of ransomlook's 40 posts, against 0 of 40 for the tracker
# reporting the same events. No vocabulary fix reaches "Alter Consultores
# Legales By qilin"; the victim and gang names are the whole post, and next
# week they are different names. What is knowable is the feed: every item in
# it is a ransomware gang publishing a victim.
#
# So these two sources carry their topics and a score floor as roster data.
# The floor is 3 because that is what the identical event already scores when
# it arrives worded as prose -- it makes the two trackers agree rather than
# introducing a new judgement. The cost is that a site announcement in one of
# those feeds would be scored as a victim posting; that is the right trade
# against hiding nine in ten real victim disclosures, but it is why this stays
# limited to feeds that publish one kind of row and is not a general mechanism.
SOURCE_TOPICS = {a["handle"]: a["topics"] for a in ALL_ACCOUNTS if a.get("topics")}
SOURCE_FLOOR = {a["handle"]: a["floor"] for a in ALL_ACCOUNTS if a.get("floor")}

# The same argument as SOURCE_FLOOR, one step weaker. Two sources mark their own
# alerts in a format no keyword rule reads, and both markers turned out to be
# perfect predictors of "worth showing" across the whole feed:
#
#   campuscodi       "Risky Bulletin: Russia starts blocking DoH and DoT"
#   DarkWebInformer  "‼️🇦🇷 Argentine Hardware Wallet Retailer Allegedly Exposed"
#
# 5 posts open with "Risky Bulletin:" and 6 carry the U+203C marker; the
# labelling census says all 11 should be shown, and the rules were hiding 5 of
# them -- a newsletter headline about DoH blocking contains no security keyword
# at all, and neither does a wallet retailer being "Exposed". This is not a
# guess about what the words mean; it is the publisher stating that this row is
# an alert, in the one channel a keyword lexicon cannot see.
#
# The floor is 1, not 3, and the difference is the whole point: 1 clears the
# noise threshold and nothing more, so these posts become visible without
# ranking above a CVE advisory. SOURCE_FLOOR's 3 is earned by feeds where every
# row is a victim disclosure; "the author flagged it" earns visibility only.
#
# Applied through the same max() as SOURCE_FLOOR, which puts it below the
# marketing gate on purpose: if DarkWebInformer ever marks its own product
# announcements with ‼️, scoring_gate() still returns 0 and the post stays
# hidden. A source's format convention is evidence, not an override.
SOURCE_ALERT = {a["handle"]: re.compile(a["alert"], re.I)
                for a in ALL_ACCOUNTS if a.get("alert")}

# Shared by the tag rule and the signal rule below. Written once because the
# first version of this had the charging vocabulary in the tag only, so
# "US charges 17 members of the Mabna Institute" came out tagged
# lawenforcement with a score of 0 -- labelled and still hidden, which is the
# worst of both.
LAW_ENFORCEMENT_SRC = (
    r"arrest(ed|s)?\b|indict(ed|ment)?|charge[sd]?\s+(\d+|with|against)|"
    r"extradit|takedown|taken down|dismantl|seiz(ed|ure|ing)|sanction(ed|s)\b|"
    r"law enforcement|europol|interpol|\bnca\b|justice department|\bdoj\b|"
    r"operation \w+ (took|seized|targeted)|"
    r"逮捕|起訴|查扣|扣押|制裁|引渡|執法(單位|機關)|搜索票")

TAG_RULES = [
    ("ransomware", re.compile(r"ransom|勒索", re.I)),
    # "stole" as well as "stolen": a leak-site listing reads "they've stole
    # 73gb of data", which the past participle alone did not reach.
    ("breach", re.compile(r"breach|leak|stol(e|en)\b|exfiltrat|\bdump\b|database.{0,20}(sale|sold|expos)|"
                          # "Customer File Offered", "Applicant Data on 142,653 Users
                          # Shared on a Forum" -- DarkWebInformer's whole headline
                          # format, which said "breach" without any of the words above
                          r"(customer|client|user|employee|applicant|patient|student|citizen|account|staff)s?\s+"
                          r"(data|records?|files?|tables?|accounts?|information|documents?)\b|"
                          r"\b(data|records?|databases?|files?|tables?|documents?|profiles?)\b.{0,40}"
                          r"\b(shared|offered|advertised|circulating|up for sale)\b|"
                          r"\bexposing\b.{0,50}(data|records?|users?|customers?|credentials?|officials?|flags?)|"
                          r"外洩|洩漏|個資|竊取", re.I)),
    # "on a cybercrime forum" is the phrase DarkWebInformer ends almost every
    # listing headline with, and it was reaching this tag through none of the
    # patterns below. It looked covered because "darkwebinformer.com" in the
    # post's own link was being read as the topic "darkweb"; once classify()
    # stopped scoring URLs, 7 listings that name the forum they appeared on were
    # left with no market or darkweb tag at all. The tag was right by accident
    # and is now right on purpose.
    ("market", re.compile(r"(cyber ?crime|criminal|hacking|hacker)\s+forum|"
                          r"darknet market|dark ?web market|underground (market|forum)|for sale|selling access|marketplace|"
                          # a dataset "Shared on a Forum" or "as a One Time Sale" is
                          # a market listing however politely it is worded
                          r"\b(shared|offered|advertised|posted|sold|available)\s+(for\s+)?"
                          r"(free\b|on\s+(a\s+)?(forum|marketplace|market|telegram))|"
                          # a price is the least ambiguous market signal there is
                          r"\b(offered|advertised|sold|selling|sells|priced|available)\s+(for|at)\s+"
                          r"(?:[$€£]\s?\d|\d[\d,.]*\s*(?:euros?|usd|dollars?|btc|xmr|bitcoin|eth)\b)|"
                          r"one[- ]time sale|地下論壇|販售|出售", re.I)),
    ("malware", re.compile(r"malware|stealer|botnet|trojan|\brat\b|loader|backdoor|spyware|"
                           # "ToxC2" has no word boundary before the c2, so the
                           # framework's own name missed; the phrase does not.
                           r"command[- ]and[- ]control|command channel|\bc2\b|\bc&c\b|"
                           r"惡意程式|惡意軟體|木馬|殭屍網路|後門|間諜軟體", re.I)),
    # The generic words below ("vulnerab", "exploit", "patch") appear in
    # commentary about vulnerabilities. The named flaw classes that follow only
    # appear in actual advisories -- and they are how TWCERT/CC writes every one
    # of its entries ("鎧應科技｜CAYIN CMS - Missing Authentication"), so all of
    # them were untagged and hidden as noise on a Taiwan-focused dashboard.
    ("vuln", re.compile(r"\bcve-\d|vulnerab|exploit|0.?day|zero.?day|\bpoc\b|patch(es|ed)?\b|"
                        r"(sql|command|code|template|ldap|xpath)\s+injection|"
                        r"cross.site (scripting|request forgery)|\bxss\b|\bcsrf\b|\bssrf\b|\bxxe\b|"
                        r"(path|directory)\s+traversal|arbitrary (file|code|command)|"
                        r"privilege escalation|(authentication|authorization)\s+bypass|"
                        r"(missing|improper|insecure|broken)\s+"
                        r"(authentication|authorization|access control|permission)|"
                        r"insecure direct object reference|\bidor\b|"
                        r"(insecure )?deserialization|buffer overflow|out.of.bounds|use.after.free|"
                        r"hard.?coded (credential|password|key)|information disclosure|open redirect|"
                        r"漏洞|零時差|修補|注入|跨站(腳本|指令碼|請求偽造)|路徑(穿越|遍歷)|"
                        r"任意檔案|權限提升|驗證繞過|緩衝區溢位|資訊洩漏", re.I)),
    ("darkweb", re.compile(r"\.onion\b|onion (service|site|link|domain)s?|tor (hidden|network|browser)|hidden service|dark ?web|darknet|暗網|深網", re.I)),
    # PhaaS contains neither "phish" nor "as a service" spelled out; it is
    # standard vendor-research shorthand and was matching nothing.
    ("phishing", re.compile(r"phish|smishing|vishing|credential harvest|fake login|\bphaas\b|"
                            r"釣魚|偽造登入", re.I)),
    ("apt", re.compile(r"\bapt(?:-?\d+)?\b|advanced persistent|nation[- ]state|state[- ]sponsored|"
                       # "China-nexus operation", "shared TTPs" -- how threat-intel
                       # research names a state-aligned actor without saying "APT"
                       r"\bttps?\b|tactics,? techniques|[a-z]+-nexus\b|state[- ](linked|aligned|backed)|"
                       r"進階持續性威脅|國家級|國家支持|駭客組織", re.I)),
    ("ddos", re.compile(r"\bddos\b|distributed denial|denial.of.service|booter|stresser|阻斷服務", re.I)),
    ("credential", re.compile(r"credential|password|login data|combo list|account(s)?.{0,20}(sale|sold|leak)|帳密|密碼|登入資料", re.I)),
    # "the sale of RDP and VPN access" is an access-broker listing that matched
    # nothing here: the verb and the noun are separated by the protocol names, so
    # "selling access" cannot reach it. Naming the protocol is what makes this
    # safe -- "VPN access" in a post is access to something, whereas a bare
    # "access" is any English sentence.
    ("access", re.compile(r"initial access|selling access|access broker|rce\b|remote code execution|intrusion|"
                          r"\b(rdp|vpn|ssh|citrix|webshell|domain admin)\s+access\b|"
                          r"初始存取|遠端(程式碼|代碼)執行|入侵", re.I)),
    ("crypto", re.compile(r"wallet|cryptocurrency|crypto.{0,20}(theft|stolen|heist)|drain(ed|ing)?\b|"
                          r"crypto ?(mining|jacking)|coinminer|\bxmrig\b|挖礦|"
                          r"加密貨幣|虛擬貨幣|錢包", re.I)),
    ("incident", re.compile(r"cyber ?attack|security incident|compromis|hacked|data wiper|disrupt(ed|ion)|unauthorized access|資安事件|遭駭|未授權存取|入侵|攻擊", re.I)),
    ("supplychain", re.compile(r"supply chain|dependency confusion|malicious package|\bnpm\b|\bpypi\b|software package|供應鏈|惡意套件", re.I)),
    ("ai", re.compile(r"AI security|artificial intelligence|\bLLM\b|language model|AI model|AI agent|model.{0,20}sandbox|人工智慧|語言模型", re.I)),
    ("fraud", re.compile(r"scam|carding|fraud|money mule|romance scheme|investment scheme|詐騙|洗錢|人頭帳戶|投資騙局", re.I)),
    # Arrests, takedowns, indictments and sanctions were a category the tag set
    # simply did not have, so Operation Endgame server seizures and the charging
    # of a state-contracted actor both came out as "other" and scored 0.
    ("lawenforcement", re.compile(LAW_ENFORCEMENT_SRC, re.I)),
]
TAG_ORDER = [tag for tag, _ in TAG_RULES]

# Security-signal scoring: 0 = no security relevance (hidden by default
# on the site), >=3 = high-priority intel (badged and sorted first).
#
# Two additions below -- "\brat\b" at weight 1 and a bare "\bdump\b" at weight 2
# -- come from a check worth repeating whenever recall stalls: which words does
# TAG_RULES know that these rules do not? A post tagged "malware" and scored 0 is
# the same defect LAW_ENFORCEMENT_SRC was written to end, and it was still
# happening -- "Millenium: A RAT Rewritten, A Threat Multiplied" was tagged
# malware by \brat\b and scored 0, and the two GossiTheDog posts about the
# TeamPCP dump were tagged breach by \bdump\b and scored 0. Both words already
# existed in this file, one line up, deciding the other half of the question.
#
# The check generates candidates; it does not license them. "scam|fraud|carding"
# is the third word the same comparison turned up, and it was measured and
# rejected: over the 453 visibility labels it buys 2 false negatives and pays 3
# new false positives, taking corpus precision from 0.8575 to 0.8487 and active
# precision from 0.9212 to 0.9069. Vendor blogs discuss fraud in the abstract far
# more often than they report one. The two words kept cost nothing on the same
# measurement; parity was the reason to look, not the reason to keep.
#
# "stol(e|en)\b" at weight 2 is the fourth and was rejected the same way. The
# breach tag below carries it and names the GossiTheDog TeamPCP post in its
# comment, so parity flagged it; measured, it recovers 0 false negatives and pays
# 4 new false positives (0.8607 -> 0.8512 corpus precision), all four of them
# @vxunderground writing about their own life -- "just stole my credit card",
# "these people have stolen from us". Theft is ordinary English in a way "dumped"
# is not, and a tag that is merely wrong costs a reader one glance while a signal
# that is wrong puts the post on the page. That is the asymmetry that lets the
# same word be right in TAG_RULES and wrong here. The post that prompted the look
# is fixed instead by the critical floor in score_post().
#
# Closing that gap wholesale -- every word that earns a tag also scoring 1 -- was
# measured once the gap was noticed again, and the census answered it. Of the 12
# hidden posts carrying a real tag, the human wanted 11 of them hidden and 1
# shown, so the sweep trades 11 true negatives for 1 true positive. The gap is
# not a bug; it is this asymmetry doing its job twelve times.
#
# A list of threat-actor and malware-family names is the fifth, and the reason it
# was rejected is worth more than the list would have been. Three of the eight
# remaining visibility false negatives are named-threat headlines -- GroupIB's
# "Tortoiseshell: New Toolset and Operational Infrastructure Exposed" and "RedHook
# Returns with a Dangerous Upgrade", and Gi7w0rm on a MageCart campaign -- and a
# 79-name lexicon written from general knowledge does recover all three and costs
# nothing: 0.8607 -> 0.8619 corpus precision, 0.9748 -> 0.9842 recall, no new
# false positives. The hold-out is what killed it. Delete the three names that
# earn those three posts and every one of those figures returns to baseline
# exactly, because 20 of the 79 names ever fire on the 469-post corpus and the
# other 17 that do fire land on ransomlook and ransomwarelive victim rows that
# already score 3 without anyone knowing who Qilin is. So the measured value of
# the list is three posts matched by three names, and the maintenance is 79 names
# that go stale on a schedule nobody controls -- three hardcoded exceptions with
# seventy-six lines of upkeep attached, which is the objection that stopped
# SOURCE_COUNTRY too.
#
# Giving GroupIB_TI a SOURCE_FLOOR of 1 was measured as the alternative, since
# two of the three posts are theirs and the source has no floor. It recovers
# three and pays seven new false positives, dropping corpus precision to 0.8455
# and active precision from 0.9237 to 0.8996: "8 Questions to Ask Before Choosing
# an Incident Response Retainer" and four instalments of a series called "One
# Adversary" are what a vendor blog publishes between its research, and a floor
# cannot tell a research post from a sales post because the floor is the source.
#
# "toolset", "operational infrastructure", "dwell time", "web skimming" and
# "carddata" were each measured as the durable phrasing the lexicon was standing
# in for, and each fires on exactly 1 of 469 posts -- the same post, in most
# cases. A rule that matches one post is that post's name spelled at greater
# length, so they were rejected as the list was. "toolset" is the one worth
# naming: a vendor writing "our toolset" is prose MARKETING_RX does not cover, so
# the word carries a false-positive risk this corpus is too small to have shown
# yet, against a benefit of one post it has.
#
# "campaigns?" at weight 1 below is the only candidate of the eight that behaved
# like a rule rather than an exception -- it fires on 28 posts and 26 of them are
# ones the human wanted -- and it is the only one kept. It recovers Gi7w0rm's
# MageCart post and takes recall from 0.9748 to 0.9779 (active 0.9664 -> 0.9706)
# with precision up a hair in both scopes. The 28th is @MonThreat announcing a
# blog about a campaign, and it stays at 0 because scoring_gate() calls it
# marketing without an incident before any of these weights are summed; that
# gate, not the word list, is what makes a word this common safe to score.
#
# What that leaves broken, on purpose: "RedHook Returns with a Dangerous Upgrade"
# contains no security vocabulary whatsoever, only a proper noun and an adjective.
# Nothing short of knowing the name reaches it, knowing the name is what was just
# rejected, and one post out of 469 is the price. ThreatActorNameTests in
# tests/test_fetch_feed.py pins that decision so the next person to reach for a
# lexicon finds this comment rather than rediscovering it.
SIGNAL_RULES = [
    (3, re.compile(r"\bcve-\d{4}-\d+|\biocs?\b|ransom|data (leak|breach)|victim|\.onion\b|zero.?day|\b0.?day\b|"
                   # A named organisation's customer/user data being offered is a
                   # breach disclosure, whether or not the word "breach" is used.
                   # Without this, "Applicant Data on 142,653 Users Offered as a One
                   # Time Sale" scored 0 and was hidden from the site as noise.
                   r"\b(customer|client|user|employee|applicant|patient|student|citizen|staff|account)s?\s+"
                   r"(data|records?|files?|tables?|accounts?|information|documents?|profiles?)\b.{0,60}"
                   r"\b(shared|offered|advertised|sold|for sale|leaked|exposed|dumped)\b|"
                   r"\b(shared|offered|advertised|sold|posted)\s+(for\s+)?"
                   r"(free\b|on\s+(a\s+)?(forum|marketplace|telegram))|"
                   # a dataset with a price on it is a sale, not a rumour
                   r"\b(offered|advertised|sold|selling|sells|priced)\s+(for|at)\s+"
                   r"(?:[$€£]\s?\d|\d[\d,.]*\s*(?:euros?|usd|dollars?|btc|xmr|bitcoin|eth)\b)|"
                   r"勒索|外洩|洩漏|竊取|受害者|暗網|零時差|資料庫.{0,6}(販售|出售|外流)", re.I)),
    (2, re.compile(r"exploit|malware|stealer|botnet|breach|leak(ed|s|age)?\b|dark ?web|darknet|threat actor|"
                   r"credential|compromis|defac|drain(ed|ing)?\b|"
                   r"crypto\w*.{0,30}(theft|stolen|heist)|for sale|selling access|intrusion|"
                   # was "data (sold|dump)": a dump is a dump whether or not the
                   # word "data" precedes it. "the TeamPCP LiteLLM dump" did not.
                   r"data sold|\bdump(ed|s)?\b|"
                   r"persistence|"
                   r"funds .{0,20}stolen|may have been stolen|"
                   # A named flaw class means an actual advisory rather than
                   # commentary, so it sits above the generic "vulnerab" at 1.
                   # The Chinese 漏洞 has always been weighted here; this is the
                   # same specificity in English.
                   r"(sql|command|code|template)\s+injection|cross.site (scripting|request forgery)|"
                   r"\bxss\b|\bcsrf\b|\bssrf\b|(path|directory)\s+traversal|arbitrary (file|code|command)|"
                   r"privilege escalation|(authentication|authorization)\s+bypass|"
                   r"(missing|improper|insecure|broken)\s+(authentication|authorization|access control)|"
                   r"insecure direct object reference|\bidor\b|deserialization|buffer overflow|"
                   # crimeware sold as a service, and mining/C2 infrastructure
                   r"\bphaas\b|\braas\b|\bmaas\b|crypto ?(mining|jacking)|coinminer|\bxmrig\b|"
                   r"command[- ]and[- ]control|"
                   # generic "records advertised" without a named data subject:
                   # real, but weaker than the level-3 pattern above
                   r"\b(data|records?|databases?|files?|tables?|profiles?)\b.{0,40}"
                   r"\b(shared|offered|advertised|circulating)\b|"
                   r"漏洞|惡意程式|惡意軟體|駭侵|入侵|攻擊|木馬|挖礦|殭屍網路|後門|竊密|"
                   r"注入|跨站(腳本|指令碼|請求偽造)|任意檔案|權限提升|驗證繞過|緩衝區溢位", re.I)),
    (1, re.compile(r"vulnerab|phishing|hack(ed|er|ing)|securit|infosec|\bapt\b|threat intel|patch(es|ed)?\b|"
                   r"backdoor|\btor\b|osint|\bddos\b|c2\b|attack|breached|forum post|underground|\brat\b|"
                   # Takedowns, arrests and sanctions are reporting on the threat
                   # actor rather than the threat, and were scoring nothing.
                   + LAW_ENFORCEMENT_SRC + r"|cybercrime|"
                   # The same act by a private party's lawyer rather than a
                   # state, which is why it is here and not in
                   # LAW_ENFORCEMENT_SRC: that constant also decides the
                   # lawenforcement tag, and a company's letter is not policing.
                   # It scores because of what such letters are aimed at here --
                   # "Both Xcancel and Nitter have had cease and desist letter
                   # from Twitter" is this feed's own collection notice, and
                   # Nitter dying already took nine sources out of ACCOUNTS.
                   # Full recall 0.9779 -> 0.9811, active 0.9706 -> 0.9748,
                   # precision up a hair in both scopes, and the one post it
                   # newly shows is the one the census wanted shown.
                   #
                   # It fires on 1 of 556 distinct posts, which is what the
                   # comment above rejected "toolset" and "web skimming" for.
                   # That count is not what disqualified them: europol,
                   # interpol, \bdoj\b, indict, justice department and
                   # charge[sd]? each fire on exactly 1 too, and 25 of the 58
                   # alternatives in this pattern -- the whole Chinese half,
                   # most of the takedown vocabulary -- fire on 0. They are
                   # here for what the feed will meet, not what it has met.
                   # What separates this phrase from "toolset" is the register:
                   # a vendor writes "our toolset" about itself, while nobody
                   # writes "cease and desist" about anything but a legal
                   # demand, and unlike a threat-actor name it does not go stale.
                   #
                   # Measured and rejected in its place: every platform this
                   # feed reads through (SOURCE_DOMAINS plus nitter/mastodon/
                   # twitter) costs active precision 0.9506 -> 0.9317 and newly
                   # shows 9 posts the human hid, all of it Mastodon chatter;
                   # the mirror names alone (nitter|xcancel|lightbrd|bird.makeup)
                   # cost 0.9469 and 2 such posts, because a source's name in a
                   # post says the post mentions the source, not that the source
                   # is in trouble. \bdmca\b, court order, injunction and legal
                   # notice change no figure at all -- they match nothing in 899
                   # rows, so they would be upkeep with nothing behind it.
                   r"cease and desist|"
                   # threat-intel shorthand that carries the whole meaning of a
                   # vendor research headline
                   # "missing authentication" is deliberately absent: the named
                   # flaw classes all score 2 above, and listing one of them here
                   # too would rank it above SQL injection for no reason.
                   r"\bttps?\b|\bopsec\b|[a-z]+-nexus\b|information disclosure|"
                   # A campaign is the unit of coordinated activity every source
                   # here reports in, and the word appeared in this file only in
                   # score_post()'s comment about not outranking one. Weight 1
                   # rather than 2: "campaign" says activity was observed, which
                   # is what "attack" and "phishing" say beside it, while the
                   # weight-2 words name an artifact or a confirmed event. No
                   # Chinese pair is needed -- 攻擊 and 駭侵 already score 2, so
                   # 攻擊行動 was covered before this line existed.
                   r"\bcampaigns?\b|"
                   # No 逮捕/起訴/查扣/制裁 here: LAW_ENFORCEMENT_SRC is composed
                   # into this same pattern above and brings all four in. They
                   # were written out here as well until DeadAlternativeTests.
                   r"資安|修補|更新程式|釣魚|威脅|風險|通報|警訊|防護|資訊洩漏", re.I)),
]

# CRITICAL is decided on the post's lead, not the whole body. These sources
# put the event first and the background after: a campuscodi bulletin is a
# dash-separated list of eleven unrelated headlines and one of them said
# "Gitea bug exploited in the wild" at character 461, and a US reward
# announcement mentioned "31 TB of academic data" at 863 while describing a
# years-old case. Both were pinned as if they were one act-today event. The
# window is generous enough to cover a flag, a headline and its first
# sentence; scale figures deeper in the body still count, but only once the
# lead has established that there is an event at all.
CRITICAL_LEAD_CHARS = 240

# Nouns that make a bare number a claim about scale rather than a price, a
# CVE year or a count of companies named in a listing. The contact-detail nouns
# are here because these listings itemise what was taken -- "25,150 unique email
# addresses * 25,101 phone numbers * 2,755 KYC records" -- and reading only the
# noun "records" would size that breach at 2,755.
COUNTED_NOUNS = (r"records?|users?|customers?|accounts?|rows|clients?|citizens?|"
                 r"subscribers?|patients?|applicants?|employees?|entries|profiles?|"
                 r"e-?mail(?:\s+address)?e?s?|phone\s+numbers?|individuals?|people|"
                 r"persons?|voters?|members?|students?|residents?")

# Counts alone also describe audiences, acquisition prices and legal follow-ups.
# Require a loss/disclosure cue in the same sentence for count-based pins only.
SCALE_RULES = (
    re.compile(r"\b\d{2,3}(\.\d+)?\s*(m|million|gb|tb)\b.{0,40}(records?|users?|customers?|rows|data)", re.I),
    # 320K records / 250 terabytes dumped -- units the numeric rule missed
    re.compile(r"\b\d{1,4}(\.\d+)?\s*(k|thousand|million|billion|gb|tb|gigabytes?|terabytes?)\b.{0,40}"
               r"(records?|users?|customers?|rows|data|files?|databases?)", re.I),
    # "142,653 Users" -- a plain grouped count, which every unit-based rule
    # above misses. Scale is then judged by CRITICAL_COUNT_FLOOR, so this rule
    # reaches the small leaks too and the floor is what sorts them out.
    re.compile(r"\b\d{1,3}(?:,\d{3})+\s*\+?\s*(?:unique\s+)?(?:" + COUNTED_NOUNS + r")\b", re.I),
)
LOSS_CUE_RX = re.compile(
    r"\b(?:breach(?:es|ed)?|leak(?:s|ed|ing)?|expos(?:e[ds]?|ing|ure)|"
    r"stolen?|theft|hack(?:ed|ing)|compromis(?:e[ds]?|ing)|exfiltrat\w*|dump(?:s|ed|ing)?|"
    r"for sale|offered for|advertised as|shared on a forum|sold)\b", re.I)
SENTENCE_BREAK_RX = re.compile(r"[!?;\n]|\.(?!\d)")
# Strip the amount, never the entire headline. A fine and a separate new
# disclosure can coexist. Keep decimal and grouped amounts together.
_AMOUNT = r"\d[\d,]*(?:\.\d+)?(?:\s*(?:million|billion|thousand|bn|mn|[mk]))?\b"
_CURRENCY = r"(?:USD|EUR|GBP|KRW|TWD)"
MONEY_RX = re.compile(
    rf"(?:[$€£₩¥]|\b{_CURRENCY}\b)\s*{_AMOUNT}|"
    rf"\b{_AMOUNT}\s+(?:{_CURRENCY}|dollars?|euros?|pounds?|won)\b", re.I)
MISSED_NOTICE_RX = re.compile(
    r"\b(?:(?:never|not)\s+(?:told|informed|notified|warned|tell|inform|notify|warn)|"
    r"failed to (?:tell|inform|notify|warn))\s+(?:the\s+)?(?:over\s+)?$", re.I)


def has_scale_incident(text):
    for sentence in SENTENCE_BREAK_RX.split(MONEY_RX.sub(" ", text)):
        if not LOSS_CUE_RX.search(sentence):
            continue
        for rule in SCALE_RULES:
            for match in rule.finditer(sentence):
                if not MISSED_NOTICE_RX.search(sentence[:match.start()]):
                    return True
    return False


# Posts that read as a victim disclosure or a data sale are the highest
# value intel; only these concrete phrases can enter CRITICAL.
CRITICAL_RULES = [
    re.compile(r"claims?\s+\d+\s+victims?|added\s+to\s+(the\s+)?(leak|victim)|listed\s+on\s+.{0,25}leak site", re.I),
    # The noun and the verb are rarely adjacent in a headline: "Client Accounts
    # and Property Files Shared Free on a Forum", "CRM Data Allegedly Leaked",
    # "Database Allegedly Offered for Sale". Requiring "records for sale" back
    # to back left nine real victim headlines at HIGH, two of them labelled as
    # pins by hand. The gap cannot cross a sentence boundary.
    re.compile(r"\b(database|records?|accounts?|credentials?|files?|data)\b[^.!?]{0,40}?"
               r"\b(for sale|on sale|being sold|offered\s+(?:for|as)|put\s+up\s+for\s+sale|"
               r"shared\s+free|leaked|exposed)\b", re.I),
    # "Alleged Sale of 5TB Lucid Motors Engineering Data Archive" -- the object
    # comes after the verb here, so the rule above cannot reach it.
    re.compile(r"\b(sale|leak|dump)\s+of\b.{0,40}?\b(data|database|records?|archive)", re.I),
    re.compile(r"(dump(ed|ing)?|exfiltrat\w*)\s+(over\s+)?\d[\d,.]*\s*(gb|tb|gigabytes?|terabytes?)", re.I),
    # persistent/admin access to a named target being sold is a live compromise.
    # Bare "claims access to" is deliberately absent: an offer to sell access is a
    # live compromise, a reporter writing that an actor "claims access to PII"
    # is a claim about data. That one word pinned both UAE lookup-service posts,
    # neither of which had any other critical phrase.
    re.compile(r"(offering|selling|sells?)\s+(persistent\s+|admin\w*\s+|initial\s+)?access\s+to", re.I),
    # ...but "claims" *is* allowed once the access is qualified, which is the
    # distinction the two posts actually turn on: "Claims Persistent
    # Administrative Access to <government ecosystem>" is a live compromise,
    # "Claims Access to Full UAE Citizen PII Database" is a claim about a dataset.
    # Feed-wide this qualified form matches nothing the rule above already had.
    # A new ransomware operation recruiting affiliates is the start of a wave of
    # intrusions, not a claim about one victim, and the maintainer pins it: the
    # 2026-09 labels pinned both reports of the Moondancer launch (#2 and #22,
    # ruled 2026-09-25). A shape, not a group name -- the names list stays
    # rejected. Thin evidence, stated rather than hidden: over the whole
    # 2026-09-25 corpus this phrase matches exactly those two posts, both about
    # one event, and nothing in the live feed; it moves no visibility decision.
    # Same footing as "cease and desist" in SIGNAL_RULES. The monthly labels
    # are what will say whether it generalises.
    re.compile(r"\brecruit\w*\s+(?:new\s+)?(?:ransomware\s+)?affiliates?\b|"
               r"\baffiliate\s+(?:program(?:me)?|recruitment)\b", re.I),
    re.compile(r"\b(?:claim\w*|obtain\w*)\s+(?:to\s+have\s+)?"
               r"(?:persistent|root|admin\w*|initial|super\w*)[- ]?(?:level\s+)?access\b", re.I),
    # "Claims Massive Breach of Defense Contractor IMCO Group". The target must be
    # capitalised, and that carries the whole rule: a *named* victim is an event,
    # while "breach of trust" or "breach of the agreement" is not. Case matters
    # here, so this one pattern is deliberately not re.I -- with the flag on,
    # [A-Z] matches anything and the rule fires on any sentence about a breach.
    re.compile(r"[Bb]reach(?:ed)?\s+of\s+(?:the\s+)?[A-Z\d]"),
    # an advisory about a flaw already under attack is act-today material
    re.compile(r"(actively (being )?exploited|exploited in the wild|under active (attack|exploitation))", re.I),
    re.compile(r"(資料庫|個資|筆資料|帳號).{0,12}(外洩|洩漏|販售|出售|外流)", re.I),
    re.compile(r"(?:聲稱|宣稱).{0,30}(?:受害者|外洩|洩漏|販售|出售)", re.I),
    re.compile(r"\d+(?:\.\d+)?\s*(?:萬|億|百萬|千萬)\s*(?:筆|名|個)?.{0,20}(?:資料|紀錄|記錄|帳號|用戶|客戶).{0,20}(?:外洩|洩漏|販售|出售|外流)", re.I),
]

# Vendor marketing reads like intel to keyword rules; these phrasings
# never describe a concrete incident, so they cannot reach CRITICAL.
#
# The two additions at the end are the content-marketing register rather than the
# event-marketing one everything above them describes. Every phrasing above sells
# attendance -- a webinar, a booth, a CFP -- and @GroupIB_TI's blog does not do
# that, so all five of its false positives walked straight through: "10
# Cybersecurity Priorities for E-Commerce Teams This Year" and "Brace Before The
# Impact: 7 Signals Your Organization Needs A Cybersecurity Services Retainer"
# scored on the word cybersecurity, and the two "How <a product> <verb>s ..."
# headlines scored on compromise/compromised. A source floor was measured as the
# alternative and rejected (see SIGNAL_RULES): a floor cannot tell this genre
# from the research the same account publishes, because the floor is the account.
#
# Both are shapes, not vocabulary. The listicle is a count, up to two adjectives
# and an enumerated noun -- no incident report is titled "8 Questions to Ask
# Before Choosing an Incident Response Retainer". The capability claim is a
# product noun as the subject of a present-tense verb, which is a vendor writing
# about what its own thing does; an incident report puts the attacker in that
# position and the verb in the past ("how attackers abused the platform"), so it
# does not match. Measured over the 469-label corpus: 5 posts matched, all five
# labelled hide, 4 of them currently visible. Full precision 0.8611 -> 0.8708,
# active-source precision 0.9240 -> 0.9390, recall unchanged in both scopes and
# the priority and Taiwan tasks untouched.
#
# Measured and rejected, so that each is re-argued rather than re-added:
#   * "\bretainer\b" -- 2 posts, both already caught by the listicle shape. A
#     word that recovers nothing is upkeep.
#   * "your (SOC|organi[sz]ation|business|team)" -- 1 unique post, on a retired
#     source. It also reads the register backwards: addressing the reader
#     directly is what an *advisory* does ("if your organization runs X, patch
#     today"), and the source that writes those is the one with the most false
#     negatives already.
#   * "is (quietly )?becoming" -- 2 posts, 1 unique. A reporter writes it about a
#     threat actor; this is one headline spelled at greater length.
#   * the bare "how ... <present-tense verb>" form without the product noun --
#     five of its eight verbs matched nothing in 469 posts, and the two that
#     worked matched one post each. "How LummaStealer detects sandboxes" is
#     research and would have been zeroed by it.
#   * "^\d{1,2}\s+[A-Z]", a headline opening with a count -- it matches "77
#     Diamonds Customer File Offered With Home Addresses and Appointment
#     Budgets", a real leak listing for a company whose name starts with a
#     number. Marketing also vetoes is_critical(), so that would not have
#     demoted the post, it would have taken it out of the pin set.
#
# Four alternatives were removed for matching nothing the rest of the pattern
# did not already match, which is the same "recovers nothing is upkeep" call as
# \bretainer\b above -- except these recovered nothing by construction, not by
# measurement: 立即報名, 會議報名 and 報名連結 all contain 報名, which is an
# alternative on its own, and "our latest (podcast|blog)" restated the "podcast"
# of "our (latest|new) (podcast|episode|report)". Its "blog" was the only part
# that earned its place and moved into that group, which is why the group now
# reads (podcast|episode|report|blog) and now also admits "our new blog". Zero
# outcome changes over all 430 feed posts and all 469 corpus posts -- score,
# gate, is_critical, tags and countries compared one by one. The same sweep found
# fifteen more in SIGNAL_RULES, TAG_RULES and COUNTRY_RULES, and
# DeadAlternativeTests now keeps every pattern in this file clear of them: an
# alternative that matches only what its neighbours match is a second definition
# of one rule, and this pattern alone is 50 rules in one string.
MARKETING_RX = re.compile(
    r"#threatvision|our (platform|solution|report)|learn more|register now|"
    r"webinar|summit|book a demo|contact us|actionable intelligence|"
    r"visibility, context|stay (informed|secured)|訂閱|報名|研討會|白皮書|"
    r"歡迎參加|高峰會|講座|工作坊|感謝(蒞臨|參觀)|活動現場|"
    r"攤位|展位|早鳥優惠|\bcfp\b|call for papers|"
    r"submit now|register start|registration (?:for .{0,40})?(?:is )?(?:open|opens|now)|"
    r"event registration|participation fee|countdown|don't miss|"
    r"join .{0,30}session|meet teamt5|exhibiting|visit (us|our booth)|we're curious|"
    r"thank you|see you at|hear from the front lines|"
    r"grab your spot|live session|upcoming (live |web)?session|save your seat|"
    r"our (latest|new) (podcast|episode|report|blog)|listen (now|here)|read more at|"
    r"\b\d{1,2}\s+(?:[a-z][\w-]*\s+){0,2}"
    r"(?:signals|priorities|ways|reasons|steps|tips|lessons|trends|predictions|"
    r"takeaways|myths|questions|mistakes|best practices)\b|"
    r"\bhow\s+(?:[\w'’-]+\s+){0,4}?[\w'’-]*"
    r"(?:protection|tokeni[sz]ation|automation|analytics|platform|solution|"
    r"service|suite|engine|orchestration)s?\s+"
    r"(?:predicts|identifies|detects|protects|prevents|prioriti[sz]es|delivers|"
    r"enables|helps)\b", re.I)


# A leak of 2,589 records is real and belongs in the feed, but pinning it
# above a 142,653-user sale makes the pin meaningless. Only an explicitly
# stated magnitude vetoes: "customer database exposed" names no number and
# stays CRITICAL, because an unstated scale is not a small one.
CRITICAL_COUNT_FLOOR = 10_000
# Up to two words may sit between the figure and the noun it counts ("1.9
# Million French Customers", "13.7 Million Chilean voter records"). The window
# is deliberately short: this expression only ever *removes* pins, so failing to
# recognise a magnitude keeps a post CRITICAL, while misreading a price as a
# record count would silently drop a real mass leak.
MAGNITUDE_RX = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*\+?\s*"
                          r"(k|thousand|m|mn|million|bn|billion)?\b"
                          r"(?:\s+[A-Za-z][\w'’-]*){0,2}?\s+(?:" + COUNTED_NOUNS + r")\b", re.I)
MULTIPLIER = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6,
              "bn": 1e9, "billion": 1e9}
# A byte figure is counted as clearing the floor rather than converted: 600 GB
# of stolen files is unambiguously mass data, but there is no honest number of
# records to divide it into.
BYTES_RX = re.compile(r"\b\d+(?:\.\d+)?\s*(?:gb|tb|pb|gigabytes?|terabytes?|petabytes?)\b", re.I)


def stated_magnitudes(text):
    """Every magnitude the text explicitly claims, normalised to a count."""
    text = MONEY_RX.sub(" ", text or "")
    found = [float(m.group(1).replace(",", "")) * MULTIPLIER.get((m.group(2) or "").lower(), 1)
             for m in MAGNITUDE_RX.finditer(text)]
    found.extend(float(CRITICAL_COUNT_FLOOR) for _ in BYTES_RX.finditer(text))
    return found


def has_incident_phrase(text):
    """Whether the post contains a concrete incident phrase anywhere.

    Kept separate from is_critical() on purpose. This one answers "is there any
    incident behind this prose", which is what the marketing cap in score_post
    needs; is_critical() answers the much narrower "is this post one act-today
    event", and only it applies the lead window and the scale floor. Collapsing
    the two would either un-cap marketing or start pinning digests again.
    """
    return any(rx.search(text or "") for rx in CRITICAL_RULES) or has_scale_incident(text or "")


# The ways these sources say "someone says so". \balleged\b missed "allegedly",
# the most common form of it in the feed, and a listing does not always use the
# word at all: "Offered for 1,000 Euros", "Advertised as a Complete Database",
# "lists what appears to be Alation ... saying they've stole 73gb of data".
UNVERIFIED_RX = re.compile(
    r"\b(?:claim\w*|alleg\w*|reportedly|purported\w*|for sale|selling|offered|"
    r"advertis\w*|appears? to be|saying (?:they|it)|shared (?:free )?on)\b|"
    r"聲稱|宣稱|據稱|疑似", re.I)


def evidence_status(text, handle=""):
    """Conservative triage cues, never an assertion of independent verification."""
    lead = (text or "")[:CRITICAL_LEAD_CHARS]
    if re.search(r"\b(?:denies?|denied|debunks?|no evidence of|did not suffer|not (?:a |been )?(?:breach|breached|hacked))\b|否認|並未遭|未發生|不實傳聞", lead, re.I):
        return "disputed"
    if re.search(r"\b(?:historical|resurfaced|old (?:data|breach)|last year|years? ago|previously leaked|retrospective)\b|舊資料|歷史事件|去年|回顧", lead, re.I):
        return "historical"
    if handle.lower() in {"ransomlook", "ransomwarelive"} or UNVERIFIED_RX.search(lead):
        return "unverified_claim"
    return "needs_verification"


def is_critical(text, handle=""):
    """CRITICAL, and so pinned: an incident in the lead that is not only a claim.

    The 2026-09 labels were the first to ask whether an unverified claim of
    scale deserves a pin, and the maintainer's answer is no: none of the five
    record-count claims the rules pinned (1.6M loan records, 105K pension
    records, TeamPCP 73GB, Ele.me 400M, ZoomInfo 185M) was pinned by hand. A
    forum listing is a lead to verify, not an act-today event, so it stays
    HIGH -- visible and ranked -- and the pin is left to what is not in
    dispute: a flaw exploited in the wild, a disclosure by the affected party.
    """
    return is_critical_incident(text) and evidence_status(text, handle) != "unverified_claim"


def is_critical_incident(text):
    """A concrete incident phrase in the post's lead, not just dense security
    vocabulary -- vendor marketing is dense too. This is the reading before
    is_critical()'s evidence veto, and the one score_post() floors on."""
    if MARKETING_RX.search(text) or evidence_status(text) in {"disputed", "historical"}:
        return False
    lead = (text or "")[:CRITICAL_LEAD_CHARS]
    if not has_incident_phrase(lead):
        return False
    # Scale is read from the whole post, not the lead. Only the *event* has to be
    # in the lead; these listings itemise the haul further down, and scoping the
    # veto to the lead as well made the outcome depend on where the window
    # happened to fall -- widening it from 240 to 280 characters demoted one post
    # and promoted none, which is not a threshold anyone can reason about.
    magnitudes = stated_magnitudes(text)
    if magnitudes and max(magnitudes) < CRITICAL_COUNT_FLOOR:
        return False
    return True


MENTION_RX = re.compile(r"@\w+")
HASHTAG_RX = re.compile(r"#\w+")
# Two jobs, two patterns, and they are deliberately not the same one.
#
# This one rewrites a citation into the words a reader would count, and it must
# consume the URL to the next whitespace precisely because a partial consume is
# the failure mode -- see the split-link bug documented at SPAN_TAG, which is
# how a 30-character slice of a slug came to be scored as prose.
#
# IOC_URL_RX below has the opposite requirement -- it publishes what it matched,
# so it must stop at markup and quoting rather than swallow it.
#
# They used to share the name URL_RX, declared once here and again 60 lines
# down, so the second definition silently won and scoreable_text() had been
# using the observable-extraction pattern for months. Measured before the fix:
# the two disagreed on 2 of 430 posts and changed no score, so this was latent,
# not live. It is the same bug class as the browser's duplicate scoring engine
# -- one rule with two definitions, one of which is a lie -- and
# ShadowedConstantTests now fails on any module-level name declared twice.
#
# The host, the query and the fragment are dropped; the path is kept. Splitting
# the URL that way is the whole rule, and each third was measured:
#
#   * the host is the publisher's name, not a claim. classify() priced this
#     already: of 20 posts once tagged from inside a link, 17 were the string
#     "darkwebinformer.com" read as the topic "darkweb" -- the publisher's own
#     domain tagging its every post, including "No onion. 😭". The last commit
#     rejected scoring source and mirror hostnames for the same reason: a post
#     that names a site says it mentions the site, not that the site is the news.
#   * the path is what the publisher said about the thing, and it is the other
#     3 of those 20 -- "malware" out of a Europol press-release slug that
#     announced the takedown of the SocGholish, Amadey and StealC malware
#     networks, and out of the slug of a Computer Weekly piece on malware used
#     to hack EncroChat. Both readings are right; they were rejected as
#     collateral when host and path were one decision.
#   * the query is machine parameters. It measures zero today and is dropped as
#     a restraint with a named failure: `?utm_campaign=` would otherwise score
#     as `\bcampaigns?\b`, a weight-1 signal, on any shared marketing link.
#
# Hyphens survive the rewrite while `/`, `_` and `.` become spaces, because a
# hyphen is how a slug spells a phrase and two of this file's weight-3 rules
# are spelled with one: `zero.?day` reads "zero-day" out of
# ".../defender-patch-for-shieldbreak-zero-day/", and `\bcve-\d{4}-\d+` would
# stop reading "cve-2026-0075" the moment it became "cve 2026 0075". Word
# boundaries still land where they should, because a hyphen is a non-word
# character: `patch(es|ed)?\b` matches the "patch" in "patch-for".
CITATION_RX = re.compile(r"https?://[^/\s]*(/[^\s?#]*)?\S*", re.I)
SLUG_SEPARATOR_RX = re.compile(r"[_/.]+")


def citation_words(match):
    """A citation's path, spaced out; its host, query and fragment dropped."""
    return " " + SLUG_SEPARATOR_RX.sub(" ", match.group(1) or "") + " "


def scoreable_text(text, citations=True):
    """The words of a post, as opposed to the machinery around them.

    An @handle carries words like "malware" or "underground" without being
    about them, and so does the host half of a citation, so both are removed.
    What a link's path says is kept: see CITATION_RX for which third of a URL
    counts as content and why.

    One function with one documented axis, rather than each caller writing its
    own reading of "the words of this post" -- that divergence is what had
    classify() tagging a post from its publisher's domain name while score_post()
    did not, and what had classify_countries() erasing whole URLs while keeping
    @handles.

    citations=False drops a link's path along with its host, and only
    classify_countries() asks for it, because a country is the one thing a slug
    is measurably no better than the prose at naming. Over the 430-post feed,
    country rules find 8 matches inside citation paths and 6 of them change
    nothing -- the post's own words already named Australia, Britain, the UK and
    China. The decision is therefore worth exactly two country lists, one each
    way:
      * won: a DOJ quote about "QScan" and "QTRouter" names only U.S. victims in
        prose, while its citation reads
        ".../seize-platforms-operated-and-used-china-state-sponsored-hackers".
      * lost: `\\bUSA?\\b` reads the "us" of ".../about-us/corporate/privacy" and
        files an Australian government leak under the United States too.
    A tie goes to the restraint, because the two sides do not recur at the same
    rate. The win needs a publisher to spell a country in a slug and not in the
    headline; the loss needs a URL to contain "us", and "/about-us/", "/en-us/",
    "/us-news/" and an embedded handle like "x.com/RFJ_USA/status/..." are
    furniture every publisher ships. A two-letter initialism cannot survive
    contact with a slug, and it has to stay, because "the US had to approve
    private contractor hacking ops" is prose.

    Countries are also the one output where a wrong answer costs more than a
    missing one: they are what fires the Taiwan alert, whose precision this
    corpus reports at 1.0.
    """
    body = MENTION_RX.sub(" ", text or "")
    return CITATION_RX.sub(citation_words if citations else " ", body)


FIRST_PERSON_RX = re.compile(r"\b(?:I|I['’](?:m|ve|d|ll)|me|my|myself)\b")
# A name, for this purpose: a capitalised word of three letters or more, or an
# initialism of two or more -- Alation, Netscaler, AWS, GTA. Searched inside the
# token rather than matched against the whole of it, so "TeamPCP", "ShieldBreak"
# and "MageCart" count too.
NAME_TOKEN_RX = re.compile(r"[A-Z][a-z]{2,}|[A-Z]{2,}")
# Words and sentence breaks in one pass, so "the first word of a sentence" is a
# position in a single scan rather than a slice of the post per candidate word.
WORD_OR_BREAK_RX = re.compile(r"[.!?\n:]+|[^\W\d_][\w'’-]*")
# The one list in this rule, and a closed one: twelve months and seven weekdays,
# no upkeep and no expiry, because a date is not the name of a victim. It earns
# exactly one post today ("In October I've been doing cybersecurity for 27
# years"), which is the arithmetic that got the 79 threat-actor names rejected in
# SIGNAL_RULES; the difference is that this list cannot grow.
CALENDAR_WORDS = frozenset("""january february march april may june july august
september october november december monday tuesday wednesday thursday friday
saturday sunday""".split())


def names_something(text):
    """Whether the post names a thing, as opposed to talking about a field.

    An incident report has a subject with a name -- Alation, Netscaler, TeamPCP,
    CVE-2026-8452 -- while commentary about the industry has only common nouns:
    companies, ransomware groups, banks. Asking whether a post names *anything* is
    the inverse of the threat-actor list this file measured and rejected: no list
    to maintain, and nothing to expire.

    The sentence-initial word is not a name. "Banks and other financial
    institutions are largely clueless about the operational reality of
    cybersecurity" opens with a capital and names nobody, and exempting that
    position is worth half of what the gate below recovers: without the exemption
    4 of its 8 wins are lost.

    Case-sensitive and English-only by construction, which is a real limit -- a
    Chinese-language post names its victims in characters this cannot see. It is
    only ever read next to FIRST_PERSON_RX, which is English too, so the pair
    never fires on the Chinese-language sources at all.
    """
    sentence_start = True
    for match in WORD_OR_BREAK_RX.finditer(text):
        token = match.group(0)
        if not token[0].isalpha():
            sentence_start = True
            continue
        first, sentence_start = sentence_start, False
        if first or token.lower() in CALENDAR_WORDS:
            continue
        if NAME_TOKEN_RX.search(token):
            return True
    return False


def scoring_gate(text):
    """Why this post's security words do not count as security content, or "".

    Shared by score_post() and classify() because the two used to answer this
    question separately and therefore differently. score_post correctly ruled a
    TeamT5 event invitation to be ad copy and gave it 0, while classify read the
    same sentence and tagged it "apt" -- and a CFP reminder listing the topics it
    wants papers on came out tagged "malware". Feed-wide, 12 hidden posts carried
    a tag asserting a topic their own score had already rejected, and all 12 are
    posts the labelling census agreed should be hidden. One rule with two
    definitions, one of which is a lie: the same shape as the browser's duplicate
    scoring engine and the shadowed URL_RX above.

    Order matters and is load-bearing. The marketing reason is checked first
    because in score_post it beats a source floor while the hashtag reason does
    not -- a leak-site tracker's row still scores its floor if its only signal
    sits in a tag, but promo copy with no incident behind it is worth nothing
    from any source.
    """
    text = scoreable_text(text)
    # Promo copy with no incident behind it is worth nothing to an analyst.
    if (MARKETING_RX.search(text) and not has_incident_phrase(text)
            and not SIGNAL_RULES[0][1].search(text)):
        return "marketing without an incident"
    # A hashtag is a label the author picked for reach, not a statement about an
    # event, and it was being scored as content. "#DarkWeb" on a post asking
    # whether combat robots are the future of warfare was worth 2 points, which
    # was enough to keep it in the feed; the human labelling loop marked exactly
    # that post as one that should have been hidden. It was the only visibility
    # false positive left on an active source when this was written -- and one
    # commit later @DailyDarkWeb was retired, which puts all four posts this gate
    # moves (2 DailyDarkWeb, 1 MonThreat, 1 TeamT5) in the retired set. So its
    # measurable effect on active sources today is zero. It stays because it is a
    # rule about how hashtags work rather than about those four posts, and every
    # source still live publishes hashtags; but the honest reading of the numbers
    # is that this fixed a class, not a currently-observable error.
    #
    # A gate and not a strip, and that distinction is the whole measurement:
    # removing hashtags before scoring also dropped an Argentine municipal
    # access-for-sale listing and a MilleniumRAT writeup out of HIGH, because
    # those posts carry their threat words half in prose and half in tags. So
    # hashtags may still reinforce a signal; they just cannot be the only source
    # of one. Feed-wide this moves 4 posts of 430, all of them normal -> noise
    # and none of them intel: two pieces of AI engagement bait, a certification
    # announcement and one thought-leadership post.
    if (any(rx.search(text) for _w, rx in SIGNAL_RULES)
            and not any(rx.search(HASHTAG_RX.sub(" ", text)) for _w, rx in SIGNAL_RULES)):
        return "signal only in hashtags"
    # Commentary about the industry is not a report about an event. @GossiTheDog is
    # the clearest case in the corpus: 9 of the 46 visibility false positives are
    # his opinion posts, and three of them scored HIGH because "ransomware" is a
    # weight-3 word. "The biggest problem I've had with fighting ransomware over
    # the past 5 years is private cyber companies basically lobbying for nothing to
    # change" is a 3-point post with no victim, no vulnerability and nothing to act
    # on. A career note ("In October I've been doing cybersecurity for 27 years")
    # and a joke about phishing awareness training scored 1 each the same way.
    #
    # Both halves are load-bearing, measured over the 469-label corpus:
    #   * first person alone: fixes 21 false positives and creates 14 false
    #     negatives, because every source writes "I" about its own findings --
    #     "I wrote some detections for CVE-2026-66804 exploitation" is first person,
    #     so is "somebody popped my honeypot with it today".
    #   * names-nothing alone: fixes 12 and creates 23, because a ransomlook victim
    #     row ("Dotlines By qilin") and a TWCERT advisory in Chinese are all name
    #     and no prose.
    #   * together: 8 fixed, 0 broken. Full precision 0.8708 -> 0.8908,
    #     active-source 0.9390 -> 0.9506, recall unchanged in both scopes,
    #     priority and Taiwan untouched. Feed-wide 8 posts move to noise, 4 of them
    #     out of HIGH.
    # The honest reading of those 8: five are @vxunderground, retired, so the live
    # gain is 3 posts on one source. It ships as a shape and not for those three
    # because every source on the roster writes in the first person.
    #
    # The incident-phrase guard measures zero on this corpus and is kept anyway,
    # which is the opposite call from \bretainer\b in MARKETING_RX. The difference
    # is direction: retainer was another way to *fire* and recovered nothing, while
    # this is a restraint. "I can confirm this is being exploited in the wild
    # against my honeypot" is first-person prose that names nothing, and it is the
    # most useful sentence @GossiTheDog writes. It also makes this reason provably
    # unable to unpin a post: is_critical() needs the phrases has_incident_phrase()
    # tests, so a post gated here was never CRITICAL.
    #
    # Rejected, each measured:
    #   * an opinion-vocabulary arm (seems, I think, in my opinion, clueless,
    #     irresponsible, problematic, optimistic) instead of, or beside, the
    #     first-person test: the entire list earns 1 post, through the single word
    #     "clueless", and holding out each of the others changes nothing. One post
    #     is that post's name spelled at greater length.
    #   * a \d{3,} clause in names_something(), on the theory that "400M records"
    #     is a subject: worth nothing in 469 posts, because a post carrying a
    #     number that large names the victim next to it.
    #   * dropping the first-person half for long enough prose (2026-09-24): the
    #     three @GossiTheDog opinion posts that still score say no "I", so "names
    #     nothing, no incident phrase, N or more Latin-script words" was tried. Over
    #     544 labels it fixes 4 (active precision 0.9545 -> 0.9663) and breaks
    #     none -- but those four are 19, 20, 22 and 56 words long, while a report
    #     headline with no name in it ("How attackers abused the payments platform
    #     to reach cardholder data", 10 words, see VendorContentMarketingTests) and
    #     a release notice the census wants shown (13) are right below them. Only
    #     N = 17..19 separates the two, a window that ends at the shortest post it
    #     was fitted to. Not shipped: a length threshold is not what separates
    #     opinion from a headline, and the next shorter opinion or longer headline
    #     would land on the wrong side of it.
    #
    # Unlike the two reasons above, this one's position in this function is not
    # load-bearing -- it and the hashtag reason are both beaten by a source floor
    # and neither can co-occur with a floored source's rows, so the order only
    # decides which string a caller reads back.
    if (FIRST_PERSON_RX.search(text) and not names_something(text)
            and not has_incident_phrase(text)):
        return "commentary without an incident"
    return ""


# The score at which a post is HIGH, read by both tier_for_score() and
# score_post() so that the boundary between "important" and "not" is one number
# in one place rather than two that can drift apart. See the critical floor below.
HIGH_SCORE = 3


def score_post(text, handle=""):
    """Signal strength 0-6. Marketing prose is capped so it stays
    visible but never outranks real reporting."""
    body = scoreable_text(text)
    gate = scoring_gate(body)
    if gate == "marketing without an incident":
        return 0
    score = 0 if gate else sum(w for w, rx in SIGNAL_RULES if rx.search(body))
    # Marketing prose that *does* have an incident behind it stays visible but
    # capped, so a vendor writeup of a real campaign never outranks the campaign.
    # The cap lives here rather than in scoring_gate() because it is a ranking
    # decision, not a claim that the post's security words are fake -- and
    # classify() must keep tagging these posts.
    if MARKETING_RX.search(body):
        score = min(score, 2)
    # A leak-site tracker's rows are victim disclosures whatever words they
    # happen to contain; the floor is applied after the marketing cap because
    # these feeds are machine-generated and have no marketing copy to cap.
    floor = SOURCE_FLOOR.get(handle, 0)
    # ...and a post the publisher marked as an alert clears the noise threshold
    # and nothing more. Below the marketing gate above, deliberately: see
    # SOURCE_ALERT.
    alert = SOURCE_ALERT.get(handle)
    if alert is not None and alert.search(body):
        floor = max(floor, 1)
    # ...and a post this file pins to the top of the site as CRITICAL is worth at
    # least what it takes to be HIGH. Three posts were badged CRITICAL, pinned,
    # and scored as if they were noise, because is_critical() and SIGNAL_RULES
    # were two independent readings of one question -- the same shape as the
    # browser's duplicate scoring engine and classify()'s duplicate gate. Worst
    # of the three was @GossiTheDog's "TeamPCP lists what appears to be Alation
    # on their portal, saying they've stole 73gb of data": red badge, first row,
    # score 0, and the labelling census says it should be shown.
    #
    # The fix is on the score side because is_critical() is the stricter rule of
    # the two -- it demands a concrete incident phrase in the post's lead, refuses
    # marketing outright, and vetoes anything whose stated magnitude is below
    # CRITICAL_COUNT_FLOOR -- so where they disagree it is the vocabulary that is
    # short a word, not the pin that is wrong. All three posts pass it on the
    # phrase: none of them state a magnitude that MAGNITUDE_RX parses. This
    # is a floor and not a rewrite of SIGNAL_RULES for the same reason
    # SOURCE_FLOOR is: it makes the contradiction unrepresentable instead of
    # patching the three posts that happen to expose it today.
    #
    # Measured feed-wide (430 labelled posts) and over both corpus scopes: 3
    # scores move (0->3, 2->3, 2->3), no tier moves, no visibility decision moves,
    # no country list moves, and all six precision/recall figures are identical to
    # four decimal places. That is the expected result and the reason to do it --
    # tier_for_score() already answered "critical" for these posts, so the only
    # things that could change are the printed number, the ranking inside the tier
    # and classify_countries()' score gate, which the GossiTheDog post now clears
    # and gets nothing from because it names no country. This buys no accuracy. It
    # removes a row where the badge and the number contradicted each other, which
    # is worth doing on its own: a reader who compares them learns which one lies.
    #
    # Applied to floor, alongside the source floors, so the marketing gate above
    # still wins: is_critical() independently refuses MARKETING_RX, and feed-wide
    # 0 of the 47 CRITICAL posts have any gate fired, so the two agree today and
    # the ordering is belt-and-braces rather than load-bearing.
    # is_critical_incident(), not is_critical(): an unverified claim loses the
    # pin, not its place among the HIGH posts.
    if is_critical_incident(text):
        floor = max(floor, HIGH_SCORE)
    return max(score, floor)


def tier_for_score(score, critical=False):
    if critical:
        return "critical"
    if score >= HIGH_SCORE:
        return "high"
    if score == 0:
        return "noise"
    return "normal"


# The only observable pattern carrying a prefix, because it is the only one
# something else in this file also needs a URL for. See CITATION_RX above.
IOC_URL_RX = re.compile(r"https?://[^\s<>\"']+", re.I)
CVE_RX = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)
ONION_RX = re.compile(r"\b(?:[a-z2-7]{16}|[a-z2-7]{56})\.onion\b", re.I)
DOMAIN_RX = re.compile(r"(?<![@\w-])(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\b", re.I)
IPV4_RX = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])")
HASH_RX = re.compile(r"\b(?:[a-f0-9]{64}|[a-f0-9]{40}|[a-f0-9]{32})\b", re.I)

# The mirrors and platforms this feed is fetched through.
SOURCE_DOMAINS = {
    "x.com", "twitter.com", "t.co", "nitter.net", "nitter.poast.org",
    "nitter.privacyredirect.com", "nitter.space", "lightbrd.com",
    "mastodon.social", "cyberplace.social", "infosec.exchange",
}

# Reporting infrastructure is not an indicator. Over one month of live
# posts the most frequent "domains" this extractor produced were the
# tracked accounts' own sites (darkwebinformer.com 20, threatmon.io 9,
# teamt5.org 10), the outlets they cite (risky.biz 11, theguardian.com)
# and the platforms they link through (github.com 4, forms.gle 4,
# youtu.be 2, justice.gov 4). Pasting those into a blocklist would break
# the analyst's own tooling, so they are not published as observables.
# Nothing is hidden: every one still appears verbatim in `urls` and in
# the post text -- it is only un-labelled as an indicator.
TRACKED_SOURCE_DOMAINS = {
    "darkwebinformer.com", "dailydarkweb.net", "threatmon.io", "teamt5.org",
    "twcert.org.tw", "group-ib.com", "vx-underground.org", "risky.biz",
    "r136a1.dev", "kktix.cc", "peatix.com", "opensanctions.org",
    "malwaresourcecode.com", "ransomware.live", "ransomlook.io",
    "infostealers.com", "hudsonrock.com",
}
# Law enforcement and public-sector research the accounts link to. The
# .gov/.gob rule below misses these because they sit on ordinary ccTLDs.
GOVERNMENT_DOMAINS = {
    "bka.de", "ega.ee", "europa.eu", "operation-endgame.com", "politie.nl",
}
NEWS_DOMAINS = {
    "404media.co", "apnews.com", "arstechnica.com", "bbc.com", "bbc.co.uk",
    "bleepingcomputer.com", "bloomberg.com", "cnn.com", "computerweekly.com",
    "csoonline.com", "cybernews.com", "cyberscoop.com", "darkreading.com",
    "databreaches.net", "defensescoop.com", "ft.com", "forbes.com",
    "hackread.com", "helpnetsecurity.com", "infosecurity-magazine.com",
    "krebsonsecurity.com", "nextgov.com", "npr.org", "nrk.no", "nytimes.com",
    "politico.com", "reuters.com", "scmp.com", "securityaffairs.com",
    "securityweek.com", "techcrunch.com", "telegraph.co.uk", "theguardian.com",
    "thehackernews.com", "theregister.com", "therecord.media", "theverge.com",
    "washingtonpost.com", "wired.com", "zdnet.com",
}
VENDOR_DOMAINS = {
    "abnormal.ai", "abuse.ch", "adobe.com", "akamai.com", "anthropic.com",
    "any.run", "apple.com", "atlassian.com", "bitdefender.com", "censys.io",
    "checkpoint.com", "cisco.com", "cloudflare.com", "crowdstrike.com",
    "cyble.com", "darktrace.com", "domaintools.com", "dragos.com", "eset.com",
    "flashpoint.io", "fortinet.com", "google.com", "greynoise.io", "hunt.io",
    "huntress.com", "hybrid-analysis.com", "ibm.com", "intel471.com",
    "joesecurity.org", "kaspersky.com", "malwarebytes.com", "mandiant.com",
    "microsoft.com", "openai.com", "paloaltonetworks.com", "proofpoint.com",
    "qualys.com", "rapid7.com", "recordedfuture.com", "redcanary.com",
    "redhat.com", "reliaquest.com", "resecurity.com", "securelist.com",
    "sentinelone.com", "shodan.io", "silentpush.com", "snyk.io",
    "socradar.io", "sophos.com", "team-cymru.com", "tenable.com",
    "trendmicro.com", "urlscan.io", "validin.com", "virustotal.com",
    "vmware.com", "vulncheck.com", "watchtowr.com", "welivesecurity.com",
    "wiz.io", "zscaler.com",
}
# Standards bodies and package registries. In a supply-chain post the
# malicious package name is the indicator; the registry hosting it is not.
REGISTRY_DOMAINS = {
    "cve.org", "crates.io", "first.org", "maven.org", "mitre.org",
    "npmjs.com", "nuget.org", "owasp.org", "packagist.org", "pypi.org",
    "rubygems.org", "sans.org",
}
PLATFORM_DOMAINS = {
    "archive.org", "archive.ph", "bit.ly", "blogspot.com", "bsky.app",
    "buff.ly", "dlvr.it", "forms.gle", "github.com", "gitlab.com",
    "ift.tt", "infosec.exchange", "ioc.exchange", "kernel.org",
    "linkedin.com", "lnkd.in", "medium.com", "mstdn.social", "ow.ly",
    "pse.is", "reddit.com", "substack.com", "t.me", "techhub.social",
    "telegram.me", "tinyurl.com", "wordpress.com", "youtu.be", "youtube.com",
}
SERVICE_DOMAINS = {
    "proton.me", "protonvpn.com", "signal.org", "stripe.com", "tails.net",
    "torproject.org",
}
NON_INDICATOR_DOMAINS = (SOURCE_DOMAINS | TRACKED_SOURCE_DOMAINS | NEWS_DOMAINS
                         | VENDOR_DOMAINS | PLATFORM_DOMAINS | SERVICE_DOMAINS
                         | GOVERNMENT_DOMAINS | REGISTRY_DOMAINS)
# This list needs periodic review: it is a list of the outlets the tracked
# accounts happen to cite, and they cite new ones every week. Two fetches
# after it was written, nextgov.com, joesecurity.org, vulncheck.com and
# openai.com had already slipped through. Re-run the domain census over
# data/feed.json when adding or removing an account.

# Government and military sites appear here as advisories, press releases
# and named victims, never as indicators, and there are too many national
# patterns to enumerate one by one: justice.gov, dfat.gov.au,
# hacienda.gob.mx, gjj.beijing.gov.cn and gob.ar all showed up in a month.
GOV_DOMAIN_RX = re.compile(r"(?:^|\.)(?:gov|mil)$|(?:^|\.)(?:gov|gob|go|govt)\.[a-z]{2}$", re.I)

# DOMAIN_RX cannot tell "evil.example" from "260818.pdf", "x.php" or
# "linux.git" -- all are label + dot + letters, and all three shipped as
# DOMAIN observables. NON_DOMAIN_SUFFIXES blocklisted file extensions and
# kept missing new ones, so the test is inverted: a suffix must be a known
# TLD to be published. Every two-letter suffix is a ccTLD by definition,
# so only gTLDs need listing, and an unrecognised gTLD is dropped rather
# than published as an indicator -- the link still survives in `urls`.
# Deliberately absent despite being real gTLDs: .zip and .mov, because in
# a malware corpus "payload.zip" vastly outnumbers zip-domain phishing;
# and vanity suffixes like .security, which only ever showed up when a
# mirror mangled a URL into "https:// a.security/blog".
GTLDS = frozenset("""
    com org net int edu gov mil arpa example
    info biz name pro mobi asia cat jobs travel aero coop museum post tel
    app dev page run cloud tech site online store shop live life world
    today news media agency digital network systems solutions services
    email exchange social chat wiki blog team group global center space
    website host hosting domains software computer
    xyz top icu vip fun fyi one monster cyou buzz sbs cfd quest bond lol
    rest fit review country stream download racing win bid loan men party
    click link work works autos homes
    capital finance money fund market trade bank insurance
""".split())
# Extensions that survive the TLD test because they collide with a ccTLD
# (.md Moldova, .py Paraguay) or are two letters by coincidence.
NON_DOMAIN_SUFFIXES = {"csv", "html", "js", "json", "jsonl", "log", "md", "py", "txt", "xml", "yaml", "yml"}


def _unique(values, limit=12):
    seen, result = set(), []
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
        if len(result) >= limit:
            break
    return result


def is_indicator_domain(domain):
    """False for reporting infrastructure and for strings that only look
    like domains. Subdomains count: www.justice.gov and news.risky.biz
    never matched their parents under the old exact-match test."""
    suffix = domain.rsplit(".", 1)[-1]
    if suffix in NON_DOMAIN_SUFFIXES or not (len(suffix) == 2 or suffix in GTLDS):
        return False
    if GOV_DOMAIN_RX.search(domain):
        return False
    return not any(domain == known or domain.endswith("." + known)
                   for known in NON_INDICATOR_DOMAINS)


def extract_iocs(text):
    """Extract copy-ready observables without treating them as verified IOCs."""
    text = text or ""
    urls = _unique(m.group(0).rstrip(".,);]") for m in IOC_URL_RX.finditer(text))
    onions = _unique(m.group(0).lower() for m in ONION_RX.finditer(text))
    cves = _unique(m.group(0).upper() for m in CVE_RX.finditer(text))
    domains = []
    for match in DOMAIN_RX.finditer(text):
        domain = match.group(0).lower().rstrip(".")
        if domain.endswith(".onion") or not is_indicator_domain(domain):
            continue
        domains.append(domain)
    ips = []
    for match in IPV4_RX.finditer(text):
        try:
            ips.append(str(ipaddress.ip_address(match.group(0))))
        except ValueError:
            continue
    hashes = _unique((m.group(0).lower() for m in HASH_RX.finditer(text)), limit=8)
    return {
        "cves": cves,
        "onions": onions,
        "domains": _unique(domains),
        "ips": _unique(ips),
        "hashes": hashes,
        "urls": urls,
    }


COUNTRY_RULES = {
    "taiwan": [re.compile(p, re.I) for p in [
        "🇹🇼", r"taiwan(?:ese)?", "台灣|臺灣|台湾", r"\btsmc\b", "中華民國", "formosa",
        "taipei|kaohsiung|taichung|tainan|hsinchu",
        # 台中/台北/台南 are substrings of ordinary words -- 平台中 ("in the
        # platform"), 舞台南 -- so the city names are matched only when the
        # preceding character cannot be forming a compound with 台.
        "(?<![平舞陽櫃電月看天站後前吧露])[台臺][北中南]|高雄|新竹",
        r"foxconn|mediatek|\basus\b|\bacer\b", "鴻海|聯發科|台積電|華碩|宏碁",
    ]],
    "japan": [re.compile(p, re.I) for p in ["🇯🇵", "japan(?:ese)?", "日本", "tokyo"]],
    "korea": [re.compile(p, re.I) for p in ["🇰🇷", "korean?", "韓國|南韓|한국", "seoul"]],
    "china": [re.compile(p, re.I) for p in ["🇨🇳", r"\bchina\b|chinese", "中國|中国", "beijing|shanghai", r"\bPRC\b"]],
    "hongkong": [re.compile(p, re.I) for p in ["🇭🇰", r"hong\s?kong", "香港", r"\bHK\b"]],
    "singapore": [re.compile(p, re.I) for p in ["🇸🇬", "singapore(?:an)?", "新加坡"]],
    "usa": [re.compile(p, re.I) for p in ["🇺🇸", r"united states|u\.s\.a?|american?\b", r"\bUSA?\b", "美國"]],
    "uk": [re.compile(p, re.I) for p in ["🇬🇧", "united kingdom|britain|british", r"\bUK\b", "英國"]],
    "germany": [re.compile(p, re.I) for p in ["🇩🇪", "germany?", "德國"]],
    "australia": [re.compile(p, re.I) for p in ["🇦🇺", "australian?", "澳洲|澳大利亞"]],
}
# Retired handles are included: their posts are still scored and rendered, so
# dropping them here would quietly move TeamT5's retained posts off the
# stricter zhtw country threshold.
ACCOUNT_CATEGORY = {a["handle"]: a["category"] for a in ALL_ACCOUNTS}

# A national CERT's advisory feed implies its own country the same way a
# leak-site tracker implies its topic. Every item in TWCERT/CC's TVN feed is
# one unpatched flaw in one Taiwanese vendor's product, and the vendor is the
# whole post: 綠色運算｜NUMail, 網韻資訊｜NewSiteServer, 逐鹿數位｜HCM. None of
# them appear in the Taiwan name list, next month's twenty will be twenty other
# companies, and the advisories never contain the word 台灣 -- so all 20 scored
# 2, passed the zhtw threshold, and still produced no Taiwan alert. The country
# is knowable from the feed even though it is absent from the text.
#
# The score gate still applies, which is what keeps this from turning the alert
# bar into decoration: promo copy scores 0 at score_post and never reaches here.
# The cost is that a non-advisory item in this category would be claimed for
# Taiwan; as with SOURCE_FLOOR this is only sound for a feed that publishes one
# kind of row, and the fix if that changes is the roster, not a text rule.
SOURCE_COUNTRY = {a["handle"]: a["country"] for a in ALL_ACCOUNTS if a.get("country")}
assert set(SOURCE_COUNTRY.values()) <= set(COUNTRY_RULES), "unknown country in roster"


def classify_countries(text, score, handle=""):
    """Match country only when the post also carries a threat signal.

    A source's implied country is unioned in rather than used as a fallback, so
    a TWCERT advisory about a Chinese-made component still reports both. Output
    stays in COUNTRY_RULES order so it does not depend on where a match came
    from.
    """
    threshold = 2 if ACCOUNT_CATEGORY.get(handle) == "zhtw" else 1
    if score < threshold:
        return []
    # scoreable_text() rather than a third reading of the post written here --
    # this line used to erase whole URLs and keep @handles, so it was the only
    # place in the file where a mention could name a country. Citations are the
    # one thing it drops that the scorer keeps, and see there for the "about-us"
    # measurement that decided it.
    body = scoreable_text(text, citations=False)
    found = {name for name, rules in COUNTRY_RULES.items() if any(rx.search(body) for rx in rules)}
    if handle in SOURCE_COUNTRY:
        found.add(SOURCE_COUNTRY[handle])
    return [name for name in COUNTRY_RULES if name in found]


# Fetch-time junk filters: thread replies to other accounts, empty media
# stubs, and pinned posts that Nitter surfaces years after the fact.
REPLY_RX = re.compile(r"^R to @(\w+):", re.I)
PINNED_RX = re.compile(r"^Pinned:", re.I)
STUB_RX = re.compile(r"^(image|video|gif|photo|/[\w/-]*)$", re.I)
MAX_POST_AGE_DAYS = 120


def junk_reason(post, now=None):
    text = (post.get("text") or "").strip()
    if not text:
        return "empty"
    if STUB_RX.match(text) and "http" not in text:
        return "media_stub"
    if len(text) < 15 and "http" not in text:
        return "short_stub"
    match = REPLY_RX.match(text)
    if match and match.group(1).lower() != post["handle"].lower():
        return "external_reply"
    now = now or datetime.now(timezone.utc)
    created = post.get("created_at", "")
    parsed = parse_iso(created)
    if not parsed:
        return "invalid_timestamp"
    if parsed > now + timedelta(minutes=5):
        return "future_timestamp"
    created = iso(parsed)
    if PINNED_RX.match(text):
        if created and created < iso(now - timedelta(days=60)):
            return "stale_pinned"
    if created and created < iso(now - timedelta(days=MAX_POST_AGE_DAYS)):
        return "stale_history"
    return None


# XML 1.0 forbids most control characters; one in a post would make the
# generated feed.xml unparseable for every subscriber.
CONTROL_RX = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(text):
    return CONTROL_RX.sub(" ", text or "")


def is_junk(post, now=None):
    return junk_reason(post, now) is not None


def is_self_reply(post):
    match = REPLY_RX.match((post.get("text") or "").strip())
    return bool(match and match.group(1).lower() == post.get("handle", "").lower())

# Retention has to cover the window the site promises, not a flat number of
# posts. A leak-site tracker publishes one item per victim -- ransomlook
# runs at ~79/day -- so a flat 40 left it with less than a day of history,
# and a Taiwanese company listed yesterday had already been evicted before
# the country alert could ever see it. The alert can only match what is
# retained, so the recent window is a guarantee and the flat cap now only
# governs archive depth beyond it.
RECENT_WINDOW_DAYS = 7          # the window index.html shows
MAX_RECENT_PER_ACCOUNT = 400    # safety ceiling inside that window
MAX_PER_ACCOUNT = 40            # archive depth beyond the window
MAX_SELF_REPLIES_PER_ACCOUNT = 8
MAX_TOTAL_POSTS = 1200

# Keyless Google Translate endpoint used to cache a zh-TW rendition of
# each post (text_zh). Translations are incremental: only posts that
# don't have one yet are translated, capped per run. POSTed because
# long posts overflow a GET query string.
TRANSLATE_URL = "https://translate.googleapis.com/translate_a/single"
MAX_TRANSLATIONS_PER_RUN = 80
MAX_CONSECUTIVE_TRANSLATE_FAILURES = 3
USER_AGENT = "DarkWebInfoFetch/1.0 (threat intel aggregator; github.com/chinchiang/DarkWebInfoFetch)"


def log(msg):
    print(msg, file=sys.stderr)


class UpstreamRejected(ValueError):
    """A mirror's response was refused (bad size, DOCTYPE, wrong shape).
    Always recoverable: try the next mirror, never fail the run."""


# Upstream mirrors are untrusted: cap how much we will read so a hostile
# or broken instance cannot exhaust the runner's memory.
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class BlockedDestination(urllib.error.URLError):
    """A URL the fetcher refuses to open: wrong scheme, credentials in the
    URL, or an address inside the runner's own network. A URLError so every
    existing except-clause around a fetch treats it like any other dead
    mirror: log it, try the next one, never fail the run."""


def public_address(host):
    """True when every address `host` resolves to is routable and public.

    A mirror chooses where it redirects us, and the GitHub Actions runner
    has an address space of its own: loopback, the metadata service at
    169.254.169.254, whatever private ranges the runner sits in. Names are
    resolved here so `metadata.google.internal` is caught as well as its
    address. This is the early, cheap refusal. It cannot by itself stop a
    name that resolves publicly now and privately a moment later (DNS
    rebinding): connect_checked below repeats the test on the addresses the
    socket is actually opened to.
    """
    if not host:
        return False
    literal = host.strip("[]")
    try:
        addresses = [ipaddress.ip_address(literal)]
    except ValueError:
        if host.lower() in {"localhost", "localhost.localdomain"}:
            return False
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        except (socket.gaierror, UnicodeError, OSError):
            return False
        addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
    if not addresses:
        return False
    return all(_routable(a) for a in addresses)


# Globally routable on paper and still not somewhere a feed lives. is_global
# already refuses 100.64.0.0/10 (carrier-grade NAT, where several clouds keep
# a metadata service); these it does not:
#   168.63.129.16  Azure's WireServer. GitHub-hosted runners are Azure VMs.
#   192.88.99.0/24 the deprecated 6to4 relay anycast range.
NON_PUBLIC_NETWORKS = (ipaddress.ip_network("168.63.129.16/32"),
                       ipaddress.ip_network("192.88.99.0/24"))


def _routable(address):
    mapped = getattr(address, "ipv4_mapped", None)
    if mapped is not None:
        address = mapped
    if (address.is_private or address.is_loopback or address.is_link_local
            or address.is_multicast or address.is_reserved or address.is_unspecified
            or not address.is_global):
        return False
    return not any(address.version == net.version and address in net
                   for net in NON_PUBLIC_NETWORKS)


def check_destination(url):
    """Raise BlockedDestination unless `url` is an http(s) URL to a public host."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise BlockedDestination(f"refusing non-http(s) URL: {url!r}")
    if parts.username or parts.password:
        raise BlockedDestination(f"refusing URL with embedded credentials: {parts.hostname!r}")
    if not public_address(parts.hostname):
        raise BlockedDestination(f"refusing non-public destination: {parts.hostname!r}")
    return url


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """urllib will follow a redirect to ftp:// or to 169.254.169.254.
    Every hop is checked before it is opened; three hops is plenty for a
    feed that moved."""

    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_destination(newurl)
        # Every configured feed is https. Following one to plain http hands
        # the body to anyone on the path, who can then publish under the
        # source's name.
        if (urllib.parse.urlsplit(req.full_url).scheme == "https"
                and urllib.parse.urlsplit(newurl).scheme != "https"):
            raise BlockedDestination(f"refusing redirect from https to plain http: {newurl!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def connect_checked(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None):
    """socket.create_connection, except that the name is resolved once and
    the socket is opened only to addresses that passed _routable.

    check_destination resolves a name to decide; http.client then resolves it
    again to connect. A hostile DNS server answers the first query with a
    public address and the second with 127.0.0.1 or 169.254.169.254, and the
    check has approved a connection it never saw. Here there is one lookup:
    its answers are vetted and the same answers are dialled. Same rule as
    public_address: one non-public answer refuses the name.
    """
    host, port = address
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except UnicodeError as exc:
        raise BlockedDestination(f"refusing unresolvable destination: {host!r}") from exc
    if not infos or not all(_routable(ipaddress.ip_address(info[4][0].split("%")[0])) for info in infos):
        raise BlockedDestination(f"refusing non-public destination at connect time: {host!r}")
    failure = None
    for family, kind, proto, _, sockaddr in infos:
        sock = None
        try:
            sock = socket.socket(family, kind, proto)
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
            return sock
        except OSError as exc:
            failure = exc
            if sock is not None:
                sock.close()
    raise failure


class CheckedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_checked


class CheckedHTTPSConnection(http.client.HTTPSConnection):
    """TLS is unchanged: the certificate is still verified against the host
    name, only the TCP connection underneath goes to a vetted address."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_checked


def _open_checked(handler, connection, req, **kwargs):
    # do_open wraps whatever the socket raised in a fresh URLError; unwrap
    # ours so a refusal reads the same wherever it was made.
    try:
        return handler.do_open(connection, req, **kwargs)
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, BlockedDestination):
            raise exc.reason from None
        raise


class CheckedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        # Through a proxy the socket goes to the proxy, which does the
        # resolving; there is no destination address here to vet.
        direct = req.type == "http" and not req.has_proxy()
        return _open_checked(self, CheckedHTTPConnection if direct else http.client.HTTPConnection, req)


class CheckedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        tunnelled = getattr(req, "_tunnel_host", None)
        return _open_checked(self, http.client.HTTPSConnection if tunnelled else CheckedHTTPSConnection,
                             req, context=self._context)


def build_opener(proxies=None):
    """The opener every feed and translation request goes through. `proxies`
    is for tests; None keeps urllib's default of reading the environment
    (GitHub-hosted runners set none, so connections there are direct)."""
    handlers = [SafeRedirectHandler, CheckedHTTPHandler, CheckedHTTPSHandler]
    if proxies is not None:
        handlers.append(urllib.request.ProxyHandler(proxies))
    return urllib.request.build_opener(*handlers)


OPENER = build_opener()


def http_get(url, headers=None, timeout=25, deadline=60):
    """GET with a size cap and a wall-clock cap.

    `timeout` is per socket operation, so a mirror dripping a byte every 20
    seconds never trips it; `deadline` bounds the whole response instead,
    which is what keeps one slow feed from eating the 15-minute job.
    """
    check_destination(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    give_up = time.monotonic() + deadline
    chunks, size = [], 0
    with OPENER.open(req, timeout=timeout) as resp:
        status = resp.status
        while size <= MAX_RESPONSE_BYTES:
            if time.monotonic() > give_up:
                raise TimeoutError(f"response not complete after {deadline}s: {url}")
            chunk = resp.read(min(65536, MAX_RESPONSE_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    body = b"".join(chunks)
    if len(body) > MAX_RESPONSE_BYTES:
        raise UpstreamRejected(f"response exceeds {MAX_RESPONSE_BYTES} bytes: {url}")
    return status, body


# xml.etree expands internal entities, so a mirror could serve a "billion
# laughs" document. No legitimate RSS feed needs a DOCTYPE declaration.


def parse_xml(xml_bytes):
    # Leading whitespace before the declaration is legal over HTTP and
    # illegal in XML; at least one live mirror indents its whole document,
    # and the resulting "text declaration not at start of entity" looked
    # exactly like a broken feed.
    xml_bytes = xml_bytes.strip()
    # An HTML error page from a mirror starts with <!DOCTYPE html>, and a
    # hostile feed could use a DOCTYPE for entity expansion. Both are
    # simply "not a usable feed", so they are skipped alike.
    #
    # The parser reports the declaration itself. This used to be a search of
    # the first 4096 bytes, which padding in front of the declaration got
    # past, and which also refused a feed that merely quoted "<!DOCTYPE" in
    # an item's CDATA near the top.
    parser = ET.XMLParser(target=_NoDoctypeBuilder())
    parser.feed(xml_bytes)
    return parser.close()


class _NoDoctypeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise UpstreamRejected("refusing XML with a DOCTYPE declaration")


def classify(text, handle=""):
    """Topic tags for a post, never empty.

    A source's implied topics are unioned in rather than used as a fallback:
    a ransomlook row that does name a CVE should carry both. Output stays in
    TAG_RULES order so the leading tag -- the one the site colours a card by --
    does not depend on whether the tag came from the text or the source.

    Reads the same text score_post() reads, and honours the same gate. Both of
    those were divergences, and both had the same cause -- this line was written
    once and then never revisited while the scoring path learned things:

    * scoreable_text(): a URL and an @handle carry words like "malware" without
      being about them. 20 of 430 posts carried a tag that existed nowhere but
      inside a link or a mention, and 17 of those were the string
      "darkwebinformer.com" being read as the topic "darkweb" -- the publisher's
      own domain name tagging its every post, including "No onion. 😭" and a
      video credit. The other three were "malware" out of a Europol press-release
      slug and out of @malwrhunterteam in a list of thanks.
    * scoring_gate(): see there. A tag asserting a topic the score has already
      ruled to be ad copy is the tag lying, not the score.

    Source topics survive the gate on purpose: they are a fact about the feed
    the row came from, not a reading of its words.
    """
    body = scoreable_text(text)
    tags = set() if scoring_gate(body) else {tag for tag, rx in TAG_RULES if rx.search(body)}
    tags |= set(SOURCE_TOPICS.get(handle, ()))
    return [tag for tag in TAG_ORDER if tag in tags] or ["other"]


PUBDATE_ZONES = {"UTC": timezone.utc}


def parse_rfc822(value, naive_zone=None):
    """An RSS pubDate as an aware datetime; ValueError when it has no zone.

    parsedate_to_datetime() returns a naive datetime for a date without a
    zone, and iso() would then read it in the runner's local time: the same
    item landed eight hours apart on a Taipei laptop and a UTC runner. RFC
    5322 defines -0000 as UTC with no local-zone information, so that one
    is kept; a date with no zone at all is rejected like an ISO one is,
    unless the source declares the zone its feed writes in (`pubdate_zone`
    in ACCOUNTS) -- that is a fact about one publisher, recorded once.
    """
    parsed = parsedate_to_datetime(value)
    if parsed.tzinfo is None:
        if re.search(r"-0000\s*$", value or ""):
            naive_zone = timezone.utc
        if naive_zone is None:
            raise ValueError(f"pubDate without a timezone: {value!r}")
        parsed = parsed.replace(tzinfo=naive_zone)
    return parsed


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------- publisher feeds

HTML_TAG = re.compile(r"<[^>]+>")
# A tag becomes a space because `<p>a</p><p>b</p>` is two words -- except for
# <span>, which in Mastodon's markup sits *inside* a single token. Mastodon
# renders a link as three spans so the browser can shorten it:
#
#   <a href="https://infosec.exchange/@BleepingComputer/117121120169040130"
#     ><span class="invisible">https://</span
#     ><span class="ellipsis">infosec.exchange/@BleepingComp</span
#     ><span class="invisible">uter/117121120169040130</span></a>
#
# and it writes a hashtag as `#<span>threatintel</span>` and a mention as
# `@<span>name</span>`. Turning those boundaries into spaces invented word
# breaks the author never typed, and every rule downstream that reads a token
# read the wrong one:
#   * `https:// infosec.exchange/@BleepingComp uter/117121...` -- the space
#     after `://` means CITATION_RX cannot match at all, so the publisher's
#     domain and a 30-character slice of its slug were scored as prose. That
#     is where the "breach" tag on a post about ReliaQuest came from: the
#     citation was databreaches.net.
#   * `# threatintel` -- HASHTAG_RX is `#\w+`, so it matched nothing, and the
#     "signal only in hashtags" gate had never once fired on a Mastodon source.
#   * `@ wdormann` -- MENTION_RX likewise, so a credit was scored as prose.
# 24 of the feed's 75 Mastodon posts carried a split URL, 4 a split hashtag
# and 2 a split mention. Users cannot write raw spans -- Mastodon sanitises
# post HTML -- so joining across one is never joining two real words.
SPAN_TAG = re.compile(r"</?span\b[^>]*>", re.I)
ATOM = "{http://www.w3.org/2005/Atom}"


def strip_html(markup):
    return re.sub(r"\s+", " ", HTML_TAG.sub(" ", SPAN_TAG.sub("", markup))).strip()


def first_text(item, *paths):
    for path in paths:
        value = item.findtext(path)
        if value and value.strip():
            return value
    return ""


def web_link(value):
    """`value` when it is an http(s) URL with a host, else "".

    The test used to be startswith("http"), which let "httpx://..." into the
    feed; validate_data.py then failed the whole run on that one post, so a
    single malformed item from one publisher stopped every source. An item
    without a usable link is dropped here instead.
    """
    value = (value or "").strip()
    try:
        parts = urllib.parse.urlsplit(value)
    except ValueError:
        return ""
    return value if parts.scheme in ("http", "https") and parts.hostname else ""


def item_link(item):
    link = web_link(first_text(item, "link", ATOM + "id"))
    if link:
        return link
    element = item.find(ATOM + "link")
    return web_link(element.get("href")) if element is not None else ""


def parse_feed(xml_bytes, handle, kind="site", naive_zone=None):
    """One parser for every source, because they all publish plain RSS.

    kind "mastodon" takes the post from <description>, because Mastodon
    repeats a truncated copy of the body in <title>. kind "site" takes the
    headline, because an article's <description> is a summary written to sell
    the click -- it scores like the article without being the intel.
    """
    posts = []
    root = parse_xml(xml_bytes)
    items = list(root.iter("item")) or list(root.iter(ATOM + "entry"))
    for item in items:
        link = item_link(item)
        raw = (strip_html(unescape(first_text(item, "description", ATOM + "summary")))
               if kind == "mastodon"
               else unescape(first_text(item, "title", ATOM + "title")).strip())
        text = clean_text(raw)
        if not link or not text:
            continue
        try:
            created = iso(parse_rfc822(first_text(item, "pubDate"), naive_zone))
        except (TypeError, ValueError):
            created = first_text(item, ATOM + "updated", ATOM + "published").strip()
        # RSS guid is defined as a stable per-item identifier, which is
        # exactly what merge() needs; the link is the only honest fallback.
        identity = first_text(item, "guid").strip() or link
        if kind == "mastodon":
            digits = re.search(r"/(\d+)/?$", link)
            identity = f"md-{digits.group(1)}" if digits else link
        posts.append({
            "id": identity,
            "handle": handle,
            "name": handle,
            "text": text,
            "url": link,
            "created_at": created,
            "tags": classify(text, handle),
            "ingest_source": kind,
        })
    return posts


def fetch_via_feeds(accounts=None):
    """Returns (posts, status_by_handle). One dead feed costs that feed only.

    Regression this shape exists for: the DOCTYPE guard used to raise a bare
    ValueError that the loop did not catch, so a single mirror serving an
    HTML error page aborted every scheduled run for three days.
    """
    posts, status = [], {}
    for account in accounts if accounts is not None else ACCOUNTS:
        handle = account["handle"]
        if account.get("publication_hold"):
            status[handle] = "policy_hold"
            continue
        status[handle] = "error"
        for kind, url in account["feeds"]:
            try:
                code, body = http_get(url)
                if code != 200 or not body.strip().startswith(b"<"):
                    status[handle] = f"http_{code}"
                    continue
                account_posts = parse_feed(body, handle, kind,
                                           PUBDATE_ZONES.get(account.get("pubdate_zone")))
            except urllib.error.HTTPError as exc:
                status[handle] = f"http_{exc.code}"
                continue
            except (urllib.error.URLError, ET.ParseError, UpstreamRejected,
                    TimeoutError, OSError) as exc:
                log(f"[feed] {handle} via {url}: {type(exc).__name__}: {exc}")
                continue
            except Exception as exc:  # never let one feed abort the run
                log(f"[feed] {handle} via {url}: unexpected {type(exc).__name__}: {exc}")
                continue
            if account_posts:
                # A feed can answer 200 with a well-formed body whose newest
                # item is already past the retention window -- dailydarkweb.net
                # went quiet in April 2026 and still serves its old items.
                # prepare_posts drops all of them, so the source contributes
                # nothing, and calling it "ok" is how accounts_ok comes to
                # include a publisher that stopped months ago. The threshold is
                # not a new judgement call: it is the same retention window,
                # which is exactly the line between "can reach the page" and
                # "cannot".
                newest = max((p["created_at"] for p in account_posts
                              if p.get("created_at")), default="")
                cutoff = iso(datetime.now(timezone.utc)
                             - timedelta(days=MAX_POST_AGE_DAYS))
                if newest and newest < cutoff:
                    log(f"[feed] {handle} via {url}: newest item {newest[:10]} is "
                        f"older than the {MAX_POST_AGE_DAYS}-day window")
                    status[handle] = "stale_feed"
                    continue
                for post in account_posts:
                    post["ingest_url"] = url
                posts.extend(account_posts)
                status[handle] = "ok" if kind == "site" else f"ok_{kind}"
                break
            # Reachable but publishing nothing is its own diagnosis: the feed
            # is fine and the author has gone quiet.
            status[handle] = "empty"
        time.sleep(1)
    return posts, status


# ------------------------------------------------------------------ merge

class CorruptFeed(RuntimeError):
    """data/feed.json exists but cannot be read back."""


def load_existing():
    """The committed feed, or {} on the very first run.

    A file that exists but does not parse is an error, not an empty feed:
    returning {} used to let the next fetch rebuild from the current RSS
    window alone and commit that, silently dropping up to 120 days of
    archive and every cached translation. Restore it from git instead.
    """
    if not DATA_FILE.exists():
        return {}
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        raise CorruptFeed(f"{DATA_FILE} is unreadable ({exc}); restore it with "
                          "`git checkout -- data/feed.json`") from exc


def translate_zh(text):
    try:
        payload = urllib.parse.urlencode({
            "client": "gtx", "sl": "auto", "tl": "zh-TW", "dt": "t", "q": text,
        }).encode()
        req = urllib.request.Request(TRANSLATE_URL, data=payload, headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        })
        with OPENER.open(req, timeout=20) as resp:
            if resp.status != 200:
                return None
            segments = json.loads(resp.read())[0] or []
        return "".join(seg[0] for seg in segments if seg and seg[0]) or None
    except Exception:  # noqa: BLE001 -- unofficial endpoint; any failure is "retry next run"
        # IncompleteRead, UnicodeDecodeError and a non-list reply (KeyError)
        # used to escape this and abort prepare_posts, so the run wrote nothing.
        return None


def add_translations(posts):
    done, consecutive_failures = 0, 0
    for post in posts:
        if post.get("text_zh") or post.get("sample") or not post.get("text"):
            continue
        if done >= MAX_TRANSLATIONS_PER_RUN:
            log(f"[translate] per-run cap reached ({MAX_TRANSLATIONS_PER_RUN})")
            break
        zh = translate_zh(post["text"])
        if zh is None:
            consecutive_failures += 1
            if consecutive_failures >= MAX_CONSECUTIVE_TRANSLATE_FAILURES:
                log("[translate] too many consecutive failures, stopping for this run")
                break
            continue  # skip this post, try the next one
        consecutive_failures = 0
        post["text_zh"] = zh
        post["translation_source_hash"] = digest(post["text"])
        post["translated_at"] = iso(datetime.now(timezone.utc))
        done += 1
        time.sleep(0.3)
    if done:
        log(f"[translate] translated {done} posts to zh-TW")


def post_key(post):
    return f"{post.get('handle', '').lower()}:{post.get('id', '')}"


def merge(existing_posts, new_posts):
    """Merge by account + post ID and preserve cached translations."""
    by_id = {post_key(p): p for p in existing_posts}
    for post in new_posts:
        key = post_key(post)
        old = by_id.get(key)
        if old and old.get("text") == post.get("text") and old.get("text_zh") and not post.get("text_zh"):
            post["text_zh"] = old["text_zh"]
            for field in ("translation_source_hash", "translated_at"):
                if old.get(field):
                    post[field] = old[field]
        by_id[key] = post
    merged = list(by_id.values())
    if any(not p.get("sample") for p in merged):
        merged = [p for p in merged if not p.get("sample")]
    return sorted(merged, key=lambda p: p.get("created_at", ""), reverse=True)


# How far ahead of the fetch a publisher's clock may run before the item is
# treated as bad data rather than skew. Every future-dated item seen so far
# came from ransomlook, 2 to 116 minutes ahead (2026-09 history); dropping
# them held back up to two hours of leak-site listings, Taiwan victims
# included, for a whole 8-16 hour fetch cycle.
CLOCK_SKEW_TOLERANCE = timedelta(hours=3)


def clamp_clock_skew(post, now):
    """Pull a slightly-future created_at back to the fetch time.

    The next fetch sees the same item with its upstream time, which is by
    then in the past, and merge() takes that one, so the clamp lasts one
    run. Beyond the tolerance the item still drops as future_timestamp.
    """
    parsed = parse_iso(post.get("created_at", ""))
    if parsed and now + timedelta(minutes=5) < parsed <= now + CLOCK_SKEW_TOLERANCE:
        log(f"[clean] clock skew: {post_key(post)} {post['created_at']} -> {iso(now)}")
        post["created_at"] = iso(now)
        return True
    return False


def clean_and_cap(posts, now=None):
    """Remove quality defects before account caps are applied."""
    now = now or datetime.now(timezone.utc)
    dropped = {}
    cleaned = []
    for post in posts:
        if post.get("sample"):
            cleaned.append(post)
            continue
        clamp_clock_skew(post, now)
        reason = junk_reason(post, now)
        if reason:
            dropped[reason] = dropped.get(reason, 0) + 1
            if reason in ("future_timestamp", "invalid_timestamp"):
                log(f"[clean] {reason}: {post_key(post)} {post.get('created_at')!r}")
            continue
        post["created_at"] = iso(parse_iso(post["created_at"]))
        cleaned.append(post)

    cleaned.sort(key=lambda p: p.get("created_at", ""), reverse=True)

    # Posts arrive newest first, so quota is spent on the newest first and
    # the total cap below trims the oldest tail.
    recent_cutoff = iso(now - timedelta(days=RECENT_WINDOW_DAYS))
    capped, per_account, per_recent, per_account_threads = [], {}, {}, {}
    for index, post in enumerate(cleaned):
        handle = post.get("handle", "")
        in_window = (post.get("created_at") or "") >= recent_cutoff
        if in_window:
            if per_recent.get(handle, 0) >= MAX_RECENT_PER_ACCOUNT:
                dropped["recent_cap"] = dropped.get("recent_cap", 0) + 1
                continue
        elif per_account.get(handle, 0) >= MAX_PER_ACCOUNT:
            dropped["account_cap"] = dropped.get("account_cap", 0) + 1
            continue
        if is_self_reply(post) and per_account_threads.get(handle, 0) >= MAX_SELF_REPLIES_PER_ACCOUNT:
            dropped["thread_cap"] = dropped.get("thread_cap", 0) + 1
            continue
        capped.append(post)
        if in_window:
            per_recent[handle] = per_recent.get(handle, 0) + 1
        else:
            per_account[handle] = per_account.get(handle, 0) + 1
        if is_self_reply(post):
            per_account_threads[handle] = per_account_threads.get(handle, 0) + 1
        if len(capped) >= MAX_TOTAL_POSTS:
            # Only what was never looked at: posts already dropped by the
            # per-account caps above are counted there.
            remaining = len(cleaned) - index - 1
            if remaining:
                dropped["total_cap"] = remaining
            break
    return capped, dropped


def derive_post(post, include_countries=False):
    handle = post.get("handle", "")
    if post.get("sample"):
        post.setdefault("score", score_post(post.get("text", ""), handle))
    text = post.get("text", "")
    score = score_post(text, handle)
    critical = is_critical(text, handle)
    post["tags"] = classify(text, handle)
    post["score"] = score
    post["critical"] = critical
    post["evidence_status"] = evidence_status(text, handle)
    post["tier"] = tier_for_score(score, critical)
    post["iocs"] = extract_iocs(text)
    post["self_reply"] = is_self_reply(post)
    if include_countries:
        # Original text only. text_zh is machine-translated *from* text, so it
        # cannot name a country the original does not -- measured over the whole
        # corpus it added exactly one match and that one was wrong: "整合到一個
        # 通用平台中" put a Panamanian CRM leak under 台中. Chinese-language
        # sources are unaffected because their original text is the Chinese one.
        post["countries"] = classify_countries(text, score, handle)
    return post


X_HOSTS = {"x.com", "www.x.com", "mobile.x.com",
           "twitter.com", "www.twitter.com", "mobile.twitter.com"}


def scraped_from_x(post):
    """True for a post taken from X.

    Until 2026-08-29 several sources were read through Nitter mirrors, which
    scrape X; X's terms forbid that collection. Those posts carry
    ingest_source "nitter", or no ingest_source at all when they predate the
    field, in which case the x.com link is what gives them away. No fetch
    path reads X any more, so nothing that links there is legitimately ours.
    """
    if post.get("ingest_source") == "nitter":
        return True
    host = (urllib.parse.urlsplit(post.get("url") or "").hostname or "").lower()
    return host in X_HOSTS


# handle:id. A site feed's id is its RSS guid, which is normally the article
# URL ("therecord:https://therecord.media/..."), so the id half has to admit
# URL characters: the first pattern here was [\w.-]+ and could not name 232 of
# 770 published posts -- every post from the five site-feed sources, two of
# them pending_review. Whitespace stays out because a key is one token, and
# "@" stays out so an e-mail address or URL credentials can never be stored
# in this public file by way of the key.
POST_KEY_RX = re.compile(r"[\w.-]+:[^\s@]{1,400}")


def validate_takedowns(doc):
    """Errors for a takedown list; empty when it is well formed."""
    if not isinstance(doc, dict) or doc.get("schema_version") != 1 or not isinstance(doc.get("takedowns"), list):
        return ["takedowns must be {schema_version: 1, takedowns: [...]}"]
    if set(doc) != {"schema_version", "takedowns"}:
        return ["Unexpected fields in public takedown list"]
    errors = []
    for index, entry in enumerate(doc["takedowns"]):
        label = f"takedowns[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label} must be an object")
            continue
        if set(entry) - {"post_key", "url", "requested_at", "reason"}:
            errors.append(f"{label} unexpected field, do not store personal information")
        key, url = entry.get("post_key"), entry.get("url")
        if not key and not url:
            errors.append(f"{label} needs a post_key or a url")
        if "post_key" in entry and (not isinstance(key, str) or not POST_KEY_RX.fullmatch(key)):
            errors.append(f"{label} invalid post_key")
        if "url" in entry and (not isinstance(url, str) or not re.fullmatch(r"https?://[^\s@?#]+", url)):
            errors.append(f"{label} use a public URL without credentials, query or fragment, or use post_key")
        try:
            date = entry.get("requested_at")
            if datetime.strptime(date, "%Y-%m-%d").date().isoformat() != date:
                raise ValueError
        except (TypeError, ValueError):
            errors.append(f"{label} invalid requested_at date")
        if entry.get("reason") not in TAKEDOWN_REASONS:
            errors.append(f"{label} use a reason code, never a free-text explanation")
    return errors


def load_takedowns(path=None):
    """Require the production list even when empty. Allow optional fixture paths."""
    path = Path(path or TAKEDOWN_FILE)
    if not path.exists():
        if path == TAKEDOWN_FILE:
            raise ValueError("Missing public takedown list")
        return set(), set()
    doc = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_takedowns(doc)
    if errors:
        raise ValueError("; ".join(errors))
    entries = doc["takedowns"]
    return ({e["post_key"].lower() for e in entries if e.get("post_key")},
            {e["url"] for e in entries if e.get("url")})


def taken_down(post, takedowns):
    keys, urls = takedowns
    return post_key(post).lower() in keys or (post.get("url") or "") in urls


def takedown_errors(posts, takedowns):
    """Posts still present that a takedown names; validate_data fails on any."""
    return [f"{post_key(p)}: taken down on request but still published"
            for p in posts if taken_down(p, takedowns)]


def prepare_posts(existing_posts, new_posts, translate=True, now=None, takedowns=None):
    posts = merge(existing_posts, new_posts)
    known = {a["handle"] for a in ALL_ACCOUNTS}
    posts = [p for p in posts if p.get("handle") in known or p.get("sample")]
    held = {a["handle"] for a in ACCOUNTS if a.get("publication_hold")}
    withheld = [p for p in posts if p.get("handle") in held]
    posts = [p for p in posts if p.get("handle") not in held]
    # Retired handles used to keep their posts until the 120-day window aged
    # them out, so that retiring a dead source did not also delete what it had
    # contributed. Dropped since 2026-09-24 (maintainer decision): four of them
    # were X accounts read through Nitter, and 146 full-text posts with
    # machine translations were still being republished from a platform whose
    # terms forbid that collection -- see
    # docs/review-2026-09-20/source-terms-precheck.zh-TW.md. The handles stay in
    # ALL_ACCOUNTS for the roster, the source registry and the evaluation
    # corpus's active_sources scope; the posts stay in git history.
    retired = [p for p in posts if p.get("handle") in RETIRED_HANDLES]
    posts = [p for p in posts if p.get("handle") not in RETIRED_HANDLES]
    # The same reasoning reaches live sources: Gi7w0rm and GroupIB_TI were read
    # through Nitter before they moved to Mastodon and a site feed, and 34 of
    # their posts were still published (2026-09-24, maintainer decision).
    scraped = [p for p in posts if scraped_from_x(p)]
    posts = [p for p in posts if not scraped_from_x(p)]
    # A single post a publisher or author asked us to remove, which a
    # publication hold would be too blunt for. The emails in
    # docs/review-2026-09-20/licence-requests.zh-TW.md promise removal "on the
    # next run" on request; this is what keeps that promise.
    takedowns = load_takedowns() if takedowns is None else takedowns
    removed = [p for p in posts if taken_down(p, takedowns)]
    posts = [p for p in posts if not taken_down(p, takedowns)]
    posts, dropped = clean_and_cap(posts, now)
    if withheld:
        dropped["policy_hold"] = len(withheld)
    if retired:
        dropped["retired"] = len(retired)
    if scraped:
        dropped["scraped_x"] = len(scraped)
    if removed:
        dropped["takedown"] = len(removed)
    for post in posts:
        derive_post(post)
    if translate:
        add_translations(posts)
    for post in posts:
        derive_post(post, include_countries=True)
    return posts, dropped


# ------------------------------------------------- posts removed upstream
#
# A feed is a window onto a publisher's newest items. A post we hold that is
# newer than the oldest item in today's response, and is not in the response,
# was taken out by its publisher: deleted, retracted or unpublished. Without
# this it stayed on the site until the 120-day retention ran out.
#
# What it deliberately does not act on:
#   - a source that failed, answered empty or stale this run (no evidence);
#   - a post read through a different feed URL than the one answered now;
#   - a post older than the window (it scrolled out, as every post does).
# So an author who deletes a whole account is not caught: the feed then
# answers empty or 404, which is indistinguishable from an outage.
UPSTREAM_GONE_RUNS = 3          # consecutive successful reads without the post
UPSTREAM_GONE_HOURS = 24        # ...spanning at least this long
# More than half of a source's in-window posts vanishing together looks like
# a publisher serving an old copy of its feed, not like deletion. Believe it
# only after a week.
UPSTREAM_MASS_SHARE = 0.5
UPSTREAM_MASS_HOURS = 7 * 24


def upstream_removals(existing_posts, fetched_posts, status, previous, now=None):
    """Returns (watch, gone): the posts now missing upstream with how long
    they have been, and the keys of those missing long enough to remove."""
    now = now or datetime.now(timezone.utc)
    windows = {}
    for post in fetched_posts:
        window = windows.setdefault((post.get("handle"), post.get("ingest_url")),
                                    {"keys": set(), "oldest": None})
        window["keys"].add(post_key(post))
        created = parse_iso(post.get("created_at"))
        if created and (window["oldest"] is None or created < window["oldest"]):
            window["oldest"] = created

    watch, inside, absent = {}, {}, {}
    for post in existing_posts:
        if post.get("sample"):
            continue
        key, handle = post_key(post), post.get("handle")
        window = windows.get((handle, post.get("ingest_url")))
        if not str(status.get(handle, "")).startswith("ok") or not window or not window["oldest"]:
            # Not read this run: keep whatever was already noted, unchanged.
            if key in previous:
                watch[key] = previous[key]
            continue
        created = parse_iso(post.get("created_at"))
        if not created or created <= window["oldest"]:
            continue
        inside[handle] = inside.get(handle, 0) + 1
        if key in window["keys"]:
            continue
        earlier = previous.get(key) or {}
        watch[key] = {"since": earlier.get("since") or iso(now),
                      "runs": int(earlier.get("runs", 0)) + 1}
        absent.setdefault(handle, []).append(key)

    gone = set()
    for handle, keys in absent.items():
        mass = len(keys) > max(2, UPSTREAM_MASS_SHARE * inside[handle])
        hours = UPSTREAM_MASS_HOURS if mass else UPSTREAM_GONE_HOURS
        if mass:
            log(f"[upstream] {handle}: {len(keys)} of {inside[handle]} in-window posts are "
                f"missing from its feed; waiting {hours}h before believing it")
        for key in keys:
            since = parse_iso(watch[key]["since"])
            if (watch[key]["runs"] >= UPSTREAM_GONE_RUNS and since
                    and now - since >= timedelta(hours=hours)):
                gone.add(key)
    for key in gone:
        log(f"[upstream] removed by its publisher, dropping: {key}")
        del watch[key]
    return watch, gone


def rate(part, total):
    return round(part / total, 4) if total else 0


# Fewer than half the accounts reporting means the page is showing a
# handful of sources, not the feed. The threshold lives here rather than
# in the browser so it is covered by tests and cannot drift from the
# fetcher the way the scoring rules did.
DEGRADED_BELOW_RATIO = 0.5


def source_health(accounts_ok, accounts_total):
    """Reader-facing health level: 'ok', 'degraded', 'down' or 'unknown'.

    This cannot be derived from the rest of the payload. A run that
    reached 2 of 12 accounts still writes a fresh generated_at and still
    reports a positive new_count from the two that worked, so both of the
    signals a reader would naturally trust say everything is fine.
    """
    if not accounts_total:
        return "unknown"
    if accounts_ok == 0:
        return "down"
    if accounts_ok < accounts_total * DEGRADED_BELOW_RATIO:
        return "degraded"
    return "ok"


def count_ok(status):
    """Working sources in the current roster.

    Handles outside it are ignored on purpose: a rebuild reads an
    account_status written before a source was retired, and counting those
    would report more working sources than the roster has -- accounts_ok
    would exceed accounts_total and the health level would be a fiction.
    """
    live = {a["handle"] for a in polled_accounts()}
    return sum(1 for handle, state in (status or {}).items()
               if handle in live and str(state).startswith("ok"))


def failing_sources(status):
    """Which roster sources did not report this run, and what they said.

    accounts_ok answers "how many" and until now nothing answered "which".
    Thirty-eight of the fifty-two snapshots written before this field existed
    are degraded, including nine days in August when ten of twelve sources were
    dead, and not one of those rows can name a single one of the ten. The same
    gap hides the more expensive case: 9/12, 10/12, 9/12, 10/12 on consecutive
    runs is either one source flapping or two alternating, and the counts cannot
    tell them apart.

    Deliberately not backfilled from the git history of data/feed.json, which
    does still hold every past account_status: a metrics line is worth reading
    because it is what that run saw, and filling old rows with figures
    reconstructed elsewhere would cost more than the nine days are worth.

    A fetch always writes a status, even "error", so a handle absent from it was
    never attempted: it was added to the roster after the last fetch and this is
    a rebuild reading that fetch's file. Reported as "unknown", the word both
    renderers already use for it, rather than as a failure it did not have.
    Handles outside the current roster are ignored for the same reason count_ok
    ignores them, which keeps len(failing) == accounts_total - accounts_ok.
    A source on publication_hold is skipped for the same reason: it was never
    asked, so it did not fail (see polled_accounts).
    """
    status = status or {}
    return {a["handle"]: str(status.get(a["handle"]) or "unknown")
            for a in sorted(polled_accounts(), key=lambda a: a["handle"])
            if not str(status.get(a["handle"], "")).startswith("ok")}


def build_metrics(feed, fetched=0, kind="fetch", dropped=None):
    posts = [p for p in feed.get("posts", []) if not p.get("sample")]
    total = len(posts)
    tiers = {name: sum(1 for p in posts if p.get("tier") == name)
             for name in ("critical", "high", "normal", "noise")}
    alerts = {country: sum(1 for p in posts if country in p.get("countries", []))
              for country in COUNTRY_RULES}
    accounts_total = len(polled_accounts())
    accounts_ok = count_ok(feed.get("account_status"))
    other = sum(1 for p in posts if p.get("tags") == ["other"])
    translated = sum(1 for p in posts if p.get("text_zh"))
    with_iocs = sum(1 for p in posts if any(p.get("iocs", {}).values()))
    return {
        "schema_version": 1, "parser_version": PARSER_VERSION,
        "at": feed.get("rebuilt_at") or feed["generated_at"],
        "kind": kind,
        "rules_version": RULES_VERSION,
        "accounts_ok": accounts_ok,
        "accounts_total": accounts_total,
        "success_rate": rate(accounts_ok, accounts_total),
        "failing": failing_sources(feed.get("account_status")),
        "fetched": fetched,
        "new": feed.get("new_count", 0),
        "total": total,
        **tiers,
        "critical_rate": rate(tiers["critical"], total),
        "high_rate": rate(tiers["high"], total),
        "noise_rate": rate(tiers["noise"], total),
        "translated": translated,
        "translation_rate": rate(translated, total),
        "other_tag": other,
        "other_tag_rate": rate(other, total),
        "ioc_posts": with_iocs,
        "ioc_rate": rate(with_iocs, total),
        "taiwan_alerts": alerts["taiwan"],
        "country_alerts": alerts,
        "thread_replies": sum(1 for p in posts if p.get("self_reply")),
        "dropped": dropped or {},
    }


def append_metrics(metrics):
    METRICS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with METRICS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(metrics, ensure_ascii=False) + "\n")


def parse_iso(value):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except (AttributeError, ValueError, TypeError):
        return None


def _site_url():
    """Determine the deployment URL from GITHUB_REPOSITORY (set by Actions)
    so forks serve correct RSS links without editing."""
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if repo and "/" in repo:
        owner, repo_name = repo.split("/", 1)
        return f"https://{owner}.github.io/{repo_name}/"
    return "https://chinchiang.github.io/DarkWebInfoFetch/"


def write_rss(feed):
    write_atomic(RSS_FILE, rss_bytes(feed))


def rss_bytes(feed):
    pending = {a["handle"] for a in ACCOUNTS if a.get("data_license") == "pending_review"}
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "generator").text = f"DARKWATCH schema={SCHEMA_VERSION} parser={PARSER_VERSION} rules={RULES_VERSION}"
    ET.SubElement(channel, "title").text = "DARK//WATCH — High-priority threat intelligence"
    ET.SubElement(channel, "link").text = _site_url()
    ET.SubElement(channel, "description").text = (
        "CRITICAL and HIGH public threat-intelligence posts curated by DARK//WATCH. "
        "Verify against the original source before operational use."
    )
    # The items are the posts' original text, which is English for every
    # source but twcertcc; the zh-TW translations are not in this feed.
    ET.SubElement(channel, "language").text = "en"
    built = parse_iso(feed.get("rebuilt_at") or feed.get("generated_at"))
    if built:
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(built, usegmt=True)
    priority = [p for p in feed.get("posts", []) if p.get("tier") in {"critical", "high"}]
    priority.sort(key=lambda p: (p.get("tier") == "critical", p.get("score", 0), p.get("created_at", "")), reverse=True)
    for post in priority[:100]:
        item = ET.SubElement(channel, "item")
        tier = post.get("tier", "high").upper()
        ET.SubElement(item, "title").text = clean_text(f"[{tier}] [{post.get('evidence_status', 'needs_verification')}] @{post.get('handle')} — {(post.get('text') or '')[:120]}")
        link = post.get("url") or ""
        ET.SubElement(item, "link").text = (
            link if link.startswith(("http://", "https://"))
            else _site_url())
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = post_key(post)
        ET.SubElement(item, "description").text = (
            f"[{post.get('evidence_status', 'needs_verification')}] "
            + clean_text(post.get("text"))
            + ("\nSource: Group-IB" if post.get("handle") == "GroupIB_TI" else "")
            + ("\nReuse rights unconfirmed. Check with the publisher." if post.get("handle") in pending else "")
            + ("\nSource: RansomLook https://www.ransomlook.io/about — CC BY 4.0; classification added."
               if post.get("handle") == "ransomlook" else ""))
        created = parse_iso(post.get("created_at"))
        if created:
            ET.SubElement(item, "pubDate").text = format_datetime(created, usegmt=True)
    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def write_atomic(path, data):
    """Replace `path` in one step so a killed job never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
    os.replace(tmp, path)


def write_feed(feed):
    write_atomic(DATA_FILE, json.dumps(feed, ensure_ascii=False, indent=1) + "\n")
    write_rss(feed)


def run_fetch():
    new_posts, status = fetch_via_feeds()
    source = "feeds"

    existing = load_existing()
    for post in new_posts:
        post["_observed_this_run"] = True
    existing_ids = {post_key(p) for p in existing.get("posts", []) if not p.get("sample")}
    upstream_missing, gone = upstream_removals(existing.get("posts", []), new_posts, status,
                                               existing.get("upstream_missing") or {})
    kept = [p for p in existing.get("posts", []) if post_key(p) not in gone]
    posts, dropped = prepare_posts(kept, new_posts)
    if gone:
        dropped["upstream_removed"] = len(gone)
    # Only posts still published can still be waited on.
    published = {post_key(p) for p in posts}
    upstream_missing = {key: value for key, value in upstream_missing.items() if key in published}
    # Count what the reader actually gained. Counting fetched-but-unseen
    # items instead reported "+539 new" on a page holding 432 posts in
    # total, because the publisher feeds re-serve a long archive every run
    # and retention discards most of it.
    fresh_count = len({post_key(p) for p in posts if not p.get("sample")} - existing_ids)
    if dropped:
        log(f"[clean] dropped {sum(dropped.values())} posts: {dropped}")

    if not new_posts:
        log("[fetch] no new posts fetched this run; keeping existing data")
        source = existing.get("source", source).removesuffix("_stale")

    # Track consecutive failed runs per account (reset on success) so
    # chronically dead accounts are easy to spot and retire.
    prev_failures = existing.get("account_failures", {})
    prev_since = existing.get("account_failing_since", {})
    now_iso = iso(datetime.now(timezone.utc))
    failures, failing_since = {}, {}
    for account in ACCOUNTS:
        handle = account["handle"]
        ok = status.get(handle, "").startswith("ok")
        if account.get("publication_hold"):
            status[handle] = "policy_hold"
            failures[handle] = 0
            continue
        failures[handle] = 0 if ok else prev_failures.get(handle, 0) + 1
        if ok:
            continue
        # Count days, not runs: manual re-runs inflate a run counter and
        # would retire an account long before the agreed grace period.
        failing_since[handle] = prev_since.get(handle) or now_iso
        started = parse_iso(failing_since[handle])
        days = (datetime.now(timezone.utc) - started).days if started else 0
        if days >= 5:
            log(f"[health] {handle} has been failing for {days} days "
                f"({failures[handle]} runs) — consider removing")

    accounts_ok = count_ok(status)
    feed = {
        "schema_version": SCHEMA_VERSION,
        "rules_version": RULES_VERSION,
        "generated_at": now_iso,
        "fetched_at": now_iso,
        "last_successful_fetch_at": now_iso if accounts_ok else existing.get("last_successful_fetch_at", existing.get("generated_at")),
        # A fresh fetch has not been deployed yet, by definition. The deploy
        # job records the publication (data/publication.json) and a later
        # rebuild of this same fetch reads it back; see run_rebuild.
        "published_at": None,
        "source": source if new_posts else f"{source}_stale",
        "new_count": fresh_count,
        "accounts_ok": accounts_ok,
        "accounts_total": len(polled_accounts()),
        "source_health": source_health(accounts_ok, len(polled_accounts())),
        "account_status": status,
        "account_failures": failures,
        "account_failing_since": failing_since,
        # Posts currently absent from their publisher's feed, and since when.
        "upstream_missing": upstream_missing,
        **roster_payload(),
        "posts": posts,
    }
    annotate(feed, existing, source_registry(ACCOUNTS, RETIRED_ACCOUNTS, RULES_VERSION), fetched=True)
    write_feed(feed)
    metrics = build_metrics(feed, fetched=len(new_posts), dropped=dropped)
    append_metrics(metrics)
    log(f"[metrics] critical={metrics['critical']} high={metrics['high']} "
        f"noise={metrics['noise']} other_tag={metrics['other_tag']} taiwan={metrics['taiwan_alerts']}")
    log(f"[fetch] done: {len(new_posts)} fetched, {fresh_count} new, {len(posts)} total, "
        f"{accounts_ok}/{len(polled_accounts())} accounts ok (health={feed['source_health']})")


def run_rebuild():
    """Recompute derived fields without network access or fake freshness."""
    existing = load_existing()
    if not existing.get("posts"):
        raise SystemExit("data/feed.json has no posts to rebuild")
    for account in ACCOUNTS:
        if account.get("publication_hold"):
            handle = account["handle"]
            existing.setdefault("account_status", {})[handle] = "policy_hold"
            existing.setdefault("account_failures", {})[handle] = 0
            existing.setdefault("account_failing_since", {}).pop(handle, None)
    posts, dropped = prepare_posts(existing.get("posts", []), [], translate=False)
    # Recomputed rather than carried over, so a rebuild backfills the health
    # fields onto a feed.json written before they existed.
    accounts_ok = count_ok(existing.get("account_status"))
    feed = dict(existing)
    feed.update({
        "schema_version": SCHEMA_VERSION,
        "rules_version": RULES_VERSION,
        "rebuilt_at": iso(datetime.now(timezone.utc)),
        "fetched_at": existing.get("fetched_at", existing.get("generated_at")),
        # Only the deploy job knows whether this fetch went live. Its record
        # names the fetch it deployed; anything else is not evidence about
        # this data and stays null rather than borrowing an older deploy.
        "published_at": published_at_for(existing.get("fetched_at", existing.get("generated_at"))),
        "new_count": 0,
        "accounts_ok": accounts_ok,
        "accounts_total": len(polled_accounts()),
        "source_health": source_health(accounts_ok, len(polled_accounts())),
        **roster_payload(),
        "posts": posts,
    })
    annotate(feed, existing, source_registry(ACCOUNTS, RETIRED_ACCOUNTS, RULES_VERSION))
    write_feed(feed)
    metrics = build_metrics(feed, kind="rule_rebuild", dropped=dropped)
    append_metrics(metrics)
    log(f"[rebuild] {len(posts)} posts retained; dropped={dropped}")


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild-only", action="store_true",
                        help="recompute stored data, RSS and metrics without fetching")
    args = parser.parse_args(argv)
    if args.rebuild_only:
        run_rebuild()
    else:
        run_fetch()


if __name__ == "__main__":
    main()
