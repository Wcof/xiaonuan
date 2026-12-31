import { createHash, randomUUID } from 'node:crypto';
import { mkdir, open, rename, unlink } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export const NEEDS = ['listen', 'comfort', 'advice', 'action', 'auto'];
export const KINDS = ['experience', 'preference', 'unfinished'];
const MAX_BYTES = 400000;

export function fail(code) { throw new Error(`XIAONUAN_${code}`); }
export function short(value, max = 500) {
  if (typeof value !== 'string' || !value.trim() || value.length > max) fail('INVALID_TEXT');
  return value.trim();
}
function exact(value, fields) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || Object.keys(value).sort().join('|') !== fields.sort().join('|')) fail('INVALID_STATE');
}
export function validateState(value) {
  exact(value, ['version', 'memories', 'preference']);
  if (value.version !== 1 || !NEEDS.includes(value.preference) || !value.memories || typeof value.memories !== 'object' || Array.isArray(value.memories)) fail('INVALID_STATE');
  const entries = Object.entries(value.memories);
  if (entries.length > 100) fail('CAPACITY');
  for (const [k, item] of entries) {
    short(k, 80); exact(item, ['text', 'kind', 'updatedAt']); short(item.text);
    if (!KINDS.includes(item.kind) || !Number.isFinite(item.updatedAt) || item.updatedAt < 0) fail('INVALID_STATE');
  }
  return value;
}
export function resolveStateDir(env = process.env) {
  const base = env.DSH_HOME?.trim();
  if (base && !path.isAbsolute(base)) fail('HOME_MUST_BE_ABSOLUTE');
  return path.join(base || path.join(os.homedir(), '.dsh'), 'xiaonuan');
}
export const statePath = (stateDir, agentId) => path.join(stateDir, `${createHash('sha256').update(short(agentId, 200)).digest('hex')}.json`);

export function createStore(stateDir = resolveStateDir()) {
  async function load(agentId) {
    try {
      const h = await open(statePath(stateDir, agentId), 'r');
      try { if ((await h.stat()).size > MAX_BYTES) fail('STATE_TOO_LARGE'); return validateState(JSON.parse(await h.readFile('utf8'))); }
      finally { await h.close(); }
    } catch (e) { if (e.code === 'ENOENT') return { version: 1, preference: 'auto', memories: {} }; fail('STATE_UNAVAILABLE'); }
  }
  async function update(agentId, mutate, signal) {
    const file = statePath(stateDir, agentId), tmp = `${file}.${randomUUID()}.tmp`;
    signal?.throwIfAborted();
    await mkdir(stateDir, { recursive: true, mode: 0o700 });
    let lock;
    try { lock = await open(`${file}.lock`, 'wx', 0o600); } catch { fail('STATE_BUSY'); }
    try {
      await lock.writeFile(JSON.stringify({ pid: process.pid, createdAt: Date.now() }));
      signal?.throwIfAborted();
      const st = validateState(mutate(await load(agentId))), body = JSON.stringify(st) + '\n';
      if (Buffer.byteLength(body) > MAX_BYTES) fail('STATE_TOO_LARGE');
      signal?.throwIfAborted();
      const out = await open(tmp, 'wx', 0o600);
      try { await out.writeFile(body); await out.sync(); } finally { await out.close(); }
      await rename(tmp, file);
      if (process.platform !== 'win32') { const dir = await open(stateDir, 'r'); try { await dir.sync(); } finally { await dir.close(); } }
      return st;
    } finally {
      await unlink(tmp).catch(e => { if (e.code !== 'ENOENT') throw e; });
      await lock.close(); await unlink(`${file}.lock`);
    }
  }
  return { load, update };
}

export const listState = state => Object.entries(state.memories).sort((a, b) => b[1].updatedAt - a[1].updatedAt).map(([key, it]) => ({ key, ...it }));
