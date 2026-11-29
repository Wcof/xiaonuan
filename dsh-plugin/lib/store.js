import { createHash, randomUUID } from 'node:crypto';
import { mkdir, open, rename, unlink } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export const NEEDS = ['listen', 'comfort', 'advice', 'action', 'auto'];
export const KINDS = ['experience', 'preference', 'unfinished'];
const MAX_BYTES = 400000;

export function fail(code) {
  // Only stable codes cross the tool/log boundary, never private file contents.
  throw new Error(`XIAONUAN_${code}`);
}

export function short(value, max = 500) {
  if (typeof value !== 'string' || !value.trim() || value.length > max) fail('INVALID_TEXT');
  return value.trim();
}

function exact(value, fields) {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).sort().join('|') !== fields.sort().join('|')) fail('INVALID_STATE');
}

export function validateState(value) {
  exact(value, ['version', 'memories', 'preference']);
  if (value.version !== 1 || !NEEDS.includes(value.preference) || !value.memories ||
      typeof value.memories !== 'object' || Array.isArray(value.memories)) fail('INVALID_STATE');
  const entries = Object.entries(value.memories);
  if (entries.length > 100) fail('CAPACITY');
  for (const [key, item] of entries) {
    short(key, 80);
    exact(item, ['text', 'kind', 'updatedAt']);
    short(item.text);
    if (!KINDS.includes(item.kind) || !Number.isFinite(item.updatedAt) || item.updatedAt < 0) fail('INVALID_STATE');
  }
  return value;
}

export function resolveStateDir(env = process.env) {
  const base = env.DSH_HOME?.trim();
  if (base && !path.isAbsolute(base)) fail('HOME_MUST_BE_ABSOLUTE');
  return path.join(base || path.join(os.homedir(), '.dsh'), 'xiaonuan');
}

export function statePath(stateDir, agentId) {
  const id = short(agentId, 200);
  return path.join(stateDir, `${createHash('sha256').update(id).digest('hex')}.json`);
}

export function createStore(stateDir = resolveStateDir()) {
  async function load(agentId) {
    try {
      const handle = await open(statePath(stateDir, agentId), 'r');
      try {
        if ((await handle.stat()).size > MAX_BYTES) fail('STATE_TOO_LARGE');
        return validateState(JSON.parse(await handle.readFile('utf8')));
      } finally { await handle.close(); }
    } catch (error) {
      if (error.code === 'ENOENT') return { version: 1, preference: 'auto', memories: {} };
      fail('STATE_UNAVAILABLE');
    }
  }

  async function update(agentId, mutate, signal) {
    const file = statePath(stateDir, agentId);
    signal?.throwIfAborted();
    await mkdir(stateDir, { recursive: true, mode: 0o700 });
    // Exclusive across processes, fail closed. A crash leaves a visible lock;
    // operators inspect it before removal instead of racing a guessed timeout.
    let lock;
    try { lock = await open(`${file}.lock`, 'wx', 0o600); }
    catch { fail('STATE_BUSY'); }
    const temporary = `${file}.${randomUUID()}.tmp`;
    try {
      await lock.writeFile(JSON.stringify({ pid: process.pid, createdAt: Date.now() }));
      signal?.throwIfAborted();
      const state = validateState(mutate(await load(agentId)));
      const body = JSON.stringify(state) + '\n';
      if (Buffer.byteLength(body) > MAX_BYTES) fail('STATE_TOO_LARGE');
      signal?.throwIfAborted();
      const output = await open(temporary, 'wx', 0o600);
      try { await output.writeFile(body); await output.sync(); }
      finally { await output.close(); }
      await rename(temporary, file);
      if (process.platform !== 'win32') {
        const dir = await open(stateDir, 'r');
        try { await dir.sync(); } finally { await dir.close(); }
      }
      return state;
    } finally {
      await unlink(temporary).catch(error => { if (error.code !== 'ENOENT') throw error; });
      await lock.close();
      await unlink(`${file}.lock`);
    }
  }
  return { load, update };
}

export function listState(state) {
  return Object.entries(state.memories).sort((a, b) => b[1].updatedAt - a[1].updatedAt)
    .map(([key, item]) => ({ key, ...item }));
}
