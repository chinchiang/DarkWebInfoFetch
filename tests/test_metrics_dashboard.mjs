/* Behavioural smoke test for the metrics dashboard, run by CI as
   `node tests/test_metrics_dashboard.mjs`.

   `node --check` only proves the file parses. Everything that has actually
   gone wrong on this page went wrong at render time: a card list where the
   first five entries were formatted as percentages by index, so an added card
   printed a raw count as "1%", and a history table whose header and body
   drifted to different column counts. Both are caught below.

   No test framework, because this repo has no dependencies. The DOM stub is
   the minimum metrics.js touches. */

import fs from "node:fs";
import path from "node:path";

const ROOT = path.resolve(import.meta.dirname, "..");
let failures = 0;

function check(name, condition, detail = "") {
  if (condition) return;
  failures++;
  console.error(`FAIL: ${name}${detail ? ` — ${detail}` : ""}`);
}

/* `extraMetrics` appends snapshots to the real history. The per-source health
   strip has two states -- "no run recorded this yet" and "here is what the runs
   recorded" -- and on the day it ships the live file only exercises the first,
   so asserting against disk alone would leave the drawn strip untested until an
   outage happened to prove it wrong. */
function loadDashboard(lang, extraMetrics = [], theme = "light") {
  const els = new Map();
  const handlers = new Map();
  /* setAttribute used to be a no-op, which meant every aria-* the page sets
     was invisible to this harness -- including the theme toggle's pressed
     state, which was simply missing. Recording them costs one Map. */
  const element = id => ({
    id, innerHTML: "", textContent: "", dataset: {}, hidden: false,
    attrs: new Map(),
    setAttribute(name, value) { this.attrs.set(name, String(value)); },
    getAttribute(name) { return this.attrs.get(name) ?? null; },
    addEventListener(type, fn) { handlers.set(`${id}:${type}`, fn); },
  });
  const metrics = fs.readFileSync(path.join(ROOT, "data/metrics.jsonl"), "utf8")
    + extraMetrics.map(m => JSON.stringify(m) + "\n").join("");
  const feed = fs.readFileSync(path.join(ROOT, "data/feed.json"), "utf8");
  const evaluation = fs.readFileSync(path.join(ROOT, "data/evaluation-results.json"), "utf8");

  global.document = {
    documentElement: { dataset: {}, lang: "" },
    querySelectorAll: () => [],
    getElementById(id) {
      if (!els.has(id)) els.set(id, element(id));
      return els.get(id);
    },
  };
  global.localStorage = {
    getItem: key => (key === "dw-lang" ? lang : key === "dw-theme" ? theme : null),
    setItem() {},
  };
  global.fetch = async url => ({
    ok: true,
    text: async () => (url.includes("metrics") ? metrics : feed),
    /* The stub used to answer {} for every JSON fetch, which meant the human
       ground-truth panel was never actually rendered by any test. */
    json: async () => (url.includes("feed.json") ? JSON.parse(feed)
      : url.includes("evaluation-results") ? JSON.parse(evaluation) : {}),
  });

  new Function(fs.readFileSync(path.join(ROOT, "assets/metrics.js"), "utf8"))();
  return {
    els, handlers,
    html: id => els.get(id)?.innerHTML ?? "",
    textOf: id => els.get(id)?.textContent ?? "",
    attr: (id, name) => els.get(id)?.attrs.get(name) ?? null,
  };
}

const text = html => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
const count = (html, pattern) => (html.match(pattern) || []).length;

const liveFeed = JSON.parse(fs.readFileSync(path.join(ROOT, "data/feed.json"), "utf8"));
const liveMetrics = fs.readFileSync(path.join(ROOT, "data/metrics.jsonl"), "utf8")
  .split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line));
/* The same filter renderHealth applies, restated from the data rather than
   copied from the assertion: only runs that recorded per-source status, and no
   rebuilds, because a rebuild carries the previous fetch's status. */
const recordedRuns = liveMetrics.filter(m => m.failing && typeof m.failing === "object");
/* renderHealth caps the strip at HEALTH_RUNS squares. The live page shows the
   last 24 recorded fetches; the injected page below appends INJECTED_RUNS more
   and is capped the same way, so its expected count is the smaller of the cap
   and everything available. The old assertion added 2 to a full 24 and passed
   only while the live file was short: once it grew past 22 recorded fetches
   the strip truncated and the expectation did not. */
