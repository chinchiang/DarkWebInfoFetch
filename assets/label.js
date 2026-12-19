"use strict";

/* Labelling workbench for the monthly human evaluation.
   Loads data/evaluation-sample.json, keeps answers in localStorage so a
   session can be interrupted, and exports the sample file with the
   `human` blocks filled in for committing back to the repository. */

document.querySelectorAll('link[rel="preload"][as="style"]').forEach(link => {
  link.rel = "stylesheet";
});

const $ = id => document.getElementById(id);
const STORE_PREFIX = "dw-labels:";

const I18N = {
  zh: {
    title: "人工標註工作台",
    intro: "每月從情資流分層抽出的樣本。逐則回答三個問題,系統會即時算出規則的準確率。答案存在本機瀏覽器,可隨時關閉再回來繼續。",
    back: "← 評鑑趨勢",
    progress: (done, total) => `已標註 ${done} / ${total} 則`,
    download: "⬇ 下載標註結果",
    copy: "複製 JSON",
    copied: "已複製",
    reset: "清除本機標註",
    resetConfirm: "確定清除這個月的所有本機標註?",
    hint: "完成後下載或複製 JSON,覆蓋 repo 的 data/evaluation-sample.json 並提交,月度評分就會自動重算。",
    qShow: "這則該出現在情資流嗎?",
    qPin: "這則值得列為「極重要」置頂嗎?",
    qAlert: "台灣組織、產品或人員是否為具體資安事件的受影響方或明確目標？（僅報導者在台灣、國家清單、地緣背景及行銷均選否）",
    yes: "是", no: "否", skip: "未答",
    predicted: "系統判定",
    stratum: "抽樣層",
    agree: "一致", disagree: "不一致",
    notes: "備註(選填)",
    empty: "找不到評鑑樣本 — 每月 1 日排程會自動產生。",
    foot: "人工標註是規則系統唯一可靠的 ground truth",
    strata: { taiwan_alert: "台灣警示", critical: "極重要", country_alert: "國別警示", high: "高優先", noise: "噪音", normal: "一般" },
    hidden: "作答後揭露",
    tiers: { critical: "極重要", high: "高優先", normal: "一般", noise: "噪音" },
    /* The Yes/No pair used to carry its answer in a CSS class and nothing
       else, so the one thing this page exists to record was the one thing a
       screen reader could not read back. */
    cardLabel: (index, handle) => `第 ${index} 則貼文,來自 @${handle}`,
    notesLabel: index => `第 ${index} 則的備註`,
    themeLabel: "深色模式",
  },
  en: {
    title: "Human labelling workbench",
    intro: "A stratified monthly sample from the feed. Answer three questions per post and the rules' accuracy is computed from your answers. Answers are stored in this browser, so you can stop and come back.",
    back: "← Evaluation",
    progress: (done, total) => `${done} / ${total} labelled`,
    download: "⬇ Download labels",
    copy: "Copy JSON",
    copied: "Copied",
    reset: "Clear local labels",
    resetConfirm: "Clear all local labels for this period?",
    hint: "When you are done, download or copy the JSON, replace data/evaluation-sample.json in the repo and commit — the monthly score recomputes automatically.",
    qShow: "Should this post appear in the feed?",
    qPin: "Does this deserve CRITICAL pinning?",
    qAlert: "Is a Taiwanese organisation, product or person affected or explicitly targeted by a concrete security event? Exclude reporting vendors, country lists, geopolitical background and marketing.",
    yes: "Yes", no: "No", skip: "Unanswered",
    predicted: "Rules said",
    stratum: "Stratum",
    agree: "agrees", disagree: "disagrees",
    notes: "Notes (optional)",
    empty: "No evaluation sample found — the monthly job creates one on the 1st.",
    foot: "human labels are the only reliable ground truth for a rule system",
    strata: { taiwan_alert: "Taiwan alert", critical: "critical", country_alert: "country alert", high: "high", noise: "noise", normal: "normal" },
    hidden: "revealed after you answer",
    tiers: { critical: "CRITICAL", high: "HIGH", normal: "normal", noise: "noise" },
    cardLabel: (index, handle) => `Post ${index}, from @${handle}`,
    notesLabel: index => `Notes for post ${index}`,
    themeLabel: "Dark mode",
  },
};

let labelStorageBlocked = false;
function labelStorageWarning() {
  labelStorageBlocked = true;
  const notice=document.getElementById('label-storage-warning');
  notice.hidden=false;
  notice.textContent='本機儲存不可用或已損壞；請下載標註備份，避免關閉後遺失。 / Storage unavailable or corrupt; download labels before closing.';
}
function labelRead(key) {try{return localStorage.getItem(key);}catch{labelStorageWarning();return null;}}
function labelWrite(key,value) {if(labelStorageBlocked)return;try{localStorage.setItem(key,value);}catch{labelStorageWarning();}}
const state = {
  lang: labelRead("dw-lang") === "en" ? "en" : "zh",
  sample: null,
  answers: {},
};
const t = () => I18N[state.lang];

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

