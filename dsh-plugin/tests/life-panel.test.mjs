import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtemp, mkdir, writeFile, readFile, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import vm from 'node:vm';
import { Context } from '@deepseek-ai/cordis';
import { snapshot, route, apply } from '../lib/life-panel.js';
import { queryLife } from '../lib/life-client.js';

const scratch = fileURLToPath(new URL('../../.tmp/soul-regression/', import.meta.url));
const makeState = () => ({
  version: 1, world_id: 'companion', paused: false, active: null, wake_at: 1000, energy: .8, last_error: null, updated_at: 1000,
  activities: [], diaries: [], self_versions: [], dialogue: [],
  sources: Array.from({ length: 25 }, (_, i) => ({ ref: `source-${i}`, source_kind: 'observed', text: `天文 ${i}`, origin: 'web_search', status: 'search_results', at: 1000, refs: [] })),
  outbox: [{ id: 'message-1', target: 'PRIVATE_TARGET', account: 'PRIVATE_ACCOUNT', text: 'PRIVATE_MESSAGE', status: 'uncertain', created_at: 1000, refs: [] }],
});
async function fixture(fn) {
  await mkdir(scratch, { recursive: true }); const dir = await mkdtemp(join(scratch, 'life-panel-'));
  try {
    await mkdir(join(dir, 'life'));
    await writeFile(join(dir, 'life/state.json'), JSON.stringify(makeState()));
    await writeFile(join(dir, 'life.json'), JSON.stringify({ world_id: 'companion', enabled: true, targets: { secret: 'PRIVATE_TARGET' } }));
    await fn({ stateRoot: dir, worldId: 'companion' });
  } finally { await rm(dir, { recursive: true, force: true }); }
}

test('bounded read-only life projections, pagination, references, errors and private routes', () => fixture(async config => {
  const ov = await snapshot(config, new URLSearchParams(), 1121);
  assert.equal(ov.overview.stale, true); assert.equal(ov.overview.counts.sources, 25);
  assert(!('spentCny' in ov.overview) && !('budgetCny' in ov.overview) && !('unknownCost' in ov.overview) && !JSON.stringify(ov).includes('PRIVATE'));
  await writeFile(join(config.stateRoot, 'life/state.json'), JSON.stringify({ ...makeState(), spent_cny: 1.2, unknown_cost: true }));
  const leg = (await snapshot(config, new URLSearchParams(), 1121)).overview;
  assert.equal(leg.paused, true); assert.equal(leg.lastError, 'tool_result_unknown'); assert(!('spentCny' in leg));
  await writeFile(join(config.stateRoot, 'life/state.json'), JSON.stringify(makeState()));
  const page = await snapshot(config, new URLSearchParams({ section: 'sources', offset: '20' }));
  assert.equal(page.items.length, 5); assert.equal(page.total, 25);
  assert.equal((await snapshot(config, new URLSearchParams({ section: 'sources', ref: 'source-7' }))).items[0].text, '天文 7');
  assert.equal((await snapshot(config, new URLSearchParams({ section: 'diaries' }))).total, 0);
  assert(!JSON.stringify(await snapshot(config, new URLSearchParams({ section: 'outbox' }))).includes('PRIVATE'));
  for (const q of [{ section: '../../life.json' }, { offset: '-1' }, { path: '/etc/passwd' }, { query: 'a'.repeat(201) }])
    await assert.rejects(snapshot(config, new URLSearchParams(q)), /INVALID_QUERY/);
  await assert.rejects(snapshot({ ...config, worldId: 'someone-else' }, new URLSearchParams()), /WORLD_MISMATCH/);
  await writeFile(join(config.stateRoot, 'life/state.json'), '{broken');
  await assert.rejects(snapshot(config, new URLSearchParams()), SyntaxError);
}));