const HEALTH_RUNS = 24;
const INJECTED_RUNS = 2;
const drawnRuns = recordedRuns.filter(m => m.kind !== "rule_rebuild").slice(-HEALTH_RUNS);
const injectedDrawn = Math.min(HEALTH_RUNS, INJECTED_RUNS + drawnRuns.length);

for (const lang of ["zh", "en"]) {
  const page = loadDashboard(lang);
  await new Promise(resolve => setTimeout(resolve, 250));
  const label = suffix => `[${lang}] ${suffix}`;

  const cards = page.html("metric-cards");
  const cardValues = [...cards.matchAll(/<strong>(.*?)<\/strong>/g)].map(m => m[1]);
  check(label("eight metric cards render"), cardValues.length === 8,
    `got ${cardValues.length}`);
  /* Every card except the alert count is a rate. This is the assertion the
     old index-based formatting would have failed. */
  check(label("all rate cards are percentages"),
    cardValues.slice(0, 7).every(v => /^\d+%$/.test(v)), cardValues.join(" "));
  check(label("the alert count is not shown as a percentage"),
    !cardValues[7].endsWith("%"), cardValues[7]);

  // `<th` and not `<th>`: the cells carry scope="col" now, and this assertion
  // is about how many there are, not what is written on them.
  const headers = (page.html("metric-table").match(/<th[\s>]/g) || []).length;
  const firstRow = page.html("metric-table").split("<tbody>")[1]?.split("</tr>")[0] ?? "";
  const cells = (firstRow.match(/<td>/g) || []).length;
  check(label("history table header and body agree on column count"),
    headers > 0 && headers === cells, `${headers} headers vs ${cells} cells`);

  const countries = text(page.html("country-alerts"));
  check(label("all ten watched countries are listed"),
    (page.html("country-alerts").match(/<div><span>/g) || []).length === 10, countries);

  const dropped = page.html("dropped-list");
  check(label("cleanup reasons are translated, not raw keys"),
    !/stale_history|account_cap|short_stub|thread_cap|total_cap|media_stub|external_reply|stale_pinned/.test(dropped),
    text(dropped));

  check(label("six trend series are plotted"),
    (page.html("trend-chart").match(/trend-series/g) || []).length === 6);

  /* ---- what a screen reader gets ----
     Each of these was missing, and none of them is visible on the page, which
     is exactly why nothing noticed. */
  check(label("the theme toggle reports which way it is set"),
    page.attr("metric-theme", "aria-pressed") === "false",
    String(page.attr("metric-theme", "aria-pressed")));
  /* The other half of this -- aria-labelledby on the grid -- is written in
     metrics.html, which this harness never parses: it fabricates an element
     per getElementById, so a check on an attribute the page author wrote would
     compare null to null and pass. That half is asserted in Python. Here: the
     heading it points at must actually say something, in this language. */
  check(label("the card grid's name is filled in and translated"),
    page.textOf("cards-title").length > 0
    && page.textOf("cards-title") === (lang === "zh" ? "本次執行的自動指標"
      : "Automated metrics for the latest run"),
    `"${page.textOf("cards-title")}"`);
  check(label("the history table is named by its own heading"),
    page.attr("metric-table", "aria-labelledby") === "history-title");
  check(label("every header cell declares its scope"),
    headers === (page.html("metric-table").match(/scope="col"/g) || []).length,
    `${headers} headers, ${(page.html("metric-table").match(/scope="col"/g) || []).length} scoped`);
  /* The chart's alternative text is the only description of it that exists,
     so it has to be in the reader's language and say what is in it. */
  const chartLabel = (page.html("trend-chart").match(/aria-label="([^"]*)"/) || [])[1] ?? "";
  check(label("the chart's alternative text is translated"),
    lang === "zh" ? /趨勢圖/.test(chartLabel) : /Automated metric trends/.test(chartLabel),
    chartLabel);
  check(label("the chart's alternative text says how much data it covers"),
    new RegExp(String(liveMetrics.length)).test(chartLabel), chartLabel);

  /* The 30-post sample reported the Taiwan alert as null for a whole month;
     the census that fixed it lives in the corpus block, so the page has to
     render both scopes and the rare-class row has to carry real numbers. */
  const human = page.html("human-eval");
  check(label("the human panel shows the sample, the corpus and the active-source scope"),
    (human.match(/task-scope/g) || []).length === 3, text(human));
  check(label("all three scopes report a labelled count"),
    (human.match(/<em>/g) || []).length === 9, text(human));
  const activeScope = human.split("task-scope").pop();
  check(label("the active-source scope reports a Taiwan precision, not an em dash"),
    !/P —|R —/.test(activeScope), text(activeScope));
  /* A quarter of the corpus is posts from retired handles. If the two scopes
     ever report the same labelled count the filter has stopped filtering, and
     the second block becomes a copy of the first that reads as corroboration. */
  const excluded = JSON.parse(
    fs.readFileSync(path.join(ROOT, "data/evaluation-results.json"), "utf8")
  ).corpus?.active_sources?.retired_excluded ?? 0;
  check(label("the active-source scope excludes posts and says how many"),
    excluded > 0 && human.includes(String(excluded)), `excluded=${excluded} ${text(human)}`);

  /* Six of the fourteen handles in the roster are retired: nothing fetches
     them, so they have no account_status, and this panel painted all six as a
     red "Failed · unknown" while the feed page reported 8 of 8 healthy. Both
     numbers are read off the feed here so the panel cannot answer differently
     from the file it renders. */
  const health = page.html("health-list");
  check(label("every roster source has a health row"),
    count(health, /class="health-row"/g) === Object.keys(liveFeed.categories).length,
    `${count(health, /class="health-row"/g)} rows vs ${Object.keys(liveFeed.categories).length} sources`);
  /* Grey is "nothing fetched this, on purpose": retired sources and sources
     on publication hold alike, and both are read off the feed. */
  const idle = liveFeed.retired.length + (liveFeed.publication_holds || []).length;
  check(label("retired and held sources are marked idle, not failed"),
    count(health, /health-dot off/g) === idle,
    `${count(health, /health-dot off/g)} off vs ${idle} retired+held`);
  check(label("the panel reports exactly as many failures as the feed does"),
    count(health, /health-dot fail/g) === liveFeed.accounts_total - liveFeed.accounts_ok,
    `${count(health, /health-dot fail/g)} failing vs ` +
    `${liveFeed.accounts_total - liveFeed.accounts_ok} in the feed`);
  /* Only recorded fetches are drawn. Thirty-eight of the first fifty-two
     snapshots are degraded and none of them says which sources were down, so a
     square for those runs would invent a history the file does not contain. */
  const firstLive = health.split('class="health-row"')
    .find(row => /health-dot ok|health-dot fail/.test(row)) ?? "";
  check(label("the run strip draws one square per recorded fetch and no others"),
    count(firstLive, /<i class=/g) === drawnRuns.length,
    `${count(firstLive, /<i class=/g)} squares vs ${drawnRuns.length} recorded fetches ` +
    `(${recordedRuns.length} snapshots carry per-source status)`);
  check(label("with no recorded fetch the strip says so instead of drawing green"),
    drawnRuns.length > 0 || /runs none/.test(firstLive), text(firstLive));
  check(label("retired sources get no run history"),
    !/<i class=/.test(health.split('class="health-row"').find(r => /health-dot off/.test(r)) ?? ""),
    text(health));

  for (const id of ["metric-cards", "country-alerts", "dropped-list", "metric-table",
                    "trend-legend", "country-title", "dropped-title", "human-eval",
                    "health-list"]) {
    const el = page.els.get(id);
    check(label(`${id} has no undefined or NaN`),
      !/undefined|NaN/.test((el?.innerHTML ?? "") + (el?.textContent ?? "")));
  }

  /* The legend is the only way to quiet a line, so its handler is load-bearing
     for the chart staying readable with six series. */
  const click = key => page.handlers.get("trend-legend:click")({
    target: { closest: () => ({ dataset: { series: key } }) },
  });
  click("success");
  check(label("hiding a series removes its line"),
    (page.html("trend-chart").match(/trend-series/g) || []).length === 5);
  check(label("the hidden series is marked unpressed"),
    (page.html("trend-legend").match(/aria-pressed="false"/g) || []).length === 1);
  click("success");
  check(label("showing it again restores the line"),
    (page.html("trend-chart").match(/trend-series/g) || []).length === 6);
}

