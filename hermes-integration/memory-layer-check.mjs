import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
await fs.mkdir(scratch, { recursive: true });
const run = await fs.mkdtemp(path.join(scratch, 'memory-layers-')), stamp = Date.parse('2026-12-01T04:00:00Z') / 1000;
async function sandbox(name) {
  const home = path.join(run, name);
  await fs.mkdir(path.join(home, 'mcp-server'), { recursive: true });
  await fs.cp(path.join(root, 'mcp-server/dist'), path.join(home, 'mcp-server/dist'), { recursive: true });
  await fs.cp(path.join(root, 'mcp-server/package.json'), path.join(home, 'mcp-server/package.json'));
  await fs.cp(path.join(root, 'src'), path.join(home, 'src'), { recursive: true });
  await fs.mkdir(path.join(home, 'config'));
  await fs.cp(path.join(root, 'config/persona.example.json'), path.join(home, 'config/persona.yaml'));
  await fs.symlink(path.join(root, 'mcp-server/node_modules'), path.join(home, 'mcp-server/node_modules'), 'dir');
  let handler; (await import(pathToFileURL(path.join(home, 'mcp-server/dist/tools/xiaonuan.js')).href)).registerXiaonuanTool((_, fn) => { handler = fn; });
  const memory = path.join(home, 'data/memory');
  return { home, memory, call: (marker, day = 0) => handler({ raw_query: `reglayer anchor ${marker} 我有点难过。`, downstream_response: '我在，慢慢说。', context_meta: { user_id: 'synthetic-regression', timestamp: stamp + day * 86400 } }) };
}
async function snapshot(s, kind) {
  const dir = path.join(s.memory, `memory_${kind}`), names = (await fs.readdir(dir).catch(e => { if (e.code === 'ENOENT') return []; throw e; })).filter(n => n.endsWith('.md')).sort();
  return Promise.all(names.map(async name => ({ name, content: await fs.readFile(path.join(dir, name), 'utf8') })));
}
try {
  const cold = await sandbox('cold-concurrency');
  assert((await Promise.all(Array.from({ length: 20 }, (_, i) => cold.call(`COLD_${i}`)))).every(o => o.memory_saved));
  assert.equal(((await snapshot(cold, 'day'))[0].content.match(/^## 2026-12-01/gm) ?? []).length, 20);
  const s = await sandbox('week');
  for (let i = 0; i < 6; i++) await s.call(`DAY_${i + 1}`, i);
  assert.equal((await snapshot(s, 'week')).length, 0);
  await s.call('DAY_7', 6);
  let weeks = await snapshot(s, 'week');
  assert.equal(weeks.length, 1);
  for (let i = 1; i <= 7; i++) assert(weeks[0].content.includes(`DAY_${i}`));
  await fs.appendFile(path.join(s.memory, 'memory_week', weeks[0].name), '\n## Summary\nMANUAL_SUMMARY_KEEP\n');
  await s.call('DAY_7_LATEST', 6); weeks = await snapshot(s, 'week');
  assert(weeks[0].content.includes('DAY_7_LATEST') && weeks[0].content.includes('MANUAL_SUMMARY_KEEP'));
  assert.equal((weeks[0].content.match(/\*\*Event\*\*: reglayer anchor DAY_1 /g) ?? []).length, 1);
  await s.call('SAME_SECOND_EVENT', 6); await s.call('SAME_SECOND_EVENT', 6);
  assert.equal(((await snapshot(s, 'week'))[0].content.match(/\*\*Event\*\*: reglayer anchor SAME_SECOND_EVENT /g) ?? []).length, 2);
  await s.call('REFRESH_DUPLICATES', 6);
  assert.equal(((await snapshot(s, 'week'))[0].content.match(/\*\*Event\*\*: reglayer anchor SAME_SECOND_EVENT /g) ?? []).length, 2);
  for (const [name, lower, count, upper] of [['month', 'week', 4, 'month'], ['year', 'month', 12, 'year']]) {
    const layer = await sandbox(name); await layer.call('seed', 6);
    const native = (await snapshot(layer, 'day'))[0].content, dir = path.join(layer.memory, `memory_${lower}`);
    const key = i => lower === 'week' ? `2026-W${45 + i}` : `2026-${String(i).padStart(2, '0')}`;
    for (let i = 1; i < count; i++) await fs.writeFile(path.join(dir, key(i) + '.md'), native.replaceAll('seed', `${name}_SOURCE_${i}`));
    await layer.call('below', 6); assert.equal((await snapshot(layer, upper)).length, 0);
    await fs.writeFile(path.join(dir, key(count) + '.md'), native.replaceAll('seed', `${name}_SOURCE_${count}`));
    await layer.call('threshold', 6); const out = await snapshot(layer, upper);
    assert.equal(out.length, 1); for (let i = 1; i <= count; i++) assert(out[0].content.includes(`${name}_SOURCE_${i}`));
    await fs.appendFile(path.join(dir, key(count) + '.md'), '\n## 2026-12-07 14:00:00\n- **Event**: LATEST_SOURCE\n');
    await layer.call('refresh', 6); assert((await snapshot(layer, upper))[0].content.includes('LATEST_SOURCE'));
  }
  const failed = await sandbox('failure'), blockedDay = path.join(failed.memory, 'memory_day', '2026-12-01.md');
  await fs.mkdir(blockedDay, { recursive: true });
  const rec = await failed.call('WRITE_FAILURE');
  assert.equal(rec.memory_saved, false); assert.equal(rec.memory_persistence.day.status, 'failed');
  assert.equal(rec.memory_persistence.candidate.status, 'saved'); assert.equal((await fs.stat(blockedDay)).isDirectory(), true);
  console.log('PASS: native 7/4/12 layers, incremental refresh, preserved sections, deduplication, accurate persistence receipts');
} finally { await fs.rm(run, { recursive: true, force: true }); }
