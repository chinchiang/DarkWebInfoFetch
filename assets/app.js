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
    name: "Daily Dark Web", category: "core", profile: "https://x.com/DailyDarkWeb",
    desc: {
      zh: "專門追蹤暗網資料外洩、勒索軟體攻擊與資料販售,更新頻繁,入門首選。",
      en: "Tracks dark web data leaks, ransomware attacks and data sales. Frequent updates — a top starting point."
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

/* security-signal scoring, mirrors scripts/fetch_feed.py; the fetcher
   stores `score` in feed.json — this is the client-side fallback */
const SIGNAL_RULES = [
  [3, /\bcve-\d{4}-\d+|\biocs?\b|ransom|data (leak|breach)|victim|\.onion\b|zero.?day|\b0.?day\b|勒索|外洩|洩漏|竊取|受害者|暗網|零時差|資料庫.{0,6}(販售|出售|外流)/i],
  [2, /exploit|malware|stealer|botnet|breach|leak(ed|s|age)?\b|dark ?web|darknet|threat actor|credential|infostealer|compromis|defac|drain(ed|ing)?\b|crypto\w*.{0,30}(theft|stolen|heist)|for sale|selling access|intrusion|data (sold|dump)|persistence|indicators? of compromise|actively exploited|funds .{0,20}stolen|may have been stolen|漏洞|惡意程式|惡意軟體|駭侵|入侵|攻擊|木馬|挖礦|殭屍網路|後門|竊密/i],
  [1, /vulnerab|phishing|hack(ed|er|ing)|securit|infosec|\bapt\b|threat intel|patch(es|ed)?\b|backdoor|\btor\b|osint|\bddos\b|c2\b|attack|breached|forum post|underground|資安|修補|更新程式|釣魚|威脅|風險|通報|警訊|防護/i]
];
const CRITICAL_RULES = [
  /claims?\s+\d+\s+victims?|added\s+to\s+(the\s+)?(leak|victim)|listed\s+on\s+.{0,25}leak site/i,
  /(database|records?|accounts?|credentials?)\s+(allegedly\s+)?(for sale|on sale|being sold|leaked|exposed)/i,
  /\b\d{2,3}(\.\d+)?\s*(m|million|gb|tb)\b.{0,40}(records?|users?|customers?|rows|data)/i,
  /\b\d{1,4}(\.\d+)?\s*(k|thousand|million|billion|gigabytes?|terabytes?)\b.{0,40}(records?|users?|customers?|rows|data|files?|databases?)/i,
  /(dump(ed|ing)?|exfiltrat\w*)\s+(over\s+)?\d[\d,.]*\s*(gb|tb|gigabytes?|terabytes?)/i,
  /(offering|selling|sells?|claims?)\s+(persistent\s+|admin\w*\s+|initial\s+)?access\s+to/i,
  /(資料庫|個資|筆資料|帳號).{0,12}(外洩|洩漏|販售|出售|外流)/i,
  /(actively (being )?exploited|exploited in the wild|under active (attack|exploitation))/i,
  /(?:聲稱|宣稱).{0,30}(?:受害者|外洩|洩漏|販售|出售)/i,
  /\d+(?:\.\d+)?\s*(?:萬|億|百萬|千萬)\s*(?:筆|名|個)?.{0,20}(?:資料|紀錄|記錄|帳號|用戶|客戶).{0,20}(?:外洩|洩漏|販售|出售|外流)/i
];
/* vendor marketing mimics intel vocabulary but never reports an
   incident, so it must not reach the CRITICAL tier */
function scoreableText(text) {
  return String(text ?? "").replace(/https?:\/\/\S+/g, " ").replace(/@\w+/g, " ");
}
const MARKETING_RX = /#threatvision|our (platform|solution|report)|learn more|register now|webinar|summit|book a demo|contact us|actionable intelligence|visibility, context|stay (informed|secured)|訂閱|報名|研討會|白皮書|立即報名|歡迎參加|高峰會|講座|工作坊|感謝(蒞臨|參觀)|活動現場|攤位|展位|會議報名|報名連結|早鳥優惠|\bcfp\b|call for papers|submit now|register start|registration (?:for .{0,40})?(?:is )?(?:open|opens|now)|event registration|participation fee|countdown|don't miss|join .{0,30}session|meet teamt5|exhibiting|visit (us|our booth)|we're curious|our latest (podcast|blog)|thank you|see you at|hear from the front lines|grab your spot|live session|upcoming (live |web)?session|save your seat|our (latest|new) (podcast|episode|report)|listen (now|here)|read more at/i;
function postScore(p) {
  if (typeof p.score === "number") return p.score;
  if (p._score == null) {
    const t = p.text || "";
    const st = scoreableText(t);
    let s = SIGNAL_RULES.reduce((acc, r) => acc + (r[1].test(st) ? r[0] : 0), 0);
    if (MARKETING_RX.test(t)) {
      if (!CRITICAL_RULES.some(r => r.test(t)) && !SIGNAL_RULES[0][1].test(t)) {
        s = 0;
      } else {
        s = Math.min(s, 2);
      }
    }
    p._score = s;
  }
  return p._score;
}
/* three tiers: CRITICAL pins to the top, HIGH is badged, rest is normal.
   CRITICAL needs a concrete incident phrase, not just dense vocabulary. */
const isCritical = p => {
  if (p.tier) return p.tier === "critical";
  if (typeof p.critical === "boolean") return p.critical;
  const t = p.text || "";
  return !MARKETING_RX.test(t) && CRITICAL_RULES.some(r => r.test(t));
};
const isPriority = p => p.tier ? ["critical", "high"].includes(p.tier) : isCritical(p) || postScore(p) >= 3;
const isNoise = p => p.tier ? p.tier === "noise" : postScore(p) === 0;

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
  taiwan:    { zh: "台灣",   en: "Taiwan",
               rx: [/\u{1F1F9}\u{1F1FC}/u, /taiwan(ese)?/i, /台灣|臺灣|台湾/, /\btsmc\b/i, /中華民國/, /formosa/i,
                    /\.tw\b/i,                                        /* .tw domains */
                    /taipei|kaohsiung|taichung|tainan|hsinchu/i,      /* major cities */
                    /台北|臺北|高雄|台中|臺中|台南|臺南|新竹/,
                    /foxconn|mediatek|\basus\b|\bacer\b/i,            /* flagship companies */
                    /鴻海|聯發科|台積電|華碩|宏碁/] },
  japan:     { zh: "日本",   en: "Japan",
               rx: [/\u{1F1EF}\u{1F1F5}/u, /japan(ese)?/i, /日本/, /tokyo/i] },
  korea:     { zh: "韓國",   en: "Korea",
               rx: [/\u{1F1F0}\u{1F1F7}/u, /korean?/i, /韓國|南韓|한국/, /seoul/i] },
  china:     { zh: "中國",   en: "China",
               rx: [/\u{1F1E8}\u{1F1F3}/u, /\bchina\b|chinese/i, /中國|中国/, /beijing|shanghai/i, /\bPRC\b/] },
  hongkong:  { zh: "香港",   en: "Hong Kong",
               rx: [/\u{1F1ED}\u{1F1F0}/u, /hong\s?kong/i, /香港/, /\bHK\b/] },
  singapore: { zh: "新加坡", en: "Singapore",
               rx: [/\u{1F1F8}\u{1F1EC}/u, /singapore(an)?/i, /新加坡/] },
  usa:       { zh: "美國",   en: "USA",
               rx: [/\u{1F1FA}\u{1F1F8}/u, /united states|u\.s\.a?|american?\b/i, /\bUSA?\b/, /美國/] },
  uk:        { zh: "英國",   en: "UK",
               rx: [/\u{1F1EC}\u{1F1E7}/u, /united kingdom|britain|british/i, /\bUK\b/, /英國/] },
  germany:   { zh: "德國",   en: "Germany",
               rx: [/\u{1F1E9}\u{1F1EA}/u, /germany?|german\b/i, /德國/] },
  australia: { zh: "澳洲",   en: "Australia",
               rx: [/\u{1F1E6}\u{1F1FA}/u, /australian?/i, /澳洲|澳大利亞/] }
};

