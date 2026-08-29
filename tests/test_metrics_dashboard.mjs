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

function loadDashboard(lang) {
  const els = new Map();
  const handlers = new Map();
  const element = id => ({
    id, innerHTML: "", textContent: "", dataset: {}, hidden: false,
    setAttribute() {},
    addEventListener(type, fn) { handlers.set(`${id}:${type}`, fn); },
  });
  const metrics = fs.readFileSync(path.join(ROOT, "data/metrics.jsonl"), "utf8");
  const feed = fs.readFileSync(path.join(ROOT, "data/feed.json"), "utf8");
  const evaluation = fs.readFileSync(path.join(ROOT, "data/evaluation-results.json"), "utf8");

  global.document = {
    documentElement: { dataset: {}, lang: "" },
    getElementById(id) {
      if (!els.has(id)) els.set(id, element(id));
      return els.get(id);
    },
  };
  global.localStorage = { getItem: key => (key === "dw-lang" ? lang : null), setItem() {} };
  global.fetch = async url => ({
    ok: true,
    text: async () => (url.includes("metrics") ? metrics : feed),
    /* The stub used to answer {} for every JSON fetch, which meant the human
       ground-truth panel was never actually rendered by any test. */
    json: async () => (url.includes("feed.json") ? JSON.parse(feed)
      : url.includes("evaluation-results") ? JSON.parse(evaluation) : {}),
  });

  new Function(fs.readFileSync(path.join(ROOT, "assets/metrics.js"), "utf8"))();
  return { els, handlers, html: id => els.get(id)?.innerHTML ?? "" };
}

const text = html => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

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

  const headers = (page.html("metric-table").match(/<th>/g) || []).length;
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

  for (const id of ["metric-cards", "country-alerts", "dropped-list", "metric-table",
                    "trend-legend", "country-title", "dropped-title", "human-eval"]) {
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

if (failures) {
  console.error(`\n${failures} dashboard check(s) failed`);
  process.exit(1);
}
console.log("metrics dashboard checks passed");
