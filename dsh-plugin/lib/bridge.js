import { LlmAdapter } from '@deepseek-ai/dsh-llm';
import { credentialRef } from '@deepseek-ai/dsh-credentials';
import { setTimeout as delay } from 'node:timers/promises';
import { documentStore, DEFAULT_SETTINGS, settings, receipts, EMPTY_RECEIPTS, TERMINAL, digest, object, text, problem } from './bridge-state.js';
import { hermesRequest, capabilities, runStatus } from './bridge-http.js';
import { snapshot } from './life-panel.js';

export const PROVIDER = 'xiaonuan-hermes', MODEL = 'hermes', CHANNEL = '/xiaonuan';
export const credentialFor = cfg => credentialRef('XIAONUAN_HERMES_' + digest(cfg.endpoint + '\0' + cfg.channel).slice(0, 24).toUpperCase());
export const inject = ['llm', 'credentials', 'connection', 'webServer'];

export function createBridge(credentials, { store = documentStore(), fetcher, pollMs = 1000 } = {}) {
  const admitted = new Map(), active = new Map(), lifetime = new AbortController();
  let saving = false;
  const getSettings = () => store.read('settings', DEFAULT_SETTINGS, settings);
  const getReceipts = () => store.read('receipts', EMPTY_RECEIPTS, receipts);
  async function connection(config, signal) {
    const cred = await credentials.resolve(credentialFor(config));
    if (!cred?.value || /[\r\n]/.test(cred.value)) problem('CREDENTIAL_REQUIRED');
    signal?.throwIfAborted();
    return (route, opts = {}) => hermesRequest(config, cred.value, route, { signal, ...opts }, fetcher);
  }
  const record = (id, mutate) => store.update('receipts', EMPTY_RECEIPTS, receipts, doc => {
    if (!Object.hasOwn(doc.entries, id) && Object.keys(doc.entries).length >= 100) {
      const oldest = Object.entries(doc.entries).filter(([, r]) => TERMINAL.has(r.status)).sort((a, b) => a[1].at - b[1].at)[0];
      if (!oldest) problem('CAPACITY');
      delete doc.entries[oldest[0]];
    }
    doc.entries[id] = mutate(doc.entries[id]); return doc;
  });
  const updateStatus = (id, status) => record(id, old => (!old ? problem('UNKNOWN_REQUEST') : TERMINAL.has(old.status) ? old : { ...old, status, at: Date.now() }));

  function admit(agent, messages) {
    if (lifetime.signal.aborted) problem('STOPPED');
    if (admitted.size >= 64 && !admitted.has(agent.id)) problem('CAPACITY');
    const users = messages.filter(m => m.role === 'user' && m.source?.kind === 'user');
    if (!users.length) problem('USER_INPUT_REQUIRED');
    if (users.some(m => !m.id || m.content.some(b => b.type !== 'text'))) problem('TEXT_ONLY');
    const input = text(users.map(m => m.content.map(b => b.text).join('\n')).join('\n'));
    admitted.set(agent.id, { input, requestId: digest(agent.id + '\0' + users.map(m => m.id).join('\0')), at: Date.now() });
  }

  async function execute(sessionId, signal) {
    const turn = admitted.get(sessionId);
    if (!turn || Date.now() - turn.at > 3600000) problem('USER_INPUT_REQUIRED');
    if (saving || active.has(sessionId)) problem('BUSY');
    const op = new AbortController(), job = { controller: op, done: null };
    active.set(sessionId, job);
    const combined = AbortSignal.any([op.signal, lifetime.signal, ...(signal ? [signal] : [])]);
    job.done = (async () => {
      const config = await getSettings(), deadline = AbortSignal.timeout(config.timeoutSeconds * 1000), running = AbortSignal.any([combined, deadline]);
      const request = await connection(config, running), epHash = digest(config.endpoint + '\0' + config.channel), id = digest(epHash + '\0' + turn.requestId);
      let row;
      try {
        running.throwIfAborted(); await capabilities(request);
        const doc = await record(id, old => {
          if (!old) return { session: digest(sessionId), inputHash: digest(turn.input), endpointHash: epHash, runId: null, status: 'submitting', at: Date.now() };
          if (old.inputHash !== digest(turn.input) || old.endpointHash !== epHash) problem('CONFLICT');
          if (!old.runId || old.status === 'acknowledged') problem('UNKNOWN_SUBMISSION');
          return old;
        });
        row = doc.entries[id];
        if (!row.runId) {
          const res = await request('/v1/runs', { method: 'POST', key: id, body: { input: turn.input, session_id: 'xn-dsh-' + digest(config.channel + '\0' + sessionId).slice(0, 40) } });
          if (typeof res?.run_id !== 'string' || !/^[A-Za-z0-9_-]{1,200}$/.test(res.run_id)) problem('INVALID_RESPONSE');
          row = { ...row, runId: res.run_id, status: 'started', at: Date.now() }; await record(id, () => row);
        }
        while (true) {
          running.throwIfAborted();
          const res = runStatus(await request('/v1/runs/' + row.runId), row.runId);
          if (res.status !== row.status) { await updateStatus(id, res.status); row.status = res.status; }
          if (res.status === 'completed') { if (!res.output.trim()) problem('EMPTY_RESPONSE'); return res.output; }
          if (TERMINAL.has(res.status) || res.status === 'unknown') problem('HERMES_' + res.status.toUpperCase());
          await delay(pollMs, undefined, { signal: running });
        }
      } catch (e) {
        if (row?.runId && running.aborted && !TERMINAL.has(row.status)) {
          try { await (await connection(config, AbortSignal.timeout(5000)))('/v1/runs/' + row.runId + '/stop', { method: 'POST', body: {} }); await updateStatus(id, 'stop_requested'); }
          catch { await updateStatus(id, 'unknown'); }
        } else if (row && !row.runId) await updateStatus(id, 'unknown');
        if (deadline.aborted) problem('TIMEOUT');
        if (combined.aborted) problem('CANCELLED');
        if (/^XIAONUAN_[A-Z_]+$/.test(e.message)) throw e;
        problem('HERMES_UNAVAILABLE');
      }
    })();
    try { return await job.done; } finally { active.delete(sessionId); }
  }

  async function task(id, action, args, signal) {
    if (!/^[a-f0-9]{64}$/.test(id)) problem('INVALID_INPUT');
    const row = (await getReceipts()).entries[id];
    if (!row?.runId) problem('UNKNOWN_SUBMISSION');
    const config = await getSettings();
    if (digest(config.endpoint + '\0' + config.channel) !== row.endpointHash) problem('ENDPOINT_CHANGED');
    const request = await connection(config, signal);
    let res = runStatus(await request('/v1/runs/' + row.runId), row.runId);
    if (action === 'stop' && !TERMINAL.has(res.status)) { await request('/v1/runs/' + row.runId + '/stop', { method: 'POST', body: {} }); res = { ...res, status: 'stop_requested' }; }
    if (action === 'respond') {
      const ctrl = res.controls.find(p => p.id === args.promptId && p.generation === args.generation);
      if (!ctrl) problem('STALE_CONTROL');
      const body = { request_id: ctrl.id, execution_generation: ctrl.generation };
      if (ctrl.kind === 'approval') {
        if (!['once', 'deny'].includes(args.choice)) problem('INVALID_INPUT');
        if (args.choice === 'once' && !ctrl.canApprove) problem('NATIVE_APPROVAL_REQUIRED');
        body.choice = args.choice;
      } else body.answer = text(args.answer, 2000);
      await request('/v1/runs/' + row.runId + '/' + ctrl.kind, { method: 'POST', body });
    }
    await updateStatus(id, res.status);
    return { id, status: res.status, controls: res.controls, output: res.output };
  }

  async function rpc(endpoint, payload, signal, peer) {
    if (peer?.principal?.kind !== 'owner') problem('OWNER_REQUIRED');
    if (lifetime.signal.aborted) problem('STOPPED');
    const joined = AbortSignal.any([signal, lifetime.signal]);
    if (endpoint === 'settings') { object(payload, []); const config = await getSettings(); return { config, credentialConfigured: (await credentials.describe(credentialFor(config))).configured }; }
    if (endpoint === 'save') {
      object(payload, ['config', 'apiKey']); const cand = settings(payload.config);
      if (payload.apiKey !== undefined && (typeof payload.apiKey !== 'string' || !payload.apiKey.trim() || payload.apiKey.length > 8192 || /[\r\n]/.test(payload.apiKey))) problem('INVALID_INPUT');
      if (active.size || saving) problem('BUSY');
      saving = true;
      try {
        const prev = await getSettings();
        if (cand.revision !== prev.revision) problem('CONFIG_CONFLICT');
        if ((cand.endpoint !== prev.endpoint || cand.channel !== prev.channel || payload.apiKey !== undefined) && Object.values((await getReceipts()).entries).some(r => !TERMINAL.has(r.status))) problem('UNRESOLVED_TASK');
        if (payload.apiKey !== undefined) await credentials.set(credentialFor(cand), payload.apiKey);
        const val = await store.update('settings', DEFAULT_SETTINGS, settings, old => old.revision !== cand.revision ? problem('CONFIG_CONFLICT') : { ...cand, revision: old.revision + 1 }, joined);
        return { config: val, credentialConfigured: (await credentials.describe(credentialFor(val))).configured };
      } finally { saving = false; }
    }
    if (endpoint === 'check') { object(payload, []); return capabilities(await connection(await getSettings(), joined)); }
    if (endpoint === 'tasks') { object(payload, []); return Object.entries((await getReceipts()).entries).sort((a, b) => b[1].at - a[1].at).map(([id, r]) => ({ id, status: r.status, at: r.at, hasRun: Boolean(r.runId) })); }
    if (endpoint === 'acknowledge') {
      object(payload, ['id', 'checkedInHermes']);
      if (!/^[a-f0-9]{64}$/.test(payload.id) || payload.checkedInHermes !== true || active.size) problem('INVALID_INPUT');
      await record(payload.id, old => (!old || !['submitting', 'unknown'].includes(old.status)) ? problem('CONFLICT') : { ...old, status: 'acknowledged', at: Date.now() });
      return { acknowledged: true };
    }
    if (['inspect', 'stop', 'respond'].includes(endpoint)) { object(payload, ['id', 'promptId', 'generation', 'choice', 'answer']); return task(payload.id, endpoint, payload, joined); }
    if (endpoint === 'life') { object(payload, ['section', 'query', 'ref', 'offset']); const cfg = await getSettings(); if (!cfg.lifeRoot) problem('LIFE_NOT_CONFIGURED'); return snapshot({ stateRoot: cfg.lifeRoot, worldId: cfg.worldId }, new URLSearchParams(payload)); }
    problem('UNKNOWN_METHOD');
  }

  return { admit, release: id => admitted.delete(id), execute, rpc, async dispose() { lifetime.abort(); admitted.clear(); await Promise.allSettled([...active.values()].map(j => j.done)); } };
}

