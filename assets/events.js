'use strict';
let readerLang = 'zh';
function eventText(zh,en) { return readerLang === 'zh' ? zh : en; }
const eventLabels = {immediate:'立即處理',today_verify:'今日查證',track:'持續追蹤',reference:'參考',unknown:'未知',asset_check:'先比對資產',needs_verification:'待查證',unverified_claim:'未證實聲稱',disputed:'有爭議／否認',historical:'歷史資料',confirmed:'人工確認（限指定聲明）',corroborated:'人工交叉佐證（限指定聲明）',withdrawn:'已撤回',claimed_victim:'被聲稱受害者',reported_actor:'被報導攻擊者',affected_product:'受影響產品',publisher_context:'發布者背景',mention_only:'僅提及'};
function eventEscape(value) { return String(value ?? '未知').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function eventLabel(value) { return eventEscape(readerLang === 'zh' ? (eventLabels[value] || value) : String(value || 'unknown').replaceAll('_',' ')); }
function eventUrl(value) { try { const u = new URL(value); return ['https:', 'http:'].includes(u.protocol) && !u.username && !u.password ? eventEscape(u.href) : '#'; } catch { return '#'; } }
function renderEventDetail(event, posts, pairs) {
  const a=event.assessment, t=eventText;
  const related=pairs.filter(p=>p.source_item_ids.some(id=>event.source_item_ids.includes(id)));
  const facts=[[t('相關性','Relevance'),a.relevance.level],[t('證據狀態','Evidence'),a.evidence_status],[t('影響','Impact'),a.impact.level],[t('急迫性','Urgency'),a.urgency.level],[t('分流優先序','Priority'),a.priority]];
  return `<h2>${eventEscape(event.title)}</h2><p>${eventEscape(event.event_id)} · v${eventEscape(event.version)} · ${eventEscape(a.assessment_version)}</p>
  <dl class="event-dimensions">${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${eventLabel(v)}</dd></div>`).join('')}</dl>
  <p>${eventEscape(event.observation_count)} ${t('筆觀測','observations')} · ${eventEscape(event.source_count)} ${t('個來源','sources')} · ${eventEscape(a.independent_confirmation_count)} ${t('組人工確認獨立證據','human-reviewed independent evidence groups')}.</p>
  <p>${t('事故發生時間：未知；以下為發布／首次觀測時間。','Incident time: unknown; timestamps below indicate publication / first observation.')}</p>
  ${a.confirmation_scope?`<p>${t('確認範圍','Confirmation scope')}: ${eventEscape(a.confirmation_scope.excerpt)}</p>`:''}
  <h3>${t('判定理由','Assessment reasons')}</h3><ul>${a.reason_codes.map(r=>`<li><code>${eventEscape(r)}</code></li>`).join('')}</ul>
  ${(a.impact.reported_signals||[]).map(s=>`<p>${t('原文訊號（未確認）','Reported signal (unconfirmed)')}: ${eventEscape(s.excerpt)} · ${eventEscape(s.source_item_id)}</p>`).join('')}
  <p>CVE: ${eventEscape(event.cves.join(', ')||t('未辨識','Not identified'))}. ${t('KEV 命中仍須確認企業資產適用性。','KEV listing still requires enterprise asset applicability checks.')}</p>
  <h3>${t('實體與國家角色','Entity and country roles')}</h3><ul>${event.entities.map(e=>`<li>${eventLabel(e.role)}: ${eventEscape(e.name)} · ${eventEscape(e.source_item_id)}<blockquote>${eventEscape(e.excerpt)}</blockquote></li>`).join('')||`<li>${t('未可靠辨識實體','No reliably identified entity')}</li>`}${event.country_roles.map(c=>`<li>${eventEscape(c.country)}: ${eventLabel(c.role)} · ${eventEscape(c.source_item_id)}</li>`).join('')}</ul>
  <h3>${t('來源時間線、原文與譯文','Source timeline, original and translation')}</h3>${event.timeline.map(x=>{const p=posts.get(x.source_item_id);return `<article class="event-source"><p>${t('發布','Published')} ${eventEscape(x.published_at)} · ${t('首次觀測','First seen')} ${eventEscape(x.observed_at||t('未知','unknown'))}</p><p>${eventEscape(x.source_item_id)} · ${eventLabel(x.status)}</p><a href="${eventUrl(p?.url)}" target="_blank" rel="noopener noreferrer">${t('原始來源','Original source')}</a>${p?.handle?.toLowerCase()==='ransomlook'?' · RansomLook / CC BY 4.0':''}<div class="parallel-text"><div><h4>${t('原文','Original')}</h4><pre>${eventEscape(p?.text)}</pre></div><div><h4>${t('機器譯文','Machine translation')}</h4><pre>${eventEscape(p?.text_zh||t('沒有譯文','Translation unavailable'))}</pre></div></div></article>`;}).join('')}
  <h3>${t('候選關聯（未自動合併）','Candidate links (not automatically merged)')}</h3><ul>${related.map(p=>`<li>${p.source_item_ids.map(k=>`<a href="#item=${encodeURIComponent(k)}">${eventEscape(k)}</a>`).join(' ↔ ')} · ${eventEscape(p.recommendation)} · ${p.reasons.map(r=>eventEscape(r.code)).join(' / ')}</li>`).join('')||`<li>${t('本批次沒有候選關聯；不代表沒有相關事件。','No candidate links in this batch; this does not establish absence of related events.')}</li>`}</ul>
  <h3>${t('版本紀錄','Version history')}</h3><ul>${event.history.map(h=>`<li>v${eventEscape(h.version)} · ${eventEscape(h.action)} · ${eventEscape(h.reason_code)} · ${eventEscape(h.at||'unknown')}</li>`).join('')||`<li>${t('初始版本','Initial version')}</li>`}</ul>`;
}
