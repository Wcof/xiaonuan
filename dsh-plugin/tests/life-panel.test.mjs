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
  version: 1, world_id: 'companion', paused: false, active: null, wake_at: 1000, energy: .8,
  last_error: null, updated_at: 1000,
  activities: [], diaries: [], self_versions: [], dialogue: [],
  sources: Array.from({ length: 25 }, (_, i) => ({ ref: `source-${i}`, source_kind: 'observed', text: `天文 ${i}`, origin: 'web_search', status: 'search_results', at: 1000, refs: [] })),
  outbox: [{ id: 'message-1', target: 'PRIVATE_TARGET', account: 'PRIVATE_ACCOUNT', text: 'PRIVATE_MESSAGE', status: 'uncertain', created_at: 1000, refs: [] }],
});
async function fixture(fn) {
  await mkdir(scratch, { recursive: true });
  const dir = await mkdtemp(join(scratch, 'life-panel-'));
  try {
    await mkdir(join(dir, 'life'));
    await writeFile(join(dir, 'life/state.json'), JSON.stringify(makeState()));
    await writeFile(join(dir, 'life.json'), JSON.stringify({ world_id: 'companion', enabled: true, targets: { secret: 'PRIVATE_TARGET' } }));
    await fn({ stateRoot: dir, worldId: 'companion' });
  } finally { await rm(dir, { recursive: true, force: true }); }
}

test('bounded read-only life projections, pagination, references, errors and private routes', async () => fixture(async config => {
  const overview = await snapshot(config, new URLSearchParams(), 1121);
  assert.equal(overview.overview.stale, true);
  assert.equal(overview.overview.counts.sources, 25);
  assert.equal('spentCny' in overview.overview, false);
  assert.equal('budgetCny' in overview.overview, false);
  assert.equal('unknownCost' in overview.overview, false);
  assert.equal(JSON.stringify(overview).includes('PRIVATE'), false);
  await writeFile(join(config.stateRoot, 'life/state.json'), JSON.stringify({ ...makeState(), spent_cny: 1.2, unknown_cost: true }));
  const legacyOverview = (await snapshot(config, new URLSearchParams(), 1121)).overview;
  assert.equal(legacyOverview.paused, true);
  assert.equal(legacyOverview.lastError, 'tool_result_unknown');
  assert.equal('spentCny' in legacyOverview, false);
  await writeFile(join(config.stateRoot, 'life/state.json'), JSON.stringify(makeState()));
  const page = await snapshot(config, new URLSearchParams({ section: 'sources', offset: '20' }));
  assert.equal(page.items.length, 5); assert.equal(page.total, 25);
  const found = await snapshot(config, new URLSearchParams({ section: 'sources', ref: 'source-7' }));
  assert.equal(found.items[0].text, '天文 7');
  assert.equal((await snapshot(config, new URLSearchParams({ section: 'diaries' }))).total, 0);
  assert.equal(JSON.stringify(await snapshot(config, new URLSearchParams({ section: 'outbox' }))).includes('PRIVATE'), false);
  for (const query of [{ section: '../../life.json' }, { offset: '-1' }, { path: '/etc/passwd' }, { query: 'a'.repeat(201) }]) {
    await assert.rejects(snapshot(config, new URLSearchParams(query)), /INVALID_QUERY/);
  }
  await assert.rejects(snapshot({ ...config, worldId: 'someone-else' }, new URLSearchParams()), /WORLD_MISMATCH/);
  await writeFile(join(config.stateRoot, 'life/state.json'), '{broken');
  await assert.rejects(snapshot(config, new URLSearchParams()), SyntaxError);
}));

