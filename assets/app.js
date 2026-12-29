"use strict";

/* page mode: "recent" (index.html, last 7 days) or "archive" (archive.html) */
const MODE = document.body.dataset.mode || "recent";
const WEEK_MS = 7 * 86400 * 1000;

/* ================= account metadata (bilingual) =================
   Mirrors the roster in scripts/fetch_feed.py. `profile` is where a reader
   checks the source by hand — it is not always x.com, because several
   sources are now read from a site or Mastodon feed instead. `retired: true`
   means the source no longer contributes: its posts are still here until the
   120-day window expires, but it is not fetched and does not count toward
   the source-health total. */
const ACCOUNT_META = {
  DarkWebInformer: {
    name: "Dark Web Informer", category: "core", profile: "https://x.com/DarkWebInformer",
    desc: {
      zh: "提供暗網與明網威脅情資:勒索軟體、資料外洩、暗網市場動態與 IOC。",
      en: "Dark & clear web threat intel: ransomware, breaches, dark web market activity and IOCs."
    }
  },
  DailyDarkWeb: {
    name: "Daily Dark Web", category: "core", retired: true,
    profile: "https://x.com/DailyDarkWeb",
    desc: {
      zh: "已停止收錄:dailydarkweb.net 的 feed 仍能解析,但最新一則是 2026-04-27,早已超出 120 天保留期。",
      en: "No longer ingested: dailydarkweb.net still serves a parseable feed, but its newest item is 2026-04-27 — well past the 120-day window."
    }
  },
  ransomwarelive: {
    name: "Ransomware.live", category: "core", profile: "https://www.ransomware.live/",
    desc: {
      zh: "自動監控勒索軟體洩密網站,受害者一上架就發布,純情資流。",
      en: "Automated ransomware leak-site monitor: publishes each victim as it is listed. Pure intel feed."
    }
  },
  ransomlook: {
    name: "RansomLook", category: "core", profile: "https://www.ransomlook.io/",
    desc: {
      zh: "追蹤勒索軟體集團洩密站與地下論壇貼文,以受害者與集團為索引。",
      en: "Tracks ransomware leak sites and underground forum posts, indexed by victim and group."
    }
  },
  databreaches: {
    name: "DataBreaches.net", category: "core", profile: "https://databreaches.net/",
    desc: {
      zh: "專門追蹤資料外洩與勒索的非營利新聞站,常第一手接觸攻擊者與受害者。只收錄標題與連結。",
      en: "Non-profit news site dedicated to data breaches and extortion, often in first-hand contact with attackers and victims. Headlines and links only."
    }
  },
  campuscodi: {
    name: "Catalin Cimpanu", category: "strong", profile: "https://x.com/campuscodi",
    desc: {
      zh: "資深資安記者,報導暗網洩漏、勒索軟體與重大資安事件。",
      en: "Veteran security journalist covering dark web leaks, ransomware and major incidents."
    }
  },
  GossiTheDog: {
    name: "Kevin Beaumont", category: "strong", profile: "https://cyberplace.social/@GossiTheDog",
    desc: {
      zh: "威脅情資專家,常分享早期警告、勒索軟體與地下趨勢。",
      en: "Threat intel expert; early warnings, ransomware and underground trends."
    }
  },
  GroupIB_TI: {
    name: "Group-IB TI", category: "strong", profile: "https://www.group-ib.com/blog/",
    desc: {
      zh: "Group-IB 官方威脅情報,集團級暗網與網路犯罪追蹤。",
      en: "Group-IB threat intelligence; corporate-grade dark web and cybercrime tracking."
    }
  },
  therecord: {
    name: "The Record", category: "strong", profile: "https://therecord.media/",
    desc: {
      zh: "Recorded Future News 的資安新聞,報導勒索軟體、網路犯罪與執法行動。只收錄標題與連結。",
      en: "Recorded Future News: reporting on ransomware, cybercrime and law-enforcement action. Headlines and links only."
    }
  },
  infostealers: {
    name: "Infostealers (Hudson Rock)", category: "strong", profile: "https://www.infostealers.com/",
    desc: {
      zh: "Hudson Rock 的竊密木馬情資研究:外洩的憑證、受感染主機與攻擊者如何利用。只收錄標題與連結。",
      en: "Hudson Rock's infostealer research: leaked credentials, infected machines and how attackers use them. Headlines and links only."
    }
  },
  Gi7w0rm: {
    name: "Gi7w0rm", category: "extra", profile: "https://infosec.exchange/@Gi7w0rm",
    desc: {
      zh: "獨立研究員,分享惡意軟體、資料洩漏與地下論壇情資。",
      en: "Independent researcher; malware, data leaks and underground forum findings."
    }
  },
  twcertcc: {
    name: "TWCERT/CC", category: "zhtw", profile: "https://www.twcert.org.tw/",
    desc: {
      zh: "台灣電腦網路危機處理暨協調中心,中文漏洞通報(TVN)與資安警訊。",
      en: "Taiwan's national CERT: Chinese-language vulnerability notes (TVN) and security alerts."
    }
  },
  vxunderground: {
    name: "vx-underground", category: "extra", retired: true,
    profile: "https://x.com/vxunderground",
    desc: {
      zh: "惡意軟體研究社群。僅在 X 與 Telegram 發布,沒有可讀取的 feed,已停止收錄。",
      en: "Malware research collective. Posts only to X and Telegram, with no readable feed — no longer ingested."
    }
  },
  MonThreat: {
    name: "ThreatMon", category: "extra", retired: true,
    profile: "https://x.com/MonThreat",
    desc: {
      zh: "ThreatMon 官方帳號。僅在 X 發布,沒有可讀取的 feed,已停止收錄。",
      en: "ThreatMon. Posts only to X, with no readable feed — no longer ingested."
    }
  },
  TeamT5_Official: {
    name: "TeamT5 杜浦數位安全", category: "zhtw", retired: true,
    profile: "https://teamt5.org/tw/",
    desc: {
      zh: "台灣威脅情資公司,專精 APT 研究。官網未提供 RSS,已停止收錄。",
      en: "Taiwan threat-intel firm specializing in APT research. Its site publishes no RSS — no longer ingested."
    }
  },
  ransomwatcher: {
    name: "RansomWatcher", category: "core", retired: true,
    profile: "https://x.com/ransomwatcher",
    desc: {
      zh: "從未成功取得任何貼文,找不到對應的 feed,已由 Ransomware.live 與 RansomLook 取代。",
      en: "Never yielded a single post and no feed could be found; replaced by Ransomware.live and RansomLook."
    }
  },
  CTI_Alerts: {
    name: "CTI Alerts", category: "strong", retired: true,
    profile: "https://x.com/CTI_Alerts",
    desc: {
      zh: "從未成功取得任何貼文,找不到對應的 feed,已停止收錄。",
      en: "Never yielded a single post and no feed could be found — no longer ingested."
    }
  }
};

const CATEGORIES = {
  core:   { color: "var(--red)",     chip: "chip-red" },
  strong: { color: "var(--blue)",    chip: "chip-blue" },
  extra:  { color: "var(--orange)",  chip: "chip-orange" },
  zhtw:   { color: "var(--magenta)", chip: "chip-magenta" }
};
const CATEGORY_ORDER = ["core", "strong", "extra", "zhtw"];
/* An unknown category is a roster the fetcher has moved on from, not a reason to
   throw: CATEGORIES[undefined].color took the whole render down with it. */
const CATEGORY_STYLE = cat => CATEGORIES[cat] || { color: "var(--muted)", chip: "chip-plain" };

/* ===== one roster, two files, and only one of them decides =====
   ACCOUNT_META above is presentation: the bilingual name and description, which
   nothing in fetch_feed.py has an opinion about. Everything a reader can act on
   -- which category a source counts in, whether it is still ingested, and where
   to check it by hand -- is the fetcher's, and is read from data/feed.json here.

   It was not, and the drift was already live: ACCOUNT_META's own `category` was
   what the filter chips, the card colours and the source list all used, while
   feed.json published `categories` every run to nobody. @DailyDarkWeb was
   missing `retired: true` here for a week and only looked right because the
   retired check happened to union both copies. `profile` for the six retired
   sources existed in this file and nowhere else at all.

   The literal is the offline fallback -- index.html renders SEED before the
   fetch resolves, and that has to keep working -- so both copies must stay true.
   DashboardLabelTests gates them against the roster field by field.

   SEED itself was the third copy and the one nobody was checking: it named
   three sources the fetcher had already retired and told the reader their posts
   were on the way. See the comment above SEED. */
function accountMeta(handle) {
  const meta = ACCOUNT_META[handle] || null;
  const data = state.data || {};
  const category = (data.categories || {})[handle] || (meta && meta.category);
  return {
    name: (meta && meta.name) || handle,
    desc: meta && meta.desc,
    category,
    profile: (data.profiles || {})[handle] || (meta && meta.profile) || "",
    /* `retired` is a list rather than a flag per source, so an absent list means
       "not published", not "nothing is retired" -- fall back rather than union. */
    retired: Array.isArray(data.retired) ? data.retired.includes(handle)
                                         : Boolean(meta && meta.retired),
    known: Boolean(meta) || Boolean((data.categories || {})[handle]),
  };
}

/* Every source the fetcher knows about, plus any this file names that it does
   not. Iterating ACCOUNT_META alone meant a source added to the Python roster
   was absent from the site's source list until someone remembered to edit here,
   and its posts were dropped by every category filter on the way. */
const rosterHandles = () => [
  ...new Set([...Object.keys((state.data || {}).categories || {}),
              ...Object.keys(ACCOUNT_META)]),
];

