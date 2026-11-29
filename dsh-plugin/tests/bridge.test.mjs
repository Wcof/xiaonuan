import assert from 'node:assert/strict';
import test from 'node:test';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { mkdtemp, mkdir, readFile, writeFile, readdir, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { Context } from '@deepseek-ai/cordis';
import Loader from '@deepseek-ai/cordis-plugin-loader';
import AgentPreset from '@deepseek-ai/dsh-agent-preset';
import AgentPresetRegistry from '@deepseek-ai/dsh-agent-preset-registry';
import { createUserMessage, LlmAdapter } from '@deepseek-ai/dsh-llm';
import { mountAgentLoopTestDependencies, mountAgentLoopTestHarness } from '@deepseek-ai/dsh-agent-loop-testkit';
import * as plugin from '../lib/bridge.js';
import { createBridge, credentialFor } from '../lib/bridge.js';
import { DEFAULT_SETTINGS, documentStore, settings, receipts, EMPTY_RECEIPTS, digest } from '../lib/bridge-state.js';
import { hermesRequest, runStatus } from '../lib/bridge-http.js';

const scratch = fileURLToPath(new URL('../../.tmp/soul-regression/', import.meta.url));
const owner = { principal: { kind: 'owner' } };
const msg = text => createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text }] });
const signal = () => new AbortController().signal;
const capabilities = { object: 'hermes.api_server.capabilities', platform: 'hermes-agent', auth: { type: 'bearer', required: true },
  features: { run_submission: true, run_status: true, run_stop: true } };
function credentials() {
  const values = new Map();
  return { values, resolve: async key => values.has(key) ? { value: values.get(key) } : undefined,
    describe: async key => ({ configured: values.has(key) }), set: async (key, value) => { values.set(key, value); } };
}
async function fixture(t, handler = () => ({ status: 'completed', output: '来自 Hermes 的真实执行结果。' })) {
  await mkdir(scratch, { recursive: true }); const home = await mkdtemp(join(scratch, 'desktop-bridge-'));
  const wire = [], runs = new Map(); let count = 0;
  const server = createServer(async (req, res) => {
    const parts = []; for await (const part of req) parts.push(part);
    const body = parts.length ? JSON.parse(Buffer.concat(parts)) : undefined;
    wire.push({ path: req.url, method: req.method, headers: req.headers, body });
    let value;
    if (req.url === '/v1/capabilities') value = capabilities;
    else if (req.url === '/v1/runs' && req.method === 'POST') {
      const id = 'run_' + ++count; runs.set(id, body); value = { run_id: id, status: 'started' };
    } else {
      const id = req.url.split('/')[3];
      value = req.url.endsWith('/stop') ? { status: 'stopping' }
        : req.url.endsWith('/approval') || req.url.endsWith('/clarify') ? { ok: true }
        : { object: 'hermes.run', run_id: id, ...await handler(req, runs.get(id)) };
    }
    res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify(value));
  });
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  const config = { ...DEFAULT_SETTINGS, endpoint: `http://127.0.0.1:${server.address().port}` };
  const store = documentStore(join(home, 'xiaonuan/bridge')), creds = credentials();
  await creds.set(credentialFor(config), 'PRIVATE_TEST_KEY');
  await store.update('settings', DEFAULT_SETTINGS, settings, () => config);
  const bridge = createBridge(creds, { store, pollMs: 5 });
  t.after(async () => { await bridge.dispose(); server.closeAllConnections(); await new Promise(resolve => server.close(resolve)); await rm(home, { recursive: true, force: true }); });
  return { home, config, store, creds, wire, bridge, server, runs };
}

