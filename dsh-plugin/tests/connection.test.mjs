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
  const previous = process.env.DSH_HOME; process.env.DSH_HOME = home;
  const ctx = new Context(), routes = new Map(), records = new Map();
  const server = createServer((req, res) => {
    if (req.url.startsWith('/?')) { ctx.connection.authorizeIndex(req, res); return; }
    const route = [...routes.values()].find(r => req.url.startsWith(r.path + '/'));
    if (!route) { res.writeHead(404); res.end(); return; }
    void route.handler(req, res);
  });
  t.after(async () => {
    await ctx.fiber.dispose(); server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
    if (previous === undefined) delete process.env.DSH_HOME; else process.env.DSH_HOME = previous;
    await rm(home, { recursive: true, force: true });
  });
  ctx.provide('credentials', {
    async modifyRecord(key, mutate) { const next = await mutate(records.get(key)); if (next) records.set(key, next); return records.get(key); },
    describe: async () => ({ configured: false }), resolve: async () => undefined,
  });
  ctx.provide('llm', { registerAdapter() {} });
  ctx.provide('webServer', { host: '127.0.0.1', protocol: 'http:', register(route) { routes.set(route.path, route); return () => routes.delete(route.path); } });
  await ctx.plugin(connection);
  const mounted = ctx.plugin(plugin); await mounted;
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  const origin = `http://127.0.0.1:${server.address().port}`;
  const body = JSON.stringify({ type: 'client-request', rpcId: 'test-1', method: 'settings', payload: {} });
  const request = headers => fetch(origin + '/xiaonuan/settings', { method: 'POST', body, headers: { 'content-type': 'application/json', ...headers } });
  assert.equal((await request({})).status, 401);
  const exchange = await fetch(ctx.connection.authenticatedUrl(origin), { redirect: 'manual' });
  assert.equal(exchange.status, 303);
  const cookie = exchange.headers.get('set-cookie').split(';')[0];
  assert.equal((await request({ cookie, origin: 'https://foreign.example' })).status, 403);
  const result = await (await request({ cookie, origin })).json();
  assert.equal(result.type, 'server-response'); assert.equal(result.rpcId, 'test-1');
  assert.equal(result.result.ok, true); assert.equal(result.result.value.credentialConfigured, false);
  assert(!JSON.stringify(result).includes(cookie));
  await mounted.dispose();
  assert.equal(routes.has('/xiaonuan'), false);
  assert.equal((await request({ cookie, origin })).status, 404);
});