const TAGS = {
  ransomware: { color: "var(--red)",     chip: "chip-red" },
  breach:     { color: "var(--orange)",  chip: "chip-orange" },
  market:     { color: "var(--purple)",  chip: "chip-purple" },
  malware:    { color: "var(--magenta)", chip: "chip-magenta" },
  vuln:       { color: "var(--blue)",    chip: "chip-blue" },
  darkweb:    { color: "var(--mint)",    chip: "chip-mint" },
  phishing:   { color: "var(--magenta)", chip: "chip-magenta" },
  apt:        { color: "var(--purple)",  chip: "chip-purple" },
  ddos:       { color: "var(--red)",     chip: "chip-red" },
  credential: { color: "var(--orange)",  chip: "chip-orange" },
  access:     { color: "var(--blue)",    chip: "chip-blue" },
  crypto:     { color: "var(--mint)",    chip: "chip-mint" },
  incident:   { color: "var(--red)",     chip: "chip-red" },
  supplychain:{ color: "var(--orange)",  chip: "chip-orange" },
  ai:         { color: "var(--purple)",  chip: "chip-purple" },
  fraud:      { color: "var(--magenta)", chip: "chip-magenta" },
  lawenforcement: { color: "var(--blue)", chip: "chip-blue" },
  other:      { color: "var(--muted)",   chip: "chip-plain" }
};

/* ===== the browser does not score anything =====
   This file used to carry a second copy of the scoring engine -- SIGNAL_RULES,
   CRITICAL_RULES, MARKETING_RX and a tierForScore() -- as a "fallback" for
   posts arriving without a tier. It was never a fallback, it was a second
   policy, and it had already drifted three ways from scripts/fetch_feed.py:
     - its CRITICAL_RULES were the pre-2026-08-29.3 set, so it knew nothing
       about the 240-character lead window, the 10,000 scale floor, headline
       phrasing or the claims-access distinction -- the exact rules the human
       labelling loop measured at 0.6923 pin precision before they were fixed;
     - its tierForScore() promoted any score >= 5 to CRITICAL, something the
       Python tier function has never done at any version;
     - its Taiwan regex had no 平台中 guard, so it would have re-created the
       one false country alert the fetcher documents as fixed.
   Nothing here decides; these read what Python wrote. A post without a tier
   is reported as unrated rather than quietly graded by a different rule set.

   Which is also why the row this file renders had to be made self-consistent on
   the Python side: three posts arrived carrying tier "critical" and score 0 or 2,
   and this file dutifully printed both, because printing what Python decided is
   its whole job. Fixed in score_post()'s critical floor as of 2026-08-30.1 -- a
   CRITICAL post now always arrives with a score of at least 3. Not asserted here:
   a guard in this file would be a fourth reading of the same rule. */
const scoreOf = p => (typeof p.score === "number" ? p.score : null);
/* -1, not 0: unrated sorts below a genuine 0 instead of tying with it */
const sortScore = p => (typeof p.score === "number" ? p.score : -1);
const isCritical = p => p.tier === "critical";
const isPriority = p => p.tier === "critical" || p.tier === "high";
/* An unrated post is not noise. Hiding it would silently drop a post for
   failing to carry a field, which is the opposite of degradation being
   visible; it stays in the feed, carries no priority badge, and reads as
   "unrated" wherever a tier is written out (report body, CSV). */
const isNoise = p => p.tier === "noise";

/* ================= mascots (inline SVG) ================= */
/* sleeping ghost — empty state */
const GHOST_SVG = `
<svg viewBox="0 0 150 122" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <ellipse cx="72" cy="114" rx="40" ry="6" fill="rgba(37,31,64,.12)"/>
  <path d="M40 104 V62 Q40 28 72 28 Q104 28 104 62 V104 L94 95 L83 104 L72 95 L61 104 L50 95 Z"
        fill="#efe9fc" stroke="#8b30f0" stroke-width="2.5" stroke-linejoin="round"/>
  <path d="M58 62 Q62 66.5 66 62" stroke="#4a3f6e" stroke-width="2.2" fill="none" stroke-linecap="round"/>
  <path d="M78 62 Q82 66.5 86 62" stroke="#4a3f6e" stroke-width="2.2" fill="none" stroke-linecap="round"/>
  <ellipse cx="55" cy="72" rx="5" ry="3" fill="#f7b8d0" opacity=".9"/>
  <ellipse cx="89" cy="72" rx="5" ry="3" fill="#f7b8d0" opacity=".9"/>
  <path d="M68 76 Q72 79 76 76" stroke="#4a3f6e" stroke-width="2" fill="none" stroke-linecap="round"/>
  <text x="112" y="34" font-family="monospace" font-size="13" fill="#0aa6bd">z</text>
  <text x="120" y="24" font-family="monospace" font-size="16" fill="#0aa6bd">Z</text>
  <circle cx="30" cy="40" r="3" fill="#e06400"/>
</svg>`;

/* alert bar faces */
const FACE_ALERT = `
<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <circle cx="8.2" cy="9.5" r="2.1" fill="currentColor"/>
  <circle cx="15.8" cy="9.5" r="2.1" fill="currentColor"/>
  <ellipse cx="12" cy="16.2" rx="2.7" ry="3.2" fill="currentColor"/>
  <path d="M20.5 4.5 q1.6 1.8 .6 4" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round"/>
</svg>`;
const FACE_CALM = `
<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
  <path d="M5.5 10 q2.2 2.6 4.4 0"/>
  <path d="M14.1 10 q2.2 2.6 4.4 0"/>
  <path d="M9 15.5 q3 3 6 0"/>
</svg>`;

/* ================= watch countries (alert bar) ================= */
const COUNTRIES = {
  taiwan:    { zh: "台灣", en: "Taiwan" },
  japan:     { zh: "日本", en: "Japan" },
  korea:     { zh: "韓國", en: "Korea" },
  china:     { zh: "中國", en: "China" },
  hongkong:  { zh: "香港", en: "Hong Kong" },
  singapore: { zh: "新加坡", en: "Singapore" },
  usa:       { zh: "美國", en: "USA" },
  uk:        { zh: "英國", en: "UK" },
  germany:   { zh: "德國", en: "Germany" },
  australia: { zh: "澳洲", en: "Australia" }
};

