import { createHash, randomUUID } from 'node:crypto';
import { constants } from 'node:fs';
import { mkdir, open, rename, unlink } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export function problem(code) { throw Object.assign(new Error(`XIAONUAN_${code}`), { code }); }
export const digest = value => createHash('sha256').update(value).digest('hex');
export function object(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value)
      || Object.keys(value).some(key => !keys.includes(key))) problem('INVALID_INPUT');
}
export function text(value, max = 200000) {
  if (typeof value !== 'string' || !value.trim() || value.length > max || value.includes('\0')) problem('INVALID_INPUT');
  return value;
}
export const DEFAULT_SETTINGS = Object.freeze({ version: 1, revision: 0, endpoint: 'http://127.0.0.1:8642',
  channel: 'desktop-owner', timeoutSeconds: 300, lifeRoot: '', worldId: 'companion' });
export function settings(value) {
  object(value, Object.keys(DEFAULT_SETTINGS));
  if (Object.keys(value).length !== Object.keys(DEFAULT_SETTINGS).length || value.version !== 1
      || !Number.isSafeInteger(value.revision) || value.revision < 0) problem('INVALID_CONFIG');
  let url;
  try { url = new URL(text(value.endpoint, 2048)); } catch { problem('INVALID_CONFIG'); }
  if (url.username || url.password || url.search || url.hash
      || !['https:', 'http:'].includes(url.protocol)
      || (url.protocol === 'http:' && !['127.0.0.1', '[::1]'].includes(url.hostname))
      || !/^\/(?:p\/[A-Za-z0-9_-]+\/?)?$/.test(url.pathname)) problem('INVALID_ENDPOINT');
  if (!/^[a-zA-Z0-9_-]{1,64}$/.test(value.channel) || !/^[a-zA-Z0-9_-]{1,64}$/.test(value.worldId)
      || !Number.isInteger(value.timeoutSeconds) || value.timeoutSeconds < 30 || value.timeoutSeconds > 1800
      || typeof value.lifeRoot !== 'string' || value.lifeRoot.length > 4096
      || (value.lifeRoot && !path.isAbsolute(value.lifeRoot))) problem('INVALID_CONFIG');
  return { ...value, endpoint: url.href.replace(/\/$/, '') };
}
export function bridgeDirectory(env = process.env) {
  if (env.DSH_HOME && !path.isAbsolute(env.DSH_HOME)) problem('HOME_MUST_BE_ABSOLUTE');
  return path.join(env.DSH_HOME || path.join(os.homedir(), '.dsh'), 'xiaonuan', 'bridge');
}

// Short transactions only: no network or model execution while holding this lock.
export function documentStore(directory = bridgeDirectory()) {
  const queues = new Map(), waiting = new Map();
  const target = name => {
    if (!['settings', 'receipts'].includes(name)) problem('INVALID_INPUT');
    return path.join(directory, name + '.json');
  };
  async function read(name, initial, validate) {
    let handle;
    try {
      handle = await open(target(name), constants.O_RDONLY | constants.O_NOFOLLOW);
      const info = await handle.stat();
      if (!info.isFile() || info.size > 2000000) problem('STATE_UNAVAILABLE');
      return validate(JSON.parse(await handle.readFile('utf8')));
    } catch (error) {
      if (error.code === 'ENOENT') return structuredClone(initial);
      problem('STATE_UNAVAILABLE');
    } finally { await handle?.close(); }
  }
  async function write(name, initial, validate, mutate, signal) {
    signal?.throwIfAborted();
    await mkdir(directory, { recursive: true, mode: 0o700 });
    const file = target(name), temporary = `${file}.${randomUUID()}.tmp`;
    let lock;
    try { lock = await open(file + '.lock', 'wx', 0o600); } catch { problem('STATE_BUSY'); }
    try {
      await lock.writeFile(JSON.stringify({ pid: process.pid, at: Date.now() }));
      const next = validate(mutate(await read(name, initial, validate)));
      const body = JSON.stringify(next) + '\n';
      if (Buffer.byteLength(body) > 2000000) problem('CAPACITY');
      signal?.throwIfAborted();
      const handle = await open(temporary, 'wx', 0o600);
      try { await handle.writeFile(body); await handle.sync(); } finally { await handle.close(); }
      signal?.throwIfAborted();
      await rename(temporary, file);
      if (process.platform !== 'win32') {
        const dir = await open(directory, 'r');
        try { await dir.sync(); } finally { await dir.close(); }
      }
      return next;
    } finally {
      await unlink(temporary).catch(e => { if (e.code !== 'ENOENT') throw e; });
      await lock.close(); await unlink(file + '.lock');
    }
  }
  function update(name, initial, validate, mutate, signal) {
    if ((waiting.get(name) ?? 0) >= 32) problem('STATE_BUSY');
    waiting.set(name, (waiting.get(name) ?? 0) + 1);
    const result = (queues.get(name) ?? Promise.resolve()).then(() => write(name, initial, validate, mutate, signal));
    const tail = result.catch(() => {}).finally(() => {
      waiting.set(name, waiting.get(name) - 1);
      if (queues.get(name) === tail) { queues.delete(name); waiting.delete(name); }
    });
    queues.set(name, tail);
    return result;
  }
  return { read, update };
}

export const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'interrupted', 'acknowledged']);
export const EMPTY_RECEIPTS = { version: 1, entries: {} };
const STATES = new Set([...TERMINAL, 'submitting', 'unknown', 'queued', 'started', 'running', 'waiting_for_approval', 'stop_requested', 'stopping']);
export function receipts(value) {
  object(value, ['version', 'entries']);
  if (value.version !== 1 || !value.entries || typeof value.entries !== 'object' || Array.isArray(value.entries)
      || Object.keys(value.entries).length > 100) problem('INVALID_STATE');
  for (const [id, row] of Object.entries(value.entries)) {
    object(row, ['session', 'inputHash', 'endpointHash', 'runId', 'status', 'at']);
    if (!/^[a-f0-9]{64}$/.test(id) || !/^[a-f0-9]{64}$/.test(row.inputHash)
        || !/^[a-f0-9]{64}$/.test(row.endpointHash) || !/^[a-f0-9]{64}$/.test(row.session)
        || !STATES.has(row.status) || !Number.isSafeInteger(row.at) || row.at < 0
        || (row.runId !== null && !/^[A-Za-z0-9_-]{1,200}$/.test(row.runId))) problem('INVALID_STATE');
  }
  return value;
}
