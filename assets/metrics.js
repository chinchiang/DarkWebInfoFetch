"use strict";

const $ = id => document.getElementById(id);
const pref = key => { try { return localStorage.getItem(key); } catch (e) { return null; } };
const save = (key, value) => { try { localStorage.setItem(key, value); } catch (e) {} };
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[c]));
const pct = value => `${Math.round((Number(value) || 0) * 100)}%`;
const state = {
  lang: pref("dw-lang") === "en" ? "en" : "zh",
  theme: pref("dw-theme") === "dark" ? "dark" : "light",
  metrics: [], feed: {}, evaluation: {},
  /* series the reader has switched off in the legend. Nothing starts hidden:
     a metric that is collected every run and shown to nobody is the failure
     this dashboard exists to prevent. */
  hidden: new Set(),
};

const COUNTRY_KEYS = ["taiwan", "japan", "korea", "china", "hongkong",
                      "singapore", "usa", "uk", "germany", "australia"];
const FLAGS = {
  taiwan: "🇹🇼", japan: "🇯🇵", korea: "🇰🇷", china: "🇨🇳", hongkong: "🇭🇰",
  singapore: "🇸🇬", usa: "🇺🇸", uk: "🇬🇧", germany: "🇩🇪", australia: "🇦🇺",
};

