'use strict';
const frame=document.getElementById('subject'), output=document.getElementById('results');
const wait=async predicate=>{const deadline=Date.now()+20000;while(Date.now()<deadline){if(predicate())return;await new Promise(r=>setTimeout(r,50));}throw new Error('Timed out on '+frame.contentWindow.location.pathname+' waiting for '+predicate+' (reader status: '+(el('event-status')?.textContent||'none')+')');};
const assert=(condition,message)=>{if(!condition)throw new Error(message);};
const el=id=>frame.contentDocument.getElementById(id);
const input=(id,value)=>{el(id).value=value;el(id).dispatchEvent(new frame.contentWindow.Event('input',{bubbles:true}));};
let navigation=0;
async function page(path,ready) {const [pathname,hash]=path.split('#');await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(new Error('Frame navigation timeout')),20000);frame.onload=()=>{clearTimeout(timer);resolve();};frame.onerror=reject;frame.src='../'+pathname+'?e2e='+(++navigation)+(hash?'#'+hash:'');});await wait(ready);}
const pass=name=>{output.textContent+='PASS '+name+'\n';};
/* The journeys search for one CVE. It used to be a literal (CVE-2026-93467,
   a TWCERT advisory from 2026-09-18) that would age out of the 120-day window
   and fail every run after 2027-01-16. Pick it from the data instead: a CVE
   carried by exactly one reader event, and present in the post feed. */
let FIXTURE='';
async function pickFixture(){
  const [index,feed]=await Promise.all([fetch('../data/reader/index.json',{cache:'no-store'}).then(r=>r.json()),fetch('../data/feed.json',{cache:'no-store'}).then(r=>r.text())]);
  const rows=index.rows.map(r=>JSON.stringify(r));
  const counts=new Map();
  for(const row of index.rows)for(const cve of row.cves||[])counts.set(cve,(counts.get(cve)||0)+1);
  const pick=[...counts].map(([cve])=>cve).find(cve=>counts.get(cve)===1&&rows.filter(r=>r.includes(cve)).length===1&&feed.includes(cve));
  assert(pick,'No CVE in the data identifies exactly one event');
  return pick;
}
async function checkLayout() {
  const widths = [320, 360, 390, 768, 1280];
  for (const path of ['index.html', 'archive.html', 'metrics.html']) {
    const metrics = path === 'metrics.html';
    await page(path, () => metrics ? !!el('health-list')?.children.length : !!el('account-list')?.children.length);
    for (const lang of ['zh', 'en']) {
      const button = el((metrics ? 'metric-' : 'lang-') + lang);
      button.click();
      await wait(() => button.getAttribute('aria-pressed') === 'true');
      for (const width of widths) {
        frame.style.width = width + 'px';
        const root = frame.contentDocument.documentElement;
        await wait(() => frame.contentWindow.innerWidth === width);
        const label = path + ' ' + lang + ' ' + width;
        assert(root.scrollWidth <= root.clientWidth, label + ' overflow: ' + root.scrollWidth);
        const languages = button.closest('.lang-switch');
        assert(languages.scrollWidth <= languages.clientWidth, label + ' language buttons clipped');
        if (width <= 390) {
          const strip = metrics ? frame.contentDocument.querySelector('.metric-table-wrap') : el('account-list');
          assert(strip.clientWidth > 0 && strip.clientWidth <= width, label + ' missing scroll region');
          strip.scrollLeft = 40;
          assert(strip.scrollWidth <= strip.clientWidth || strip.scrollLeft > 0, label + ' cannot scroll locally');
          strip.scrollLeft = 0;
        }
      }
    }
  }
  output.textContent += 'PASS Layout: 3 pages × 2 languages × 5 widths\n';
}