test('HTTP adapter rejects remote, cross-origin, proxy and write requests', async () => fixture(async config => {
  const web = { host: '127.0.0.1', getOrigin: () => 'http://127.0.0.1:3080' };
  const handler = route(config, web);
  async function request(change = {}) {
    const req = { method: 'GET', url: '/api/xiaonuan-life', socket: { remoteAddress: '127.0.0.1' },
      headers: { host: '127.0.0.1:3080', 'sec-fetch-site': 'same-origin', 'x-xiaonuan-read': '1' }, ...change };
    const result = {};
    await handler(req, { writeHead(status, headers) { result.status = status; result.headers = headers; }, end(body) { result.body = JSON.parse(body); } });
    return result;
  }
  assert.equal((await request()).status, 200);
  assert.equal((await request()).headers['cache-control'], 'no-store');
  assert.equal((await request({ method: 'POST' })).status, 405);
  assert.equal((await request({ socket: { remoteAddress: '192.168.1.10' } })).status, 403);
  for (const change of [{ origin: 'https://evil.example' }, { host: 'evil.example' }, { 'x-forwarded-for': '1.2.3.4' },
    { 'x-xiaonuan-read': undefined }, { 'sec-fetch-site': 'cross-site' }]) {
    assert.equal((await request({ headers: { host: '127.0.0.1:3080', 'x-xiaonuan-read': '1', 'sec-fetch-site': 'same-origin', ...change } })).status, 403);
  }
  assert.equal((await request({ url: '/api/xiaonuan-life?path=/private' })).status, 400);
}));

test('Cordis display route has a lifecycle and remains disabled without opt-in', async () => fixture(async config => {
  const ctx = new Context(); let registration; let disposed = 0;
  ctx.provide('webServer');
  ctx.set('webServer', { host: '127.0.0.1', getOrigin: () => 'http://127.0.0.1:3080', register(value) { registration = value; return () => disposed++; } });
  const fork = ctx.plugin({ apply }, { ...config, enabled: true });
  await fork;
  assert.equal(registration.path, '/api/xiaonuan-life');
  await fork.dispose(); assert.equal(disposed, 1);
  registration = null;
  const disabled = ctx.plugin({ apply }, { enabled: false });
  await disabled.dispose();
  assert.equal(registration, null); await ctx.fiber.dispose();
}));

test('domain client propagates failures and cancellation; bundle registers native slot with matched locales', async () => {
  const controller = new AbortController(); let options;
  await queryLife({ section: 'sources', query: '<script>' }, controller.signal, async (url, opts) => {
    options = opts; assert.match(url, /%3Cscript%3E/);
    return { ok: true, json: async () => ({ overview: {}, items: [] }) };
  });
  assert.equal(options.signal, controller.signal); assert.equal(options.headers['X-Xiaonuan-Read'], '1');
  await assert.rejects(queryLife({}, controller.signal, async () => ({ ok: false, json: async () => ({ error: 'WORLD_MISMATCH' }) })), /WORLD_MISMATCH/);
  let module, component, dictionaries; const effects = [];
  const React = { createElement: (tag, props, ...children) => ({ tag, props, children }),
    useState: initial => [initial, () => {}], useEffect: fn => effects.push(fn), useSyncExternalStore: () => {} };
  vm.runInNewContext(await readFile(new URL('../dist/client.js', import.meta.url), 'utf8'), {
    window: { __ModuleLoader__: { load(value) { module = value; } }, location: { protocol: 'http:' } },
    URLSearchParams, AbortController, setTimeout, clearTimeout, fetch: () => { throw Error('must not fetch closed panel'); },
  });
  const client = module.factory(name => { assert.equal(name, 'react'); return React; });
  client.apply({ effect: fn => fn(), locale: { register(namespace, value) { dictionaries = value; }, bind: () => key => dictionaries.zh[key], subscribe: () => () => {}, getSnapshot: () => 'zh' },
    slots: { inject: (slot, fn) => fn(), register: (spec, value) => { assert(['conversation.composer.dock', 'settings.section'].includes(spec.name)); if (spec.name === 'conversation.composer.dock') component = value; } } });
  assert.deepEqual(Object.keys(dictionaries.zh).sort(), Object.keys(dictionaries.en).sort());
  const tree = component(); assert.equal(tree.tag, 'section'); assert.equal(tree.props['aria-label'], '小暖 · Hermes');
  effects.forEach(fn => assert.equal(fn(), undefined));
});