export class HermesAdapter extends LlmAdapter {
  constructor(bridge) { super(); this.bridge = bridge; }
  providerInfo(provider) { return { id: provider, name: 'Hermes' }; }
  async listModels(provider) { return [{ provider, id: MODEL, name: 'Hermes · 日常对话', inputModalities: ['text'] }]; }
  async *stream(options) {
    if (options.purpose || options.model !== MODEL || !options.sessionId) problem('USER_INPUT_REQUIRED');
    const reply = await this.bridge.execute(options.sessionId, options.signal);
    options.signal?.throwIfAborted();
    yield { type: 'block-start', index: 0, blockType: 'text' }; yield { type: 'text-delta', index: 0, text: reply };
    yield { type: 'block-end', index: 0, block: { type: 'text', text: reply } }; yield { type: 'finish', reason: { kind: 'stop' } };
  }
}

export function apply(ctx) {
  const bridge = createBridge(ctx.credentials);
  ctx.provide('xiaonuanBridge'); ctx.set('xiaonuanBridge', bridge); ctx.effect(() => () => bridge.dispose());
  ctx.llm.registerAdapter([PROVIDER], new HermesAdapter(bridge));
  ctx.effect(() => ctx.connection.rpc.handle(CHANNEL, async (endpoint, payload, signal, peer) => {
    try { return { ok: true, value: await bridge.rpc(endpoint, payload, signal, peer) }; }
    catch (e) { const code = /^[A-Z_]+$/.test(e.code ?? '') ? e.code : 'OPERATION_FAILED'; return { ok: false, error: { code, message: 'XIAONUAN_' + code, details: {} } }; }
  }));
}
