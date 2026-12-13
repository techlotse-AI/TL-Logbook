const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../app/static/app.js'), 'utf8');

test('untrusted logbook text is HTML escaped', () => {
  const code = source.slice(source.indexOf('function escapeHtml'), source.indexOf('function formatMinutes'));
  const context = vm.createContext({});
  vm.runInContext(code, context);
  assert.equal(context.escapeHtml('<img src=x onerror="alert(1)">'), '&lt;img src=x onerror=&quot;alert(1)&quot;&gt;');
});

test('proxy non-JSON errors remain readable', async () => {
  const code = source.slice(source.indexOf('async function getJson'), source.indexOf('function updateStatus'));
  const context = vm.createContext({fetch: async () => new Response('Upload too large', {status: 413})});
  vm.runInContext(code, context);
  await assert.rejects(context.getJson('/api/upload'), /Upload too large/);
});