/* ================= i18n ================= */
const I18N = {
  zh: {
    docTitle: "DARKWATCH — 暗網威脅情資監控台",
    docTitleArchive: "DARKWATCH — 歷史情資",
    eyebrow: "DARK WEB · THREAT INTELLIGENCE · 每日 05:00 / 13:00 更新",
    titleHtml: '暗網<span class="hl-a">威脅情資</span>即時<span class="hl-b">監控台</span>',
    tagline: "彙整 12 個以暗網為主的精選 X(Twitter)情資帳號:暗網資料外洩、勒索軟體洩密網站、地下市場與惡意軟體動態,每日約 05:00 與 13:00(UTC+8)自動抓取更新。",
    updated: "最後更新", source: "資料來源", cadence: "每日 05:00 / 13:00 自動抓取",
    postsUnit: "則情資", newPosts: "本次新增",
    staleNotice: hours => `⚠ 資料已 ${hours} 小時未更新(正常為每日兩次)—— 抓取排程可能中斷,請以原始來源為準。`,
    sourcesLabel: "來源回報",
    degradedNotice: (ok, total) => `⚠ 只有 ${ok}/${total} 個追蹤來源回報成功 —— 本頁顯示的是這少數帳號的貼文,不是完整情資,上方「新增」數也只反映它們。缺漏的來源不會有任何提示,請勿把本頁的「沒有相關情資」當作結論。`,
    downNotice: total => `🔴 ${total} 個追蹤來源全部抓取失敗 —— 以下完全是歷史資料,沒有任何新情資。請以原始來源為準。`,
    sampleNotice: "目前顯示為示範資料 — 首次排程抓取完成後,將自動替換為各帳號的即時貼文。",
    searchPlaceholder: "搜尋全部貼文:關鍵字、帳號、CVE…",
    catLabel: "分類", tagLabel: "主題",
    catAll: "全部", catCore: "高度推薦", catStrong: "強力推薦", catExtra: "補充推薦", catZh: "中文情資",
    catRetired: "已停止收錄",
    tagNames: { ransomware: "勒索軟體", breach: "資料外洩", market: "暗網市場", malware: "惡意軟體", vuln: "漏洞/利用", darkweb: "Onion/Tor", phishing: "網路釣魚", apt: "APT", ddos: "DDoS", credential: "帳密", access: "初始存取", crypto: "加密資產", incident: "資安事件", supplychain: "供應鏈", ai: "AI 安全", fraud: "詐騙", lawenforcement: "執法行動", other: "其他" },
    sortLabel: "排序", sortPriority: "🔴 CRITICAL 置頂", sortLatest: "最新",
    priorityBadge: "⚡ 高優先", criticalBadge: "🔴 極重要",
    top5Title: "今日優先情資 Top 5", top5Note: "依 CRITICAL／HIGH、分數與時間排序;所有內容仍須回到原始來源查證。",
    favorite: "收藏", unfavorite: "取消收藏", favoritesOnly: "只看收藏", exportCsv: "匯出目前結果 CSV",
    reportError: "回報誤判", copyIoc: "複製", copied: "已複製", loadMore: "載入更多", showing: "目前顯示",
    iocLabel: "觀測值",
    iocNote: "自動擷取、未經驗證的觀測值,可能包含新聞與來源網站;請先查證,勿直接匯入封鎖清單。",
    themeDark: "深色模式", themeLight: "亮色模式", metricsNav: "評鑑趨勢", rssNav: "RSS 訂閱",
    noiseChip: "一般貼文(非資安)",
    accounts: "追蹤帳號",
    feedTitle: "即時情資流・近 7 天", feedTitleArchive: "歷史情資流・7 天以前",
    navRecent: "最新情資", navArchive: "歷史情資",
    watchLabel: "警示國別",
    kwLabel: "★ 關注關鍵字",
    kwPlaceholder: "輸入關鍵字後按 Enter 加入…",
    kwRemove: "移除",
    alertHit: (name, n) => `警示:偵測到 ${n} 則與「${name}」相關的情資 — 點擊只看相關貼文`,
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
    sources: { sample: "示範資料", x_api: "X API v2", feeds: "來源自家 RSS", "x_api+feeds": "X API + 來源 RSS", nitter: "Nitter RSS", x_api_stale: "X API(快取)", feeds_stale: "來源 RSS(快取)", "x_api+feeds_stale": "X API + 來源 RSS(快取)", nitter_stale: "Nitter RSS(快取)" },
    ago: { now: "剛剛", m: n => `${n} 分鐘前`, h: n => `${n} 小時前`, d: n => `${n} 天前` },
    footCadence: "GitHub Actions 每日 05:00 / 13:00(UTC+8)自動抓取",
    footSource: "資料來自各帳號公開貼文,著作權屬原作者",
    footDisclaimer: "本站為情資彙整工具,內容由來源帳號自動抓取,不代表本站立場;引用前請自行查證原始來源。"
  },
  en: {
    docTitle: "DARKWATCH — Dark Web Threat Intel Console",
    docTitleArchive: "DARKWATCH — Threat Intel Archive",
    eyebrow: "DARK WEB · THREAT INTELLIGENCE · REFRESHED DAILY AT 05:00 & 13:00",
    titleHtml: 'Dark Web <span class="hl-a">Threat Intel</span>, <span class="hl-b">Live Console</span>',
    tagline: "Aggregates 12 curated, dark-web-focused X (Twitter) accounts: dark web data leaks, ransomware leak sites, underground markets and malware activity — automatically fetched twice daily around 05:00 & 13:00 (UTC+8).",
    updated: "Updated", source: "Source", cadence: "Auto-fetch 05:00 & 13:00",
    postsUnit: "posts", newPosts: "new this update",
    staleNotice: hours => `⚠ Data has not refreshed for ${hours}h (normally twice daily) — the fetch pipeline may be down; verify against the original sources.`,
    sourcesLabel: "Sources",
    degradedNotice: (ok, total) => `⚠ Only ${ok}/${total} tracked sources reported successfully — this page shows posts from those few accounts, not the full picture, and the "new" count above reflects only them. The missing sources fail silently, so do not read "nothing here" as an answer.`,
    downNotice: total => `🔴 All ${total} tracked sources failed to fetch — everything below is historical data with nothing new. Verify against the original sources.`,
    sampleNotice: "Showing sample data — it will be replaced with live posts after the first scheduled fetch completes.",
    searchPlaceholder: "Search all posts: keywords, accounts, CVEs…",
    catLabel: "Category", tagLabel: "Topic",
    catAll: "All", catCore: "Top picks", catStrong: "Strong", catExtra: "Extra", catZh: "Chinese",
    catRetired: "retired",
    tagNames: { ransomware: "Ransomware", breach: "Data breach", market: "Dark market", malware: "Malware", vuln: "Vuln/Exploit", darkweb: "Onion/Tor", phishing: "Phishing", apt: "APT", ddos: "DDoS", credential: "Credentials", access: "Initial access", crypto: "Crypto theft", incident: "Incident", supplychain: "Supply chain", ai: "AI security", fraud: "Fraud", lawenforcement: "Law enforcement", other: "Other" },
    sortLabel: "Sort", sortPriority: "🔴 CRITICAL first", sortLatest: "Latest",
    priorityBadge: "⚡ PRIORITY", criticalBadge: "🔴 CRITICAL",
    top5Title: "Today's Top 5 priority intel", top5Note: "Ranked by CRITICAL/HIGH, score and time. Verify every claim against its original source.",
    favorite: "Save", unfavorite: "Unsave", favoritesOnly: "Saved only", exportCsv: "Export current results CSV",
    reportError: "Report misclassification", copyIoc: "Copy", copied: "Copied", loadMore: "Load more", showing: "Showing",
    iocLabel: "Observables",
    iocNote: "Auto-extracted, unverified observables. May include news and source sites — verify before use, do not import into a blocklist as-is.",
    themeDark: "Dark mode", themeLight: "Light mode", metricsNav: "Evaluation trends", rssNav: "RSS feed",
    noiseChip: "Non-security posts",
    accounts: "Tracked accounts",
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
    sources: { sample: "Sample data", x_api: "X API v2", feeds: "Publisher RSS", "x_api+feeds": "X API + publisher RSS", nitter: "Nitter RSS", x_api_stale: "X API (cached)", feeds_stale: "Publisher RSS (cached)", "x_api+feeds_stale": "X API + publisher RSS (cached)", nitter_stale: "Nitter RSS (cached)" },
    ago: { now: "just now", m: n => `${n}m ago`, h: n => `${n}h ago`, d: n => `${n}d ago` },
    footCadence: "auto-fetched by GitHub Actions daily at 05:00 & 13:00 (UTC+8)",
    footSource: "content belongs to the original authors",
    footDisclaimer: "This site is an aggregation tool; posts are fetched automatically from the source accounts and do not represent this site's views. Verify with the original source before citing."
  }
};