const storeKey = () => STORE_PREFIX + (state.sample?.sample_id || state.sample?.period || "unknown");

function loadAnswers() {
  try {
    state.answers = JSON.parse(labelRead(storeKey()) || "{}");
    if(!state.answers || typeof state.answers !== 'object' || Array.isArray(state.answers) || Object.values(state.answers).some(a=>!a||typeof a!=='object'||Array.isArray(a))) throw new Error('Invalid answers');
  } catch (e) { state.answers = {}; labelStorageWarning(); }
}
function saveAnswers() {
  try { labelWrite(storeKey(), JSON.stringify(state.answers)); } catch (e) { /* quota */ }
}

const FIELDS = [
  { key: "should_show", question: "qShow", predicted: "show" },
  { key: "should_pin", question: "qPin", predicted: "pin" },
  { key: "should_taiwan_alert", question: "qAlert", predicted: "taiwan_alert" },
];

function answered(key) {
  const a = state.answers[key] || {};
  return FIELDS.every(f => typeof a[f.key] === "boolean");
}

function renderStatic() {
  const L = t();
  document.documentElement.lang = state.lang === "zh" ? "zh-Hant" : "en";
  document.title = `DARK//WATCH — ${L.title}`;
  $("label-title").textContent = L.title;
  const sample = state.sample;
  const snapshot = sample?.feed_fetched_at;
  const caption = state.lang === "zh" ? "抽樣依據的抓取時間" : "Sample feed fetched";
  $("label-intro").textContent = L.intro + (snapshot ? ` · ${sample.period} · ${caption} ${snapshot}` : "");
  $("back-link").textContent = L.back;
  $("download-json").textContent = L.download;
  $("copy-json").textContent = L.copy;
  $("reset-labels").textContent = L.reset;
  $("submit-hint").textContent = L.hint;
  $("foot-note").textContent = L.foot;
  $("label-zh").setAttribute("aria-pressed", String(state.lang === "zh"));
  $("label-en").setAttribute("aria-pressed", String(state.lang === "en"));
  renderTheme();     // its label is translated, so it changes with the language
}

function renderProgress() {
  const L = t();
  const items = state.sample?.items || [];
  const done = items.filter(i => answered(i.post_key)).length;
  $("progress-text").textContent = L.progress(done, items.length);
  $("progress-fill").style.width = items.length ? `${(done / items.length) * 100}%` : "0%";
}

function renderItems() {
  const L = t();
  const items = state.sample?.items || [];
  $("label-list").innerHTML = items.map((item, index) => {
    const answer = state.answers[item.post_key] || {};
    const pred = item.prediction || {};
    const questions = FIELDS.map(field => {
      const value = answer[field.key];
      const predicted = Boolean(pred[field.predicted]);
      const mark = typeof value === "boolean"
        ? `<span class="label-verdict ${value === predicted ? "ok" : "bad"}">${escapeHtml(value === predicted ? L.agree : L.disagree)}</span>`
        : "";
      /* Two buttons named "Yes" and "No", three times a card, thirty cards:
         without the group label they are 180 identical buttons in a row and
         the question they answer is a sibling <span> that nothing points at. */
      const groupId = `q-${field.key}-${index}`;
      return `<div class="label-q">
        <span class="label-q-text" id="${groupId}" title="${escapeHtml(state.sample?.label_instructions?.[field.key] || "")}">${escapeHtml(L[field.question])}</span>
        <span class="label-choice" role="group" aria-labelledby="${groupId}">
          <button type="button" class="label-btn${value === true ? " on-yes" : ""}" aria-pressed="${value === true}" data-key="${escapeHtml(item.post_key)}" data-field="${field.key}" data-value="1">${escapeHtml(L.yes)}</button>
          <button type="button" class="label-btn${value === false ? " on-no" : ""}" aria-pressed="${value === false}" data-key="${escapeHtml(item.post_key)}" data-field="${field.key}" data-value="0">${escapeHtml(L.no)}</button>
        </span>
        <span class="label-pred">${answered(item.post_key)
          ? `${escapeHtml(L.predicted)}: <b>${escapeHtml(predicted ? L.yes : L.no)}</b> ${mark}`
          : `<i>${escapeHtml(L.hidden)}</i>`}</span>
      </div>`;
    }).join("");
    /* Withheld until the post is answered. The labeller here is usually also
       the person who wrote the rules, and this line used to print the tier, the
       score and "Rules said: Yes" directly beside the buttons -- which collects
       agreement, not judgement. The date is what the blind CLI worksheet shows. */
    const tier = L.tiers[pred.tier] || pred.tier || "—";
    const stratum = L.strata[item.stratum] || item.stratum || "—";
    const meta = answered(item.post_key)
      ? `${escapeHtml(L.stratum)}: ${escapeHtml(stratum)} · ${escapeHtml(tier)} · score ${escapeHtml(String(pred.score ?? "—"))}`
      : escapeHtml(String(item.created_at || "").slice(0, 10));
    return `<article class="label-card${answered(item.post_key) ? " done" : ""}" aria-label="${escapeHtml(L.cardLabel(index + 1, item.handle || "?"))}">
      <div class="label-head">
        <span class="label-index">#${index + 1}</span>
        <span class="label-handle">@${escapeHtml(item.handle)}</span>
        <span class="label-meta">${meta}</span>
      </div>
      <p class="label-text">${escapeHtml(item.text || "")}</p>
      ${questions}
      <input class="label-notes" type="text" maxlength="200" placeholder="${escapeHtml(L.notes)}"
             aria-label="${escapeHtml(L.notesLabel(index + 1))}"
             data-notes="${escapeHtml(item.post_key)}" value="${escapeHtml(answer.notes || "")}">
    </article>`;
  }).join("");
}

