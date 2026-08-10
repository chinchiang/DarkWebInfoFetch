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
};

const TEXT = {
  zh: {
    title: "評鑑與資料品質趨勢", subtitle: "把成功率、分級分布、噪音、標籤覆蓋、警示量與人工 ground truth 放在同一個可稽核閉環。",
    back: "返回情資流", dark: "◐ 深色", light: "☀ 亮色", trend: "自動指標趨勢", trendNote: "比例以每次執行當下的保留資料為分母;規則版本變更會保留在紀錄中。",
    health: "來源帳號健康", human: "每月人工抽樣", history: "最近執行紀錄", noData: "尚無足夠資料。",
    cards: ["來源成功率", "CRITICAL 比例", "HIGH 比例", "噪音率", "其他標籤率", "台灣警示"],
    series: { success: "成功率", critical: "CRITICAL", noise: "噪音", other: "其他標籤" },
    ok: "正常", fail: "失敗", consecutive: "連續失敗", labeled: "已標註", coverage: "覆蓋率", pending: "待人工標註",
    tasks: { visibility: "顯示/隱藏", priority: "CRITICAL 置頂", taiwan_alert: "台灣警示" },
    cols: ["時間", "類型", "版本", "成功", "新增", "總量", "CRITICAL", "HIGH", "噪音", "台灣警示"],
  },
  en: {
    title: "Evaluation & data-quality trends", subtitle: "A traceable loop covering source success, tier distribution, noise, tag coverage, alert volume and human ground truth.",
    back: "Back to feed", dark: "◐ Dark", light: "☀ Light", trend: "Automated metric trends", trendNote: "Each rate uses the retained dataset for that run. Rule-version changes remain visible in history.",
    health: "Source account health", human: "Monthly human sample", history: "Recent run history", noData: "Not enough data yet.",
    cards: ["Source success", "CRITICAL rate", "HIGH rate", "Noise rate", "Other-tag rate", "Taiwan alerts"],
    series: { success: "Success", critical: "CRITICAL", noise: "Noise", other: "Other tag" },
    ok: "Healthy", fail: "Failed", consecutive: "consecutive failures", labeled: "Labeled", coverage: "Coverage", pending: "Awaiting human labels",
    tasks: { visibility: "Show/hide", priority: "CRITICAL pinning", taiwan_alert: "Taiwan alert" },
    cols: ["Time", "Kind", "Rules", "Success", "New", "Total", "CRITICAL", "HIGH", "Noise", "Taiwan"],
  },
};
const t = () => TEXT[state.lang];

function metricRate(m, field, countField) {
  if (typeof m[field] === "number") return m[field];
  return m.total ? (Number(m[countField]) || 0) / m.total : 0;
}

function renderCards() {
  const latest = state.metrics.at(-1) || {};
  const values = [
    typeof latest.success_rate === "number" ? latest.success_rate : (latest.accounts_ok || 0) / (latest.accounts_total || 1),
    metricRate(latest, "critical_rate", "critical"), metricRate(latest, "high_rate", "high"),
    metricRate(latest, "noise_rate", "noise"), metricRate(latest, "other_tag_rate", "other_tag"),
    latest.taiwan_alerts ?? "—",
  ];
  $("metric-cards").innerHTML = t().cards.map((label, i) =>
    `<article class="metric-card"><span>${esc(label)}</span><strong>${i < 5 ? pct(values[i]) : esc(values[i])}</strong></article>`
  ).join("");
}

function renderChart() {
  const rows = state.metrics.slice(-30);
  const series = [
    { key: "success", color: "#0aa6bd", value: m => typeof m.success_rate === "number" ? m.success_rate : (m.accounts_ok || 0) / (m.accounts_total || 1) },
    { key: "critical", color: "#e8264f", value: m => metricRate(m, "critical_rate", "critical") },
    { key: "noise", color: "#8b30f0", value: m => metricRate(m, "noise_rate", "noise") },
    { key: "other", color: "#e06400", value: m => metricRate(m, "other_tag_rate", "other_tag") },
  ];
  $("trend-legend").innerHTML = series.map(s =>
    `<span><i style="--legend:${s.color}"></i>${esc(t().series[s.key])}</span>`).join("");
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
  $("trend-chart").innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Metric trend chart">${grid}${paths}` +
    `<text class="axis-date" x="${left}" y="${height - 8}">${esc(first)}</text>` +
    `<text class="axis-date" text-anchor="end" x="${width - right}" y="${height - 8}">${esc(last)}</text></svg>`;
}

