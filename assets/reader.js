'use strict';
const READER_STORAGE = 'darkwatch-reader-v1';
const PUBLIC_FILTERS = ['q','scope','priority','evidence','from','to'];
const READER_DAY = new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit'});
const WORK_STATES = ['unread','read','verify','tracking','closed'];
function readerDefaults() { return {q:'',scope:'today',priority:'',evidence:'',from:'',to:'',work:'',star:false}; }
function readerDate(value) { return value ? READER_DAY.format(new Date(value)) : ''; }
function readerFilters(hash) {
  const params=new URLSearchParams(hash.replace(/^#/,'')), f=readerDefaults();
  for (const k of PUBLIC_FILTERS) if(params.has(k)) f[k]=params.get(k).slice(0,200);
  if(!['today','all','updates'].includes(f.scope)) f.scope='today';
  if(!['','immediate','today_verify','track','reference'].includes(f.priority))f.priority='';
  if(!['','needs_verification','unverified_claim','disputed','historical','withdrawn','confirmed','corroborated'].includes(f.evidence))f.evidence='';
  for(const k of ['from','to']) {
    const time=Date.parse(f[k]+'T00:00:00Z');
    if(!/^\d{4}-\d{2}-\d{2}$/.test(f[k])||!Number.isFinite(time)||new Date(time).toISOString().slice(0,10)!==f[k])f[k]='';
  }
  return f;
}
function readerRecord(row, local) {
  const direct=local.records[row.event_id];
  if(direct) return direct;
  // A merged event can inherit a star, but never inherit a closed/read decision.
  return {state:'unread',star:(row.supersedes||[]).some(id=>local.records[id]?.star),version:0};
}
function readerSelect(rows, f, local, now=new Date()) {
  const today=readerDate(now), q=f.q.toLocaleLowerCase();
  const ranks=['immediate','today_verify','track','reference'];
  return rows.filter(r=>{
    const saved=readerRecord(r,local), fresh=saved.version!==r.version;
    const date=readerDate(r.updated_at), work=fresh?'unread':saved.state;
    return (f.scope==='all'||(f.scope==='today'?date===today:fresh && !!saved.version)) &&
      (!f.priority||r.priority===f.priority) && (!f.evidence||r.evidence_status===f.evidence) &&
      (!f.from||date>=f.from) && (!f.to||date<=f.to) && (!f.work||work===f.work) &&
      (!f.star||saved.star) && [r.title,r.title_zh,r.event_id,...r.cves,...r.entities,...r.sources].join(' ').toLocaleLowerCase().includes(q);
  }).sort((a,b)=>ranks.indexOf(a.priority)-ranks.indexOf(b.priority)||String(b.updated_at).localeCompare(String(a.updated_at))||a.event_id.localeCompare(b.event_id));
}
function readerEmptyLocal() { return {schema_version:1,records:{},watches:[]}; }
function readerValidateLocal(value) {
  if(!value||value.schema_version!==1||!value.records||typeof value.records!=='object'||Array.isArray(value.records)||!Array.isArray(value.watches)||value.watches.length>50||Object.keys(value.records).length>10000) throw new Error('Invalid local state');
  const clean=readerEmptyLocal();
  for(const [id,r] of Object.entries(value.records)) {
    if(!/^evt-[a-f0-9]{24}$/.test(id)||!r||!WORK_STATES.includes(r.state)||typeof r.star!=='boolean'||!Number.isInteger(r.version)||r.version<0) throw new Error('Invalid event state');
    clean.records[id]={state:r.state,star:r.star,version:r.version};
  }
  for(const w of value.watches) {
    if(!w||typeof w.name!=='string'||!w.name.trim()||w.name.length>80||!w.filters||typeof w.filters!=='object') throw new Error('Invalid saved search');
    const f=readerDefaults();
    for(const k of PUBLIC_FILTERS) if(w.filters[k]!==undefined) {
      if(typeof w.filters[k]!=='string'||w.filters[k].length>200) throw new Error('Invalid saved filter');
      f[k]=w.filters[k];
    }
    clean.watches.push({name:w.name,filters:readerFilters(readerPublicHash(f,'zh'))});
  }
  return clean;
}
function readerLoad(storage) {
  try { const raw=storage.getItem(READER_STORAGE);return {value:raw?readerValidateLocal(JSON.parse(raw)):readerEmptyLocal(),error:null}; }
  catch(error) { return {value:readerEmptyLocal(),error}; }
}
function readerSave(storage,value) {
  try {storage.setItem(READER_STORAGE,JSON.stringify(readerValidateLocal(value)));return true;} catch {return false;}
}
function readerCsv(rows,snapshot,metadata={}) {
  // Same rule as csvCell in app.js: = + - @, their full-width forms, a leading tab or CR, with or without white space first.
  const cell=v=>typeof v==='number'&&Number.isFinite(v)?'"'+v+'"':'"'+String(v??'').replace(/^(?:[\s\uFEFF]*[=+\-@\uFF1D\uFF0B\uFF0D\uFF20]|[\t\r\n])/,m=>"'"+m).replaceAll('"','""')+'"';
  return '\uFEFF'+[['snapshot','event_id','version','title','priority','evidence_status','updated_at','source_item_ids','schema_version','reader_version','parser_version','rules_version','assessment_version'],...rows.map(r=>[snapshot,r.event_id,r.version,r.title,r.priority,r.evidence_status,r.updated_at,r.source_item_ids.join(' | '),metadata.schema_version||1,metadata.reader_version,metadata.parser_version,metadata.rules_version,metadata.assessment_version])].map(r=>r.map(cell).join(',')).join('\r\n');
}
function readerRss(rows,snapshot,base,metadata={}) {
  const xml=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
  return '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>DARKWATCH filtered events</title><link>'+xml(base)+'</link><description>Snapshot '+xml(snapshot)+'</description><generator>'+xml('reader/'+(metadata.reader_version||'1')+' parser/'+(metadata.parser_version||'unknown')+' rules/'+(metadata.rules_version||'unknown')+' assessment/'+(metadata.assessment_version||'unknown'))+'</generator>'+[...rows].sort((a,b)=>String(b.updated_at).localeCompare(String(a.updated_at))).map(r=>`<item><title>${xml(r.title)}</title><link>${xml(base+'#event='+r.event_id)}</link><guid isPermaLink="false">${r.event_id}:v${r.version}</guid><description>${xml(r.evidence_status+'; '+r.priority+'; snapshot '+snapshot+(r.sources.includes('ransomlook')?'; RansomLook / CC BY 4.0':''))}</description>${r.updated_at?'<pubDate>'+new Date(r.updated_at).toUTCString()+'</pubDate>':''}</item>`).join('')+'</channel></rss>';
}
function readerPublicHash(filters,lang) {
  const p=new URLSearchParams();
  for(const key of PUBLIC_FILTERS) if(filters[key]) p.set(key,filters[key]);
  p.set('lang',lang);
  return '#'+p.toString();
}
async function readerFetch(url,expectedHash) {
  const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),15000);
  try {
    const response=await fetch(url,{cache:'no-store',signal:controller.signal});
    if(!response.ok) throw new Error('HTTP '+response.status);
    const bytes=await response.arrayBuffer();
    if(bytes.byteLength>8*1024*1024) throw new Error('Data exceeds size limit');
    if(expectedHash) {
      const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
      if(hash!==expectedHash) throw new Error('Snapshot mismatch');
    }
    return JSON.parse(new TextDecoder().decode(bytes));
  } finally {clearTimeout(timer);}
}
function readerValidateIndex(data) {
  if(data?.schema_version!==1||!/^([a-f0-9]{24})$/.test(data.snapshot)||!Array.isArray(data.rows)||!data.files||!Array.isArray(data.retired_ids)||!data.aliases) throw new Error('Invalid reader index');
  const seen=new Set();
  for(const r of data.rows) {
    if(!/^evt-[a-f0-9]{24}$/.test(r.event_id)||seen.has(r.event_id)||!Number.isInteger(r.version)||r.version<1||typeof r.title!=='string'||!/^detail-[a-f0-9]{24}\.json$/.test(r.detail)||!/^[a-f0-9]{64}$/.test(data.files[r.detail])||!['immediate','today_verify','track','reference'].includes(r.priority)||![r.cves,r.entities,r.sources,r.source_item_ids].every(a=>Array.isArray(a)&&a.every(x=>typeof x==='string'))||r.updated_at&&!Number.isFinite(Date.parse(r.updated_at))) throw new Error('Invalid event index record');
    seen.add(r.event_id);
  }
  return data;
}
async function startReader() {
  const $=id=>document.getElementById(id), t=eventText;
  let data=null, local, filters=readerFilters(location.hash), limit=25, selected=null, sequence=0, indexGeneration=0, storage=null, storageBad=false, cache=new Map();
  readerLang=new URLSearchParams(location.hash.slice(1)).get('lang')==='en'?'en':'zh';
  try {storage=window.localStorage;} catch {storageBad=true;}
  const loaded=readerLoad(storage);local=loaded.value;storageBad=storageBad||!!loaded.error;
  function storageNotice() {$('storage-status').textContent=storageBad?t('儲存不可用、已損壞或空間不足：本次變更僅留在記憶體。請匯出備份；修復後按「重試儲存」，或先檢查備份再重設。','Storage blocked, corrupt or full: changes are session-only. Export a backup, then retry storage or inspect your backup before resetting.'):t('個人狀態與保存搜尋僅存在此瀏覽器，不會上傳或跨裝置同步。','States and saved searches stay in this browser; no upload or device sync.');}
  function persist() {if(!storageBad) storageBad=!readerSave(storage,local);storageNotice();}
  function translate() {
    document.documentElement.lang=readerLang==='zh'?'zh-Hant':'en';
    document.querySelectorAll('[data-zh]').forEach(el=>{el.textContent=t(el.dataset.zh,el.dataset.en);});
    $('reader-lang').textContent=readerLang==='zh'?'English':'中文';
    storageNotice();watches();
  }
  function inputs() {
    for(const k of ['q','scope','priority','evidence','from','to','work']) $('filter-'+k).value=filters[k];
    $('filter-star').checked=filters.star;
  }
  function readInputs() {for(const k of ['q','scope','priority','evidence','from','to','work']) filters[k]=$('filter-'+k).value;filters.star=$('filter-star').checked;limit=25;render();}
  function rows() {return data?readerSelect(data.rows,filters,local):[];}
  function render() {
    if(!data)return;
    const age=Date.now()-Date.parse(data.fetched_at);
    const stale=!Number.isFinite(age)||age>26*3600000||age< -300000||['degraded','down'].includes(data.source_health);
    $('reader-freshness').hidden=!stale;
    $('reader-freshness').textContent=t('來源資料過期、時間未知或收集不完整；請查閱來源健康，今日空白不代表沒有風險。','Source data is stale, incomplete or has an unknown timestamp. Check source health; an empty today view does not establish absence of risk.');
    const result=rows();
    const updates=result.filter(r=>{const saved=readerRecord(r,local);return saved.version&&saved.version!==r.version;}).length;
    $('event-status').textContent=`${data.rows.length} ${t('事件','events')} · ${data.candidate_total} ${t('候選關聯（不自動合併）','candidate links (manual merge only)')} · ${t('版本','Snapshot')} ${data.snapshot} · ${t('來源抓取','Source fetch')} ${data.fetched_at||'unknown'}`;
    $('event-count').textContent=filters.from&&filters.to&&filters.from>filters.to?t('日期區間無效：開始日期晚於結束日期。','Invalid date range: start is after end.'):`${result.length} ${t('個符合條件','matching events')} · ${t('顯示','showing')} ${Math.min(limit,result.length)} · ${result.reduce((n,r)=>n+r.source_item_ids.length,0)} ${t('筆來源觀測','source observations')} · ${updates} ${t('筆已處理事件更新','reviewed-event updates')}`;
    $('event-list').innerHTML=result.slice(0,limit).map(r=>{const saved=readerRecord(r,local);return `<article class="event-row"><a href="#event=${r.event_id}" data-event="${r.event_id}"><strong>${eventLabel(r.priority)}</strong> · ${eventLabel(r.evidence_status)}<br>${eventEscape(readerLang==='zh'&&r.title_zh?r.title_zh:r.title)}</a><small>${eventEscape(r.updated_at)} · v${r.version} · ${saved.version!==r.version?t('未讀／新版本','Unread / new version'):eventEscape(workLabel(saved.state))}${saved.star?' · ★':''}</small><button type="button" data-star="${r.event_id}" aria-pressed="${!!saved.star}">${saved.star?t('取消收藏','Unstar'):t('收藏','Star')}</button></article>`;}).join('')||`<p>${t('沒有符合的事件。可切換全部日期或清除篩選；今日沒有結果不代表沒有風險。','No matching events. Try all dates or clear filters; an empty today view does not establish absence of risk.')}</p>`;
    $('event-more').hidden=result.length<=limit;
  }
  function workLabel(s) {return t({unread:'未讀',read:'已讀',verify:'待查證',tracking:'追蹤',closed:'結案'}[s],{unread:'Unread',read:'Read',verify:'Verify',tracking:'Tracking',closed:'Closed'}[s]);}
  function controls(row) {
    const saved=readerRecord(row,local);
    return `<div class="reader-actions"><label>${t('處理狀態（此瀏覽器）','Work state (this browser)')} <select id="detail-state">${WORK_STATES.map(s=>`<option value="${s}" ${s===(saved.version===row.version?saved.state:'unread')?'selected':''}>${eventEscape(workLabel(s))}</option>`).join('')}</select></label><button type="button" id="detail-star" aria-pressed="${!!saved.star}">${saved.star?t('取消收藏','Unstar'):t('收藏','Star')}</button><button type="button" id="detail-link">${t('複製事件連結','Copy event link')}</button></div>${saved.version&&saved.version!==row.version?`<p>${t('事件已有新版本；先前處理狀態保留於備份，但不自動套用至新證據。','This event has a new version. Earlier work state remains in backup and is not applied to new evidence.')}</p>`:''}`;
  }
  function update(row,delta) {local.records[row.event_id]={state:'unread',star:false,...readerRecord(row,local),...delta};persist();render();}
  async function detail(focus=false) {
    const turn=++sequence, p=new URLSearchParams(location.hash.slice(1));
    if(!data)return;
    const id=p.get('event'), resolved=data.aliases[id]||id;
    const row=data.rows.find(r=>r.event_id===resolved||r.source_item_ids.includes(p.get('item')));
    selected=row||null;
    if(!row) { $('event-detail').innerHTML=`<h2>${t('事件詳情','Event detail')}</h2><p>${id&&data.retired_ids.includes(id)?t('此事件已移出資料保留窗口；連結仍可辨識，不代表事故已結案或撤回。','This event is outside the retention window. Its identity is retained; this does not mean resolved or withdrawn.'):t('選擇事件以檢視證據；未知連結不會顯示替代事件。','Select an event. Unknown links never show a substitute event.')}</p>`;return;}
    $('event-detail').innerHTML=`<p role="status">${t('載入事件詳情…','Loading event detail…')}</p>`;
    try {
      let payload=cache.get(row.detail);
      if(!payload) {payload=await readerFetch('data/reader/'+row.detail,data.files[row.detail]);if(payload.snapshot!==data.snapshot||!Array.isArray(payload.events)||!Array.isArray(payload.posts)||!Array.isArray(payload.candidates))throw new Error('Snapshot mismatch');if(cache.size>=4)cache.delete(cache.keys().next().value);cache.set(row.detail,payload);}
      if(turn!==sequence)return;
      const event=payload.events.find(e=>e.event_id===row.event_id);
      if(!event||event.version!==row.version)throw new Error('Event mismatch');
      $('event-detail').innerHTML=controls(row)+renderEventDetail(event,new Map(payload.posts.map(p=>[p.source_item.source_item_id,p])),payload.candidates);
      $('detail-state').addEventListener('change',()=>{update(row,{state:$('detail-state').value,version:row.version});});
      $('detail-star').addEventListener('click',()=>{const value=!readerRecord(row,local).star;update(row,{star:value});$('detail-star').setAttribute('aria-pressed',String(value));$('detail-star').textContent=value?t('取消收藏','Unstar'):t('收藏','Star');});
      $('detail-link').addEventListener('click',()=>share(location.origin+location.pathname+'#event='+row.event_id));
      if(focus)$('event-detail').focus();
    } catch(error) {if(turn!==sequence)return;$('event-detail').innerHTML=`<p role="alert">${t('詳情載入失敗或版本不一致。請重試；若持續失敗，重新載入索引。','Detail failed or snapshot changed. Retry; reload the index if this persists.')}</p><button type="button" id="detail-retry">${t('重試詳情','Retry detail')}</button>`;$('detail-retry').onclick=()=>detail(true);}
  }
  function watches() {
    $('watch-list').innerHTML=`<option value="">${t('選擇保存搜尋','Choose saved search')}</option>`+local.watches.map((w,i)=>`<option value="${i}">${eventEscape(w.name)}</option>`).join('');
  }
  function download(name,text,type) {const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function share(url) {$('share-url').hidden=false;$('share-url').value=url;try {await navigator.clipboard.writeText(url);$('action-status').textContent=t('連結已複製。','Link copied.');}catch{$('share-url').focus();$('share-url').select();$('action-status').textContent=t('請手動複製連結。','Copy the selected link manually.');}}
  async function load() {
    const generation=++indexGeneration; ++sequence;data=null;cache.clear();$('event-list').replaceChildren();$('event-detail').replaceChildren();$('event-status').textContent=t('載入資料…','Loading data…');$('reader-retry').hidden=true;
    try {const next=readerValidateIndex(await readerFetch('data/reader/index.json'));if(generation!==indexGeneration)return;data=next;render();await detail();}
    catch(error) {if(generation!==indexGeneration)return;$('event-status').textContent=t('資料載入失敗或格式錯誤；請檢查連線後重試。不使用示範資料替代。','Data unavailable or invalid. Check your connection and retry. No sample data is substituted.');$('reader-retry').hidden=false;}
  }
  $('event-filters').addEventListener('submit',e=>e.preventDefault());
  $('event-filters').addEventListener('input',readInputs);
  $('clear-filters').onclick=()=>{filters={...readerDefaults(),scope:'all'};inputs();limit=25;render();};
  $('event-more').onclick=()=>{const start=limit;limit+=25;render();const links=$('event-list').querySelectorAll('[data-event]');if(links[start])links[start].focus();};
  $('event-list').addEventListener('click',e=>{const star=e.target.closest('[data-star]');if(star){const row=data.rows.find(r=>r.event_id===star.dataset.star);update(row,{star:!readerRecord(row,local).star});const next=$('event-list').querySelector(`[data-star="${row.event_id}"]`);(next||$('filter-star')).focus();if(selected?.event_id===row.event_id)detail();}});
  $('reader-lang').onclick=()=>{readerLang=readerLang==='zh'?'en':'zh';translate();render();detail();};
  $('share-filters').onclick=()=>share(location.origin+location.pathname+readerPublicHash(filters,readerLang));
  $('export-csv').onclick=()=>{if(data)download('events-'+data.snapshot+'.csv',readerCsv(rows(),data.snapshot,data),'text/csv;charset=utf-8');};
  $('export-rss').onclick=()=>{if(data)download('events-'+data.snapshot+'.xml',readerRss(rows(),data.snapshot,location.origin+location.pathname,data),'application/rss+xml');};
  $('save-watch').onclick=()=>{const name=$('watch-name').value.trim();if(!name||name.length>80||local.watches.length>=50){$('action-status').textContent=t('請輸入名稱；最多保存 50 個搜尋。','Enter a name; maximum 50 searches.');return;}local.watches.push({name,filters:{...filters,work:'',star:false}});persist();watches();$('action-status').textContent=t('搜尋已保存；不會發送通知。','Search saved; no notifications are sent.');};
  $('apply-watch').onclick=()=>{const w=local.watches[$('watch-list').value];if(w){filters={...readerDefaults(),...w.filters};inputs();limit=25;render();}};
  $('delete-watch').onclick=()=>{const i=$('watch-list').value;if(i!==''){local.watches.splice(Number(i),1);persist();watches();}};
  $('export-local').onclick=()=>download('darkwatch-private-reader-backup.json',JSON.stringify(local,null,2),'application/json');
  $('import-local').addEventListener('change',async()=>{try{const file=$('import-local').files[0];if(!file)return;if(file.size>2*1024*1024)throw new Error('Too large');const restored=readerValidateLocal(JSON.parse(await file.text()));local=restored;persist();watches();render();detail();$('action-status').textContent=t('已還原備份。','Backup restored.');}catch{$('action-status').textContent=t('備份格式錯誤或超過 2 MB；原狀態未更動。','Backup invalid or over 2 MB; prior state unchanged.');}finally{$('import-local').value='';}});
  $('retry-storage').onclick=()=>{try{storage=window.localStorage;const raw=storage.getItem(READER_STORAGE);if(raw)readerValidateLocal(JSON.parse(raw));storageBad=!readerSave(storage,local);}catch{storageBad=true;}storageNotice();};
  $('reset-local').onclick=()=>{if(!window.confirm(t('清除此瀏覽器的收藏、處理狀態與保存搜尋？請先匯出備份。','Clear this browser’s stars, states and saved searches? Export a backup first.')))return;local=readerEmptyLocal();try{storage=window.localStorage;storage.removeItem(READER_STORAGE);storageBad=!readerSave(storage,local);}catch{storageBad=true;}storageNotice();watches();render();detail();};
  $('reader-retry').onclick=load;
  $('reload-index').onclick=load;
  window.addEventListener('hashchange',()=>{if(location.hash==='#event-list')return;const p=new URLSearchParams(location.hash.slice(1));if(p.has('lang')){readerLang=p.get('lang')==='en'?'en':'zh';translate();}if(PUBLIC_FILTERS.some(k=>p.has(k))){filters=readerFilters(location.hash);inputs();render();}detail(true);});
  window.addEventListener('storage',e=>{if(e.key!==READER_STORAGE)return;const fresh=readerLoad(storage);if(!fresh.error){local=fresh.value;watches();render();detail();}else{storageBad=true;storageNotice();}});
  translate();inputs();await load();
}
if(typeof document!=='undefined') startReader();