const TEXT = {
  zh: {
    title: "評鑑與資料品質趨勢", subtitle: "把成功率、分級分布、噪音、標籤覆蓋、觀測值覆蓋、翻譯率、警示量、清理原因與人工 ground truth 放在同一個可稽核閉環。",
    back: "返回情資流", footEvents: "事件分流", footFeed: "情資列表", dark: "◐ 深色", light: "☀ 亮色", trend: "自動指標趨勢", trendNote: "比例以每次執行當下的保留資料為分母;規則版本變更會保留在紀錄中。點圖例可隱藏或顯示單一條線。",
    health: "來源帳號健康", human: "每月人工抽樣", history: "最近執行紀錄", noData: "尚無足夠資料。",
    countries: "十國警示量(最近一次執行)",
    countryNote: "情資流的警示列一次只看一個國別,這裡是十國全貌。",
    dropped: "本次清理掉什麼", noDrops: "本次沒有任何貼文被清理。",
    droppedNote: "這些貼文在套用每帳號額度之前就被移除,不會出現在網站上。",
    dropTotal: n => `共移除 ${n} 則`,
    cards: {
      success: "來源成功率", critical: "CRITICAL 比例", high: "HIGH 比例", noise: "噪音率",
      other: "其他標籤率", ioc: "觀測值覆蓋率", translation: "翻譯率", taiwan: "台灣警示",
    },
    series: { success: "成功率", critical: "CRITICAL", noise: "噪音", other: "其他標籤", ioc: "觀測值", translation: "翻譯" },
    countryNames: {
      taiwan: "台灣", japan: "日本", korea: "韓國", china: "中國", hongkong: "香港",
      singapore: "新加坡", usa: "美國", uk: "英國", germany: "德國", australia: "澳洲",
    },
    reasons: {
      empty: "內容空白", media_stub: "只有媒體、沒有文字", short_stub: "過短殘句",
      external_reply: "對他人討論串的回覆", stale_pinned: "過期的置頂貼文",
      invalid_timestamp: "缺少或無效時間", future_timestamp: "未來時間",
      policy_hold: "來源再發布權限待確認",
      retired: "已停用來源，不再公開",
      scraped_x: "經非官方管道自 X 取得",
      takedown: "應權利人要求下架",
      stale_history: "超過 120 天", account_cap: "超出每來源封存上限(7 天窗外)",
      recent_cap: "7 天內超出單一來源上限",
      thread_cap: "超出自家討論串 8 則上限", total_cap: "超出總量上限",
    },
    ok: "正常", fail: "失敗", retired: "已停止收錄", held: "政策暫停", consecutive: "連續失敗",
    runsClean: n => `最近 ${n} 次抓取都正常`,
    runsBroken: (b, n) => `最近 ${n} 次抓取失敗 ${b} 次`,
    noRunHistory: "尚無逐次紀錄",
    healthNote: "每個方塊是一次排程抓取,左舊右新。只畫有記錄各來源狀態的執行:" +
      "更早的快照沒有記,就不畫,不會補成正常。重建不算,它沒有連線,狀態是沿用上一次抓取的。",
    labeled: "已標註", coverage: "覆蓋率", pending: "待人工標註",
    sampleScope: "當期樣本", corpusScope: "累積語料庫", activeScope: "累積語料庫(僅現役來源)",
    corpusNote: n => `${n} 則已標註貼文;台灣警示為全站普查而非抽樣估計`,
    activeNote: (n, gone) => `${n} 則,已排除 ${gone} 則來自已停止收錄來源的貼文。` +
      `上一組是讀者今天實際看到的(退休來源的貼文仍顯示到 120 天過期),` +
      `這一組是下個月規則還會被評到的。`,
    labeledCount: n => `${n} 則已標註`,
    tasks: { visibility: "顯示/隱藏", priority: "CRITICAL 置頂", taiwan_alert: "台灣警示" },
    /* A chart is an image to a screen reader; "Metric trend chart" told
       it nothing and told it in English on both sides of the switch. */
    cardsTitle: "本次執行的自動指標",
    chartLabel: runs => `自動指標趨勢圖,涵蓋最近 ${runs} 次執行;下方歷史表格是同一份資料的文字版`,
    cols: ["時間", "類型", "版本", "成功", "抓取", "新增", "總量", "CRITICAL", "HIGH", "噪音", "觀測值", "翻譯", "串內回覆", "台灣警示"],
  },
  en: {
    title: "Evaluation & data-quality trends", subtitle: "A traceable loop covering source success, tier distribution, noise, tag coverage, observable coverage, translation, alert volume, what was discarded and human ground truth.",
    back: "Back to feed", footEvents: "Events", footFeed: "Threat feed", dark: "◐ Dark", light: "☀ Light", trend: "Automated metric trends", trendNote: "Each rate uses the retained dataset for that run. Rule-version changes remain visible in history. Click a legend entry to hide or show that line.",
    health: "Source account health", human: "Monthly human sample", history: "Recent run history", noData: "Not enough data yet.",
    countries: "Country alert volume (latest run)",
    countryNote: "The feed's alert bar watches one country at a time; this is all ten.",
    dropped: "What the latest run discarded", noDrops: "Nothing was dropped in this run.",
    droppedNote: "These posts were removed before per-source caps were applied and never reach the site.",
    dropTotal: n => `${n} posts removed`,
    cards: {
      success: "Source success", critical: "CRITICAL rate", high: "HIGH rate", noise: "Noise rate",
      other: "Other-tag rate", ioc: "Observable coverage", translation: "Translated", taiwan: "Taiwan alerts",
    },
    series: { success: "Success", critical: "CRITICAL", noise: "Noise", other: "Other tag", ioc: "Observables", translation: "Translated" },
    countryNames: {
      taiwan: "Taiwan", japan: "Japan", korea: "Korea", china: "China", hongkong: "Hong Kong",
      singapore: "Singapore", usa: "USA", uk: "UK", germany: "Germany", australia: "Australia",
    },
    reasons: {
      empty: "Empty text", media_stub: "Media only, no text", short_stub: "Too short to be intel",
      external_reply: "Reply to someone else's thread", stale_pinned: "Stale pinned post",
      invalid_timestamp: "Invalid timestamp", future_timestamp: "Future timestamp",
      policy_hold: "Source redistribution on hold",
      retired: "Retired source, no longer published",
      scraped_x: "Taken from X outside the official API",
      takedown: "Removed at the rights holder's request",
      stale_history: "Older than 120 days", account_cap: "Over the per-source archive cap (outside 7 days)",
      recent_cap: "Over the per-source cap inside the 7-day window",
      thread_cap: "Over the 8-per-thread cap", total_cap: "Over the corpus cap",
    },
    ok: "Healthy", fail: "Failed", retired: "Retired", held: "Paused by policy", consecutive: "consecutive failures",
    runsClean: n => `healthy in the last ${n} fetches`,
    runsBroken: (b, n) => `failed ${b} of the last ${n} fetches`,
    noRunHistory: "No per-run history yet",
    healthNote: "Each square is one scheduled fetch, oldest on the left. Only runs that " +
      "recorded per-source status are drawn: an earlier snapshot did not record it, and is " +
      "left out rather than filled in as healthy. Rebuilds do not count — they reach no " +
      "network and carry the previous fetch's status.",
    labeled: "Labeled", coverage: "Coverage", pending: "Awaiting human labels",
    sampleScope: "Selected sample", corpusScope: "Cumulative corpus",
    activeScope: "Cumulative corpus (active sources only)",
    corpusNote: n => `${n} labelled posts; the Taiwan alert is a census of the feed, not an estimate`,
    activeNote: (n, gone) => `${n} posts, excluding ${gone} from sources no longer ingested. ` +
      `The block above is what a reader sees today (a retired source's posts stay ` +
      `visible until the 120-day window expires); this one is what the rules will ` +
      `still be scored on next month.`,
    labeledCount: n => `${n} labelled`,
    tasks: { visibility: "Show/hide", priority: "CRITICAL pinning", taiwan_alert: "Taiwan alert" },
    cardsTitle: "Automated metrics for the latest run",
    chartLabel: runs => `Automated metric trends across the last ${runs} runs; the history table below is the same data as text`,
    cols: ["Time", "Kind", "Rules", "Success", "Fetched", "New", "Total", "CRITICAL", "HIGH", "Noise", "Observables", "Translated", "Thread replies", "Taiwan"],
  },
};
const t = () => TEXT[state.lang];