test('real HTTP bridge forwards only current user text, preserves session and receipt, never credentials/history', async t => {
  const f = await fixture(t), agent = { id: 'native-session' }, input = msg('请记住我喜欢天文。');
  f.bridge.admit(agent, [input, createUserMessage({ source: { kind: 'xiaonuan' }, content: [{ type: 'text', text: 'PRIVATE_INJECTED_CONTEXT' }] })]);
  assert.match(await f.bridge.execute(agent.id, signal()), /Hermes/);
  assert.match(await f.bridge.execute(agent.id, signal()), /Hermes/); // same admitted item polls, never re-submits
  const submitted = f.wire.filter(x => x.method === 'POST');
  assert.equal(submitted.length, 1);
  assert.deepEqual(Object.keys(submitted[0].body).sort(), ['input', 'session_id']);
  assert.equal(submitted[0].body.input, '请记住我喜欢天文。');
  assert.match(submitted[0].body.session_id, /^xn-dsh-[a-f0-9]{40}$/);
  assert.match(submitted[0].headers['idempotency-key'], /^[a-f0-9]{64}$/);
  assert.equal(submitted[0].headers.authorization, 'Bearer PRIVATE_TEST_KEY');
  assert.equal(submitted[0].headers['x-hermes-session-key'], 'agent:main:xiaonuan:dm:desktop-owner');
  assert(!JSON.stringify(f.wire).includes('PRIVATE_INJECTED_CONTEXT'));
  const saved = await readFile(join(f.home, 'xiaonuan/bridge/receipts.json'), 'utf8');
  assert(!saved.includes('天文')); assert(!saved.includes('PRIVATE_TEST_KEY'));
  const restarted = createBridge(f.creds, { store: f.store, pollMs: 5 });
  restarted.admit(agent, [input]); await restarted.execute(agent.id, signal()); await restarted.dispose();
  assert.equal(f.wire.filter(x => x.method === 'POST').length, 1);
  f.bridge.admit(agent, [msg('那么我喜欢什么？')]); await f.bridge.execute(agent.id, signal());
  assert.equal(f.wire.at(-2).body.session_id, submitted[0].body.session_id);
});

test('internal input, unsafe endpoint, foreign owner, stale config and credentials cannot cross boundaries', async t => {
  const f = await fixture(t);
  assert.throws(() => f.bridge.admit({ id: 'internal' }, [createUserMessage({ source: { kind: 'schedule' }, content: [{ type: 'text', text: '记住' }] })]), /USER_INPUT_REQUIRED/);
  await assert.rejects(f.bridge.execute('unadmitted', signal()), /USER_INPUT_REQUIRED/);
  for (const endpoint of ['http://evil.example', 'http://localhost:8642', 'file:///tmp', 'https://name:pass@example.com', 'https://example.com/v1', 'https://example.com?token=x']) {
    assert.throws(() => settings({ ...f.config, endpoint }), /INVALID_ENDPOINT/);
  }
  await assert.rejects(f.bridge.rpc('settings', {}, signal(), { principal: { kind: 'agent' } }), /OWNER_REQUIRED/);
  await assert.rejects(f.bridge.rpc('life', { path: '/etc/passwd' }, signal(), owner), /INVALID_INPUT/);
  await assert.rejects(f.bridge.rpc('save', { config: { ...f.config, revision: 99 }, apiKey: 'WRONG' }, signal(), owner), /CONFIG_CONFLICT/);
  assert.equal((await f.creds.resolve(credentialFor(f.config))).value, 'PRIVATE_TEST_KEY');
  const second = { ...f.config, endpoint: 'https://different.example' };
  assert.notEqual(credentialFor(second), credentialFor(f.config));
  const result = await f.bridge.rpc('settings', {}, signal(), owner);
  assert(!JSON.stringify(result).includes('PRIVATE_TEST_KEY'));
  await writeFile(join(f.home, 'xiaonuan/bridge/settings.json'), '{PRIVATE_CORRUPTION');
  await assert.rejects(f.bridge.rpc('settings', {}, signal(), owner), /STATE_UNAVAILABLE/);
  assert.equal(await readFile(join(f.home, 'xiaonuan/bridge/settings.json'), 'utf8'), '{PRIVATE_CORRUPTION');
});