/* ================= i18n ================= */
const I18N = {
  zh: {
    docTitle: "DARKWATCH — 暗網威脅情資監控台",
    docTitleArchive: "DARKWATCH — 歷史情資",
    eyebrow: "DARK WEB · THREAT INTELLIGENCE · 每日兩次排程",
    titleHtml: '暗網<span class="hl-a">威脅情資</span>即時<span class="hl-b">監控台</span>',
    tagline: "彙整公開資安來源、勒索聲稱與官方漏洞公告，提供企業資安分流及供應鏈監看線索。每來源的新鮮度、原始依據與查證狀態可供核對。",
    updated: "最近抓取", source: "資料來源", cadence: "每日兩次排程，可能延遲",
    postsUnit: "則情資", newPosts: "本次新增",
    staleNotice: hours => `⚠ 資料已 ${hours} 小時未更新(正常為每日兩次)—— 抓取排程可能中斷,請以原始來源為準。`,
    sourcesLabel: "來源回報",
    degradedNotice: (ok, total) => `⚠ 只有 ${ok}/${total} 個追蹤來源回報成功 —— 本頁顯示的是這少數帳號的貼文,不是完整情資,上方「新增」數也只反映它們。缺漏的來源不會有任何提示,請勿把本頁的「沒有相關情資」當作結論。`,
    downNotice: total => `🔴 ${total} 個追蹤來源全部抓取失敗 —— 以下完全是歷史資料,沒有任何新情資。請以原始來源為準。`,
    sampleNotice: "目前顯示為示範資料 — 首次排程抓取完成後,將自動替換為各帳號的即時貼文。",
    searchPlaceholder: "搜尋全部貼文:關鍵字、帳號、CVE…",
    /* A placeholder is not a name: it disappears the moment you type and is
       not what every screen reader reads out. Both inputs get a real one. */
    searchLabel: "搜尋全部貼文", kwInputLabel: "新增關注關鍵字",
    skipToFeed: "跳到情資流",
    feedStatus: (shown, total) => `目前顯示 ${shown} 則,共 ${total} 則`,
    catLabel: "分類", tagLabel: "主題",
    catAll: "全部", catCore: "高度推薦", catStrong: "強力推薦", catExtra: "補充推薦", catZh: "中文情資",
    catRetired: "已停止收錄",
    pagesNav: "頁面",
    tabTriage: "今日分流",
    footEvents: "事件分流",
    footMetrics: "評鑑儀表板",
    footLabel: "人工標註（僅限本機工作區）",
    eventAssessment: "事件判定",
    accountHeld: "再發布權限待確認 · 已暫停",
    tagNames: { ransomware: "勒索軟體", breach: "資料外洩", market: "暗網市場", malware: "惡意軟體", vuln: "漏洞/利用", darkweb: "Onion/Tor", phishing: "網路釣魚", apt: "APT", ddos: "DDoS", credential: "帳密", access: "初始存取", crypto: "加密資產", incident: "資安事件", supplychain: "供應鏈", ai: "AI 安全", fraud: "詐騙", lawenforcement: "執法行動", other: "其他" },
    sortLabel: "排序", sortPriority: "🔴 CRITICAL 置頂", sortLatest: "最新",
    priorityBadge: "⚡ 高優先", criticalBadge: "🔴 極重要",
    top5Title: "近七天優先情資 Top 5", top5Note: "跨所有來源、不套用下方篩選；依 CRITICAL／HIGH、分數與時間排序。優先度不代表事件已確認。",
    favorite: "收藏", unfavorite: "取消收藏", favoritesOnly: "只看收藏", exportCsv: "匯出目前結果 CSV",
    reportError: "回報誤判", copyIoc: "複製", copied: "已複製", loadMore: "載入更多", showing: "目前顯示",
    iocLabel: "觀測值",
    iocNote: "自動擷取、未經驗證的觀測值,可能包含新聞與來源網站;請先查證,勿直接匯入封鎖清單。",
    themeDark: "深色模式", themeLight: "亮色模式", metricsNav: "評鑑趨勢", rssNav: "RSS 訂閱",
    noiseChip: "一般貼文(非資安)",
    accounts: "追蹤來源",
    feedTitle: "即時情資流・近 7 天", feedTitleArchive: "歷史情資流・7 天以前",
    navRecent: "最新情資", navArchive: "歷史情資",
    watchLabel: "警示國別",
    kwLabel: "★ 關注關鍵字",
    kwPlaceholder: "輸入關鍵字後按 Enter 加入…",
    kwRemove: "移除",
    alertHit: (name, n) => `警示:偵測到 ${n} 則與「${name}」相關的情資 — 點選只看相關貼文`,
    alertNone: name => `目前沒有與「${name}」相關的情資`,
    alertView: "只看相關貼文", alertClear: "✕ 清除篩選,顯示全部",
    watchTag: name => `${name}相關`,
    postsCount: n => `${n} 則`,
    openOnX: "在 X 上查看 ↗",
    openSource: "查看來源 ↗",
    mtNote: "機器翻譯",
    showOrig: "看原文", showTrans: "看譯文",
    empty: "沒有符合條件的情資 — 請調整過濾條件。",
    emptyArchive: "還沒有 7 天以前的歷史貼文。",
    sources: { sample: "示範資料", feeds: "來源自家 RSS", nitter: "Nitter RSS", feeds_stale: "來源 RSS(快取)", nitter_stale: "Nitter RSS(快取)" },
    ago: { now: "剛剛", m: n => `${n} 分鐘前`, h: n => `${n} 小時前`, d: n => `${n} 天前` },
    footCadence: "GitHub Actions 每日 04:23 / 12:30(UTC+8)排程，非即時保證",
    footSource: "資料來自各帳號公開貼文,著作權屬原作者",
    footDisclaimer: "本站為情資彙整工具,內容由來源帳號自動抓取,不代表本站立場;引用前請自行查證原始來源。"
  },
  en: {
    docTitle: "DARKWATCH — Dark Web Threat Intel Console",
    docTitleArchive: "DARKWATCH — Threat Intel Archive",
    eyebrow: "DARK WEB · THREAT INTELLIGENCE · SCHEDULED TWICE DAILY",
    titleHtml: 'Dark Web <span class="hl-a">Threat Intel</span>, <span class="hl-b">Live Console</span>',
    tagline: "Public security reporting, ransomware claims and official advisories for enterprise triage and supply-chain monitoring. Check each source's freshness, original evidence and verification status.",
    updated: "Last fetch", source: "Source", cadence: "Twice daily; delays possible",
    postsUnit: "posts", newPosts: "new this update",
    staleNotice: hours => `⚠ Data has not refreshed for ${hours}h (normally twice daily) — the fetch pipeline may be down; verify against the original sources.`,
    sourcesLabel: "Sources",
    degradedNotice: (ok, total) => `⚠ Only ${ok}/${total} tracked sources reported successfully — this page shows posts from those few accounts, not the full picture, and the "new" count above reflects only them. The missing sources fail silently, so do not read "nothing here" as an answer.`,
    downNotice: total => `🔴 All ${total} tracked sources failed to fetch — everything below is historical data with nothing new. Verify against the original sources.`,
    sampleNotice: "Showing sample data — it will be replaced with live posts after the first scheduled fetch completes.",
    searchPlaceholder: "Search all posts: keywords, accounts, CVEs…",
    searchLabel: "Search all posts", kwInputLabel: "Add a watch keyword",
    skipToFeed: "Skip to the intel feed",
    feedStatus: (shown, total) => `Showing ${shown} of ${total} posts`,
    catLabel: "Category", tagLabel: "Topic",
    catAll: "All", catCore: "Top picks", catStrong: "Strong", catExtra: "Extra", catZh: "Chinese",
    catRetired: "retired",
    pagesNav: "Pages",
    tabTriage: "Daily triage",
    footEvents: "Events",
    footMetrics: "Evaluation dashboard",
    footLabel: "Labelling (local checkout only)",
    eventAssessment: "Event assessment",
    accountHeld: "Paused: redistribution permission pending",
    tagNames: { ransomware: "Ransomware", breach: "Data breach", market: "Dark market", malware: "Malware", vuln: "Vuln/Exploit", darkweb: "Onion/Tor", phishing: "Phishing", apt: "APT", ddos: "DDoS", credential: "Credentials", access: "Initial access", crypto: "Crypto theft", incident: "Incident", supplychain: "Supply chain", ai: "AI security", fraud: "Fraud", lawenforcement: "Law enforcement", other: "Other" },
    sortLabel: "Sort", sortPriority: "🔴 CRITICAL first", sortLatest: "Latest",
    priorityBadge: "⚡ PRIORITY", criticalBadge: "🔴 CRITICAL",
    top5Title: "Past 7 days: Top 5 priority intel", top5Note: "Across all sources, independent of filters below. Ranked by tier, score and time; priority does not mean confirmed.",
    favorite: "Save", unfavorite: "Unsave", favoritesOnly: "Saved only", exportCsv: "Export current results CSV",
    reportError: "Report misclassification", copyIoc: "Copy", copied: "Copied", loadMore: "Load more", showing: "Showing",
    iocLabel: "Observables",
    iocNote: "Auto-extracted, unverified observables. May include news and source sites — verify before use, do not import into a blocklist as-is.",
    themeDark: "Dark mode", themeLight: "Light mode", metricsNav: "Evaluation trends", rssNav: "RSS feed",
    noiseChip: "Non-security posts",
    accounts: "Tracked sources",
    feedTitle: "Live intel feed · last 7 days", feedTitleArchive: "Archive feed · older than 7 days",
    navRecent: "Latest", navArchive: "Archive",
    watchLabel: "Watch country",
    kwLabel: "★ Watch keywords",
    kwPlaceholder: "Type a keyword and press Enter…",
    kwRemove: "Remove",
    alertHit: (name, n) => `Alert: ${n} post${n > 1 ? "s" : ""} matching ${name} detected — click to view only those`,
    alertNone: name => `No intel matching ${name} right now`,
    alertView: "Only matches", alertClear: "✕ Clear filter, show all",
    watchTag: name => `${name}-related`,
    postsCount: n => `${n} posts`,
    openOnX: "Open on X ↗",
    openSource: "View source ↗",
    mtNote: "machine translated",
    showOrig: "Original", showTrans: "Translation",
    empty: "No intel matches the current filters — try adjusting them.",
    emptyArchive: "No posts older than 7 days yet.",
    sources: { sample: "Sample data", feeds: "Publisher RSS", nitter: "Nitter RSS", feeds_stale: "Publisher RSS (cached)", nitter_stale: "Nitter RSS (cached)" },
    ago: { now: "just now", m: n => `${n}m ago`, h: n => `${n}h ago`, d: n => `${n}d ago` },
    footCadence: "GitHub Actions scheduled at 04:23 / 12:30 (UTC+8); not a real-time guarantee",
    footSource: "content belongs to the original authors",
    footDisclaimer: "This site is an aggregation tool; posts are fetched automatically from the source accounts and do not represent this site's views. Verify with the original source before citing."
  }
};

/* ===== seed data start (replaced by data/feed.json at runtime) ===== */
/* The offline fallback, and a promise this file has to be able to keep.
   Every post says "will appear here after the first scheduled fetch", so a
   handle in here that the fetcher no longer reads is the page telling a reader
   to wait for something that is never coming. Three of the seven did exactly
   that -- @DailyDarkWeb, @vxunderground and @MonThreat, retired months ago --
   two more sent the reader to x.com for sources that publish on a Mastodon
   instance, and four active sources had no placeholder at all, among them both
   leak-site trackers. It is one post per *active* source now -- not retired
   and not on publication hold, since a held source is not fetched either --
   asserted handle for handle and URL for URL against the Python roster by
   SeedFallbackTests,
   which is the only thing that will keep it true: nothing a reader does reaches
   this code path, so it cannot rot loudly.

   The tier, score and tags are what scripts/fetch_feed.py returns for these
   texts, pasted in -- not values chosen by hand and not values the browser
   works out. Before the client-side engine was deleted the seed was scored in
   the browser instead, and its `score >= 5 -> critical` rule badged four of the
   then seven as CRITICAL: the drift was on display in the demo the whole time.
   The score and tier survived that because a test checked them. `tags` did not:
   five of the seven carried chips chosen by hand, one of them "other" -- the
   tag that means the classifier found nothing -- for text classify() tags
   "darkweb". All three are derived now, and if a rule change moves one of these
   numbers the suite names the post and what the engine returns; pasting that in
   is the whole fix. `countries` is the one field left alone, for the reason the
   comment above s8 gives.

   The dates are frozen on purpose. A literal cannot know what today is, and a
   fallback that is only on screen until fetch() resolves does not need to. */