function metricRate(m, field, countField) {
  if (typeof m[field] === "number") return m[field];
  return m.total ? (Number(m[countField]) || 0) / m.total : 0;
}

const successRate = m => typeof m.success_rate === "number"
  ? m.success_rate : (m.accounts_ok || 0) / (m.accounts_total || 1);

/* Keyed rather than two positional arrays: the old shape formatted the first
   five entries as percentages by index, so adding a card silently printed a
   raw count as "N%". */
const CARD_SPECS = [
  { key: "success", value: successRate },
  { key: "critical", value: m => metricRate(m, "critical_rate", "critical") },
  { key: "high", value: m => metricRate(m, "high_rate", "high") },
  { key: "noise", value: m => metricRate(m, "noise_rate", "noise") },
  { key: "other", value: m => metricRate(m, "other_tag_rate", "other_tag") },
  { key: "ioc", value: m => metricRate(m, "ioc_rate", "ioc_posts") },
  { key: "translation", value: m => metricRate(m, "translation_rate", "translated") },
  { key: "taiwan", raw: m => m.taiwan_alerts ?? "—" },
];

function renderCards() {
  const latest = state.metrics.at(-1) || {};
  $("metric-cards").innerHTML = CARD_SPECS.map(spec =>
    `<article class="metric-card"><span>${esc(t().cards[spec.key])}</span>` +
    `<strong>${spec.raw ? esc(spec.raw(latest)) : pct(spec.value(latest))}</strong></article>`
  ).join("");
}

const SERIES = [
  { key: "success", color: "#0aa6bd", value: successRate },
  { key: "critical", color: "#e8264f", value: m => metricRate(m, "critical_rate", "critical") },
  { key: "noise", color: "#8b30f0", value: m => metricRate(m, "noise_rate", "noise") },
  { key: "other", color: "#e06400", value: m => metricRate(m, "other_tag_rate", "other_tag") },
  { key: "ioc", color: "#1f9d55", value: m => metricRate(m, "ioc_rate", "ioc_posts") },
  { key: "translation", color: "#c026a3", value: m => metricRate(m, "translation_rate", "translated") },
];

function renderChart() {
  const rows = state.metrics.slice(-30);
  const series = SERIES.filter(s => !state.hidden.has(s.key));
  $("trend-legend").innerHTML = SERIES.map(s =>
    `<button type="button" data-series="${esc(s.key)}" style="--legend:${s.color}"` +
    ` aria-pressed="${!state.hidden.has(s.key)}"><i></i>${esc(t().series[s.key])}</button>`).join("");
  if (!rows.length) { $("trend-chart").textContent = t().noData; return; }
  const width = 900, height = 280, left = 46, right = 18, top = 18, bottom = 34;
  const x = i => left + (rows.length === 1 ? 0 : i * (width - left - right) / (rows.length - 1));
  const y = value => top + (1 - Math.max(0, Math.min(1, value))) * (height - top - bottom);
  const grid = [0, .25, .5, .75, 1].map(v =>
    `<g><line x1="${left}" x2="${width - right}" y1="${y(v)}" y2="${y(v)}"/><text x="4" y="${y(v) + 4}">${Math.round(v * 100)}%</text></g>`).join("");
  const paths = series.map(s => {
    const points = rows.map((row, i) => `${x(i)},${y(s.value(row))}`);
    const dots = rows.map((row, i) => `<circle cx="${x(i)}" cy="${y(s.value(row))}" r="3"><title>${esc(row.at)} · ${esc(t().series[s.key])} ${pct(s.value(row))}</title></circle>`).join("");
    return `<g class="trend-series" style="--series:${s.color}"><polyline points="${points.join(" ")}"/>${dots}</g>`;
  }).join("");
  const first = rows[0]?.at?.slice(5, 16) || "";
  const last = rows.at(-1)?.at?.slice(5, 16) || "";
  $("trend-chart").innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(t().chartLabel(state.metrics.length))}">${grid}${paths}` +
    `<text class="axis-date" x="${left}" y="${height - 8}">${esc(first)}</text>` +
    `<text class="axis-date" text-anchor="end" x="${width - right}" y="${height - 8}">${esc(last)}</text></svg>`;
}