const finish=(ok)=>{document.title=ok?'E2E PASS':'E2E FAIL';document.body.dataset.result=ok?'pass':'fail';};
document.getElementById('run').onclick=async()=>{
  if(!['localhost','127.0.0.1'].includes(location.hostname)){output.textContent='Localhost only';finish(false);return;}
  const backup=new Map(Object.keys(localStorage).filter(k=>k.startsWith('dw-')||k.startsWith('dw:')||k==='darkwatch-reader-v1').map(k=>[k,localStorage.getItem(k)]));
  document.getElementById('run').disabled=true;output.textContent='';
  try {
    localStorage.removeItem('darkwatch-reader-v1');
    await page('events.html#scope=all',()=>!!frame.contentDocument.querySelector('[data-event]'));
    // Let the application fetch its own index before the harness reads fixtures.
    FIXTURE=await pickFixture();output.textContent+='Fixture '+FIXTURE+'\n';
    const initial=el('event-count').textContent;
    el('reader-lang').click();assert(el('event-count').textContent.match(/^\d+/)[0]===initial.match(/^\d+/)[0],'Language changed membership');
    input('filter-q',FIXTURE);await wait(()=>frame.contentDocument.querySelectorAll('[data-event]').length===1);
    frame.contentDocument.querySelector('[data-event]').click();await wait(()=>!!el('detail-state'));
    assert(el('event-detail').textContent.includes(FIXTURE),'Missing CVE detail');
    assert(el('event-detail').textContent.includes('Original'),'English detail absent');
    el('reader-lang').click();await wait(()=>el('event-detail').textContent.includes('來源時間線'));
    pass('1. Bilingual search and event evidence');

    const id=new URLSearchParams(frame.contentWindow.location.hash.slice(1)).get('event');
    el('detail-state').value='verify';el('detail-state').dispatchEvent(new frame.contentWindow.Event('change',{bubbles:true}));
    el('detail-star').click();
    el('clear-filters').click();el('event-more').click();assert(frame.contentDocument.querySelectorAll('[data-event]').length===50,'Pagination failed');
    await page('events.html#event='+id,()=>!!el('detail-state'));
    assert(el('detail-state').value==='verify','Work state lost on reload');assert(el('detail-star').getAttribute('aria-pressed')==='true','Star lost on pagination/reload');
    pass('2. Persistent star and work state across pagination/reload');

    el('clear-filters').click();input('filter-q',FIXTURE);
    frame.contentDocument.querySelector('details:not(.filter-panel)').open=true;
    input('watch-name','E2E local query');el('save-watch').click();input('filter-q','no-match-e2e');
    el('watch-list').value='0';el('apply-watch').click();assert(el('filter-q').value===FIXTURE,'Saved search failed');
    el('share-filters').click();await wait(()=>!!el('share-url').value);
    const shared=el('share-url').value;
    assert(!shared.includes('work=')&&!shared.includes('star='),'Private state in shared URL');
    const blobs=[], win=frame.contentWindow, create=win.URL.createObjectURL, click=win.HTMLAnchorElement.prototype.click;
    win.URL.createObjectURL=blob=>{blobs.push(blob);return 'blob:test';};win.HTMLAnchorElement.prototype.click=function(){};
    el('export-csv').click();el('export-rss').click();
    const csv=await blobs[0].text(),rss=await blobs[1].text();
    const snapshot=el('event-status').textContent.match(/[a-f0-9]{24}/)[0];
    assert(csv.includes(snapshot)&&rss.includes(snapshot)&&csv.includes(id)&&rss.includes(id),'Export snapshot/membership mismatch');
    win.URL.createObjectURL=create;win.HTMLAnchorElement.prototype.click=click;
    await page('events.html'+new URL(shared).hash,()=>frame.contentDocument.querySelectorAll('[data-event]').length===1);
    assert(el('filter-q').value===FIXTURE,'Shared filter not restored');
    pass('3. Saved search, share link, CSV/RSS snapshot alignment');

    const w=frame.contentWindow, originalFetch=w.fetch;
    w.fetch=async()=>{throw new Error('Synthetic offline');};el('reload-index').click();await wait(()=>!el('reader-retry').hidden);
    assert(!frame.contentDocument.querySelector('[data-event]'),'Old results shown after failure');
    w.fetch=async()=>new w.Response('{"schema_version":999}',{status:200});el('reader-retry').click();await wait(()=>!el('reader-retry').hidden);
    w.fetch=originalFetch;el('reader-retry').click();await wait(()=>!!frame.contentDocument.querySelector('[data-event]'));
    const setter=w.Storage.prototype.setItem;
    w.Storage.prototype.setItem=function(){throw new w.DOMException('Synthetic quota','QuotaExceededError');};
    frame.contentDocument.querySelector('[data-star]').click();assert(el('storage-status').textContent.includes('記憶體')||el('storage-status').textContent.includes('session-only'),'Quota failure hidden');
    w.Storage.prototype.setItem=setter;el('retry-storage').click();assert(el('storage-status').textContent.includes('不會上傳')||el('storage-status').textContent.includes('no upload'),'Storage recovery failed');
    localStorage.setItem('darkwatch-reader-v1','{broken');
    await page('events.html#scope=all',()=>!!frame.contentDocument.querySelector('[data-event]'));
    assert(el('storage-status').textContent.includes('記憶體'),'Corrupt storage not signalled');
    frame.contentDocument.querySelector('[data-star]').click();assert(localStorage.getItem('darkwatch-reader-v1')==='{broken','Corrupt stored data silently overwritten');
    pass('4. Offline, invalid data, quota and corrupt storage recovery');

    await page('index.html',()=>frame.contentDocument.querySelectorAll('.post').length>0||!!el('feed')?.querySelector('article'));
    input('search',FIXTURE);el('lang-en').click();await wait(()=>el('feed').textContent.includes(FIXTURE.split('-').pop()));
    assert(!!frame.contentDocument.querySelector('a[href^="events.html#item="]'),'Home event navigation absent');
    await page('label.html',()=>!!frame.contentDocument.querySelector('.label-btn'));
    el('label-en').click();
    const first=frame.contentDocument.querySelector('.label-btn'), key=first.dataset.key, field=first.dataset.field, value=first.dataset.value;
    first.click();const current=Array.from(frame.contentDocument.querySelectorAll('.label-btn')).find(b=>b.dataset.key===key&&b.dataset.field===field&&b.dataset.value===value);
    assert(frame.contentDocument.activeElement===current,'Label keyboard focus lost');
    const pressed=current.getAttribute('aria-pressed');
    await page('label.html',()=>!!frame.contentDocument.querySelector('.label-btn'));
    const restored=Array.from(frame.contentDocument.querySelectorAll('.label-btn')).find(b=>b.dataset.key===key&&b.dataset.field===field&&b.dataset.value===value);
    assert(restored.getAttribute('aria-pressed')===pressed,'Local annotation lost');
    pass('5. Home search/navigation and local annotation reload/focus');
    await checkLayout();
    output.textContent+='ALL FIVE JOURNEYS PASSED (automated; not human acceptance)\n';
    finish(true);
  } catch(error) {output.textContent+='FAIL '+error.message+'\n';finish(false);}
  finally {
    frame.style.width='';
    frame.src='about:blank';
    for(const k of Object.keys(localStorage))if(k.startsWith('dw-')||k.startsWith('dw:')||k==='darkwatch-reader-v1')localStorage.removeItem(k);
    for(const [k,v] of backup)localStorage.setItem(k,v);
    document.getElementById('run').disabled=false;
  }
};
/* ?autorun lets a headless browser in CI run the journeys without a click. */
if(new URLSearchParams(location.search).has('autorun'))document.getElementById('run').click();
