import { LlmAdapter } from '@deepseek-ai/dsh-llm';
import { credentialRef } from '@deepseek-ai/dsh-credentials';
import { setTimeout as delay } from 'node:timers/promises';
import { documentStore, DEFAULT_SETTINGS, settings, receipts, EMPTY_RECEIPTS, TERMINAL, digest, object, text, problem } from './bridge-state.js';
import { hermesRequest, capabilities, runStatus } from './bridge-http.js';
import { snapshot } from './life-panel.js';

export const PROVIDER = 'xiaonuan-hermes';
export const MODEL = 'hermes';
export const CHANNEL = '/xiaonuan';
export const credentialFor = config => credentialRef('XIAONUAN_HERMES_' + digest(config.endpoint + '\0' + config.channel).slice(0, 24).toUpperCase());
export const inject = ['llm', 'credentials', 'connection', 'webServer'];

export function createBridge(credentials, { store = documentStore(), fetcher, pollMs = 1000 } = {}) {
  const admitted = new Map(), active = new Map();
  const lifetime = new AbortController();
  let saving = false;
  const getSettings = () => store.read('settings', DEFAULT_SETTINGS, settings);
  const getReceipts = () => store.read('receipts', EMPTY_RECEIPTS, receipts);
  async function connection(config, signal) {
    const credential = await credentials.resolve(credentialFor(config));
    if (!credential?.value || /[\r\n]/.test(credential.value)) problem('CREDENTIAL_REQUIRED');
    signal?.throwIfAborted();
    return (route, options = {}) => hermesRequest(config, credential.value, route, { signal, ...options }, fetcher);
  }
  async function record(id, mutate) {
    return store.update('receipts', EMPTY_RECEIPTS, receipts, doc => {
      if (!Object.hasOwn(doc.entries, id) && Object.keys(doc.entries).length >= 100) {
        const oldest = Object.entries(doc.entries).filter(([, row]) => TERMINAL.has(row.status)).sort((a, b) => a[1].at - b[1].at)[0];
        if (!oldest) problem('CAPACITY');
        delete doc.entries[oldest[0]];
      }
      doc.entries[id] = mutate(doc.entries[id]);
      return doc;
    });
  }
  async function updateStatus(id, status) {
    await record(id, old => {
      if (!old) problem('UNKNOWN_REQUEST');
      if (TERMINAL.has(old.status)) return old;
      return { ...old, status, at: Date.now() };
    });
  }
  function admit(agent, messages) {
    if (lifetime.signal.aborted) problem('STOPPED');
    if (admitted.size >= 64 && !admitted.has(agent.id)) problem('CAPACITY');
    const users = messages.filter(m => m.role === 'user' && m.source?.kind === 'user');
    if (!users.length) problem('USER_INPUT_REQUIRED');
    if (users.some(m => !m.id || m.content.some(b => b.type !== 'text'))) problem('TEXT_ONLY');
    const input = text(users.map(m => m.content.map(b => b.text).join('\n')).join('\n'));
    const ids = users.map(m => m.id).join('\0');
    admitted.set(agent.id, { input, requestId: digest(agent.id + '\0' + ids), at: Date.now() });
  }
  async function execute(sessionId, signal) {
    const turn = admitted.get(sessionId);
    if (!turn || Date.now() - turn.at > 3600000) problem('USER_INPUT_REQUIRED');
    if (saving || active.has(sessionId)) problem('BUSY');
    const operation = new AbortController();
    // Mark active before the first await, including configuration/credential reads.
    const job = { controller: operation, done: null };
    active.set(sessionId, job);
    const combined = AbortSignal.any([operation.signal, lifetime.signal, ...(signal ? [signal] : [])]);
    job.done = (async () => {
      const config = await getSettings();
      const deadline = AbortSignal.timeout(config.timeoutSeconds * 1000);
      const running = AbortSignal.any([combined, deadline]);
      const request = await connection(config, running);
      const endpointHash = digest(config.endpoint + '\0' + config.channel);
      const id = digest(endpointHash + '\0' + turn.requestId);
      let row;
      try {
        running.throwIfAborted();
        await capabilities(request);
        const document = await record(id, old => {
          if (old) {
            if (old.inputHash !== digest(turn.input) || old.endpointHash !== endpointHash) problem('CONFLICT');
            if (!old.runId || old.status === 'acknowledged') problem('UNKNOWN_SUBMISSION');
            return old;
          }
          return { session: digest(sessionId), inputHash: digest(turn.input), endpointHash, runId: null,
            status: 'submitting', at: Date.now() };
        });
        row = document.entries[id];
        if (!row.runId) {
          const result = await request('/v1/runs', { method: 'POST', key: id,
            body: { input: turn.input, session_id: 'xn-dsh-' + digest(config.channel + '\0' + sessionId).slice(0, 40) } });
          if (typeof result?.run_id !== 'string' || !/^[A-Za-z0-9_-]{1,200}$/.test(result.run_id)) problem('INVALID_RESPONSE');
          row = { ...row, runId: result.run_id, status: 'started', at: Date.now() };
          await record(id, () => row);
        }
        while (true) {
          running.throwIfAborted();
          const result = runStatus(await request('/v1/runs/' + row.runId), row.runId);
          if (result.status !== row.status) { await updateStatus(id, result.status); row.status = result.status; }
          if (result.status === 'completed') {
            if (!result.output.trim()) problem('EMPTY_RESPONSE');
            return result.output;
          }
          if (TERMINAL.has(result.status) || result.status === 'unknown') problem('HERMES_' + result.status.toUpperCase());
          await delay(pollMs, undefined, { signal: running });
        }
      } catch (error) {
        if (row?.runId && running.aborted && !TERMINAL.has(row.status)) {
          // Stop is a separate bounded request; aborting HTTP alone does not stop Hermes.
          try {
            const stop = await connection(config, AbortSignal.timeout(5000));
            await stop('/v1/runs/' + row.runId + '/stop', { method: 'POST', body: {} });
            await updateStatus(id, 'stop_requested');
          } catch { await updateStatus(id, 'unknown'); }
        } else if (row && !row.runId) await updateStatus(id, 'unknown');
        if (deadline.aborted) problem('TIMEOUT');
        if (combined.aborted) problem('CANCELLED');
        if (/^XIAONUAN_[A-Z_]+$/.test(error.message)) throw error;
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
    let result = runStatus(await request('/v1/runs/' + row.runId), row.runId);
    if (action === 'stop' && !TERMINAL.has(result.status)) {
      await request('/v1/runs/' + row.runId + '/stop', { method: 'POST', body: {} });
      result = { ...result, status: 'stop_requested' };
    }
    if (action === 'respond') {
      const control = result.controls.find(p => p.id === args.promptId && p.generation === args.generation);
      if (!control) problem('STALE_CONTROL');
      const body = { request_id: control.id, execution_generation: control.generation };
      if (control.kind === 'approval') {
        if (!['once', 'deny'].includes(args.choice)) problem('INVALID_INPUT');
        if (args.choice === 'once' && !control.canApprove) problem('NATIVE_APPROVAL_REQUIRED');
        body.choice = args.choice;
      } else body.answer = text(args.answer, 2000);
      await request('/v1/runs/' + row.runId + '/' + control.kind, { method: 'POST', body });
    }
    await updateStatus(id, result.status);
    // Original request/response text is never stored in the bridge receipt file.
    return { id, status: result.status, controls: result.controls, output: result.output };
  }
  async function rpc(endpoint, payload, signal, peer) {
    if (peer?.principal?.kind !== 'owner') problem('OWNER_REQUIRED');
    if (lifetime.signal.aborted) problem('STOPPED');
    const joined = AbortSignal.any([signal, lifetime.signal]);
    if (endpoint === 'settings') {
      object(payload, []);
      const config = await getSettings();
      return { config, credentialConfigured: (await credentials.describe(credentialFor(config))).configured };
    }
    if (endpoint === 'save') {
      object(payload, ['config', 'apiKey']);
      const candidate = settings(payload.config);
      if (payload.apiKey !== undefined && (typeof payload.apiKey !== 'string' || !payload.apiKey.trim()
          || payload.apiKey.length > 8192 || /[\r\n]/.test(payload.apiKey))) problem('INVALID_INPUT');
      if (active.size || saving) problem('BUSY');
      saving = true;
      try {
        const previous = await getSettings();
        if (candidate.revision !== previous.revision) problem('CONFIG_CONFLICT');
        const changing = candidate.endpoint !== previous.endpoint || candidate.channel !== previous.channel || payload.apiKey !== undefined;
        if (changing && Object.values((await getReceipts()).entries).some(row => !TERMINAL.has(row.status))) problem('UNRESOLVED_TASK');
        // Store the secret through the host's credential seam, never in JSON config.
        if (payload.apiKey !== undefined) await credentials.set(credentialFor(candidate), payload.apiKey);
        const value = await store.update('settings', DEFAULT_SETTINGS, settings, old => {
          if (old.revision !== candidate.revision) problem('CONFIG_CONFLICT');
          return { ...candidate, revision: old.revision + 1 };
        }, joined);
        return { config: value, credentialConfigured: (await credentials.describe(credentialFor(value))).configured };
      } finally { saving = false; }
    }
    if (endpoint === 'check') {
      object(payload, []);
      return capabilities(await connection(await getSettings(), joined));
    }
    if (endpoint === 'tasks') {
      object(payload, []);
      return Object.entries((await getReceipts()).entries).sort((a, b) => b[1].at - a[1].at)
        .map(([id, row]) => ({ id, status: row.status, at: row.at, hasRun: Boolean(row.runId) }));
    }
    if (endpoint === 'acknowledge') {
      object(payload, ['id', 'checkedInHermes']);
      if (!/^[a-f0-9]{64}$/.test(payload.id) || payload.checkedInHermes !== true || active.size) problem('INVALID_INPUT');
      await record(payload.id, old => {
        if (!old || !['submitting', 'unknown'].includes(old.status)) problem('CONFLICT');
        return { ...old, status: 'acknowledged', at: Date.now() };
      });
      return { acknowledged: true }; // Local reconciliation only, never a claim that Hermes stopped.
    }
    if (['inspect', 'stop', 'respond'].includes(endpoint)) {
      object(payload, ['id', 'promptId', 'generation', 'choice', 'answer']);
      return task(payload.id, endpoint, payload, joined);
    }
    if (endpoint === 'life') {
      object(payload, ['section', 'query', 'ref', 'offset']);
      const config = await getSettings();
      if (!config.lifeRoot) problem('LIFE_NOT_CONFIGURED');
      return snapshot({ stateRoot: config.lifeRoot, worldId: config.worldId }, new URLSearchParams(payload));
    }
    problem('UNKNOWN_METHOD');
  }
  return { admit, release: id => admitted.delete(id), execute, rpc,
    async dispose() { lifetime.abort(); admitted.clear(); await Promise.allSettled([...active.values()].map(job => job.done)); } };
}

export class HermesAdapter extends LlmAdapter {
  constructor(bridge) { super(); this.bridge = bridge; }
  providerInfo(provider) { return { id: provider, name: 'Hermes' }; }
  async listModels(provider) { return [{ provider, id: MODEL, name: 'Hermes · 日常对话', inputModalities: ['text'] }]; }
  async *stream(options) {
    if (options.purpose || options.model !== MODEL || !options.sessionId) problem('USER_INPUT_REQUIRED');
    const reply = await this.bridge.execute(options.sessionId, options.signal);
    options.signal?.throwIfAborted();
    yield { type: 'block-start', index: 0, blockType: 'text' };
    yield { type: 'text-delta', index: 0, text: reply };
    yield { type: 'block-end', index: 0, block: { type: 'text', text: reply } };
    yield { type: 'finish', reason: { kind: 'stop' } };
  }
}

export function apply(ctx) {
  const bridge = createBridge(ctx.credentials);
  ctx.provide('xiaonuanBridge'); ctx.set('xiaonuanBridge', bridge);
  ctx.effect(() => () => bridge.dispose());
  ctx.llm.registerAdapter([PROVIDER], new HermesAdapter(bridge));
  ctx.effect(() => ctx.connection.rpc.handle(CHANNEL, async (endpoint, payload, signal, peer) => {
    try { return { ok: true, value: await bridge.rpc(endpoint, payload, signal, peer) }; }
    catch (error) {
      const code = /^[A-Z_]+$/.test(error.code ?? '') ? error.code : 'OPERATION_FAILED';
      return { ok: false, error: { code, message: 'XIAONUAN_' + code, details: {} } };
    }
  }));
}