test('unknown submission survives restart, refuses blind resend and connection change', async t => {
  const f = await fixture(t), input = msg('可能有副作用的任务'), agent = { id: 'ambiguous' };
  const key = digest(digest(f.config.endpoint + '\0' + f.config.channel) + '\0' + digest(agent.id + '\0' + input.id));
  await f.store.update('receipts', EMPTY_RECEIPTS, receipts, () => ({ version: 1, entries: { [key]: {
    session: digest(agent.id), inputHash: digest('可能有副作用的任务'), endpointHash: digest(f.config.endpoint + '\0' + f.config.channel), runId: null, status: 'submitting', at: Date.now(),
  } } }));
  f.bridge.admit(agent, [input]);
  await assert.rejects(f.bridge.execute(agent.id, signal()), /UNKNOWN_SUBMISSION/);
  assert.equal(f.wire.filter(x => x.method === 'POST').length, 0);
  await assert.rejects(f.bridge.rpc('save', { config: { ...f.config, channel: 'another-owner' } }, signal(), owner), /UNRESOLVED_TASK/);
  await assert.rejects(f.bridge.rpc('acknowledge', { id: key, checkedInHermes: false }, signal(), owner), /INVALID_INPUT/);
  await f.bridge.rpc('acknowledge', { id: key, checkedInHermes: true }, signal(), owner);
  await assert.rejects(f.bridge.execute(agent.id, signal()), /UNKNOWN_SUBMISSION/);
  await f.bridge.rpc('save', { config: { ...f.config, channel: 'another-owner' } }, signal(), owner);
});

test('cancel propagates a separate stop to Hermes; unload joins active work and does not claim completion', async t => {
  const f = await fixture(t, () => ({ status: 'running' }));
  const agent = { id: 'cancelled-turn' }; f.bridge.admit(agent, [msg('长任务')]);
  const controller = new AbortController();
  const promise = f.bridge.execute(agent.id, controller.signal);
  const rejected = assert.rejects(promise, /CANCELLED/);
  while (!f.wire.some(x => /runs\/run_/.test(x.path))) await delay(5);
  await assert.rejects(f.bridge.rpc('save', { config: f.config }, signal(), owner), /BUSY/);
  controller.abort(); await rejected;
  assert.equal(f.wire.filter(x => x.path.endsWith('/stop')).length, 1);
  assert.equal(Object.values((await f.store.read('receipts', EMPTY_RECEIPTS, receipts)).entries)[0].status, 'stop_requested');
  f.bridge.admit(agent, [msg('另一个长任务')]);
  const second = assert.rejects(f.bridge.execute(agent.id, signal()), /CANCELLED/);
  while (f.wire.filter(x => x.path === '/v1/runs').length < 2) await delay(5);
  await f.bridge.dispose(); await second;
  assert.throws(() => f.bridge.admit(agent, [msg('不能再执行')]), /STOPPED/);
});

test('current approval identity is validated and no implicit approvals or success on failure', async t => {
  const f = await fixture(t, () => ({ status: 'waiting_for_approval', execution_generation: 3,
    pending_controls: [{ kind: 'approval', prompt_id: 'prompt-1', description: 'Approve a concrete test action' }] }));
  const agent = { id: 'approval' }; f.bridge.admit(agent, [msg('受限任务')]);
  const controller = new AbortController(); const done = assert.rejects(f.bridge.execute(agent.id, controller.signal), /CANCELLED/);
  while (!f.wire.some(x => /runs\/run_/.test(x.path))) await delay(5);
  const [row] = await f.bridge.rpc('tasks', {}, signal(), owner);
  const detail = await f.bridge.rpc('inspect', { id: row.id }, signal(), owner);
  assert.equal(detail.controls[0].id, 'prompt-1');
  await assert.rejects(f.bridge.rpc('respond', { id: row.id, promptId: 'old', generation: 3, choice: 'once' }, signal(), owner), /STALE_CONTROL/);
  assert.equal(f.wire.filter(x => x.path.endsWith('/approval')).length, 0);
  await f.bridge.rpc('respond', { id: row.id, promptId: 'prompt-1', generation: 3, choice: 'once' }, signal(), owner);
  assert.deepEqual(f.wire.findLast(x => x.path.endsWith('/approval')).body, { request_id: 'prompt-1', execution_generation: 3, choice: 'once' });
  controller.abort(); await done;
  assert.throws(() => runStatus({ run_id: 'wrong', status: 'completed', output: 'fake' }, 'correct'), /INVALID_RESPONSE/);
});

