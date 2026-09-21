/* Local-only review workbench for twcert-review-worksheet.json.
   Serve the repo with `python -m http.server 8765 --bind 127.0.0.1` and open
   http://127.0.0.1:8765/docs/review-2026-09-20/twcert-review.html
   Answers live in localStorage until exported; nothing is sent anywhere. */
"use strict";

const WORKSHEET = "twcert-review-worksheet.json";
const DRAFT_KEY = "darkwatch-twcert-review-draft-v1";
const QUESTIONS = [
  ["cves_correct", "CVE 清單正確"],
  ["versions_correct", "受影響產品／版本正確"],
  ["remediation_correct", "修補方法正確"],
];

let worksheet = null;
let draft = {};

const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = u => /^https:\/\/www\.twcert\.org\.tw\//.test(u) ? u : "#";

function loadDraft() {
  try { draft = JSON.parse(localStorage.getItem(DRAFT_KEY) || "{}") || {}; } catch (e) { draft = {}; }
}
function saveDraft() {
  try { localStorage.setItem(DRAFT_KEY, JSON.stringify(draft)); $("status").textContent = "草稿已存於本機 " + new Date().toLocaleTimeString(); }
  catch (e) { $("status").innerHTML = '<span class="warn">本機儲存失敗（私密視窗或空間不足）；請儘快匯出。</span>'; }
}

function tick(v) { return v === true ? '<span class="y">✔</span>' : v === false ? '<span class="n">✘</span>' : "—"; }

function render() {
  const items = worksheet.items;
  const done = items.filter(it => complete(it.tvn_id)).length;
  $("status").textContent = `已完成 ${done}/${items.length}（目標 ≥ ${worksheet.precheck_summary?.target_human_reviewed ?? 20}）`;
  $("list").innerHTML = items.map(it => {
    const p = it.precheck || {};
    const d = draft[it.tvn_id] || {};
    const existing = it.human_review || {};
    return `<section class="item${complete(it.tvn_id) ? " done" : ""}" data-tvn="${esc(it.tvn_id)}">
      <div class="head">
        <h2>${esc(it.tvn_id)}</h2>
        <a href="${esc(safeUrl(it.source_url))}" target="_blank" rel="noopener noreferrer">開啟官方原頁 ↗</a>
        <span class="pre">預檢 ${esc(p.fetched_at || "")}：CVE ${tick(p.cves_match)} 產品 ${tick(p.products_match)} 修補 ${tick(p.remediation_match)}${p.notes ? " · " + esc(p.notes) : ""}</span>
      </div>
      <div class="grid">
        <div class="field"><b>CVE（抽取）</b><pre>${esc((it.cves || []).join(", ") || "（無）")}</pre></div>
        <div class="field"><b>官方 CVSS（預檢抓取，僅供參考）</b><pre>${esc(p.official_cvss || "（無）")}</pre></div>
        <div class="field"><b>受影響產品／版本（抽取）</b><pre>${esc(it.affected_products || "（無）")}</pre>${it.affected_versions == null ? '<span class="pre">版本＝unknown（官方無版本敘述）</span>' : ""}</div>
        <div class="field"><b>修補方法（抽取）</b><pre>${esc(it.remediation || "（無）")}</pre></div>
      </div>
      <div class="q">${QUESTIONS.map(([key, label]) => `
        <fieldset><legend>${esc(label)}</legend>
          <label><input type="radio" name="${esc(it.tvn_id)}:${key}" value="yes"${(d[key] ?? existing[key]) === true ? " checked" : ""}> 是</label>
          <label><input type="radio" name="${esc(it.tvn_id)}:${key}" value="no"${(d[key] ?? existing[key]) === false ? " checked" : ""}> 否</label>
          <label><input type="radio" name="${esc(it.tvn_id)}:${key}" value="unsure"${(d[key] ?? existing[key]) === "unsure" ? " checked" : ""}> 無法判斷</label>
        </fieldset>`).join("")}
      </div>
      <textarea placeholder="備註（差異在哪、廠商頁怎麼說、需追問什麼）" data-notes="${esc(it.tvn_id)}">${esc(d.notes ?? existing.notes ?? "")}</textarea>
    </section>`;
  }).join("");
}

function complete(tvn) {
  const d = draft[tvn] || {};
  return QUESTIONS.every(([key]) => d[key] === true || d[key] === false || d[key] === "unsure");
}

function onChange(event) {
  const target = event.target;
  const section = target.closest("[data-tvn]");
  if (!section) return;
  const tvn = section.dataset.tvn;
  draft[tvn] = draft[tvn] || {};
  if (target.type === "radio") {
    const key = target.name.split(":")[1];
    draft[tvn][key] = target.value === "yes" ? true : target.value === "no" ? false : "unsure";
  } else if (target.dataset.notes) {
    draft[tvn].notes = target.value;
  }
  saveDraft();
  section.classList.toggle("done", complete(tvn));
  const done = worksheet.items.filter(it => complete(it.tvn_id)).length;
  $("status").textContent = `已完成 ${done}/${worksheet.items.length}`;
}

function exportWorksheet() {
  const reviewer = $("reviewer").value.trim();
  if (!reviewer) { alert("請先填核對人。"); return; }
  const now = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
  const out = JSON.parse(JSON.stringify(worksheet));
  let filled = 0;
  for (const it of out.items) {
    const d = draft[it.tvn_id];
    if (!d || !complete(it.tvn_id)) continue;
    it.human_review = { reviewer, reviewed_at: now, cves_correct: d.cves_correct, versions_correct: d.versions_correct,
                        remediation_correct: d.remediation_correct, notes: d.notes || "" };
    filled++;
  }
  if (out.precheck_summary) out.precheck_summary.human_reviewed = filled;
  const blob = new Blob([JSON.stringify(out, null, 2) + "\n"], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "twcert-review-worksheet.json";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  $("status").textContent = `已匯出 ${filled} 則人工核對結果`;
}

async function main() {
  loadDraft();
  try {
    const resp = await fetch(WORKSHEET, { cache: "no-store" });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    worksheet = await resp.json();
    if (!Array.isArray(worksheet.items)) throw new Error("worksheet has no items");
  } catch (err) {
    $("status").innerHTML = '<span class="warn">無法載入核對表：' + esc(err.message) + '。請用 http.server 從 repo 根目錄開啟。</span>';
    return;
  }
  render();
  $("list").addEventListener("change", onChange);
  $("list").addEventListener("input", onChange);
  $("export").addEventListener("click", exportWorksheet);
  $("clear").addEventListener("click", () => {
    if (!confirm("清除本機草稿？未匯出的答案會消失。")) return;
    draft = {}; try { localStorage.removeItem(DRAFT_KEY); } catch (e) { /* ignore */ }
    render();
  });
}
main();