const SEED = {
  generated_at: "2026-07-11T00:00:00Z",
  source: "sample",
  posts: [
    { id: "s3", handle: "ransomlook", name: "RansomLook", sample: true,
      tier: "high", score: 6, countries: [],
      text: "[Sample 示範] Leak-site and forum tracking placeholder — ransomware victims and underground forum posts indexed by @ransomlook will appear here after the first scheduled fetch.",
      url: "https://www.ransomlook.io/", created_at: "2026-07-10T21:05:00Z", tags: ["ransomware", "breach", "market"] },
    { id: "s4", handle: "campuscodi", name: "Catalin Cimpanu", sample: true,
      tier: "high", score: 6, countries: [],
      text: "[Sample 示範] Security journalism placeholder — dark web leak and ransomware reporting from @campuscodi will appear here after the first scheduled fetch.",
      url: "https://x.com/campuscodi", created_at: "2026-07-10T18:20:00Z", tags: ["ransomware", "breach", "darkweb"] },
    { id: "s5", handle: "GossiTheDog", name: "Kevin Beaumont", sample: true,
      tier: "high", score: 6, countries: [],
      text: "[Sample 示範] Early warning placeholder — vulnerability and exploitation alerts from @GossiTheDog will appear here after the first scheduled fetch. CVE-0000-00000",
      url: "https://cyberplace.social/@GossiTheDog", created_at: "2026-07-10T16:55:00Z", tags: ["vuln"] },
    { id: "s6", handle: "GroupIB_TI", name: "Group-IB TI", sample: true,
      tier: "high", score: 3, countries: [],
      text: "[Sample 示範] Vendor research placeholder — APT campaign and malware writeups from @GroupIB_TI will appear here after the first scheduled fetch.",
      url: "https://www.group-ib.com/blog/", created_at: "2026-07-10T15:30:00Z", tags: ["malware", "apt"] },
    /* countries stays empty here as it does on every sample, and this is the
       only field in the seed that is not what the fetcher would return:
       classify_countries() gives ["taiwan"] for any twcertcc post scoring this
       high, because the roster pins that source to a country. The watch panel
       counts what it is given, so pasting that in would open a cold visit on
       "台灣警訊 1" -- a number a reader would act on and that stands for no
       real post. A wrong score is a wrong label on a placeholder; a wrong
       alert count is an alert. */
    { id: "s8", handle: "twcertcc", name: "TWCERT/CC", sample: true,
      tier: "high", score: 3, countries: [],
      text: "[Sample 示範] 中文漏洞通報範例 —— @twcertcc 的 TVN 漏洞通報與資安警訊會在首次排程抓取後顯示於此。",
      url: "https://www.twcert.org.tw/", created_at: "2026-07-10T11:15:00Z", tags: ["vuln"] },
    { id: "s9", handle: "databreaches", name: "DataBreaches.net", sample: true,
      tier: "high", score: 5, countries: [],
      text: "[Sample 示範] Breach reporting placeholder — data breach and extortion headlines from @databreaches will appear here after the first scheduled fetch.",
      url: "https://databreaches.net/", created_at: "2026-07-10T10:40:00Z", tags: ["breach"] },
    { id: "s10", handle: "therecord", name: "The Record", sample: true,
      tier: "high", score: 4, countries: [],
      text: "[Sample 示範] Cybercrime news placeholder — ransomware and law-enforcement headlines from @therecord will appear here after the first scheduled fetch.",
      url: "https://therecord.media/", created_at: "2026-07-10T10:10:00Z", tags: ["ransomware"] },
    { id: "s11", handle: "infostealers", name: "Infostealers (Hudson Rock)", sample: true,
      tier: "normal", score: 2, countries: [],
      text: "[Sample 示範] Infostealer research placeholder — stolen-credential and infostealer headlines from @infostealers will appear here after the first scheduled fetch.",
      url: "https://www.infostealers.com/", created_at: "2026-07-10T09:40:00Z", tags: ["breach", "malware", "credential"] }
  ]
};
/* ===== seed data end ===== */

/* ================= state ================= */
function readPref(key) {
  try { return localStorage.getItem(key); } catch (e) { return null; }
}
function savePref(key, val) {
  try { localStorage.setItem(key, val); } catch (e) {}
}
/* first visit: default to the browser language; afterwards the saved choice wins */
const browserLang = ((navigator.language || navigator.userLanguage || "zh")
  .toLowerCase().startsWith("zh")) ? "zh" : "en";