test('HTTP blocks redirects, large bodies, auth failures and malformed responses without disclosing private body', async () => {
  const config = DEFAULT_SETTINGS;
  await assert.rejects(hermesRequest(config, 'secret', '/v1/runs', {}, async () => new Response('PRIVATE_DETAILS', { status: 403 })), e => e.message === 'XIAONUAN_HERMES_AUTH');
  await assert.rejects(hermesRequest(config, 'secret', '/v1/capabilities', {}, async () => new Response('x'.repeat(1000001), { headers: { 'content-type': 'application/json' } })), /RESPONSE_TOO_LARGE/);
  await assert.rejects(hermesRequest(config, 'secret', '/anything', {}, fetch), /INVALID_ROUTE/);
  let mode;
  await hermesRequest(config, 'secret', '/v1/capabilities', {}, async (url, options) => { mode = options.redirect; return Response.json({}); });
  assert.equal(mode, 'error');
});

test('file-diff approvals stay native and truncated or malformed controls cannot grant permission', () => {
  const control = change => runStatus({ run_id: 'run_1', status: 'waiting_for_approval', execution_generation: 4,
    pending_controls: [{ kind: 'approval', prompt_id: 'p1', description: 'review action', command: 'echo test', ...change }] }, 'run_1').controls[0];
  assert.match(control({}).text, /echo test/);
  assert.equal(control({ edit: { path: 'example.txt', diff: '+unreviewed' } }).canApprove, false);
  assert.equal(control({ command: 'x'.repeat(4001) }).canApprove, false);
  assert.equal(control({ choices: ['deny'] }).canApprove, false);
  assert.throws(() => control({ choices: 'once' }), /INVALID_RESPONSE/);
  assert.throws(() => control({ prompt_id: '' }), /INVALID_RESPONSE/);
  assert.throws(() => control({ execution_generation: '4' }), /INVALID_RESPONSE/);
});

test('failed or empty Hermes replies never become assistant success', async t => {
  let status = 'failed', output = 'partial output is not success';
  const f = await fixture(t, () => ({ status, output }));
  const agent = { id: 'failed-turn' }; f.bridge.admit(agent, [msg('测试失败')]);
  await assert.rejects(f.bridge.execute(agent.id, signal()), /HERMES_FAILED/);
  status = 'completed'; output = '';
  f.bridge.admit(agent, [msg('测试空回复')]);
  await assert.rejects(f.bridge.execute(agent.id, signal()), /EMPTY_RESPONSE/);
});

test('concurrent receipt updates preserve all writes and older unknown tasks remain accessible', async t => {
  const f = await fixture(t);
  await Promise.all(Array.from({ length: 30 }, (_, index) => f.store.update('receipts', EMPTY_RECEIPTS, receipts, doc => {
    doc.entries[digest(String(index))] = { session: digest('s'), inputHash: digest('i'), endpointHash: digest(f.config.endpoint + '\0' + f.config.channel),
      runId: index ? 'run_' + index : null, status: index ? 'completed' : 'unknown', at: index };
    return doc;
  })));
  const rows = await f.bridge.rpc('tasks', {}, signal(), owner);
  assert.equal(rows.length, 30);
  assert.equal(rows.at(-1).status, 'unknown');
  await assert.rejects(f.bridge.rpc('acknowledge', { id: rows.at(-1).id, checkedInHermes: true }, signal(), { principal: { kind: 'agent' } }), /OWNER_REQUIRED/);
  await f.bridge.rpc('acknowledge', { id: rows.at(-1).id, checkedInHermes: true }, signal(), owner);
  assert.equal(f.wire.filter(x => x.method === 'POST').length, 0);
});

