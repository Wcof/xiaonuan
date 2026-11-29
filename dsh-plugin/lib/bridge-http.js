import { attributionHeaders } from '@deepseek-ai/dsh-llm';
import { problem } from './bridge-state.js';

// Never follow a redirect carrying the Hermes credential to another authority.
export async function hermesRequest(config, token, route, { method = 'GET', body, key, signal } = {}, fetcher = fetch) {
  if (!/^\/v1\/(?:capabilities|runs(?:\/[A-Za-z0-9_-]{1,200}(?:\/(?:stop|approval|clarify))?)?)$/.test(route)) problem('INVALID_ROUTE');
  const timeout = AbortSignal.timeout(15000);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  const headers = { ...attributionHeaders(), Authorization: `Bearer ${token}`, 'Content-Type': 'application/json',
    'X-Hermes-Session-Key': `agent:main:xiaonuan:dm:${config.channel}` };
  if (key) headers['Idempotency-Key'] = key;
  let response;
  try {
    response = await fetcher(config.endpoint + route, { method, headers, body: body === undefined ? undefined : JSON.stringify(body),
      signal: combined, redirect: 'error' });
    if (!response.ok) {
      await response.body?.cancel();
      problem(response.status === 401 || response.status === 403 ? 'HERMES_AUTH'
        : response.status === 409 ? 'HERMES_CONFLICT' : 'HERMES_HTTP');
    }
    if (!response.headers.get('content-type')?.includes('application/json')) problem('INVALID_RESPONSE');
    const reader = response.body.getReader();
    const chunks = []; let size = 0;
    try {
      while (true) {
        const chunk = await reader.read(); if (chunk.done) break;
        size += chunk.value.byteLength;
        if (size > 1000000) problem('RESPONSE_TOO_LARGE');
        chunks.push(chunk.value);
      }
    } finally { await reader.cancel().catch(() => {}); }
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch (error) {
    if (signal?.aborted) problem('CANCELLED');
    if (timeout.aborted) problem('TIMEOUT');
    if (/^XIAONUAN_[A-Z_]+$/.test(error.message)) throw error;
    problem('HERMES_UNAVAILABLE');
  }
}

export async function capabilities(request) {
  const value = await request('/v1/capabilities');
  if (value?.object !== 'hermes.api_server.capabilities' || value.platform !== 'hermes-agent'
      || value.auth?.required !== true
      || !['run_submission', 'run_status', 'run_stop'].every(key => value.features?.[key] === true)) problem('HERMES_INCOMPATIBLE');
  return { connected: true, platform: value.platform };
}

export function runStatus(value, runId) {
  const accepted = ['queued', 'started', 'running', 'stopping', 'waiting_for_approval', 'completed', 'failed', 'cancelled', 'interrupted', 'unknown'];
  if (!value || value.run_id !== runId || !accepted.includes(value.status)) problem('INVALID_RESPONSE');
  const controls = value.pending_controls ?? [];
  if (!Array.isArray(controls) || controls.length > 20) problem('INVALID_RESPONSE');
  return { runId, status: value.status,
    output: typeof value.output === 'string' && value.output.length <= 200000 ? value.output : '',
    controls: controls.filter(p => p && ['approval', 'clarify'].includes(p.kind)).map(p => {
      const generation = p.execution_generation ?? value.execution_generation;
      if (typeof p.prompt_id !== 'string' || !p.prompt_id || p.prompt_id.length > 200
          || !Number.isSafeInteger(generation) || generation < 0
          || (p.choices !== undefined && (!Array.isArray(p.choices) || p.choices.length > 100
            || p.choices.some(choice => typeof choice !== 'string' || choice.length > 2000)))) problem('INVALID_RESPONSE');
      const parts = [p.question, p.description, p.command,
        ...(p.kind === 'clarify' ? p.choices ?? [] : [])].filter(x => typeof x === 'string' && x.trim());
      const display = [...new Set(parts)].join('\n');
      // Edited-file approvals require the native diff UI; a generic text button
      // cannot imply the user reviewed a patch they have never been shown.
      return { kind: p.kind, id: p.prompt_id, generation,
        text: display.slice(0, 4000), canApprove: !p.edit && display.length > 0 && display.length <= 4000
          && (p.choices === undefined || p.choices.includes('once')) };
    }) };
}