/* Runs that recorded which sources failed, oldest first.

   Snapshots written before `failing` existed are excluded rather than drawn as
   healthy. Thirty-eight of the first fifty-two are degraded -- including nine
   days in August when ten of twelve sources were dead -- and a green square for
   any of them would be a claim the file never made.

   Rebuilds are excluded too: a rebuild reaches no network and copies the last
   fetch's account_status, so counting them reports one outage as several. */
const HEALTH_RUNS = 24;
const healthHistory = () => state.metrics.filter(
  m => m.kind !== "rule_rebuild" && m.failing && typeof m.failing === "object"
).slice(-HEALTH_RUNS);

function runStrip(handle, runs) {
  if (!runs.length) return `<span class="runs none">${esc(t().noRunHistory)}</span>`;
  const broken = runs.filter(m => m.failing[handle]).length;
  const summary = broken ? t().runsBroken(broken, runs.length) : t().runsClean(runs.length);
  const squares = runs.map(m => {
    const why = m.failing[handle];
    return `<i class="${why ? "bad" : "good"}" title="${esc(m.at || "")} · ` +
      `${esc(why || t().ok)}"></i>`;
  }).join("");
  return `<span class="runs"><span class="run-strip" aria-hidden="true">${squares}</span>` +
    `<b>${esc(summary)}</b></span>`;
}

function renderHealth() {
  const statuses = state.feed.account_status || {};
  const failures = state.feed.account_failures || {};
  const retired = new Set(state.feed.retired || []);
  /* Live sources first: this panel is read to find out whether the feed is
     working, and six of the fourteen handles are answers to a different
     question. */
  const handles = Object.keys(state.feed.categories || statuses)
    .sort((a, b) => (retired.has(a) - retired.has(b)) || a.localeCompare(b));
  const runs = healthHistory();
  const rows = handles.map(handle => {
    /* A retired source is not a failing one. Nothing fetches it, so it has no
       account_status, and this list rendered all six as a red "Failed ·
       unknown" while the feed page reported 8 of 8 healthy -- two answers to
       one question, and the louder one was wrong. Its cells are emitted empty
       rather than omitted so the grid columns stay aligned. */
    const off = retired.has(handle);
    const status = statuses[handle] || "unknown";
    /* A source on publication hold is the same shape as a retired one: the
       fetcher never asked it, by policy, so it has nothing to fail. Painting
       "policy_hold" red was how the strip reported a licensing decision as an
       outage, and the reason it is paused is more useful than a red dot. */
    const held = !off && status === "policy_hold";
    const idle = off || held;
    const healthy = !idle && status.startsWith("ok");
    return `<div class="health-row"><span class="health-dot ${idle ? "off" : healthy ? "ok" : "fail"}">●</span>` +
      `<strong>@${esc(handle)}</strong>` +
      `<span>${off ? esc(t().retired)
                   : held ? `${esc(t().held)} · ${esc(t().reasons.policy_hold)}`
                   : `${esc(healthy ? t().ok : t().fail)} · ${esc(status)}`}</span>` +
      `<em>${idle ? "" : `${esc(failures[handle] || 0)} ${esc(t().consecutive)}`}</em>` +
      `${idle ? `<span class="runs"></span>` : runStrip(handle, runs)}</div>`;
  }).join("");
  $("health-list").innerHTML = rows
    ? rows + `<p class="health-note">${esc(t().healthNote)}</p>`
    : `<p>${esc(t().noData)}</p>`;
}