function renderAll() {
  renderStatic();
  renderProgress();
  renderItems();
}

function exportSample() {
  const out = JSON.parse(JSON.stringify(state.sample));
  out.items.forEach(item => {
    const answer = state.answers[item.post_key] || {};
    item.human = {
      should_show: typeof answer.should_show === "boolean" ? answer.should_show : null,
      should_pin: typeof answer.should_pin === "boolean" ? answer.should_pin : null,
      should_taiwan_alert: typeof answer.should_taiwan_alert === "boolean" ? answer.should_taiwan_alert : null,
      notes: answer.notes || "",
    };
  });
  return JSON.stringify(out, null, 2) + "\n";
}

document.addEventListener("click", ev => {
  const btn = ev.target.closest(".label-btn");
  if (btn) {
    const { key, field, value } = btn.dataset;
    const answer = state.answers[key] || (state.answers[key] = {});
    const next = value === "1";
    /* null, not delete: "cleared" has to survive a reload, or the seeding
       below refills it from the committed label and the click is lost */
    answer[field] = answer[field] === next ? null : next;
    saveAnswers();
    renderProgress();
    renderItems();
    const restored=Array.from(document.querySelectorAll('.label-btn')).find(el=>el.dataset.key===key&&el.dataset.field===field&&el.dataset.value===value);
    restored?.focus();
    return;
  }
  if (ev.target.id === "download-json") {
    const blob = new Blob([exportSample()], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "evaluation-sample.json";
    link.click();
    URL.revokeObjectURL(link.href);
    return;
  }
  if (ev.target.id === "copy-json") {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(exportSample()).then(() => {
        const button = $("copy-json");
        button.textContent = t().copied;
        setTimeout(() => { button.textContent = t().copy; }, 1200);
      }).catch(() => {});
    }
    return;
  }
  if (ev.target.id === "reset-labels") {
    if (window.confirm(t().resetConfirm)) {
      state.answers = {};
      labelStorageBlocked = false;
      saveAnswers();
      renderProgress();
      renderItems();
    }
    return;
  }
  if (ev.target.id === "label-zh" || ev.target.id === "label-en") {
    state.lang = ev.target.id === "label-en" ? "en" : "zh";
    labelWrite("dw-lang", state.lang);
    renderAll();
  }
});

document.addEventListener("input", ev => {
  const key = ev.target.dataset?.notes;
  if (!key) return;
  const answer = state.answers[key] || (state.answers[key] = {});
  answer.notes = ev.target.value;
  saveAnswers();
});

/* "◐" is not a name. The same control on index.html says "深色模式 / Dark
   mode" and reports aria-pressed; here it was an unlabelled button whose
   state existed only as the colour of the page. */
function renderTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  const btn = $("label-theme");
  btn.textContent = "◐";
  btn.setAttribute("aria-label", t().themeLabel);
  btn.setAttribute("aria-pressed", String(dark));
}
$("label-theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme === "dark";
  document.documentElement.dataset.theme = dark ? "light" : "dark";
  labelWrite("dw-theme", dark ? "light" : "dark");
  renderTheme();
});
if (labelRead("dw-theme") === "dark") document.documentElement.dataset.theme = "dark";
renderTheme();

$("label-retry").addEventListener("click",()=>location.reload());
fetch("data/evaluation-sample.json", { cache: "no-store" })
  .then(r => (r.ok ? r.json() : Promise.reject(new Error("no sample"))))
  .then(sample => {
    $("label-loading").hidden = true;
    state.sample = sample;
    loadAnswers();
    // seed from any labels already committed to the repository
    (sample.items || []).forEach(item => {
      const human = item.human || {};
      const local = state.answers[item.post_key] || (state.answers[item.post_key] = {});
      FIELDS.forEach(f => {
        if (!(f.key in local) && typeof human[f.key] === "boolean") local[f.key] = human[f.key];
      });
      if (!local.notes && human.notes) local.notes = human.notes;
    });
    renderAll();
  })
  .catch(() => {
    $("label-loading").hidden = true;
    $("label-retry").hidden = false;
    renderStatic();
    $("label-status").hidden = true;
    $("label-empty").hidden = false;
    $("label-empty").textContent = t().empty;
  });