function readKeywords() {
  try {
    const arr = JSON.parse(readPref("dw-keywords") || "[]");
    return Array.isArray(arr) ? arr.filter(k => typeof k === "string" && k.trim()).slice(0, 20) : [];
  } catch (e) { return []; }
}
function readSet(key) {
  try {
    const arr = JSON.parse(readPref(key) || "[]");
    return new Set(Array.isArray(arr) ? arr.filter(v => typeof v === "string") : []);
  } catch (e) { return new Set(); }
}
const state = {
  lang: readPref("dw-lang") || browserLang,
  watch: COUNTRIES[readPref("dw-watch")] ? readPref("dw-watch") : "taiwan",
  keywords: readKeywords(),  /* user-defined watch keywords */
  watchOnly: false,
  sort: readPref("dw-sort") === "latest" ? "latest" : "priority",
  showNoise: false,     /* score-0 posts (coffee, music…) hidden by default */
  showOrig: new Set(),  /* post ids temporarily showing the original text */
  favorites: readSet("dw-favorites"),
  favoritesOnly: false,
  limit: 60,
  theme: readPref("dw-theme") === "dark" ? "dark" : "light",
  q: "",
  cat: "all",
  tags: new Set(),
  account: null,
  data: SEED
};
const $ = id => document.getElementById(id);
const t = () => I18N[state.lang];

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function safeUrl(value, fallback = "#") {
  if (!value) return fallback;
  try {
    const url = new URL(String(value || ""), location.href);
    return ["http:", "https:"].includes(url.protocol) ? url.href : fallback;
  } catch (e) { return fallback; }
}
function linkify(text) {
  const raw = String(text ?? "");
  const rx = /https?:\/\/[^\s<>"']+/g;
  let html = "", last = 0, match;
  while ((match = rx.exec(raw))) {
    html += escapeHtml(raw.slice(last, match.index));
    const url = safeUrl(match[0], "");
    html += url
      ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(match[0])}</a>`
      : escapeHtml(match[0]);
    last = match.index + match[0].length;
  }
  return html + escapeHtml(raw.slice(last));
}
function timeAgo(isoStr) {
  const then = Date.parse(isoStr);
  if (isNaN(then)) return isoStr || "";
  const s = Math.max(0, (Date.now() - then) / 1000);
  const ago = t().ago;
  if (s < 60) return ago.now;
  if (s < 3600) return ago.m(Math.floor(s / 60));
  if (s < 86400) return ago.h(Math.floor(s / 3600));
  return ago.d(Math.floor(s / 86400));
}
function fmtUtc(isoStr) {
  const d = new Date(isoStr);
  if (isNaN(d)) return "—";
  return d.toISOString().slice(0, 16).replace("T", " ") + " UTC";
}
/* viewer-local time with an explicit UTC-offset label, e.g. "2026-07-18 05:11 (UTC+8)" */
function fmtLocal(isoStr) {
  const d = new Date(isoStr);
  if (isNaN(d)) return "—";
  const pad = n => String(n).padStart(2, "0");
  const off = -d.getTimezoneOffset() / 60;
  const offLabel = "UTC" + (off >= 0 ? "+" : "") + (Number.isInteger(off) ? off : off.toFixed(1));
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
         `${pad(d.getHours())}:${pad(d.getMinutes())} (${offLabel})`;
}

/* ================= filtering ================= */
function isRecent(p) {
  // bundled sample data has fixed dates; keep it visible so a failed
  // feed fetch shows the placeholder feed instead of a blank page
  if (p.sample) return MODE !== "archive";
  const ts = Date.parse(p.created_at);
  return Number.isFinite(ts) && ts <= Date.now() + 300000 && (Date.now() - ts) <= WEEK_MS;
}
/* Country matching is decided by classify_countries() in the fetcher and read
   from p.countries here. The browser-side copy of the ten country regexes went
   with the scoring engine: it had no 平台中 guard and no SOURCE_COUNTRY roster,
   so on a post without p.countries it answered a different question than the
   site's own metrics did. A post that carries no countries field matches no
   country -- the fetcher writes the field for every post it keeps. */
function matchCountry(p) {
  return Array.isArray(p.countries) && p.countries.includes(state.watch);
}
function matchedKeywords(p) {
  if (!state.keywords.length) return [];
  const hay = ((p.text || "") + " " + (p.text_zh || "")).toLowerCase();
  return state.keywords.filter(k => hay.includes(k.toLowerCase()));
}
/* a post is "watched" if it matches the country rules OR any user keyword */
function matchWatch(p) {
  return matchCountry(p) || matchedKeywords(p).length > 0;
}
function visiblePosts() {
  const q = state.q.trim().toLowerCase();
  return (state.data.posts || []).filter(p => {
    /* A post from a source neither the data nor this file names is shown under
       "all" and filtered out of every category, which is the old behaviour; what
       changed is that the fetcher's roster is now what decides the category. */
    if (state.cat !== "all" && accountMeta(p.handle).category !== state.cat) return false;
    if (state.account && p.handle !== state.account) return false;
    if (state.tags.size && !(p.tags || []).some(tag => state.tags.has(tag))) return false;
    const iocText = Object.values(p.iocs || {}).flat().join(" ") + " " + (p.enrichment?.cves || []).map(row => row.cve).join(" ");
    const hay = `${p.text || ""} ${p.text_zh || ""} ${p.handle || ""} ${p.name || ""} ${iocText}`.toLowerCase();
    if (q && !hay.includes(q)) return false;
    if (state.watchOnly && !matchWatch(p)) return false;
    if (state.favoritesOnly && !state.favorites.has(favoriteKey(p))) return false;
    // hide non-security chatter unless toggled on; search still covers it
    if (!state.showNoise && !q && isNoise(p)) return false;
    // The 7-day window only applies when browsing: searching and the
    // alert view always cover ALL posts.
    if (!q && !state.watchOnly) {
      if (MODE === "archive" ? isRecent(p) : !isRecent(p)) return false;
    }
    return true;
  });
}

function resetLimit() { state.limit = 60; }

/* ================= rendering ================= */
function renderStatic() {
  const L = t();
  document.documentElement.lang = state.lang === "zh" ? "zh-Hant" : "en";
  document.documentElement.dataset.theme = state.theme;
  document.title = MODE === "archive" ? L.docTitleArchive : L.docTitle;
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const val = L[el.dataset.i18n];
    if (typeof val === "string") el.textContent = val;
  });
  document.querySelectorAll("[data-i18n-aria]").forEach(el => {
    const val = L[el.dataset.i18nAria];
    if (typeof val === "string") el.setAttribute("aria-label", val);
  });
  $("hero-title").innerHTML = L.titleHtml;
  $("search").placeholder = L.searchPlaceholder;
  $("search").setAttribute("aria-label", L.searchLabel);
  $("lang-zh").setAttribute("aria-pressed", String(state.lang === "zh"));
  $("lang-en").setAttribute("aria-pressed", String(state.lang === "en"));
  if ($("theme-toggle")) {
    $("theme-toggle").textContent = state.theme === "dark" ? `☀ ${L.themeLight}` : `◐ ${L.themeDark}`;
    $("theme-toggle").setAttribute("aria-pressed", String(state.theme === "dark"));
  }
  if ($("tab-metrics")) $("tab-metrics").textContent = L.metricsNav;
  if ($("tab-rss")) $("tab-rss").textContent = L.rssNav;
}

function renderAlert() {
  const L = t();
  const country = COUNTRIES[state.watch];
  const name = country[state.lang] + (state.keywords.length ? " / ★" : "");
  const matches = (state.data.posts || []).filter(matchWatch);
  const bar = $("alert-bar");
  bar.hidden = false;
  bar.classList.toggle("alert-hot", matches.length > 0);
  const clickable = matches.length > 0 || state.watchOnly;
  bar.classList.toggle("alert-clickable", clickable);
  /* This element used to become role="button" with tabindex="0" while it is
     clickable. It contains a <select>, a text input and three buttons, and a
     role="button" ancestor flattens all of them: the country selector and the
     keyword field stop being a selector and a field. Nothing was gained for
     it either -- #alert-view is a real button, shown under exactly this
     condition, running exactly this handler, so keyboard users already had
     the action. The click handler on the bar stays as a mouse affordance. */
  $("alert-ico").innerHTML = matches.length ? FACE_ALERT : FACE_CALM;
  $("alert-text").textContent = matches.length
    ? L.alertHit(name, matches.length)
    : L.alertNone(name);
  const btn = $("alert-view");
  btn.hidden = !matches.length && !state.watchOnly;
  btn.textContent = state.watchOnly ? L.alertClear : L.alertView;
  btn.setAttribute("aria-pressed", String(state.watchOnly));
  const sel = $("watch-country");
  sel.innerHTML = Object.entries(COUNTRIES).map(([key, c]) =>
    `<option value="${key}"${key === state.watch ? " selected" : ""}>${escapeHtml(c[state.lang])}</option>`
  ).join("");
  $("kw-chips").innerHTML = state.keywords.map(k =>
    `<button class="kw-chip" data-kw-del="${escapeHtml(k)}" title="${escapeHtml(L.kwRemove)}">` +
    `★ ${escapeHtml(k)} <span class="x">×</span></button>`
  ).join("");
  $("kw-input").placeholder = L.kwPlaceholder;
  $("kw-input").setAttribute("aria-label", L.kwInputLabel);
}

function renderNav() {
  const L = t();
  const posts = state.data.posts || [];
  const recent = posts.filter(isRecent).length;
  $("tab-recent").textContent = `${L.navRecent} · ${recent}`;
  $("tab-archive").textContent = `${L.navArchive} · ${posts.length - recent}`;
  $("tab-recent").classList.toggle("active", MODE !== "archive");
  $("tab-archive").classList.toggle("active", MODE === "archive");
  if (MODE === "archive") $("tab-archive").setAttribute("aria-current", "page");
  else $("tab-recent").setAttribute("aria-current", "page");
}

function favoriteKey(p) { return `${p.handle || ""}:${p.id || ""}`; }

function priorityCompare(a, b) {
  const rank = { critical: 3, high: 2, normal: 1, noise: 0 };
  return ((rank[b.tier] ?? -1) - (rank[a.tier] ?? -1)) ||
    (sortScore(b) - sortScore(a)) ||
    ((Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0)) ||
    favoriteKey(a).localeCompare(favoriteKey(b));
}

function sortedVisiblePosts() {
  return visiblePosts().sort(state.sort === "priority" ? priorityCompare :
    (a, b) => (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0));
}

function evidenceLabel(p) {
  const labels = state.lang === "zh"
    ? { disputed: "否認／爭議內容，待查證", historical: "歷史／回顧內容，待查證", unverified_claim: "未確認聲稱", needs_verification: "待查證" }
    : { disputed: "Disputed / denial — verify", historical: "Historical context — verify", unverified_claim: "Unverified claim", needs_verification: "Needs verification" };
  return labels[p.evidence_status] || labels.needs_verification;
}

function sourceFreshnessText(handle) {
  const record = (state.data.source_freshness || {})[handle];
  const source = state.data.source_registry?.sources?.find(s => s.source_id === handle);
  if (!record || !source) return "";
  const zh = state.lang === "zh";
  const endpoint = record.last_success_at ? Date.parse(record.last_success_at) : NaN;
  const content = record.last_content_at ? Date.parse(record.last_content_at) : NaN;
  const label = (stamp, threshold) => !Number.isFinite(stamp) ? (zh ? "未知" : "unknown") :
    Date.now() - stamp > threshold * 3600000 ? (zh ? "逾期" : "stale") : (zh ? "近期" : "recent");
  return `${zh ? "端點" : "Endpoint"}: ${source.status === "active" ? label(endpoint, source.endpoint_stale_after_hours) : source.status} · ${zh ? "內容" : "Content"}: ${label(content, source.content_stale_after_hours)}`;
}

function renderEvidence(p) {
  const zh = state.lang === "zh";
  const info = p.enrichment;
  const item = p.source_item;
  if (!item && !info) return "";
  const advisory = info?.advisory;
  const value = advisory?.value;
  const unknown = zh ? "未知" : "unknown";
  const stale = record => record?.stale || record?.status === "stale_cache" ||
    (record?.checked_at && Date.now() - Date.parse(record.checked_at) > 86400000);
  let html = `<details class="evidence-details"><summary>${zh ? "來源、版本與漏洞依據" : "Source, revision and vulnerability evidence"}</summary>`;
  if (item) html += `<p>${zh ? "來源版本" : "Source revision"}: ${escapeHtml(item.revision)} · SHA256 ${escapeHtml(item.content_hash?.slice(0, 12))}<br>` +
    `${zh ? "首次觀測" : "First observed"}: ${escapeHtml(item.first_seen_at || unknown)}<br>` +
    `<a href="${escapeHtml(safeUrl(item.source_url))}" target="_blank" rel="noopener noreferrer">${zh ? "原始來源" : "Original source"}</a> · ${escapeHtml(p.claim?.independent_confirmation || unknown)}</p>`;
  if (advisory) {
    html += `<p>${zh ? "公告查核" : "Advisory retrieval"}: ${escapeHtml(advisory.checked_at || unknown)} · ${escapeHtml(stale(advisory) ? (zh ? "舊快取／待更新" : "stale cache") : advisory.status || unknown)}</p>`;
    if (value) html += `<dl><dt>${zh ? "影響產品（原文）" : "Affected products (source text)"}</dt><dd>${escapeHtml(value.affected_products || unknown)}</dd>` +
      `<dt>${zh ? "影響版本（原文）" : "Affected versions (source text)"}</dt><dd>${escapeHtml(value.affected_versions || unknown)}</dd>` +
      `<dt>${zh ? "解決方法（原文）" : "Remediation (source text)"}</dt><dd>${escapeHtml(value.remediation || unknown)}</dd>` +
      `<dt>CVSS</dt><dd>${escapeHtml(value.cvss || unknown)}</dd></dl>`;
  }
  for (const row of info?.cves || []) {
    const kev = row.kev || {}, epss = row.epss || {};
    const listed = kev.listed === true ? (zh ? "已列入" : "listed") : kev.listed === false ? (zh ? "未列於此版目錄" : "not in this catalog snapshot") : unknown;
    const probability = epss.value?.probability;
    html += `<p><strong>${escapeHtml(row.cve)}</strong><br><a href="${escapeHtml(safeUrl(kev.source_url))}" target="_blank" rel="noopener noreferrer">CISA KEV</a>: ${listed}${stale(kev) ? (zh ? "（舊快取）" : " (stale)") : ""}<br>` +
      `<a href="https://www.first.org/epss/" target="_blank" rel="noopener noreferrer">FIRST EPSS</a>: ${typeof probability === "number" ? (probability * 100).toFixed(2) + "%" : unknown} · ${escapeHtml(epss.value?.date || unknown)}${stale(epss) ? (zh ? "（舊快取）" : " (stale)") : ""}</p>`;
  }
  html += `<p>${zh ? "EPSS 是未來 30 天漏洞遭利用的機率估計；未列入 KEV 不代表安全。版本適用性與修補完成情形仍須核對企業資產。" : "EPSS estimates exploitation probability over the next 30 days. Absence from KEV does not mean safe. Verify affected versions and patch status against your own assets."}</p></details>`;
  return html;
}

function renderTop5() {
  const section = $("top5-section");
  const list = $("top5-list");
  if (!section || !list || MODE === "archive") return;
  const L = t();
  const items = (state.data.posts || []).filter(p => isRecent(p) && isPriority(p));
  items.sort(priorityCompare);
  const top = items.slice(0, 5);
  section.hidden = !top.length;
  $("top5-title").textContent = L.top5Title;
  $("top5-note").textContent = L.top5Note;
  list.innerHTML = top.map((p, index) => {
    const url = safeUrl(p.url);
    const tier = isCritical(p) ? L.criticalBadge : L.priorityBadge;
    return `<a class="top5-item" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">` +
      `<b>${index + 1}</b><span class="top5-tier">${escapeHtml(tier)}</span>` +
      `<span><strong>@${escapeHtml(p.handle)}</strong> · ${escapeHtml(evidenceLabel(p))} · ${escapeHtml(((state.lang === "zh" && p.text_zh) || p.text || "").slice(0, 150))}</span></a>`;
  }).join("");
}