test('HTTP adapter rejects remote, cross-origin, proxy and write requests', () => fixture(async config => {
  const handler = route(config, { host: '127.0.0.1', getOrigin: () => 'http://127.0.0.1:3080' });
  async function req(change = {}) {
    const r = { method: 'GET', url: '/api/xiaonuan-life', socket: { remoteAddress: '127.0.0.1' }, headers: { host: '127.0.0.1:3080', 'sec-fetch-site': 'same-origin', 'x-xiaonuan-read': '1' }, ...change }, out = {};
    await handler(r, { writeHead(s, h) { out.status = s; out.headers = h; }, end(b) { out.body = JSON.parse(b); } }); return out;
  }
  assert.equal((await req()).status, 200); assert.equal((await req()).headers['cache-control'], 'no-store');
  assert.equal((await req({ method: 'POST' })).status, 405); assert.equal((await req({ socket: { remoteAddress: '192.168.1.10' } })).status, 403);
  for (const c of [{ origin: 'https://evil.example' }, { host: 'evil.example' }, { 'x-forwarded-for': '1.2.3.4' }, { 'x-xiaonuan-read': undefined }, { 'sec-fetch-site': 'cross-site' }])
    assert.equal((await req({ headers: { host: '127.0.0.1:3080', 'x-xiaonuan-read': '1', 'sec-fetch-site': 'same-origin', ...c } })).status, 403);
  assert.equal((await req({ url: '/api/xiaonuan-life?path=/private' })).status, 400);
}));

test('Cordis lifecycle, domain client and bundled UI slots', async () => {
  await fixture(async config => {
    const ctx = new Context(); let reg, disposed = 0;
    ctx.provide('webServer'); ctx.set('webServer', { host: '127.0.0.1', getOrigin: () => 'http://127.0.0.1:3080', register(v) { reg = v; return () => disposed++; } });
    const fork = ctx.plugin({ apply }, { ...config, enabled: true }); await fork;
    assert.equal(reg.path, '/api/xiaonuan-life'); await fork.dispose(); assert.equal(disposed, 1);
    reg = null; await ctx.plugin({ apply }, { enabled: false }).dispose(); assert.equal(reg, null); await ctx.fiber.dispose();
  });
  const c = new AbortController(); let opts;
  await queryLife({ section: 'sources', query: '<script>' }, c.signal, async (url, o) => { opts = o; assert.match(url, /%3Cscript%3E/); return { ok: true, json: async () => ({ overview: {}, items: [] }) }; });
  assert.equal(opts.signal, c.signal); assert.equal(opts.headers['X-Xiaonuan-Read'], '1');
  await assert.rejects(queryLife({}, c.signal, async () => ({ ok: false, json: async () => ({ error: 'WORLD_MISMATCH' }) })), /WORLD_MISMATCH/);
  let mod, comp, dicts; const effects = [];
  const React = { createElement: (tag, props, ...children) => ({ tag, props, children }), useState: init => [init, () => {}], useEffect: fn => effects.push(fn), useSyncExternalStore: () => {} };
  vm.runInNewContext(await readFile(new URL('../dist/client.js', import.meta.url), 'utf8'), {
    window: { __ModuleLoader__: { load(v) { mod = v; } }, location: { protocol: 'http:' } }, URLSearchParams, AbortController, setTimeout, clearTimeout, fetch: () => { throw Error('closed'); },
  });
  mod.factory(n => { assert.equal(n, 'react'); return React; }).apply({ effect: fn => fn(), locale: { register(_, v) { dicts = v; }, bind: () => k => dicts.zh[k], subscribe: () => () => {}, getSnapshot: () => 'zh' },
    slots: { inject: (_, fn) => fn(), register: (sp, v) => { assert(['conversation.composer.dock', 'settings.section'].includes(sp.name)); if (sp.name === 'conversation.composer.dock') comp = v; } } });
  assert.deepEqual(Object.keys(dicts.zh).sort(), Object.keys(dicts.en).sort());
  const tree = comp(); assert.equal(tree.tag, 'section'); assert.equal(tree.props['aria-label'], '小暖 · Hermes');
  effects.forEach(fn => assert.equal(fn(), undefined));
});
