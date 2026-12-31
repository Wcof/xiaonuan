import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, readdir, rm, symlink, writeFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
await mkdir(scratch, { recursive: true });
const sandbox = await mkdtemp(path.join(scratch, 'topic-'));
try {
  await cp(path.join(root, 'mcp-server/dist'), path.join(sandbox, 'mcp-server/dist'), { recursive: true });
  await cp(path.join(root, 'mcp-server/package.json'), path.join(sandbox, 'mcp-server/package.json'));
  await cp(path.join(root, 'src'), path.join(sandbox, 'src'), { recursive: true });
  await mkdir(path.join(sandbox, 'config'), { recursive: true });
  await cp(path.join(root, 'config/persona.example.json'), path.join(sandbox, 'config/persona.yaml'));
  await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
  const load = name => import(pathToFileURL(path.join(sandbox, 'mcp-server/dist', name)).href), handlers = {};
  const register = (def, h) => { handlers[def.name] = h; };
  (await load('tools/xiaonuan.js')).registerXiaonuanTool(register);
  (await load('tools/memory.js')).registerMemoryTool(register);
  const topicRoot = path.join(sandbox, 'data/memory/memory_topic');
  const records = async () => {
    const rows = [];
    for (const state of ['staging', 'active', 'archived'])
      for (const file of await readdir(path.join(topicRoot, state)).catch(() => []))
        if (file.endsWith('.md')) rows.push({ state, file, content: await readFile(path.join(topicRoot, state, file), 'utf8') });
    return rows;
  };
  const start = Date.parse('2026-11-01T10:00:00Z') / 1000;
  const invoke = (ev, off) => handlers.xiaonuan({ raw_query: `regtopic anchor ${ev} 我有点难过。`, downstream_response: `记录这次进展：${ev}。`, context_meta: { user_id: 'topic-regression', timestamp: start + off * 86400 } });
  await invoke('EV_A', 0); await invoke('EV_B', 1);
  let rows = await records();
  assert.equal(rows.length, 1); assert(rows[0].content.includes('EV_A') && rows[0].content.includes('EV_B') && rows[0].content.includes('**Occurrences**: 2'));
  await invoke('EV_C', 3); rows = await records(); assert.equal(rows.length, 1); assert.equal(rows[0].state, 'active'); assert(rows[0].content.includes('**Occurrences**: 3'));
  await invoke('EV_D', 4); rows = await records();
  assert.equal(rows.length, 1); assert.equal(rows[0].state, 'active');
  assert(['EV_A', 'EV_B', 'EV_C', 'EV_D'].every(ev => rows[0].content.includes(ev)) && rows[0].content.includes('**Occurrences**: 4'));
  const topicName = rows[0].file.slice(0, -3);
  assert.equal(await handlers.get_memory({ type: 'topic', date: topicName }), rows[0].content);
  assert((await handlers.get_memory({ type: 'topic' })).includes(topicName));

  const activeFile = path.join(topicRoot, 'active', rows[0].file), archivedFile = path.join(topicRoot, 'archived', rows[0].file);
  const archived = rows[0].content.replace('**Status**: active', '**Status**: archived');
  await writeFile(archivedFile, archived); await writeFile(path.join(topicRoot, 'legacy-note.md'), '# Legacy topic\nPreserved legacy record.\n');
  assert.equal(await handlers.get_memory({ type: 'topic', date: topicName, state: 'archived' }), archived);
  assert((await handlers.get_memory({ type: 'topic', date: 'legacy-note' })).includes('Preserved legacy record.'));
  assert((await handlers.get_memory({ type: 'topic', state: 'archived' })).includes(topicName));
  assert((await handlers.get_memory({ type: 'topic' })).includes('[active, archived]'));
  for (const date of ['', '../private', 'active/topic', 'active\\topic', '\0']) await assert.rejects(handlers.get_memory({ type: 'topic', date }), /date/);
  await assert.rejects(handlers.get_memory({ type: 'topic', state: '../outside' }), /state/);
  await assert.rejects(handlers.get_memory({ type: 'week', state: 'active' }), /state/);

  for (const raw_query of ['家人 健康 我有点难过。', '工作 进展 我有点难过。'])
    await handlers.xiaonuan({ raw_query, downstream_response: '请继续说。', context_meta: { user_id: 'topic-regression', timestamp: start } });
  const chinese = (await records()).filter(r => r.content.includes('家人 健康') || r.content.includes('工作 进展'));
  assert.equal(chinese.length, 2); assert.notEqual(chinese[0].file, chinese[1].file);

  const before = await readFile(activeFile, 'utf8'), lockFile = path.join(topicRoot, `${topicName}.lock`);
  await writeFile(lockFile, 'held-by-regression');
  const busy = await invoke('EV_BUSY', 5);
  assert.equal(busy.memory_persistence.topic.status, 'failed'); assert.equal(busy.memory_saved, false);
  assert.equal(await readFile(activeFile, 'utf8'), before); assert.equal(await readFile(lockFile, 'utf8'), 'held-by-regression');
  await rm(lockFile);
  await writeFile(path.join(topicRoot, 'staging', `${topicName}.md`), before.replace('**Status**: active', '**Status**: staging').replace('EV_D', 'EV_SPLIT'));
  await invoke('EV_E', 6);
  rows = (await records()).filter(r => r.file === `${topicName}.md` && r.state !== 'archived');
  assert.equal(rows.length, 1); assert.equal(rows[0].state, 'active');
  assert(['EV_A', 'EV_B', 'EV_C', 'EV_D', 'EV_SPLIT', 'EV_E'].every(ev => rows[0].content.includes(ev)));
  assert.equal(await readFile(archivedFile, 'utf8'), archived);

  const latest = await readFile(activeFile, 'utf8');
  await invoke('EV_MULTILINE\n## Summary\nnot-a-section', 7); await invoke('EV_AFTER_MULTILINE', 8);
  const ml = await handlers.get_memory({ type: 'topic', date: topicName });
  assert(['EV_MULTILINE', 'not-a-section', 'EV_AFTER_MULTILINE', 'EV_A'].every(ev => ml.includes(ev)) && ml.length > latest.length);
  const countBefore = Number(ml.match(/\*\*Occurrences\*\*:\s*(\d+)/)[1]);
  await Promise.all([invoke('EV_PARALLEL_A', 9), invoke('EV_PARALLEL_B', 9)]);
  const par = await handlers.get_memory({ type: 'topic', date: topicName });
  assert(par.includes('EV_PARALLEL_A') && par.includes('EV_PARALLEL_B') && Number(par.match(/\*\*Occurrences\*\*:\s*(\d+)/)[1]) === countBefore + 2);
  const malformed = path.join(topicRoot, 'staging', 'topic_emotion_malformed_anchor.md');
  await writeFile(malformed, 'Existing unparseable bytes must not be overwritten.\n');
  const failed = await handlers.xiaonuan({ raw_query: 'malformed anchor EV_INVALID 我有点难过。', downstream_response: '请继续说。', context_meta: { timestamp: start } });
  assert.equal(failed.memory_persistence.topic.status, 'failed'); assert.equal(failed.memory_saved, false);
  assert.equal(await readFile(malformed, 'utf8'), 'Existing unparseable bytes must not be overwritten.\n');

  const repIn = { raw_query: 'repeat anchor EV_SAME 我有点难过。', downstream_response: '请继续说。', context_meta: { user_id: 'topic-regression', timestamp: start } };
  await handlers.xiaonuan(repIn); await handlers.xiaonuan(repIn);
  const repName = 'topic_emotion_repeat_anchor', rep = await handlers.get_memory({ type: 'topic', date: repName });
  assert(rep.includes('**Occurrences**: 2') && (rep.match(/^## \d{4}-\d{2}-\d{2}(?:[ T]|$)/gm) || []).length === 2);
  await writeFile(path.join(topicRoot, 'active', `${repName}.md`), rep); await handlers.xiaonuan(repIn);
  const merged = await handlers.get_memory({ type: 'topic', date: repName });
  assert(merged.includes('**Occurrences**: 3') && (merged.match(/^## \d{4}-\d{2}-\d{2}(?:[ T]|$)/gm) || []).length === 3);
  console.log('PASS: topic lifecycle, promotion, legacy/archive reads, Chinese keys, lock safety, merge, multiline, concurrency, duplicates');
} finally { await rm(sandbox, { recursive: true, force: true }); }
