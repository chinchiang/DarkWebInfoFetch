'use strict';
const eventLabels = {immediate:'立即處理',today_verify:'今日查證',track:'持續追蹤',reference:'參考',unknown:'未知',asset_check:'先比對資產',needs_verification:'待查證',unverified_claim:'未證實聲稱',disputed:'有爭議／否認',historical:'歷史資料',confirmed:'人工確認（限指定聲明）',corroborated:'人工交叉佐證（限指定聲明）',withdrawn:'已撤回',claimed_victim:'被聲稱受害者',reported_actor:'被報導攻擊者',affected_product:'受影響產品',publisher_context:'發布者背景',mention_only:'僅提及'};
function eventEscape(value) { return String(value ?? '未知').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function eventLabel(value) { return eventEscape(eventLabels[value] || value); }
function eventUrl(value) { try { const u = new URL(value); return ['https:', 'http:'].includes(u.protocol) && !u.username && !u.password ? eventEscape(u.href) : '#'; } catch { return '#'; } }
function renderEventDetail(event, posts, pairs) {
  const a = event.assessment;
  const related = pairs.filter(p => p.source_item_ids.some(id => event.source_item_ids.includes(id)));
  const facts = [['相關性',eventLabel(a.relevance.level)],['證據狀態',eventLabel(a.evidence_status)],['影響',eventLabel(a.impact.level)],['急迫性',eventLabel(a.urgency.level)],['分流優先序',eventLabel(a.priority)]];
  return `<h2>${eventEscape(event.title)}</h2><p>${eventEscape(event.event_id)} · v${event.version} · 判定 ${eventEscape(a.assessment_version)}</p><dl class="event-dimensions">${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>
  <p>${event.observation_count} 筆觀測 · ${event.source_count} 個來源 · ${a.independent_confirmation_count} 組人工確認獨立證據。${a.human_override ? '含人工覆寫' : '規則判定，尚未人工覆寫'}。</p>
  <p>事故發生時間：未知；以下時間為發布或首次觀測時間。</p>
  ${a.confirmation_scope ? `<p>確認範圍：${eventEscape(a.confirmation_scope.excerpt)}（${eventEscape(a.confirmation_scope.source_item_id)}）</p>` : ''}
  ${(a.impact.reported_signals || []).map(s=>`<p>原文訊號（未確認）：${eventEscape(s.excerpt)} · ${eventEscape(s.source_item_id)}</p>`).join('')}
  <h3>判定理由</h3><ul>${a.reason_codes.map(r=>`<li><code>${eventEscape(r)}</code></li>`).join('')}</ul>
  <p>CVE：${eventEscape(event.cves.join(', ') || '未辨識')}。KEV 僅代表已知遭利用，仍需資產適用性確認。</p>
  <h3>實體與國家角色</h3><ul>${event.entities.map(e=>`<li>${eventLabel(e.role)}：${eventEscape(e.name)} · ${eventEscape(e.source_item_id)}<blockquote>${eventEscape(e.excerpt)}</blockquote></li>`).join('') || '<li>未可靠辨識實體；不推測受害組織。</li>'}${event.country_roles.map(c=>`<li>${eventEscape(c.country)}：${eventLabel(c.role)} · ${eventEscape(c.source_item_id)}</li>`).join('')}</ul>
  <h3>來源時間線與原文</h3>${event.timeline.map(t=>{ const p=posts.get(t.source_item_id); return `<article class="event-source"><p>發布 ${eventEscape(t.published_at)} · 首次觀測 ${eventEscape(t.observed_at)}</p><p>${eventEscape(t.source_item_id)} · ${eventLabel(t.status)}</p><a href="${eventUrl(p?.url)}" target="_blank" rel="noopener noreferrer">原始來源</a>${p?.handle?.toLowerCase()==='ransomlook' ? ' · RansomLook / CC BY 4.0' : ''}<pre>${eventEscape(p?.text)}</pre></article>`;}).join('')}
  <h3>候選關聯（未自動合併）</h3><ul>${related.map(p=>`<li>${p.recommendation==='related_only'?'僅 CVE 關聯':'待人工判斷是否同一事件'}：${p.source_item_ids.map(k=>`<a href="#item=${encodeURIComponent(k)}">${eventEscape(k)}</a>`).join(' ↔ ')}<br>${p.reasons.map(r=>eventEscape(r.code)).join(' / ')}</li>`).join('') || '<li>本批次沒有候選關聯；不代表沒有相關事件。</li>'}</ul>
  <h3>版本與決策紀錄</h3><ul>${event.history.map(h=>`<li>v${h.version} · ${eventEscape(h.action)} · ${eventEscape(h.reason_code)} · ${eventEscape(h.at || '資料重建時偵測')}<br>${eventEscape(h.decision_hash || '')}</li>`).join('') || '<li>初始版本；未人工合併或拆分。</li>'}</ul><p>人工決策需使用私有決策檔、版本檢查與證據引用；公開頁面不儲存企業筆記。</p>`;
}
async function startEvents() {
  const status = document.getElementById('event-status');
  try {
    const responses = await Promise.all(['data/events.json','data/feed.json'].map(url=>fetch(url,{cache:'no-store'})));
    if (responses.some(r=>!r.ok)) throw new Error('資料載入失敗');
    const [data,feedBytes] = await Promise.all([responses[0].json(), responses[1].arrayBuffer()]);
    const feedText = new TextDecoder().decode(feedBytes).replace(/\r\n?/g,'\n');
    const actualHash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(feedText))), x=>x.toString(16).padStart(2,'0')).join('');
    if (actualHash!==data.feed_file_hash) throw new Error('事件與來源版本不一致，請重新整理');
    const feed = JSON.parse(feedText);
    // Verify UTF-8 feed content with normalized line endings across Windows/Linux checkouts.
    const posts = new Map(feed.posts.map(p=>[p.source_item.source_item_id,p]));
    if (data.events.flatMap(e=>e.source_item_ids).length!==posts.size || data.events.some(e=>e.source_item_ids.some(k=>!posts.has(k)))) throw new Error('事件與來源版本不一致，請重新整理');
    status.textContent = `${data.events.length} 個事件 · ${data.candidate_total} 組候選關聯 · 人工評測 ${data.evaluation.human_reviewed_pairs} 組 · 自動合併關閉${data.candidates_truncated?' · 候選清單已截斷':''}。產生時間 ${data.generated_at}`;
    const search = document.getElementById('event-search'), priority = document.getElementById('event-priority');
    let limit = 50;
    const sorted = [...data.events].sort((a,b)=>['immediate','today_verify','track','reference'].indexOf(a.assessment.priority)-['immediate','today_verify','track','reference'].indexOf(b.assessment.priority) || String(b.timeline.at(-1)?.published_at).localeCompare(String(a.timeline.at(-1)?.published_at)));
    function list() {
      const q = search.value.trim().toLowerCase();
      const rows = sorted.filter(e=>(!priority.value || e.assessment.priority===priority.value) && [e.title,e.event_id,...e.cves,...e.entities.map(x=>x.name)].join(' ').toLowerCase().includes(q));
      document.getElementById('event-count').textContent = `${rows.length} 個符合條件，顯示 ${Math.min(limit,rows.length)} 個`;
      document.getElementById('event-list').innerHTML = rows.slice(0,limit).map(e=>`<a class="event-row" href="#event=${encodeURIComponent(e.event_id)}"><strong>${eventLabel(e.assessment.priority)}</strong> · ${eventLabel(e.assessment.evidence_status)}<br>${eventEscape(e.title)}<small>${e.observation_count} 筆觀測 · ${eventEscape(e.timeline.at(-1)?.published_at)}</small></a>`).join('') || '<p>沒有符合的事件。</p>';
      document.getElementById('event-more').hidden = rows.length<=limit;
    }
    function detail() {
      const params = new URLSearchParams(location.hash.slice(1));
      const event = data.events.find(e=>e.event_id===params.get('event') || e.supersedes?.includes(params.get('event')) || e.source_item_ids.includes(params.get('item')));
      const panel = document.getElementById('event-detail');
      panel.innerHTML = event ? renderEventDetail(event,posts,data.candidates) : '<h2>選擇事件以檢視證據</h2><p>若連結的事件不在目前保留窗口，請回到事件清單。</p>';
    }
    document.getElementById('event-filters').addEventListener('submit',e=>e.preventDefault());
    for (const control of [search,priority]) control.addEventListener('input',()=>{limit=50;list();});
    document.getElementById('event-more').addEventListener('click',()=>{limit+=50;list();});
    window.addEventListener('hashchange',detail);
    list();detail();
  } catch (error) { status.textContent = `無法顯示事件：${error.message}。請稍後重試；不使用示範事件替代。`; }
}
if (typeof document !== 'undefined') startEvents();
