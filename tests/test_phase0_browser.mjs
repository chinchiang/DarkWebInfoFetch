// Execute the actual view functions against a tiny DOM: no copied sorting rules.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const code = fs.readFileSync(new URL('../assets/app.js', import.meta.url), 'utf8');
const functions = ['favoriteKey', 'priorityCompare', 'sortedVisiblePosts', 'evidenceLabel', 'publishedLabel', 'renderTop5', 'renderMeta'];
const source = functions.map(name => {
  const start = code.indexOf(`function ${name}(`);
  const next = code.indexOf('\nfunction ', start + 1);
  return code.slice(start, next < 0 ? undefined : next);
}).join('\n');
const elements = new Map();
const $ = id => {
  if (!elements.has(id)) elements.set(id, {});
  return elements.get(id);
};
const now = Date.now();
const posts = [
  { id: 'normal', tier: 'normal', score: 2, created_at: new Date(now).toISOString() },
  { id: 'high', tier: 'high', score: 3, created_at: new Date(now - 1000).toISOString() },
  { id: 'critical', tier: 'critical', score: 3, created_at: new Date(now - 2000).toISOString(), text: 'original', text_zh: 'translation' },
];
const state = { lang: 'en', sort: 'priority', data: { posts, fetched_at: new Date(now - 72 * 3600000).toISOString(), generated_at: new Date(now - 72 * 3600000).toISOString(), rebuilt_at: new Date(now).toISOString() } };
const context = vm.createContext({ $, state, MODE: 'recent', Date, Number,
  visiblePosts: () => [...posts], sortScore: p => p.score,
  isCritical: p => p.tier === 'critical', isPriority: p => ['critical', 'high'].includes(p.tier),
  isRecent: () => true, escapeHtml: v => String(v ?? ''), safeUrl: () => 'https://example.com',
  fmtLocal: v => v, fmtUtc: v => v, renderSourceHealth: () => {},
  t: () => ({ sources: {}, staleNotice: h => `stale ${h}`, criticalBadge: 'CRITICAL', priorityBadge: 'HIGH' }),
});
vm.runInContext(source, context);
assert.equal(vm.runInContext('sortedVisiblePosts().map(p => p.id).join(",")', context), 'critical,high,normal');
vm.runInContext('renderTop5(); renderMeta();', context);
assert.ok($('top5-list').innerHTML.includes('original'));
assert.ok(!$('top5-list').innerHTML.includes('translation'));
assert.equal($('stale-banner').hidden, false);
assert.match($('stale-banner').textContent, /72/);
state.lang = 'zh';
vm.runInContext('renderTop5()', context);
assert.ok($('top5-list').innerHTML.includes('translation'));
state.data.generated_at = new Date(now).toISOString();
state.data.fetched_at = new Date(now - 26 * 3600000 - 1000).toISOString();
vm.runInContext('renderMeta()', context);
assert.equal($('stale-banner').hidden, false);
state.data.fetched_at = new Date(now).toISOString();
vm.runInContext('renderMeta()', context);
assert.equal($('stale-banner').hidden, true);
delete state.data.fetched_at;
vm.runInContext('renderMeta()', context);
assert.equal($('stale-banner').hidden, false);
console.log('phase-0 browser contracts passed');