test('rc.5 production AgentLoop routes daily to Hermes with zero local model calls; coding keeps native tools', async t => {
  const f = await fixture(t), prior = process.env.DSH_HOME; process.env.DSH_HOME = f.home;
  const ctx = new Context().extend({ baseUrl: new URL('../', import.meta.url).href });
  t.after(async () => { await ctx.fiber.dispose(); if (prior === undefined) delete process.env.DSH_HOME; else process.env.DSH_HOME = prior; });
  await mountAgentLoopTestDependencies(ctx);
  ctx.provide('credentials', f.creds);
  ctx.provide('webServer', {});
  let rpc; ctx.provide('connection', { rpc: { handle(channel, handler) { assert.equal(channel, '/xiaonuan'); rpc = handler; return () => { rpc = null; }; } } });
  await ctx.plugin(plugin);
  await ctx.plugin(Loader, { baseUrl: new URL('../', import.meta.url).href });
  await ctx.plugin(AgentPresetRegistry, { default: 'xiaonuan' });
  for (const [id, module] of [['xiaonuan', 'daily'], ['xiaonuan-coding', 'coding']]) {
    await ctx.plugin(AgentPreset, { id, plugins: [{ id, name: 'dsh-xiaonuan/' + module }] });
  }
  await mountAgentLoopTestHarness(ctx);
  let localCalls = 0, executions = 0;
  class LocalAdapter extends LlmAdapter {
    async *stream() {
      localCalls++;
      const block = localCalls === 1 ? { type: 'tool-call', id: 'native-1', name: 'coding_probe', arguments: '{}' } : { type: 'text', text: 'Native coding completed.' };
      yield { type: 'block-start', index: 0, blockType: block.type };
      if (block.type === 'tool-call') yield { type: 'tool-call-delta', index: 0, id: block.id, name: block.name, argumentsDelta: block.arguments };
      else yield { type: 'text-delta', index: 0, text: block.text };
      yield { type: 'block-end', index: 0, block };
      yield { type: 'finish', reason: { kind: block.type === 'tool-call' ? 'tool-calls' : 'stop' } };
    }
  }
  ctx.llm.registerAdapter(['local-test'], new LocalAdapter());
  ctx.tools.register({ name: 'coding_probe', description: 'Local fixture', parameters: { type: 'object', properties: {} },
    output: { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] },
    execute: async () => { executions++; return 'ok'; } });
  const events = []; ctx.on('session/event', (session, event) => events.push({ id: session.id, event }));
  const make = (sessionId, preset) => ctx.agents.create({ sessionId, agentOptions: { provider: 'local-test', model: 'test' },
    setup: async agentCtx => { await ctx.agentPresets.mount(agentCtx, preset); } });
  const daily = await make('daily-session', 'xiaonuan');
  assert.equal(daily.agent.model.current().provider, 'xiaonuan-hermes');
  daily.agent.followup(msg('今天有点累。')); await daily.agent.whenIdle();
  assert.equal(localCalls, 0); assert.equal(executions, 0);
  assert.equal(f.wire.filter(x => x.method === 'POST' && x.path === '/v1/runs').length, 1);
  assert(events.some(x => x.event.type === 'assistant/message' && JSON.stringify(x.event).includes('来自 Hermes')));
  assert.equal(ctx.tools.get('xiaonuan_companion', daily.agent), undefined);
  daily.agent.model.select({ provider: 'local-test', model: 'test' });
  daily.agent.followup(msg('不得绕过日常路由')); await daily.agent.whenIdle();
  assert.equal(localCalls, 0);
  await daily.dispose();
  const coding = await make('coding-session', 'xiaonuan-coding');
  coding.agent.followup(msg('修复测试文件')); await coding.agent.whenIdle();
  assert.equal(localCalls, 2); assert.equal(executions, 1);
  assert.equal(f.wire.filter(x => x.path === '/v1/runs').length, 1);
  assert.equal(ctx.tools.get('xiaonuan_companion', coding.agent), undefined);
  assert.deepEqual((await readdir(join(f.home, 'xiaonuan'))).sort(), ['bridge']);
  assert.equal((await rpc('settings', {}, signal(), { principal: { kind: 'agent' } })).ok, false);
  await coding.dispose();
});