function renderHuman() {
  const result = state.evaluation || {};
  const labeled = Number(result.labeled || 0), size = Number(result.sample_size || 0);
  let html = `<div class="human-summary"><strong>${esc(result.period || "—")}</strong>` +
    `<span>${esc(t().labeled)} ${labeled}/${size}</span><span>${esc(t().coverage)} ${pct(size ? labeled / size : 0)}</span></div>`;
  if (result.feed_fetched_at) {
    const description = state.lang === "zh"
      ? `抽樣快照 ${result.feed_fetched_at} · 近 ${result.window_days} 天 · 候選 ${result.population_size} 筆 · 排除重複 ${result.excluded?.duplicate || 0} 筆`
      : `Snapshot ${result.feed_fetched_at} · ${result.window_days} days · ${result.population_size} eligible · ${result.excluded?.duplicate || 0} duplicates excluded`;
    html += `<p class="health-note">${esc(description)}</p>`;
  }
  if (!labeled) html += `<p class="pending-note">${esc(t().pending)}</p>`;
  html += taskGrid(result.tasks, t().sampleScope);
  /* The 30-post sample cannot measure a rare class: a whole month of labels
     reported the Taiwan alert as null. The corpus block is where the census
     lives, and it was being written to disk and shown to nobody. */
  if (result.corpus) {
    html += taskGrid(result.corpus, t().corpusScope);
    html += `<p class="pending-note">${esc(t().corpusNote(result.corpus.corpus_size || 0))}</p>`;
    /* A third of the labelled corpus comes from four handles that will never
       post again, and they carry 31 of the 50 visibility false positives and
       none of the 8 remaining false negatives. Shown as a second scope rather
       than replacing the first: both are true, and tuning a threshold against
       the retired posts is fitting to a dead source. Reads corpus_size and
       retired_excluded off the data, so retiring a source moves these numbers
       without touching this file.

       Visibility precision reads far worse here than it did a week ago because
       the whole feed got labelled, not because a rule changed -- until then the
       labels were drawn mostly from posts the rules already showed. The number
       shown is the one being measured; it is not a claim that it improved.
       Recall then moved for a real reason (0.950 -> 0.975 full, 0.933 -> 0.966
       active): the publishers' own alert markers and two words of signal
       vocabulary recovered 8 buried posts and added no false positives. */
    const active = result.corpus.active_sources;
    if (active) {
      html += taskGrid(active, t().activeScope);
      html += `<p class="pending-note">` +
        `${esc(t().activeNote(active.corpus_size || 0, active.retired_excluded || 0))}</p>`;
    }
  }
  $("human-eval").innerHTML = html;
}

function taskGrid(tasks, scope) {
  return `<h3 class="task-scope">${esc(scope)}</h3><div class="task-grid">` +
    Object.entries(t().tasks).map(([key, label]) => {
      const task = (tasks || {})[key] || {};
      return `<div><span>${esc(label)}</span><b>P ${task.precision == null ? "—" : pct(task.precision)}</b>` +
        `<b>R ${task.recall == null ? "—" : pct(task.recall)}</b>` +
        `<em>${esc(t().labeledCount(task.labeled || 0))}</em></div>`;
    }).join("") + `</div>`;
}

/* The feed's alert bar shows one country at a time, so nine of the ten counts
   the fetcher records were being written every run and read by nobody. */
function renderCountries() {
  const counts = (state.metrics.at(-1) || {}).country_alerts;
  const box = $("country-alerts");
  if (!counts) { box.innerHTML = `<p>${esc(t().noData)}</p>`; return; }
  box.innerHTML = `<div class="task-grid">` + COUNTRY_KEYS.map(key =>
    `<div><span>${esc(FLAGS[key])} ${esc(t().countryNames[key])}</span>` +
    `<b>${esc(counts[key] ?? 0)}</b></div>`).join("") + `</div>`;
}

/* Why the corpus looks the way it does. Without this, a cap quietly throwing
   away a few hundred posts per run is indistinguishable from sources having
   published nothing. */
function renderDropped() {
  const dropped = (state.metrics.at(-1) || {}).dropped;
  const box = $("dropped-list");
  const entries = Object.entries(dropped || {}).filter(([, n]) => Number(n) > 0)
    .sort((a, b) => b[1] - a[1]);
  if (!entries.length) {
    box.innerHTML = `<p>${esc(dropped ? t().noDrops : t().noData)}</p>`;
    return;
  }
  const total = entries.reduce((sum, [, n]) => sum + Number(n), 0);
  box.innerHTML = `<p class="drop-total">${esc(t().dropTotal(total))}</p>` +
    `<div class="task-grid">` + entries.map(([reason, n]) =>
      `<div><span>${esc(t().reasons[reason] || reason)}</span><b>${esc(n)}</b></div>`
    ).join("") + `</div>`;
}