function renderHealth() {
  const statuses = state.feed.account_status || {};
  const failures = state.feed.account_failures || {};
  const handles = Object.keys(state.feed.categories || statuses).sort();
  $("health-list").innerHTML = handles.map(handle => {
    const status = statuses[handle] || "unknown";
    const healthy = status.startsWith("ok");
    return `<div class="health-row"><span class="health-dot ${healthy ? "ok" : "fail"}">●</span>` +
      `<strong>@${esc(handle)}</strong><span>${esc(healthy ? t().ok : t().fail)} · ${esc(status)}</span>` +
      `<em>${esc(failures[handle] || 0)} ${esc(t().consecutive)}</em></div>`;
  }).join("") || `<p>${esc(t().noData)}</p>`;
}

function renderHuman() {
  const result = state.evaluation || {};
  const labeled = Number(result.labeled || 0), size = Number(result.sample_size || 0);
  let html = `<div class="human-summary"><strong>${esc(result.period || "—")}</strong>` +
    `<span>${esc(t().labeled)} ${labeled}/${size}</span><span>${esc(t().coverage)} ${pct(size ? labeled / size : 0)}</span></div>`;
  if (!labeled) html += `<p class="pending-note">${esc(t().pending)}</p>`;
  html += `<div class="task-grid">${Object.entries(t().tasks).map(([key, label]) => {
    const task = (result.tasks || {})[key] || {};
    return `<div><span>${esc(label)}</span><b>P ${task.precision == null ? "—" : pct(task.precision)}</b>` +
      `<b>R ${task.recall == null ? "—" : pct(task.recall)}</b></div>`;
  }).join("")}</div>`;
  $("human-eval").innerHTML = html;
}

function renderTable() {
  const head = `<thead><tr>${t().cols.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead>`;
  const body = state.metrics.slice(-20).reverse().map(m => `<tr>` + [
    m.at?.replace("T", " ").slice(0, 16), m.kind || "fetch", m.rules_version || "legacy",
    `${m.accounts_ok || 0}/${m.accounts_total || 0}`, m.new ?? 0, m.total ?? 0,
    m.critical ?? 0, m.high ?? m.priority ?? 0, m.noise ?? 0, m.taiwan_alerts ?? "—",
  ].map(v => `<td>${esc(v)}</td>`).join("") + `</tr>`).join("");
  $("metric-table").innerHTML = head + `<tbody>${body}</tbody>`;
}

function render() {
  const L = t();
  document.documentElement.lang = state.lang === "zh" ? "zh-Hant" : "en";
  document.documentElement.dataset.theme = state.theme;
  $("metric-title").textContent = L.title; $("metric-subtitle").textContent = L.subtitle;
  $("back-link").textContent = L.back; $("trend-title").textContent = L.trend; $("trend-note").textContent = L.trendNote;
  $("health-title").textContent = L.health; $("human-title").textContent = L.human; $("history-title").textContent = L.history;
  $("metric-theme").textContent = state.theme === "dark" ? L.light : L.dark;
  $("metric-zh").setAttribute("aria-pressed", String(state.lang === "zh"));
  $("metric-en").setAttribute("aria-pressed", String(state.lang === "en"));
  const latest = state.metrics.at(-1);
  $("metric-meta").textContent = latest ? `${latest.at} · rules ${latest.rules_version || "legacy"}` : L.noData;
  renderCards(); renderChart(); renderHealth(); renderHuman(); renderTable();
}

async function load() {
  const [metrics, feed, evaluation] = await Promise.allSettled([
    fetch("data/metrics.jsonl", { cache: "no-store" }).then(r => r.ok ? r.text() : ""),
    fetch("data/feed.json", { cache: "no-store" }).then(r => r.ok ? r.json() : {}),
    fetch("data/evaluation-results.json", { cache: "no-store" }).then(r => r.ok ? r.json() : {}),
  ]);
  if (metrics.status === "fulfilled") state.metrics = metrics.value.split(/\r?\n/).filter(Boolean).flatMap(line => {
    try { return [JSON.parse(line)]; } catch (e) { return []; }
  });
  if (feed.status === "fulfilled") state.feed = feed.value;
  if (evaluation.status === "fulfilled") state.evaluation = evaluation.value;
  render();
}

$("metric-zh").addEventListener("click", () => { state.lang = "zh"; save("dw-lang", "zh"); render(); });
$("metric-en").addEventListener("click", () => { state.lang = "en"; save("dw-lang", "en"); render(); });
$("metric-theme").addEventListener("click", () => {
  state.theme = state.theme === "dark" ? "light" : "dark"; save("dw-theme", state.theme); render();
});
render();
load();