function renderTools() {
  const L = t();
  const fav = $("favorites-only");
  if (fav) {
    fav.textContent = `★ ${L.favoritesOnly} · ${state.favorites.size}`;
    fav.setAttribute("aria-pressed", String(state.favoritesOnly));
  }
  if ($("export-csv")) $("export-csv").textContent = `⇩ ${L.exportCsv}`;
}

function chipHtml(id, cls, label, count, pressed) {
  return `<button class="chip ${cls}" data-chip="${id}" aria-pressed="${pressed}">` +
    `${escapeHtml(label)}${count != null ? ` <span class="n">${count}</span>` : ""}</button>`;
}

function renderChips() {
  const L = t();
  const posts = state.data.posts || [];

  const catCounts = { core: 0, strong: 0, extra: 0, zhtw: 0 };
  posts.forEach(p => {
    const cat = accountMeta(p.handle).category;
    if (cat in catCounts) catCounts[cat]++;
  });
  const catNames = { all: L.catAll, core: L.catCore, strong: L.catStrong, extra: L.catExtra, zhtw: L.catZh };
  let html = `<span class="chip-label">${escapeHtml(L.catLabel)}</span>`;
  html += chipHtml("cat:all", "chip-plain", catNames.all, posts.length, state.cat === "all");
  for (const c of CATEGORY_ORDER) {
    html += chipHtml("cat:" + c, CATEGORIES[c].chip, catNames[c], catCounts[c], state.cat === c);
  }
  $("cat-chips").innerHTML = html;

  const tagCounts = {};
  posts.forEach(p => (p.tags || []).forEach(tag => { tagCounts[tag] = (tagCounts[tag] || 0) + 1; }));
  let thtml = `<span class="chip-label">${escapeHtml(L.tagLabel)}</span>`;
  for (const tag of Object.keys(TAGS)) {
    if (!tagCounts[tag]) continue;
    thtml += chipHtml("tag:" + tag, TAGS[tag].chip, L.tagNames[tag] || tag, tagCounts[tag], state.tags.has(tag));
  }
  const noiseCount = posts.filter(isNoise).length;
  if (noiseCount) {
    thtml += chipHtml("noise:toggle", "chip-plain", L.noiseChip, noiseCount, state.showNoise);
  }
  $("tag-chips").innerHTML = thtml;

  let shtml = `<span class="chip-label">${escapeHtml(L.sortLabel)}</span>`;
  shtml += chipHtml("sort:priority", "chip-orange", L.sortPriority, null, state.sort === "priority");
  shtml += chipHtml("sort:latest", "chip-plain", L.sortLatest, null, state.sort === "latest");
  $("sort-chips").innerHTML = shtml;
}

function renderAccounts() {
  const posts = state.data.posts || [];
  const counts = {};
  posts.forEach(p => { counts[p.handle] = (counts[p.handle] || 0) + 1; });
  const L = t();
  const catNames = { core: L.catCore, strong: L.catStrong, extra: L.catExtra, zhtw: L.catZh };
  let html = "";
  for (const handle of rosterHandles()) {
    const meta = accountMeta(handle);
    const status = (state.data.account_status || {})[handle] || "unknown";
    const failures = (state.data.account_failures || {})[handle] || 0;
    const healthy = status.startsWith("ok");
    /* a retired source is not a failing one: painting it red for ever is how
       a health indicator gets learned as decoration and stops being read */
    const off = meta.retired;
    /* ...and neither is a source paused by policy: the fetcher never asked it,
       so "policy_hold" is a reason, not a failure, and gets the grey dot */
    const held = !off && (state.data.publication_holds || []).includes(handle);
    const dot = off || held ? "off" : (healthy ? "ok" : "fail");
    /* A source the fetcher knows and this file does not still gets a row, with
       its handle in place of a name and no description. Silently omitting it is
       how the roster and the site drifted in the first place. */
    const desc = meta.desc ? meta.desc[state.lang] : "";
    const healthText = off ? L.catRetired : held ? status : status + " · " + failures;
    html += `<button class="account${off ? " account-off" : ""}" data-account="${escapeHtml(handle)}" style="--acc:${CATEGORY_STYLE(meta.category).color}"` +
      ` aria-pressed="${state.account === handle}">` +
      `<span class="acc-head">` +
        `<span class="ava" aria-hidden="true">${escapeHtml(handle[0].toUpperCase())}</span>` +
        `<span class="handle">@${escapeHtml(handle)}</span>` +
        `<span class="cat">${escapeHtml(off ? L.catRetired : (catNames[meta.category] || meta.category || ""))}</span>` +
        /* colour and a tooltip are not a state a screen reader can hear */
        `<span class="health ${dot}" title="${escapeHtml(healthText)}"><span aria-hidden="true">●</span><span class="visually-hidden">${escapeHtml(healthText)}</span></span>` +
      `</span>` +
      /* spans, not divs: a <button> may only hold phrasing content */
      `<span class="desc">${escapeHtml(desc)}</span>` +
      `<span class="source-freshness">${escapeHtml(sourceFreshnessText(handle))}</span>` +
      `<span class="count">${escapeHtml(held ? L.accountHeld : L.postsCount(counts[handle] || 0))}</span>` +
      `</button>`;
  }
  $("account-list").innerHTML = html;
}

function repoInfo() {
  const host = location.hostname;
  const parts = location.pathname.replace(/\/$/, "").split("/").filter(Boolean);
  if (host.endsWith("github.io") && parts.length > 0) {
    return { owner: host.split(".")[0], repo: parts[0] };
  }
  return { owner: "chinchiang", repo: "DarkWebInfoFetch" };
}