/* The toggle's pressed state, from the other side. Checked against a stored
   dark preference because "false" is also what a hardcoded attribute and a
   forgotten one both look like. */
{
  const page = loadDashboard("en", [], "dark");
  await new Promise(resolve => setTimeout(resolve, 250));
  check("[dark] the theme toggle reports pressed when the theme is dark",
    page.attr("metric-theme", "aria-pressed") === "true",
    String(page.attr("metric-theme", "aria-pressed")));
  const toggle = page.handlers.get("metric-theme:click");
  toggle();
  await new Promise(resolve => setTimeout(resolve, 50));
  check("[dark] switching back to light updates the state, not just the colours",
    page.attr("metric-theme", "aria-pressed") === "false",
    String(page.attr("metric-theme", "aria-pressed")));
}

/* The drawn strip, against fabricated runs. The live file cannot exercise this
   until a scheduled fetch has recorded per-source status, and the point of the
   strip is to make the next outage legible -- so the outage is simulated rather
   than waited for. Two of the three injected runs are fetches; the third is a
   rebuild that names a broken source and must be ignored, because a rebuild
   reaches no network and repeats whatever the last fetch saw. */
{
  const base = liveMetrics.at(-1);
  /* Chosen by status, not by position: the second key used to be taken as the
     healthy source, and the day it became a publication-hold entry the
     assertion started failing on the live file and blocked every publish. */
  const [broken, healthy] = Object.entries(liveFeed.account_status)
    .filter(([, status]) => String(status).startsWith("ok")).map(([handle]) => handle);
  const held = Object.entries(liveFeed.account_status)
    .find(([, status]) => status === "policy_hold")?.[0];
  const page = loadDashboard("en", [
    { ...base, at: "2026-09-01T05:00:00Z", kind: "fetch", failing: {} },
    { ...base, at: "2026-09-01T06:00:00Z", kind: "rule_rebuild", failing: { [broken]: "error" } },
    { ...base, at: "2026-09-01T17:00:00Z", kind: "fetch", failing: { [broken]: "http_404" } },
  ]);
  await new Promise(resolve => setTimeout(resolve, 250));
  const health = page.html("health-list");
  const rowFor = handle => health.split('class="health-row"')
    .find(row => row.includes(`@${handle}<`)) ?? "";
  const label = suffix => `[injected] ${suffix}`;

  const brokenRow = rowFor(broken), healthyRow = rowFor(healthy);
  check(label(`a row is found for @${broken} and @${healthy}`),
    brokenRow && healthyRow, `${text(brokenRow)} / ${text(healthyRow)}`);
  check(label("the rebuild is not drawn as a run of its own"),
    count(brokenRow, /<i class=/g) === injectedDrawn,
    `${count(brokenRow, /<i class=/g)} squares, expected ${injectedDrawn}`);
  check(label("the failing fetch is the only red square"),
    count(brokenRow, /class="bad"/g) === 1, text(brokenRow));
  check(label("the failure reason is on the square, not just a count"),
    /title="2026-09-01T17:00:00Z · http_404"/.test(brokenRow), brokenRow);
  check(label("the summary counts fetches, not rebuilds"),
    brokenRow.includes(`failed 1 of the last ${injectedDrawn} fetches`), text(brokenRow));
  check(label("a source the rebuild never blamed stays clean"),
    count(healthyRow, /class="bad"/g) === 0
    && healthyRow.includes(`healthy in the last ${injectedDrawn} fetches`),
    text(healthyRow));
  check(label("the injected page still has no undefined or NaN"),
    !/undefined|NaN/.test(health), text(health));
  if (held) {
    const heldRow = rowFor(held);
    check(label(`@${held} on publication hold is paused, not failed`),
      heldRow.includes('class="health-dot off"') && !/class="bad"|Failed|失敗/.test(heldRow),
      text(heldRow));
  }
}

if (failures) {
  console.error(`\n${failures} dashboard check(s) failed`);
  process.exit(1);
}
console.log("metrics dashboard checks passed");
