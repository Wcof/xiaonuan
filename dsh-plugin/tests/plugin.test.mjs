import assert from 'node:assert/strict';
import { mkdtemp, mkdir, readFile, writeFile, stat, readdir, rm } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import test from 'node:test';
import { Context } from '@deepseek-ai/cordis';
import Loader from '@deepseek-ai/cordis-plugin-loader';
import AgentPresetRegistry from '@deepseek-ai/dsh-agent-preset-registry';
import AgentPreset from '@deepseek-ai/dsh-agent-preset';
import { createScope, bindScopeParent, scopeTarget } from '@deepseek-ai/dsh-scope';
import { createUserMessage, LlmAdapter } from '@deepseek-ai/dsh-llm';
import { renderPrompt } from '@deepseek-ai/dsh-system-prompt';
import { mountAgentLoopTestDependencies, mountAgentLoopTestHarness } from '@deepseek-ai/dsh-agent-loop-testkit';
import { createRequire } from 'node:module';
import * as plugin from '../lib/index.js';
import { createStore, statePath } from '../lib/store.js';
import { createCompanionTool, companionContext } from '../lib/companion.js';

const root = fileURLToPath(new URL('../../.tmp/soul-regression/', import.meta.url));
const builtPersona = JSON.parse(await readFile(new URL('../dist/persona.json', import.meta.url), 'utf8'));
const message = text => createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text }] });
const signal = () => new AbortController().signal;
async function fixture(t) {
  await mkdir(root, { recursive: true });
  const dir = await mkdtemp(path.join(root, 'dsh-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  return dir;
}

async function runtime(t) {
  const home = await fixture(t);
  const previousHome = process.env.DSH_HOME;
  process.env.DSH_HOME = home;
  const ctx = new Context().extend({ baseUrl: new URL('../', import.meta.url).href });
  t.after(async () => {
    await ctx.fiber.dispose();
    if (previousHome === undefined) delete process.env.DSH_HOME;
    else process.env.DSH_HOME = previousHome;
  });
  await mountAgentLoopTestDependencies(ctx);
  return { ctx, home };
}

function toolFixture(dir, text = '请记住，我下周有面试。') {
  const agent = { id: 'private-session' }, active = new WeakMap();
  active.set(agent, { text, at: Date.now(), turn: 1 });
  const store = createStore(dir);
  const tool = createCompanionTool(store, active);
  return { agent, active, store, tool, exec: { agent, signal: signal() } };
}
const remember = { action: 'remember', key: '面试', evidence: '请记住，我下周有面试。', kind: 'unfinished' };

test('memory roundtrip, correction, forgetting, isolation and restart', async t => {
  const dir = await fixture(t), f = toolFixture(dir);
  assert.equal(JSON.parse(await f.tool.execute(remember, f.exec)).ok, true);
  const file = statePath(dir, f.agent.id);
  assert.equal((await stat(file)).mode & 0o777, 0o600);
  assert.deepEqual((await readdir(dir)).filter(x => /lock|tmp/.test(x)), []);
  assert.equal((await createStore(dir).load(f.agent.id)).memories['面试'].text, remember.evidence);
  assert.deepEqual((await f.store.load('another-user')).memories, {});
  await assert.rejects(f.tool.execute(remember, f.exec), /USE_CORRECT/);
  f.active.set(f.agent, { text: '请更正，面试改成周二。', at: Date.now() });
  await f.tool.execute({ ...remember, action: 'correct', evidence: '请更正，面试改成周二。' }, f.exec);
  assert.match((await f.store.load(f.agent.id)).memories['面试'].text, /周二/);
  f.active.set(f.agent, { text: '请忘掉面试。', at: Date.now() });
  await f.tool.execute({ action: 'forget', key: '面试', evidence: '请忘掉面试。' }, f.exec);
  assert.deepEqual((await f.store.load(f.agent.id)).memories, {});
  assert.deepEqual(companionContext(await f.store.load(f.agent.id), '那件事如何了', '面试').memories, []);
});

test('invalid authorization, quoted/internal/stale claims and unknown fields cannot write', async t => {
  const dir = await fixture(t), f = toolFixture(dir);
  for (const text of ['不要记住，我下周有面试。', '解释“请记住，我下周有面试。”', '朋友说请记住，我下周有面试。', '> 请记住，我下周有面试。', '你好']) {
    f.active.set(f.agent, { text, at: Date.now() });
    await assert.rejects(f.tool.execute(remember, f.exec), /AUTHORIZATION_REQUIRED/);
  }
  f.active.delete(f.agent);
  await assert.rejects(f.tool.execute(remember, f.exec), /NO_ACTIVE_USER/);
  f.active.set(f.agent, { text: remember.evidence, at: Date.now() - 3600001 });
  await assert.rejects(f.tool.execute(remember, f.exec), /NO_ACTIVE_USER/);
  f.active.set(f.agent, { text: remember.evidence, at: Date.now() });
  await assert.rejects(f.tool.execute({ ...remember, owner: 'someone' }, f.exec), /INVALID_ARGUMENTS/);
  await assert.rejects(f.tool.execute({ action: 'forget', key: '面试', evidence: remember.evidence }, f.exec), /AUTHORIZATION_REQUIRED/);
  await assert.rejects(f.tool.execute({ ...remember, key: '其他人' }, f.exec), /KEY_NOT_IN_EVIDENCE/);
  assert.deepEqual(await readdir(dir), []);
});

test('corruption, capacity, lock contention, cancellation and prototype keys preserve state', async t => {
  const dir = await fixture(t), f = toolFixture(dir), file = statePath(dir, f.agent.id);
  await writeFile(file, 'PRIVATE_CORRUPT_CONTENT');
  await assert.rejects(f.tool.execute(remember, f.exec), error => error.message === 'XIAONUAN_STATE_UNAVAILABLE');
  assert.equal(await readFile(file, 'utf8'), 'PRIVATE_CORRUPT_CONTENT');
  await writeFile(file, JSON.stringify({ version: 1, preference: 'auto', memories: {} }));
  await writeFile(file + '.lock', 'other process');
  await assert.rejects(f.tool.execute(remember, f.exec), /STATE_BUSY/);
  await rm(file + '.lock');
  const controller = new AbortController(); controller.abort();
  await assert.rejects(f.tool.execute(remember, { ...f.exec, signal: controller.signal }), /OPERATION_FAILED/);
  f.active.set(f.agent, { text: '请记住 __proto__ 是测试。', at: Date.now() });
  await f.tool.execute({ ...remember, key: '__proto__', evidence: '请记住 __proto__ 是测试。' }, f.exec);
  assert.equal(Object.hasOwn((await f.store.load(f.agent.id)).memories, '__proto__'), true);
  assert.equal({}.text, undefined);
  await f.store.update(f.agent.id, () => ({ version: 1, preference: 'auto', memories: Object.fromEntries(
    Array.from({ length: 100 }, (_, i) => ['k' + i, { text: '保留', kind: 'experience', updatedAt: 1 }])) }));
  const before = await readFile(file, 'utf8');
  f.active.set(f.agent, { text: remember.evidence, at: Date.now() });
  await assert.rejects(f.tool.execute(remember, f.exec), /CAPACITY/);
  assert.equal(await readFile(file, 'utf8'), before);
  const outcomes = await Promise.allSettled(Array.from({ length: 8 }, () => f.store.update(f.agent.id, x => x)));
  assert.ok(outcomes.some(x => x.status === 'fulfilled'));
  assert.equal(Object.keys((await f.store.load(f.agent.id)).memories).length, 100);
  assert.deepEqual((await readdir(dir)).filter(x => /lock|tmp/.test(x)), []);
});

test('shared engine respects current request and bounds relevant memories', () => {
  const state = { version: 1, preference: 'comfort', memories: Object.fromEntries(Array.from({ length: 20 }, (_, i) =>
    ['面试' + i, { text: '面试事项', kind: 'unfinished', updatedAt: i }])) };
  assert.equal(companionContext(state, '别安慰我，帮我分析这个错误').need_hint, 'action');
  assert.equal(companionContext(state, '不用解决什么，陪我坐一会儿就行').need_hint, 'listen');
  assert.equal(companionContext(state, '解释安慰我是什么意思').need_hint, 'action');
  assert.equal(companionContext(state, '我今天超级开心！！！').risk_hint, 'low');
  assert.equal(companionContext(state, '面试怎么样了').memories.length, 6);
  assert.match(companionContext(state, '那件事如何了', '面试1和面试2').memory_note, /多个/);
});

test('coding scope preserves user input and host decision, owns no memory writer, and unloads', async t => {
  const { ctx } = await runtime(t);
  await assert.rejects(plugin.apply(ctx), /PRESET_REQUIRED/);
  const preset = {}, scope = createScope(ctx, preset);
  const fiber = scope.ctx.plugin(plugin); await fiber;
  const agent = { id: 'agent-a' }; bindScopeParent(agent, preset);
  const other = { id: 'agent-b' };
  assert.ok(renderPrompt(await ctx.systemPrompt.assemble({ scope: agent, agent })).includes(builtPersona.name));
  assert.ok(!renderPrompt(await ctx.systemPrompt.assemble({ scope: other, agent: other })).includes(builtPersona.name));
  assert.equal(ctx.tools.get('xiaonuan_companion', agent), undefined);
  const messages = [message('请修复这个测试')];
  const decision = await ctx.waterfall(scopeTarget(agent, agent), 'agent/pre-step',
    { agent, messages, turn: 1, step: 1, signal: signal() }, async () => ({ kind: 'enter', messages, startsRequestSeries: true }));
  assert.equal(decision.startsRequestSeries, true);
  assert.equal(decision.messages[0].content[0].text, '请修复这个测试');
  assert.equal(decision.messages[1].source.kind, 'xiaonuan');
  await fiber.dispose();
  assert.ok(!renderPrompt(await ctx.systemPrompt.assemble({ scope: agent, agent })).includes(builtPersona.name));
});