function reportUrl(p) {
  const { owner, repo } = repoInfo();
  const key = favoriteKey(p);
  const title = `Misclassification report: ${key}`;
  const body = [
    "## DARK//WATCH misclassification report",
    "",
    `- Post: ${key}`,
    // What the reader was actually shown, not a re-derivation. A report saying
    // "predicted tier: high" when the site rendered nothing would send the
    // maintainer looking for a rule that never fired.
    `- Predicted tier: ${p.tier || "unrated"}`,
    `- Score: ${scoreOf(p) ?? "unrated"}`,
    `- Country matches: ${(p.countries || []).join(", ") || "none"}`,
    `- Source: ${safeUrl(p.url, "")}`,
    "",
    "### Expected decision",
    "<!-- Should this be hidden, promoted, demoted, or have a country alert changed? -->",
    "",
    "### Reason",
  ].join("\n");
  return `https://github.com/${owner}/${repo}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
}

function iocButtons(p, L) {
  const labels = { cves: "CVE", onions: "ONION", domains: "DOMAIN", ips: "IP", hashes: "HASH" };
  const values = [];
  for (const type of Object.keys(labels)) {
    for (const value of (p.iocs && p.iocs[type]) || []) values.push({ type, value });
  }
  if (!values.length) return "";
  /* Calling these "IOC" claims a verification step that never happened:
     they are regex hits on a third party's prose, so the row is labelled
     as unverified observables and carries the caveat in its tooltip. */
  return `<div class="ioc-row" aria-label="${escapeHtml(L.iocLabel)}">` +
    `<span class="ioc-label" title="${escapeHtml(L.iocNote)}">${escapeHtml(L.iocLabel)}</span>` +
    values.slice(0, 10).map(item =>
      `<button class="ioc-chip" data-copy-ioc="${escapeHtml(item.value)}" title="${escapeHtml(L.copyIoc)}">` +
      `<small>${labels[item.type]}</small>${escapeHtml(item.value)}</button>`).join("") + `</div>`;
}

function renderFeed() {
  const L = t();
  const allPosts = sortedVisiblePosts();
  const posts = allPosts.slice(0, state.limit);
  const title = MODE === "archive" ? L.feedTitleArchive : L.feedTitle;
  $("feed-title").textContent = `${title} — ${L.showing} ${posts.length}/${allPosts.length}`;
  /* The heading above carries the same two numbers, but a heading is not
     announced when it changes. This is: one sentence per filter change,
     instead of the 60 cards the feed container used to re-announce when it
     was the live region. */
  if ($("feed-status")) $("feed-status").textContent = L.feedStatus(posts.length, allPosts.length);
  if (!allPosts.length) {
    const noFilters = !state.q.trim() && !state.watchOnly && state.cat === "all" &&
      !state.tags.size && !state.account && !state.favoritesOnly;
    const msg = MODE === "archive" && noFilters ? L.emptyArchive : L.empty;
    $("feed").innerHTML = `<div class="empty">${GHOST_SVG}<p>${escapeHtml(msg)}</p></div>`;
    return;
  }
  $("feed").innerHTML = posts.map(p => {
    const meta = accountMeta(p.handle);
    const accColor = CATEGORY_STYLE(meta.category).color;
    const mainTag = (p.tags || ["other"])[0];
    const tagColor = (TAGS[mainTag] || TAGS.other).color;
    let tags = (p.tags || []).map(tag =>
      `<span class="tag" style="--tc:${(TAGS[tag] || TAGS.other).color}">${escapeHtml(t().tagNames[tag] || tag)}</span>`
    ).join("");
    const kwHits = matchedKeywords(p);
    const watched = matchCountry(p) || kwHits.length > 0;
    if (kwHits.length) {
      tags = kwHits.slice(0, 2).map(k =>
        `<span class="tag tag-kw">★ ${escapeHtml(k)}</span>`).join("") + tags;
    }
    if (matchCountry(p)) {
      tags = `<span class="tag tag-watch">⚑ ${escapeHtml(L.watchTag(COUNTRIES[state.watch][state.lang]))}</span>` + tags;
    }
    const postUrl = safeUrl(p.url);
    const openLabel = postUrl.includes("x.com/") ? L.openOnX : L.openSource;
    /* zh mode shows the cached translation when available, with a
       per-card toggle back to the original text */
    const hasZh = state.lang === "zh" && p.text_zh;
    const favKey = favoriteKey(p);
    const showingOrig = state.showOrig.has(favKey);
    const bodyText = hasZh && !showingOrig ? p.text_zh : (p.text || "");
    let transUi = "";
    if (hasZh) {
      transUi = `<button class="mt-toggle" data-orig="${escapeHtml(favKey)}" aria-pressed="${showingOrig}">` +
        `${escapeHtml(showingOrig ? L.showTrans : L.showOrig)}</button>` +
        (showingOrig ? "" : `<span class="mt-note">${escapeHtml(L.mtNote)}</span>`);
    }
    const prio = isCritical(p)
      ? `<span class="prio prio-critical">${escapeHtml(L.criticalBadge)}</span>`
      : (isPriority(p) ? `<span class="prio">${escapeHtml(L.priorityBadge)}</span>` : "");
    const saved = state.favorites.has(favKey);
    const rights = state.data.source_registry?.sources?.find(s => s.source_id === p.handle);
    const pending = ["pending_review", "unknown"].includes(rights?.data_license);
    const removal = "https://github.com/chinchiang/DarkWebInfoFetch/issues/new?template=takedown.yml&post=" +
      encodeURIComponent((p.handle || "").toLowerCase() + ":" + p.id);
    const actions = `<button class="card-action favorite" data-favorite="${escapeHtml(favKey)}" aria-pressed="${saved}" title="${escapeHtml(saved ? L.unfavorite : L.favorite)}">${saved ? "★" : "☆"}</button>` +
      `<a class="card-action report" href="${escapeHtml(reportUrl(p))}" target="_blank" rel="noopener noreferrer">${escapeHtml(L.reportError)}</a>`;
    return `<article class="card${watched ? " card-watch" : ""}" data-post-key="${escapeHtml(favKey)}" style="--tagc:${tagColor};--acc:${accColor}">` +
      `<div class="card-head">` +
        /* not every source is an X account any more, so the profile link
           comes from the roster instead of being assumed to be x.com */
        `<a class="handle" href="${escapeHtml(safeUrl(meta.profile || `https://x.com/${encodeURIComponent(p.handle || "")}`))}" target="_blank" rel="noopener noreferrer">@${escapeHtml(p.handle)}</a>` +
        `<span class="name">${escapeHtml(p.name || meta.name)}</span>` + prio +
        `<time datetime="${escapeHtml(p.created_at || "")}" title="${escapeHtml(fmtUtc(p.created_at))}">${escapeHtml(timeAgo(p.created_at))}</time>` +
      `</div>` +
      `<p class="evidence-note">${escapeHtml(evidenceLabel(p))}</p>` +
      (pending ? `<p class="evidence-note"><a href="privacy.html#rights">${escapeHtml(rights.attribution || p.handle)} · ${state.lang === "zh" ? "轉載授權待確認" : "Reuse rights unconfirmed"}</a></p>` : "") +
      `<p class="evidence-note"><a href="${escapeHtml(removal)}" target="_blank" rel="noopener noreferrer">${state.lang === "zh" ? "申請下架（公開表單）" : "Request removal (public form)"}</a> · <a href="privacy.html#remove">${state.lang === "zh" ? "隱私須知" : "Privacy notice"}</a></p>` +
      (p.handle === "ransomlook" ? `<p class="evidence-note"><a href="https://www.ransomlook.io/about" target="_blank" rel="noopener noreferrer">Source: RansomLook · CC BY 4.0</a> · ${state.lang === "zh" ? "已加分類；譯文為機器翻譯" : "Classification added; translations are machine-generated"}</p>` : "") +
      `<p class="card-text">${linkify(bodyText)}</p>` +
      iocButtons(p, L) +
      '<a class="event-link" href="events.html#item=' + encodeURIComponent(p.source_item?.source_item_id || (p.handle.toLowerCase() + ':' + p.id)) + '">' + escapeHtml(t().eventAssessment) + '</a>' +
      renderEvidence(p) +
      `<div class="card-foot">${tags}${transUi}` +
        actions +
        `<a class="open-link" href="${escapeHtml(postUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(openLabel)}</a>` +
      `</div></article>`;
  }).join("") + (posts.length < allPosts.length
    ? `<button class="load-more" id="load-more" data-load-more>${escapeHtml(L.loadMore)} · ${allPosts.length - posts.length}</button>`
    : "");
}

function renderMeta() {
  const L = t();
  const d = state.data;
  $("updated-at").textContent = fmtLocal(d.generated_at);
  $("updated-at").title = fmtUtc(d.generated_at);
  $("updated-at").title += ` | fetched: ${d.fetched_at || d.generated_at || "unknown"} | rebuilt: ${d.rebuilt_at || "—"} | published: ${publishedLabel(d)}`;
  $("source").textContent = L.sources[d.source] || d.source || "—";
  $("post-count").textContent = (d.posts || []).length;
  const hasNew = typeof d.new_count === "number";
  $("new-count-pill").hidden = !hasNew;
  if (hasNew) $("new-count").textContent = d.new_count;
  // a pipeline outage is invisible from inside the data it stopped writing,
  // so surface it where the reader is instead of only in the run logs
  const built = Date.parse(Object.hasOwn(d, "last_successful_fetch_at") ? d.last_successful_fetch_at : d.fetched_at);
  const elapsed = Date.now() - built;
  const ageHours = Math.floor(elapsed / 3600000);
  const staleBanner = $("stale-banner");
  if (staleBanner) {
    staleBanner.hidden = Number.isFinite(built) && elapsed >= -300000 && elapsed <= 26 * 3600000;
    if (elapsed > 26 * 3600000) staleBanner.textContent = L.staleNotice(ageHours);
    else if (!staleBanner.hidden) staleBanner.textContent = state.lang === "zh" ? "⚠ 抓取時間缺失或無效，資料新鮮度未知。" : "⚠ Missing or invalid fetch timestamp; freshness unknown.";
  }
  renderSourceHealth(L, d);
  $("sample-banner").hidden = d.source !== "sample";
}

/* The stale banner above only catches a pipeline that stopped running. The
   worse case is a run that succeeds while most accounts fail: generated_at is
   fresh, new_count is positive from the survivors, and the page looks healthy
   while showing a fraction of the feed. The threshold itself is Python's --
   source_health comes from the fetcher so the two implementations cannot drift
   apart the way the scoring rules did. */
function renderSourceHealth(L, d) {
  const total = d.accounts_total;
  const ok = d.accounts_ok;
  const known = typeof ok === "number" && typeof total === "number" && total > 0;
  const pill = $("sources-pill");
  if (pill) {
    pill.hidden = !known;
    if (known) {
      $("sources-ok").textContent = `${ok}/${total}`;
      pill.className = "meta-pill" + (d.source_health === "ok" ? " pill-mint" : " pill-red");
    }
  }
  const banner = $("degraded-banner");
  if (!banner) return;
  const degraded = known && (d.source_health === "down" || d.source_health === "degraded");
  banner.hidden = !degraded;
  if (degraded) {
    banner.textContent = d.source_health === "down"
      ? L.downNotice(total) : L.degradedNotice(ok, total);
  }
}

function renderAll() {
  renderStatic();
  renderMeta();
  renderAlert();
  renderNav();
  renderTop5();
  renderTools();
  renderChips();
  renderAccounts();
  renderFeed();
}

/* Every re-render rewrites the controls it draws, so the button a keyboard
   user just pressed is gone and focus falls to <body>: starring a card sent
   them back to the top of the page. Find the control's replacement by the
   same data attribute (or id) and put focus back on it. */
const FOCUS_KEYS = ["favorite", "orig", "chip", "account"];
function keepFocus(render) {
  const el = document.activeElement;
  const key = el && el.dataset ? FOCUS_KEYS.find(k => el.dataset[k] !== undefined) : null;
  const value = key ? el.dataset[key] : null;
  const id = el && el.id;
  render();
  if (!el || document.contains(el)) return;
  const attr = key && "data-" + key.replace(/[A-Z]/g, c => "-" + c.toLowerCase());
  const next = key
    ? [...document.querySelectorAll(`[${attr}]`)].find(n => n.dataset[key] === value)
    : (id ? document.getElementById(id) : null);
  if (next) next.focus();
}

