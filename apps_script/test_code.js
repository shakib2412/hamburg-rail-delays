// Local test for the pure functions in Code.gs. Run: node apps_script/test_code.js
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const sandbox = { module: { exports: {} } };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8'), sandbox);
const { parseSummary, buildHtml } = sandbox.module.exports;

const csv = fs.readFileSync(
  path.join(__dirname, '..', 'data', 'aggregates', 'monthly_summary.csv'), 'utf8');
const table = csv.trim().split('\n').map((line) => line.split(','));
const rows = parseSummary(table);
assert.strictEqual(rows.length, 12);
assert.strictEqual(rows[11].month, '2026-11');
assert.strictEqual(typeof rows[11].punctuality_rate, 'number');

const html = buildHtml(rows[11], rows[10]);
assert.ok(html.includes('Hamburg rail report 2026-11'));
assert.ok(html.includes('Compared with 2026-10'));
assert.ok(html.includes('pp (worse)') || html.includes('pp (better)'));
assert.ok(html.includes('CC BY 4.0'));

assert.throws(() => parseSummary([['month'], ['2026-01']]), /missing columns/);
assert.throws(() => parseSummary([['month']]), /no data rows/);
fs.writeFileSync(path.join(__dirname, 'sample_email.html'), html);
console.log('ok: parsed', rows.length, 'months; sample email written to apps_script/sample_email.html');