/* ===== seed data start (replaced by data/feed.json at runtime) ===== */
const SEED = {
  generated_at: "2026-07-11T00:00:00Z",
  source: "sample",
  posts: [
    { id: "s1", handle: "DailyDarkWeb", name: "Daily Dark Web", sample: true,
      text: "[Sample 示範] Ransomware victim claim placeholder — live posts from @DailyDarkWeb will appear here after the first scheduled fetch.",
      url: "https://x.com/DailyDarkWeb", created_at: "2026-07-10T22:10:00Z", tags: ["ransomware"] },
    { id: "s2", handle: "DarkWebInformer", name: "Dark Web Informer", sample: true,
      text: "[Sample 示範] Data breach / leak alert placeholder — IOC and dark web market updates from @DarkWebInformer will appear here.",
      url: "https://x.com/DarkWebInformer", created_at: "2026-07-10T21:05:00Z", tags: ["breach", "market"] },
    { id: "s4", handle: "campuscodi", name: "Catalin Cimpanu", sample: true,
      text: "[Sample 示範] Security journalism placeholder — dark web leak and ransomware reporting from @campuscodi will appear here.",
      url: "https://x.com/campuscodi", created_at: "2026-07-10T18:20:00Z", tags: ["breach"] },
    { id: "s5", handle: "GossiTheDog", name: "Kevin Beaumont", sample: true,
      text: "[Sample 示範] Early warning placeholder — vulnerability and exploitation alerts from @GossiTheDog will appear here. CVE-0000-00000",
      url: "https://x.com/GossiTheDog", created_at: "2026-07-10T16:55:00Z", tags: ["vuln"] },
    { id: "s7", handle: "vxunderground", name: "vx-underground", sample: true,
      text: "[Sample 示範] Malware research placeholder — sample analysis and underground forum notes from @vxunderground will appear here.",
      url: "https://x.com/vxunderground", created_at: "2026-07-10T14:00:00Z", tags: ["malware"] },
    { id: "s8", handle: "Gi7w0rm", name: "Gi7w0rm", sample: true,
      text: "[Sample 示範] Researcher notes placeholder — malware and data leak findings from @Gi7w0rm will appear here.",
      url: "https://x.com/Gi7w0rm", created_at: "2026-07-10T12:45:00Z", tags: ["malware", "breach"] },
    { id: "s9", handle: "MonThreat", name: "ThreatMon", sample: true,
      text: "[Sample 示範] Threat intel placeholder — Middle East & global dark web tracking from @MonThreat will appear here.",
      url: "https://x.com/MonThreat", created_at: "2026-07-10T11:15:00Z", tags: ["other"] }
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
  return isNaN(ts) ? true : (Date.now() - ts) <= WEEK_MS;
}
/* Country matching ignores URLs: TWCERT links twcert.org.tw in every
   post, which would otherwise make every one of them "Taiwan-related". */
const stripUrls = t => (t || "").replace(/https?:\/\/\S+/g, " ");
function matchCountry(p) {
  if (Array.isArray(p.countries)) return p.countries.includes(state.watch);
  const c = COUNTRIES[state.watch];
  if (!c) return false;
  const body = stripUrls(p.text) + " " + stripUrls(p.text_zh);
  if (!c.rx.some(r => r.test(body))) return false;
  // Chinese-source accounts require the stricter threshold requested by
  // the audit; other accounts only need a non-zero threat signal.
  const meta = ACCOUNT_META[p.handle];
  return postScore(p) >= (meta && meta.category === "zhtw" ? 2 : 1);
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
    const meta = ACCOUNT_META[p.handle];
    if (state.cat !== "all" && (!meta || meta.category !== state.cat)) return false;
    if (state.account && p.handle !== state.account) return false;
    if (state.tags.size && !(p.tags || []).some(tag => state.tags.has(tag))) return false;
    const iocText = Object.values(p.iocs || {}).flat().join(" ");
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
  $("hero-title").innerHTML = L.titleHtml;
  $("search").placeholder = L.searchPlaceholder;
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
  bar.setAttribute("role", clickable ? "button" : "status");
  if (clickable) bar.setAttribute("tabindex", "0");
  else bar.removeAttribute("tabindex");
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

function renderTop5() {
  const section = $("top5-section");
  const list = $("top5-list");
  if (!section || !list || MODE === "archive") return;
  const L = t();
  const items = (state.data.posts || []).filter(p => isRecent(p) && isPriority(p));
  items.sort((a, b) => (isCritical(b) - isCritical(a)) ||
    (postScore(b) - postScore(a)) ||
    ((Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0)));
  const top = items.slice(0, 5);
  section.hidden = !top.length;
  $("top5-title").textContent = L.top5Title;
  $("top5-note").textContent = L.top5Note;
  list.innerHTML = top.map((p, index) => {
    const url = safeUrl(p.url);
    const tier = isCritical(p) ? L.criticalBadge : L.priorityBadge;
    return `<a class="top5-item" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">` +
      `<b>${index + 1}</b><span class="top5-tier">${escapeHtml(tier)}</span>` +
      `<span><strong>@${escapeHtml(p.handle)}</strong> · ${escapeHtml((p.text_zh || p.text || "").slice(0, 150))}</span></a>`;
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
    const m = ACCOUNT_META[p.handle];
    if (m) catCounts[m.category]++;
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
  const retired = new Set(state.data.retired || []);
  for (const [handle, meta] of Object.entries(ACCOUNT_META)) {
    const color = CATEGORIES[meta.category].color;
    const status = (state.data.account_status || {})[handle] || "unknown";
    const failures = (state.data.account_failures || {})[handle] || 0;
    const healthy = status.startsWith("ok");
    /* a retired source is not a failing one: painting it red for ever is how
       a health indicator gets learned as decoration and stops being read */
    const off = meta.retired || retired.has(handle);
    const dot = off ? "off" : (healthy ? "ok" : "fail");
    html += `<button class="account${off ? " account-off" : ""}" data-account="${handle}" style="--acc:${color}"` +
      ` aria-pressed="${state.account === handle}">` +
      `<span class="acc-head">` +
        `<span class="ava" aria-hidden="true">${escapeHtml(handle[0].toUpperCase())}</span>` +
        `<span class="handle">@${handle}</span>` +
        `<span class="cat">${escapeHtml(off ? L.catRetired : catNames[meta.category])}</span>` +
        `<span class="health ${dot}" title="${escapeHtml(off ? L.catRetired : status + " · " + failures)}">●</span>` +
      `</span>` +
      `<div class="desc">${escapeHtml(meta.desc[state.lang])}</div>` +
      `<div class="count">${escapeHtml(L.postsCount(counts[handle] || 0))}</div>` +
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
    `- Predicted tier: ${p.tier || tierForScore(postScore(p))}`,
    `- Score: ${postScore(p)}`,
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

function tierForScore(score) {
  return score >= 5 ? "critical" : score >= 3 ? "high" : score === 0 ? "noise" : "normal";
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
  const allPosts = visiblePosts();
  if (state.sort === "priority") {
    allPosts.sort((a, b) => (isCritical(b) - isCritical(a)) ||
      (Date.parse(b.created_at || 0) || 0) - (Date.parse(a.created_at || 0) || 0));
  } else {
    allPosts.sort((a, b) => (Date.parse(b.created_at || 0) || 0) - (Date.parse(a.created_at || 0) || 0));
  }
  const posts = allPosts.slice(0, state.limit);
  const title = MODE === "archive" ? L.feedTitleArchive : L.feedTitle;
  $("feed-title").textContent = `${title} — ${L.showing} ${posts.length}/${allPosts.length}`;
  if (!allPosts.length) {
    const noFilters = !state.q.trim() && !state.watchOnly && state.cat === "all" &&
      !state.tags.size && !state.account && !state.favoritesOnly;
    const msg = MODE === "archive" && noFilters ? L.emptyArchive : L.empty;
    $("feed").innerHTML = `<div class="empty">${GHOST_SVG}<p>${escapeHtml(msg)}</p></div>`;
    return;
  }
  $("feed").innerHTML = posts.map(p => {
    const meta = ACCOUNT_META[p.handle];
    const accColor = meta ? CATEGORIES[meta.category].color : "var(--muted)";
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
    const actions = `<button class="card-action favorite" data-favorite="${escapeHtml(favKey)}" aria-pressed="${saved}" title="${escapeHtml(saved ? L.unfavorite : L.favorite)}">${saved ? "★" : "☆"}</button>` +
      `<a class="card-action report" href="${escapeHtml(reportUrl(p))}" target="_blank" rel="noopener noreferrer">${escapeHtml(L.reportError)}</a>`;
    return `<article class="card${watched ? " card-watch" : ""}" data-post-key="${escapeHtml(favKey)}" style="--tagc:${tagColor};--acc:${accColor}">` +
      `<div class="card-head">` +
        /* not every source is an X account any more, so the profile link
           comes from the roster instead of being assumed to be x.com */
        `<a class="handle" href="${escapeHtml(safeUrl((meta && meta.profile) || `https://x.com/${encodeURIComponent(p.handle || "")}`))}" target="_blank" rel="noopener noreferrer">@${escapeHtml(p.handle)}</a>` +
        `<span class="name">${escapeHtml(p.name || (meta ? meta.name : ""))}</span>` + prio +
        `<time datetime="${escapeHtml(p.created_at || "")}" title="${escapeHtml(fmtUtc(p.created_at))}">${escapeHtml(timeAgo(p.created_at))}</time>` +
      `</div>` +
      `<p class="card-text">${linkify(bodyText)}</p>` +
      iocButtons(p, L) +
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
  $("source").textContent = L.sources[d.source] || d.source || "—";
  $("post-count").textContent = (d.posts || []).length;
  const hasNew = typeof d.new_count === "number";
  $("new-count-pill").hidden = !hasNew;
  if (hasNew) $("new-count").textContent = d.new_count;
  // a pipeline outage is invisible from inside the data it stopped writing,
  // so surface it where the reader is instead of only in the run logs
  const built = Date.parse(d.rebuilt_at || d.generated_at);
  const ageHours = isNaN(built) ? 0 : Math.floor((Date.now() - built) / 3600000);
  const staleBanner = $("stale-banner");
  if (staleBanner) {
    staleBanner.hidden = ageHours <= 26;
    if (ageHours > 26) staleBanner.textContent = L.staleNotice(ageHours);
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

/* ================= events ================= */
document.addEventListener("click", ev => {
  const fav = ev.target.closest("[data-favorite]");
  if (fav) {
    const key = fav.dataset.favorite;
    state.favorites.has(key) ? state.favorites.delete(key) : state.favorites.add(key);
    savePref("dw-favorites", JSON.stringify([...state.favorites]));
    renderTools(); renderFeed();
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
    return;
  }
  const orig = ev.target.closest("[data-orig]");
  if (orig) {
    const id = orig.dataset.orig;
    state.showOrig.has(id) ? state.showOrig.delete(id) : state.showOrig.add(id);
    renderFeed();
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
    renderChips(); renderFeed();
    return;
  }
  const acc = ev.target.closest("[data-account]");
  if (acc) {
    state.account = state.account === acc.dataset.account ? null : acc.dataset.account;
    resetLimit();
    renderAccounts(); renderFeed();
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
$("alert-bar").addEventListener("keydown", ev => {
  if ((ev.key === "Enter" || ev.key === " ") &&
      !ev.target.closest(".watch-wrap") && !ev.target.closest(".kw-wrap")) {
    ev.preventDefault();
    toggleWatchOnly();
  }
});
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
function csvCell(value) {
  let text = String(value ?? "");
  if (/^[=+\-@]/.test(text)) text = "'" + text;
  return `"${text.replace(/"/g, '""')}"`;
}
function exportCsv() {
  const headers = ["id", "handle", "created_at", "tier", "score", "tags", "countries", "observables", "text", "text_zh", "url"];
  const rows = visiblePosts().map(p => [
    favoriteKey(p), p.handle, p.created_at, p.tier || tierForScore(postScore(p)), postScore(p),
    (p.tags || []).join("|"), (p.countries || []).join("|"), Object.values(p.iocs || {}).flat().join("|"),
    p.text, p.text_zh, safeUrl(p.url, ""),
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

/* ================= live data + clock ================= */
async function loadLive() {
  try {
    const resp = await fetch("data/feed.json", { cache: "no-store" });
    if (!resp.ok) return;
    const data = await resp.json();
    if (data && Array.isArray(data.posts) && data.posts.length) {
      state.data = data;
      renderAll();
    }
  } catch (err) { /* offline / preview mode — keep seed data */ }
}
function tickClock() {
  $("clock").textContent = new Date().toISOString().slice(0, 19).replace("T", " ") + " UTC";
}

/* hero artwork: the original illustration at assets/mascot.png; the
   panel stays hidden until the file exists so no placeholder shows */
/* CSP forbids inline event handlers, so the preloaded font stylesheet is
   promoted here instead of from an onload attribute in the markup */
document.querySelectorAll('link[rel="preload"][as="style"]').forEach(link => {
  link.rel = "stylesheet";
});

const heroArt = $("hero-art");
if (heroArt) {
  heroArt.hidden = true;
  const art = new Image();
  art.alt = "";
  art.onload = () => { heroArt.appendChild(art); heroArt.hidden = false; };
  art.src = "assets/mascot.png";
}
renderAll();
tickClock();
setInterval(tickClock, 1000);
loadLive();
setInterval(loadLive, 10 * 60 * 1000);
