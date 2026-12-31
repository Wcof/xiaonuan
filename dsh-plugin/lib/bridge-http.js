import { attributionHeaders } from '@deepseek-ai/dsh-llm';
import { problem } from './bridge-state.js';

export async function hermesRequest(config, token, route, { method = 'GET', body, key, signal } = {}, fetcher = fetch) {
  if (!/^\/v1\/(?:capabilities|runs(?:\/[A-Za-z0-9_-]{1,200}(?:\/(?:stop|approval|clarify))?)?)$/.test(route)) problem('INVALID_ROUTE');
  const timeout = AbortSignal.timeout(15000), combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const headers = { ...attributionHeaders(), Authorization: `Bearer ${token}`, 'Content-Type': 'application/json',
    'X-Hermes-Session-Key': `agent:main:xiaonuan:dm:${config.channel}`, ...(key ? { 'Idempotency-Key': key } : {}) };
  try {
    const resp = await fetcher(config.endpoint + route, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), signal: combined, redirect: 'error' });
    if (!resp.ok) {
      await resp.body?.cancel();
      problem(resp.status === 401 || resp.status === 403 ? 'HERMES_AUTH' : resp.status === 409 ? 'HERMES_CONFLICT' : 'HERMES_HTTP');
    }
    if (!resp.headers.get('content-type')?.includes('application/json')) problem('INVALID_RESPONSE');
    const reader = resp.body.getReader(), chunks = [];
    let size = 0;
    try {
      while (true) {
        const ch = await reader.read(); if (ch.done) break;
        if ((size += ch.value.byteLength) > 1000000) problem('RESPONSE_TOO_LARGE');
        chunks.push(ch.value);
      }
    } finally { await reader.cancel().catch(() => {}); }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch (e) {
    if (signal?.aborted) problem('CANCELLED');
    if (timeout.aborted) problem('TIMEOUT');
    if (/^XIAONUAN_[A-Z_]+$/.test(e.message)) throw e;
    problem('HERMES_UNAVAILABLE');
  }
}

export async function capabilities(request) {
  const val = await request('/v1/capabilities');
  if (val?.object !== 'hermes.api_server.capabilities' || val.platform !== 'hermes-agent' || val.auth?.required !== true
      || !['run_submission', 'run_status', 'run_stop'].every(k => val.features?.[k] === true)) problem('HERMES_INCOMPATIBLE');
  return { connected: true, platform: val.platform };
}

export function runStatus(value, runId) {
  const ok = ['queued', 'started', 'running', 'stopping', 'waiting_for_approval', 'completed', 'failed', 'cancelled', 'interrupted', 'unknown'];
  const controls = value?.pending_controls ?? [];
  if (!value || value.run_id !== runId || !ok.includes(value.status) || !Array.isArray(controls) || controls.length > 20) problem('INVALID_RESPONSE');
  return {
    runId, status: value.status, output: typeof value.output === 'string' && value.output.length <= 200000 ? value.output : '',
    controls: controls.filter(p => p && ['approval', 'clarify'].includes(p.kind)).map(p => {
      const gen = p.execution_generation ?? value.execution_generation;
      if (typeof p.prompt_id !== 'string' || !p.prompt_id || p.prompt_id.length > 200 || !Number.isSafeInteger(gen) || gen < 0
          || (p.choices !== undefined && (!Array.isArray(p.choices) || p.choices.length > 100 || p.choices.some(c => typeof c !== 'string' || c.length > 2000)))) problem('INVALID_RESPONSE');
      const display = [...new Set([p.question, p.description, p.command, ...(p.kind === 'clarify' ? p.choices ?? [] : [])].filter(x => typeof x === 'string' && x.trim()))].join('\n');
      return { kind: p.kind, id: p.prompt_id, generation: gen, text: display.slice(0, 4000),
               canApprove: !p.edit && display.length > 0 && display.length <= 4000 && (p.choices === undefined || p.choices.includes('once')) };
    }),
  };
}
