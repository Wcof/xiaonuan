import { open } from 'node:fs/promises';
import { isAbsolute, join } from 'node:path';

export const name = 'xiaonuan-life-panel';
const sections = ['overview', 'activities', 'diaries', 'self_versions', 'sources', 'dialogue', 'outbox'];
const loopback = address => ['127.0.0.1', '::1', '::ffff:127.0.0.1', '[::1]'].includes(address);
const fail = code => { throw Object.assign(new Error(code), { code }); };

async function readBounded(path, limit) {
  const file = await open(path, 'r');
  try {
    if (!(await file.stat()).isFile() || (await file.stat()).size > limit) fail('INVALID_ARCHIVE');
    const bytes = Buffer.alloc(limit + 1);
    let total = 0;
    while (total <= limit) {
      const { bytesRead } = await file.read(bytes, total, bytes.length - total, total);
      if (!bytesRead) break;
      total += bytesRead;
    }
    if (total > limit) fail('INVALID_ARCHIVE');
    return JSON.parse(bytes.subarray(0, total).toString('utf8'));
  } finally { await file.close(); }
}

export async function snapshot(config, query, now = Date.now() / 1000) {
  if (!isAbsolute(config.stateRoot ?? '') || !/^[A-Za-z0-9_-]{1,64}$/.test(config.worldId ?? '')) fail('INVALID_CONFIG');
  if ([...query.keys()].some(k => !['section', 'query', 'ref', 'offset'].includes(k))) fail('INVALID_QUERY');
  const section = query.get('section') ?? 'overview';
  const search = query.get('query') ?? '';
  const ref = query.get('ref') ?? '';
  const offsetText = query.get('offset') ?? '0';
  if (!sections.includes(section) || search.length > 200 || ref.length > 80 || !/^\d{1,4}$/.test(offsetText)) fail('INVALID_QUERY');
  const offset = Number(offsetText);
  if (offset > 2000) fail('INVALID_QUERY');
  const [state, policy] = await Promise.all([
    readBounded(join(config.stateRoot, 'life/state.json'), 16000000),
    readBounded(join(config.stateRoot, 'life.json'), 64000),
  ]);
  if (state.version !== 1 || state.world_id !== config.worldId || policy.world_id !== config.worldId
      || state.owner !== policy.owner) fail('WORLD_MISMATCH');
  if (sections.slice(1).some(k => !Array.isArray(state[k])) || !Number.isFinite(state.updated_at)) fail('INVALID_ARCHIVE');
  const legacyUnknown = state.unknown_cost === true;
  const overview = {
    worldId: state.world_id, enabled: policy.enabled === true, paused: Boolean(state.paused) || legacyUnknown,
    plan: state.active?.plan ?? '', wakeAt: state.wake_at, energy: state.energy,
    lastError: state.last_error ?? (legacyUnknown ? 'tool_result_unknown' : null), updatedAt: state.updated_at,
    stale: policy.enabled === true && now - state.updated_at > 120,
    counts: Object.fromEntries(sections.slice(1).map(k => [k, state[k].length])),
  };
  if (section === 'overview') return { overview, items: [], total: 0, offset: 0 };
  const fields = {
    activities: ['id', 'kind', 'status', 'error', 'plan', 'refs', 'started_at', 'ended_at'],
    diaries: ['date', 'text', 'refs', 'ref', 'at'], self_versions: ['text', 'refs', 'at'],
    sources: ['ref', 'source_kind', 'text', 'origin', 'status', 'refs', 'at'],
    dialogue: ['turn_id', 'user', 'assistant', 'at'],
    outbox: ['id', 'status', 'refs', 'created_at', 'message_id'],
  };
  const rows = [...state[section]].reverse().map(row => {
    if (!row || typeof row !== 'object' || Array.isArray(row)) fail('INVALID_ARCHIVE');
    return Object.fromEntries(fields[section].filter(k => Object.hasOwn(row, k)).map(k => [k, row[k]]));
  }).filter(row => (!ref || row.ref === ref) && (!search || JSON.stringify(row).toLowerCase().includes(search.toLowerCase())));
  return { overview, items: rows.slice(offset, offset + 20), total: rows.length, offset };
}

export function route(config, webServer) {
  return async (req, res) => {
    const reply = (status, value) => {
      res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store',
        'x-content-type-options': 'nosniff', 'cross-origin-resource-policy': 'same-origin' });
      res.end(JSON.stringify(value));
    };
    try {
      const origin = new URL(webServer.getOrigin());
      if (!loopback(webServer.host) || !loopback(req.socket.remoteAddress) || req.headers.host !== origin.host
          || req.headers['x-xiaonuan-read'] !== '1' || req.headers['x-forwarded-for'] || req.headers.forwarded
          || (req.headers.origin && req.headers.origin !== origin.origin)
          || req.headers['sec-fetch-site'] !== 'same-origin') return reply(403, { error: 'LOCAL_ONLY' });
      if (req.method !== 'GET') return reply(405, { error: 'READ_ONLY' });
      const url = new URL(req.url, origin);
      if (url.origin !== origin.origin || url.pathname !== '/api/xiaonuan-life') return reply(400, { error: 'INVALID_QUERY' });
      reply(200, await snapshot(config, url.searchParams));
    } catch (error) {
      const code = error.code === 'ENOENT' ? 'ARCHIVE_UNAVAILABLE'
        : ['INVALID_CONFIG', 'INVALID_QUERY', 'WORLD_MISMATCH'].includes(error.code) ? error.code : 'INVALID_ARCHIVE';
      reply(code === 'INVALID_QUERY' ? 400 : 503, { error: code });
    }
  };
}

export function apply(ctx, config = {}) {
  if (config.enabled !== true) return;
  if (!isAbsolute(config.stateRoot ?? '') || !/^[A-Za-z0-9_-]{1,64}$/.test(config.worldId ?? '')) fail('INVALID_CONFIG');
  ctx.inject(['webServer'], child => {
    if (!loopback(child.webServer.host)) fail('LOCAL_ONLY');
    child.effect(() => child.webServer.register({ kind: 'exact', path: '/api/xiaonuan-life', handler: route(config, child.webServer) }));
  });
}
