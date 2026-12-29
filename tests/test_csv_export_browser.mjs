import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

// Both pages export CSV built from third-party text. A cell a spreadsheet
// would run as a formula must come out with a leading apostrophe.
const app = fs.readFileSync(new URL('../assets/app.js', import.meta.url), 'utf8');
const start = app.indexOf('const CSV_FORMULA_START');
const appCtx = vm.createContext({ Number });
vm.runInContext(app.slice(start, app.indexOf('\nfunction exportCsv(', start)), appCtx);
const csvCell = value => { appCtx.v = value; return vm.runInContext('csvCell(v)', appCtx); };

const readerCtx = vm.createContext({ URLSearchParams, Intl, Date, Set, Map, Number });
vm.runInContext(fs.readFileSync(new URL('../assets/reader.js', import.meta.url), 'utf8'), readerCtx);
const readerCell = value => {
  readerCtx.row = { event_id: 'e', version: 1, title: value, priority: 'p', evidence_status: 's', updated_at: 'u', source_item_ids: [] };
  const line = vm.runInContext('readerCsv([row],"snap")', readerCtx).split('\r\n')[1];
  return line.split('","')[3];
};

const dangerous = [
  '=HYPERLINK("https://evil.example","x")', '+1+1', '-2+3', '@SUM(A1)',
  '\t=1+1', '\r=1+1', '\n=1+1', '  =1+1', '\uFEFF=1+1',
  '\tplain after a tab', '\rplain after a carriage return',
  '\uFF1D1+1', '\uFF0B1', '\uFF0D1', '\uFF20SUM(A1)',
];
for (const text of dangerous) {
  assert.ok(csvCell(text).startsWith('"\''), `app.js left ${JSON.stringify(text)} runnable`);
  assert.ok(readerCell(text).startsWith('\''), `reader.js left ${JSON.stringify(text)} runnable`);
}

const harmless = ['Ransomware group claims breach', 'CVE-2026-1234 exploited', 'a=b', 'user@example.org', '中文標題', ''];
for (const text of harmless) {
  assert.equal(csvCell(text), `"${text}"`);
  assert.equal(readerCell(text), text);
}

// Quotes are still doubled, after the apostrophe is added.
assert.equal(csvCell('=A1&"x"'), `"'=A1&""x"""`);
// A number stays a number, so a spreadsheet can still sum the score column.
assert.equal(csvCell(-3), '"-3"');
assert.equal(csvCell(12.5), '"12.5"');
// ...but a string that only looks like one is text from a publisher.
assert.equal(csvCell('-3'), `"'-3"`);
assert.equal(csvCell(null), '""');
console.log('csv export browser contracts passed');