function renderTable() {
  const head = `<thead><tr>${t().cols.map(c => `<th scope="col">${esc(c)}</th>`).join("")}</tr></thead>`;
  const body = state.metrics.slice(-20).reverse().map(m => `<tr>` + [
    m.at?.replace("T", " ").slice(0, 16), m.kind || "fetch", m.rules_version || "legacy",
    `${m.accounts_ok || 0}/${m.accounts_total || 0}`, m.fetched ?? "—", m.new ?? 0, m.total ?? 0,
    m.critical ?? 0, m.high ?? m.priority ?? 0, m.noise ?? 0,
    m.ioc_posts ?? "—", m.translated ?? "—", m.thread_replies ?? "—", m.taiwan_alerts ?? "—",
  ].map(v => `<td>${esc(v)}</td>`).join("") + `</tr>`).join("");
  $("metric-table").setAttribute("aria-labelledby", "history-title");
  $("metric-table").innerHTML = head + `<tbody>${body}</tbody>`;
}

function render() {
  const L = t();
  document.documentElement.lang = state.lang === "zh" ? "zh-Hant" : "en";
  document.documentElement.dataset.theme = state.theme;
  $("metric-title").textContent = L.title; $("metric-subtitle").textContent = L.subtitle;
  $("cards-title").textContent = L.cardsTitle;
  $("back-link").textContent = L.back;
  $("foot-events").textContent = L.footEvents; $("foot-feed").textContent = L.footFeed; $("trend-title").textContent = L.trend; $("trend-note").textContent = L.trendNote;
  $("health-title").textContent = L.health; $("human-title").textContent = L.human; $("history-title").textContent = L.history;
  $("country-title").textContent = L.countries; $("country-note").textContent = L.countryNote;
  $("dropped-title").textContent = L.dropped; $("dropped-note").textContent = L.droppedNote;
  $("metric-theme").textContent = state.theme === "dark" ? L.light : L.dark;
  $("metric-theme").setAttribute("aria-pressed", String(state.theme === "dark"));
  $("metric-zh").setAttribute("aria-pressed", String(state.lang === "zh"));
  $("metric-en").setAttribute("aria-pressed", String(state.lang === "en"));
  const latest = state.metrics.at(-1);
  $("metric-meta").textContent = latest ? `${latest.at} · rules ${latest.rules_version || "legacy"}` : L.noData;
  renderCards(); renderChart(); renderHealth(); renderHuman();
  renderCountries(); renderDropped(); renderTable();
}

async function load() {
  const [metrics, feed, evaluation] = await Promise.allSettled([
    fetch("data/metrics.jsonl", { cache: "no-cache" }).then(r => r.ok ? r.text() : ""),
    fetch("data/feed.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : {}),
    fetch("data/evaluation-results.json", { cache: "no-cache" }).then(r => r.ok ? r.json() : {}),
  ]);
  if (metrics.status === "fulfilled") state.metrics = metrics.value.split(/\r?\n/).filter(Boolean).flatMap(line => {
    try { return [JSON.parse(line)]; } catch (e) { return []; }
  });
  if (feed.status === "fulfilled") state.feed = feed.value;
  if (evaluation.status === "fulfilled") state.evaluation = evaluation.value;
  render();
}

/* Same as app.js: the web fonts are preloaded so they do not block first
   paint, and CSP forbids the inline onload that would usually promote them. */
document.querySelectorAll('link[rel="preload"][as="style"]').forEach(link => {
  link.rel = "stylesheet";
});
$("metric-zh").addEventListener("click", () => { state.lang = "zh"; save("dw-lang", "zh"); render(); });
$("metric-en").addEventListener("click", () => { state.lang = "en"; save("dw-lang", "en"); render(); });
/* delegated: the legend is rebuilt on every render */
$("trend-legend").addEventListener("click", event => {
  const button = event.target.closest("button[data-series]");
  if (!button) return;
  const key = button.dataset.series;
  if (state.hidden.has(key)) state.hidden.delete(key); else state.hidden.add(key);
  renderChart();
});
$("metric-theme").addEventListener("click", () => {
  state.theme = state.theme === "dark" ? "light" : "dark"; save("dw-theme", state.theme); render();
});
render();
load();
