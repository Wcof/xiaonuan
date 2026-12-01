import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const scratch = path.join(root, '.tmp/soul-regression');
await fs.mkdir(scratch, { recursive: true });
const run = await fs.mkdtemp(path.join(scratch, 'memory-layers-'));
const stamp = Date.parse('2026-12-01T04:00:00Z') / 1000;
async function sandbox(name) {
    const home = path.join(run, name);
    await fs.mkdir(path.join(home, 'mcp-server'), { recursive: true });
    await fs.cp(path.join(root, 'mcp-server/dist'), path.join(home, 'mcp-server/dist'), { recursive: true });
    await fs.cp(path.join(root, 'mcp-server/package.json'), path.join(home, 'mcp-server/package.json'));
    await fs.cp(path.join(root, 'src'), path.join(home, 'src'), { recursive: true });
    await fs.mkdir(path.join(home, 'config'));
    await fs.cp(path.join(root, 'config/persona.example.json'), path.join(home, 'config/persona.yaml'));
    await fs.symlink(path.join(root, 'mcp-server/node_modules'), path.join(home, 'mcp-server/node_modules'), 'dir');
    let handler;
    const tool = await import(pathToFileURL(path.join(home, 'mcp-server/dist/tools/xiaonuan.js')).href);
    tool.registerXiaonuanTool((_, fn) => { handler = fn; });
    const memory = path.join(home, 'data/memory');
    return { home, memory, call: (marker, day = 0) => handler({
        raw_query: `reglayer anchor ${marker} 我有点难过。`, downstream_response: '我在，慢慢说。',
        context_meta: { user_id: 'synthetic-regression', timestamp: stamp + day * 86400 }
    }) };
}
async function snapshot(s, kind) {
    const dir = path.join(s.memory, `memory_${kind}`);
    const names = (await fs.readdir(dir).catch(e => { if (e.code === 'ENOENT') return []; throw e; }))
        .filter(name => name.endsWith('.md')).sort();
    return Promise.all(names.map(async name => ({ name, content: await fs.readFile(path.join(dir, name), 'utf8') })));
}
try {
    const cold = await sandbox('cold-concurrency');
    const concurrent = await Promise.all(Array.from({ length: 20 }, (_, i) => cold.call(`COLD_${i}`)));
    assert(concurrent.every(output => output.memory_saved), 'cold concurrent calls must initialize once and persist');
    assert.equal(((await snapshot(cold, 'day'))[0].content.match(/^## 2026-12-01/gm) ?? []).length, 20);
    const s = await sandbox('week');
    for (let i = 0; i < 6; i++) await s.call(`DAY_${i + 1}`, i);
    assert.equal((await snapshot(s, 'week')).length, 0, 'six days must remain below threshold');
    await s.call('DAY_7', 6);
    let weeks = await snapshot(s, 'week');
    assert.equal(weeks.length, 1, 'seven native day files must generate a week');
    for (let i = 1; i <= 7; i++) assert(weeks[0].content.includes(`DAY_${i}`), `week must retain DAY_${i}`);
    const weekFile = path.join(s.memory, 'memory_week', weeks[0].name);
    await fs.appendFile(weekFile, '\n## Summary\nMANUAL_SUMMARY_KEEP\n');
    await s.call('DAY_7_LATEST', 6);
    weeks = await snapshot(s, 'week');
    assert(weeks[0].content.includes('DAY_7_LATEST'), 'same-period aggregate must refresh');
    assert(weeks[0].content.includes('MANUAL_SUMMARY_KEEP'), 'refresh must preserve unrelated sections');
    assert.equal((weeks[0].content.match(/\*\*Event\*\*: reglayer anchor DAY_1 /g) ?? []).length, 1, 'refresh must not duplicate source events');
    await s.call('SAME_SECOND_EVENT', 6);
    await s.call('SAME_SECOND_EVENT', 6);
    const duplicatedWeek = (await snapshot(s, 'week'))[0].content;
    assert.equal((duplicatedWeek.match(/\*\*Event\*\*: reglayer anchor SAME_SECOND_EVENT /g) ?? []).length, 2,
        'independent identical events in the same second must both survive aggregation');
    await s.call('REFRESH_DUPLICATES', 6);
    assert.equal(((await snapshot(s, 'week'))[0].content.match(/\*\*Event\*\*: reglayer anchor SAME_SECOND_EVENT /g) ?? []).length, 2);

    for (const [name, lower, count, upper] of [['month', 'week', 4, 'month'], ['year', 'month', 12, 'year']]) {
        const layer = await sandbox(name);
        await layer.call('seed', 6);
        const native = (await snapshot(layer, 'day'))[0].content;
        const dir = path.join(layer.memory, `memory_${lower}`);
        const key = i => lower === 'week' ? `2026-W${45 + i}` : `2026-${String(i).padStart(2, '0')}`;
        for (let i = 1; i < count; i++) await fs.writeFile(path.join(dir, key(i) + '.md'), native.replaceAll('seed', `${name}_SOURCE_${i}`));
        await layer.call('below', 6);
        assert.equal((await snapshot(layer, upper)).length, 0, `${name} below threshold`);
        await fs.writeFile(path.join(dir, key(count) + '.md'), native.replaceAll('seed', `${name}_SOURCE_${count}`));
        await layer.call('threshold', 6);
        const output = await snapshot(layer, upper);
        assert.equal(output.length, 1, `${name} must be generated from native lower files`);
        for (let i = 1; i <= count; i++) assert(output[0].content.includes(`${name}_SOURCE_${i}`));
        await fs.appendFile(path.join(dir, key(count) + '.md'), '\n## 2026-12-07 14:00:00\n- **Event**: LATEST_SOURCE\n');
        await layer.call('refresh', 6);
        assert((await snapshot(layer, upper))[0].content.includes('LATEST_SOURCE'), `${name} must refresh`);
    }

    const failed = await sandbox('failure');
    const blockedDay = path.join(failed.memory, 'memory_day', '2026-12-01.md');
    await fs.mkdir(blockedDay, { recursive: true });
    const receipt = await failed.call('WRITE_FAILURE');
    assert.equal(receipt.memory_saved, false, 'failed Markdown must not claim full persistence');
    assert.equal(receipt.memory_persistence.day.status, 'failed');
    assert.equal(receipt.memory_persistence.candidate.status, 'saved', 'candidate JSONL success must remain visible');
    assert.equal((await fs.stat(blockedDay)).isDirectory(), true, 'failure must preserve existing object');
    console.log('PASS: native 7/4/12 layers, incremental refresh, preserved sections, deduplication, accurate persistence receipts');
} finally {
    await fs.rm(run, { recursive: true, force: true });
}
