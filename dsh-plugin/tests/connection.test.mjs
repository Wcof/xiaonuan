import assert from 'node:assert/strict';
import test from 'node:test';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Context } from '@deepseek-ai/cordis';
import * as connection from '@deepseek-ai/dsh-client-connection';
import * as plugin from '../lib/bridge.js';

test('published Connection authenticates the real HTTP RPC channel and disposes its routes', async t => {
  const home = await mkdtemp(fileURLToPath(new URL('../../.tmp/soul-regression/rpc-', import.meta.url)));
  const prev = process.env.DSH_HOME; process.env.DSH_HOME = home;
  const ctx = new Context(), routes = new Map(), records = new Map();
  const server = createServer((req, res) => {
    if (req.url.startsWith('/?')) { ctx.connection.authorizeIndex(req, res); return; }
    const route = [...routes.values()].find(r => req.url.startsWith(r.path + '/'));
    if (!route) { res.writeHead(404); res.end(); return; }
    void route.handler(req, res);
  });
  t.after(async () => {
    await ctx.fiber.dispose(); server.closeAllConnections(); await new Promise(r => server.close(r));
    if (prev === undefined) delete process.env.DSH_HOME; else process.env.DSH_HOME = prev;
    await rm(home, { recursive: true, force: true });
  });
  ctx.provide('credentials', { async modifyRecord(k, m) { const n = await m(records.get(k)); if (n) records.set(k, n); return records.get(k); }, describe: async () => ({ configured: false }), resolve: async () => undefined });
  ctx.provide('llm', { registerAdapter() {} });
  ctx.provide('webServer', { host: '127.0.0.1', protocol: 'http:', register(r) { routes.set(r.path, r); return () => routes.delete(r.path); } });
  await ctx.plugin(connection); const mounted = ctx.plugin(plugin); await mounted;
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  const origin = `http://127.0.0.1:${server.address().port}`, body = JSON.stringify({ type: 'client-request', rpcId: 'test-1', method: 'settings', payload: {} });
  const req = headers => fetch(origin + '/xiaonuan/settings', { method: 'POST', body, headers: { 'content-type': 'application/json', ...headers } });
  assert.equal((await req({})).status, 401);
  const ex = await fetch(ctx.connection.authenticatedUrl(origin), { redirect: 'manual' });
  assert.equal(ex.status, 303); const cookie = ex.headers.get('set-cookie').split(';')[0];
  assert.equal((await req({ cookie, origin: 'https://foreign.example' })).status, 403);
  const res = await (await req({ cookie, origin })).json();
  assert.equal(res.type, 'server-response'); assert.equal(res.rpcId, 'test-1'); assert.equal(res.result.ok, true);
  assert.equal(res.result.value.credentialConfigured, false); assert(!JSON.stringify(res).includes(cookie));
  await mounted.dispose(); assert.equal(routes.has('/xiaonuan'), false); assert.equal((await req({ cookie, origin })).status, 404);
});