/* ================= events ================= */
document.addEventListener("click", ev => {
  const fav = ev.target.closest("[data-favorite]");
  if (fav) {
    const key = fav.dataset.favorite;
    state.favorites.has(key) ? state.favorites.delete(key) : state.favorites.add(key);
    savePref("dw-favorites", JSON.stringify([...state.favorites]));
    keepFocus(() => { renderTools(); renderFeed(); });
    return;
  }
  const copy = ev.target.closest("[data-copy-ioc]");
  if (copy) {
    const value = copy.dataset.copyIoc;
    const done = () => {
      const previous = copy.textContent;
      copy.textContent = t().copied;
      setTimeout(() => { copy.textContent = previous; }, 1200);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(value).then(done).catch(() => {});
    }
    return;
  }
  if (ev.target.closest("[data-load-more]")) {
    state.limit += 60;
    renderFeed();
    /* renderFeed() rewrites the whole list, which destroys the button that was
       just pressed and drops focus to <body> -- a keyboard user loses their
       place in the feed entirely. Put it back on the new button, or on the
       feed itself once everything is loaded and there is no button left. */
    const next = $("load-more") || $("feed");
    if (next) next.focus();
    return;
  }
  const orig = ev.target.closest("[data-orig]");
  if (orig) {
    const id = orig.dataset.orig;
    state.showOrig.has(id) ? state.showOrig.delete(id) : state.showOrig.add(id);
    keepFocus(renderFeed);
    return;
  }
  const chip = ev.target.closest("[data-chip]");
  if (chip) {
    const [kind, value] = chip.dataset.chip.split(":");
    if (kind === "cat") state.cat = value;
    else if (kind === "tag") state.tags.has(value) ? state.tags.delete(value) : state.tags.add(value);
    else if (kind === "noise") state.showNoise = !state.showNoise;
    else if (kind === "sort") { state.sort = value; savePref("dw-sort", value); }
    resetLimit();
    keepFocus(() => { renderChips(); renderFeed(); });
    return;
  }
  const acc = ev.target.closest("[data-account]");
  if (acc) {
    state.account = state.account === acc.dataset.account ? null : acc.dataset.account;
    resetLimit();
    keepFocus(() => { renderAccounts(); renderFeed(); });
  }
});
let searchTimer = 0;
$("search").addEventListener("input", ev => {
  state.q = ev.target.value;
  clearTimeout(searchTimer);              // one re-render per pause, not per keystroke
  searchTimer = setTimeout(() => { resetLimit(); renderFeed(); }, 120);
});
$("lang-zh").addEventListener("click", () => setLang("zh"));
$("lang-en").addEventListener("click", () => setLang("en"));
function toggleWatchOnly() {
  const hasMatches = (state.data.posts || []).some(matchWatch);
  if (!hasMatches && !state.watchOnly) return;
  state.watchOnly = !state.watchOnly;
  resetLimit();
  renderAlert(); renderFeed();
  if (state.watchOnly) $("feed-title").scrollIntoView({ behavior: "smooth", block: "start" });
}
/* the whole alert bar toggles the filter (except country selector and keyword editor) */
$("alert-bar").addEventListener("click", ev => {
  if (ev.target.closest(".watch-wrap") || ev.target.closest(".kw-wrap")) return;
  toggleWatchOnly();
});
/* No keydown handler here on purpose: the bar is not a button any more (see
   renderAlert), and #alert-view inside it is, so Enter and Space already
   reach toggleWatchOnly() through the click that a real button fires. */
/* user watch keywords: Enter adds, chip click removes */
function saveKeywords() {
  savePref("dw-keywords", JSON.stringify(state.keywords));
  resetLimit();
  renderAlert(); renderFeed();
}
$("kw-input").addEventListener("keydown", ev => {
  if (ev.key !== "Enter") return;
  ev.preventDefault();
  const kw = ev.target.value.trim().slice(0, 40);
  if (kw && !state.keywords.some(k => k.toLowerCase() === kw.toLowerCase()) &&
      state.keywords.length < 20) {
    state.keywords.push(kw);
    saveKeywords();
  }
  const input = $("kw-input");
  input.value = "";
  input.focus();
});
document.addEventListener("click", ev => {
  const del = ev.target.closest("[data-kw-del]");
  if (del) {
    state.keywords = state.keywords.filter(k => k !== del.dataset.kwDel);
    saveKeywords();
  }
});
$("watch-country").addEventListener("change", ev => {
  state.watch = ev.target.value;
  savePref("dw-watch", state.watch);
  resetLimit();
  renderAlert(); renderFeed();
});
if ($("theme-toggle")) $("theme-toggle").addEventListener("click", () => {
  state.theme = state.theme === "dark" ? "light" : "dark";
  savePref("dw-theme", state.theme);
  renderStatic();
});
if ($("favorites-only")) $("favorites-only").addEventListener("click", () => {
  state.favoritesOnly = !state.favoritesOnly;
  resetLimit(); renderTools(); renderFeed();
});
/* A spreadsheet runs a cell as a formula when it starts with = + - or @,
   and Excel also when it starts with a tab or carriage return, when white
   space comes first, or (in CJK locales) with the full-width forms. Post
   text comes from third parties, so any such cell gets a leading apostrophe.
   Real numbers are left alone: a negative score is a number, not a formula. */
const CSV_FORMULA_START = /^[\s\uFEFF]*[=+\-@\uFF1D\uFF0B\uFF0D\uFF20]|^[\t\r\n]/;
function csvCell(value) {
  if (typeof value === "number" && Number.isFinite(value)) return `"${value}"`;
  let text = String(value ?? "");
  if (CSV_FORMULA_START.test(text)) text = "'" + text;
  return `"${text.replace(/"/g, '""')}"`;
}
function exportCsv() {
  const headers = ["id", "handle", "created_at", "tier", "score", "tags", "countries", "observables", "text", "text_zh", "url", "evidence_status", "schema_version", "parser_version", "rules_version", "content_hash", "enriched_cves"];
  const rows = sortedVisiblePosts().map(p => [
    // tier gets the explicit string "unrated"; score is left blank, because it
    // is a numeric column and a word in it breaks every spreadsheet that sums it.
    favoriteKey(p), p.handle, p.created_at, p.tier || "unrated", scoreOf(p) ?? "",
    (p.tags || []).join("|"), (p.countries || []).join("|"), Object.values(p.iocs || {}).flat().join("|"),
    p.text, p.text_zh, safeUrl(p.url, ""), p.evidence_status || "needs_verification",
    state.data.schema_version, state.data.parser_version, state.data.rules_version, p.source_item?.content_hash || "", (p.enrichment?.cves || []).map(row => row.cve).join("|"),
  ]);
  const csv = "\uFEFF" + [headers, ...rows].map(row => row.map(csvCell).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url; link.download = `darkwatch-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
}
if ($("export-csv")) $("export-csv").addEventListener("click", exportCsv);
function setLang(lang) {
  state.lang = lang;
  savePref("dw-lang", lang);
  renderAll();
}

/* What the deploy job wrote back after the last successful publish. The
   feed's own published_at is null on a fresh fetch (nothing is known at
   build time), so this is the only place the site can say when it went
   live; a record for a different fetch is reported as pending, not reused. */
function publishedLabel(d) {
  if (d.published_at) return d.published_at;
  const latest = state.publication && state.publication.latest;
  if (!latest) return "unknown";
  if (latest.feed_fetched_at === d.fetched_at) return `${latest.published_at} (release ${latest.release_id})`;
  return `pending (last recorded ${latest.published_at} for fetch ${latest.feed_fetched_at})`;
}

/* ================= live data + clock ================= */
/* The feed changes twice a day and is ~1.5 MB. "no-cache" revalidates, so an
   unchanged file comes back as a 304 instead of a full download ("no-store"
   forbade that); a hidden tab does not poll at all and catches up when it is
   shown again; and an unchanged feed is not re-rendered, because a re-render
   closes an open <select> and moves a screen reader's place. */
const LIVE_EVERY_MS = 10 * 60 * 1000;
let liveLoadedAt = 0;
function feedStamp(data) {
  return data ? [data.fetched_at, data.generated_at, data.rebuilt_at, data.published_at].join("|") : "";
}
async function loadLive() {
  if (document.hidden && liveLoadedAt) return;
  try {
    const resp = await fetch("data/feed.json", { cache: "no-cache" });
    if (!resp.ok) return;
    const data = await resp.json();
    if (data && Array.isArray(data.posts) && data.posts.length) {
      let publication = null;
      try {
        const pub = await fetch("data/publication.json", { cache: "no-cache" });
        publication = pub.ok ? await pub.json() : null;
      } catch (err) { publication = null; }
      const unchanged = liveLoadedAt && feedStamp(data) === feedStamp(state.data) &&
        JSON.stringify(publication) === JSON.stringify(state.publication);
      liveLoadedAt = Date.now();
      if (unchanged) return;
      state.data = data;
      state.publication = publication;
      keepFocus(renderAll);
    }
  } catch (err) { /* offline / preview mode — keep seed data */ }
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && Date.now() - liveLoadedAt >= LIVE_EVERY_MS) loadLive();
});
function tickClock() {
  $("clock").textContent = new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC";
}

/* hero artwork: assets/mascot.webp (528px, ~100 KB) with the quantised
   PNG as fallback for a browser without WebP. The original 1024x1536 PNG
   was 2.4 MB on every visit for a 264 CSS px panel; git history keeps it.
   The panel stays hidden until a file loads so no placeholder shows */
const heroArt = $("hero-art");
if (heroArt) {
  heroArt.hidden = true;
  const art = new Image();
  art.alt = "";
  art.decoding = "async";
  art.width = 528;
  art.height = 792;
  art.onload = () => { heroArt.appendChild(art); heroArt.hidden = false; };
  art.onerror = () => {
    if (art.src.endsWith("mascot.webp")) { art.onerror = null; art.src = "assets/mascot.png"; }
  };
  art.src = "assets/mascot.webp";
}
renderAll();
tickClock();
setInterval(tickClock, 1000);
loadLive();
setInterval(loadLive, LIVE_EVERY_MS);
