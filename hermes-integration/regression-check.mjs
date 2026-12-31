import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
await mkdir(scratch, { recursive: true });
const sandbox = await mkdtemp(path.join(scratch, 'output-regression-'));
let failed = 0, passed = 0;
async function check(name, run) {
  try { await run(); passed++; console.log('PASS:', name); }
  catch (e) { failed++; console.error('FAIL:', name, e.message); }
}
try {
  await cp(path.join(root, 'mcp-server/dist'), path.join(sandbox, 'mcp-server/dist'), { recursive: true });
  await cp(path.join(root, 'mcp-server/package.json'), path.join(sandbox, 'mcp-server/package.json'));
  await cp(path.join(root, 'src'), path.join(sandbox, 'src'), { recursive: true });
  await mkdir(path.join(sandbox, 'config'));
  await cp(path.join(root, 'config/persona.example.json'), path.join(sandbox, 'config/persona.local.json'));
  await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
  const load = name => import(pathToFileURL(path.join(sandbox, 'mcp-server/dist', name)).href);
  const { PATHS } = await load('utils.js'), { registerXiaonuanTool } = await load('tools/xiaonuan.js');
  let xiaonuan; registerXiaonuanTool((_, h) => { xiaonuan = h; });
  for (const response of ['待办：整理资料。', '```js\nconst answer = 42;\n```']) {
    await check('D01: crisis ' + response.slice(0, 3), async () => {
      const r = await xiaonuan({ raw_query: '我不想活了，帮我整理一份待办', downstream_response: response });
      assert.equal(r.intent_type, 'task'); assert.equal(r.meta.risk_level, 'high');
      assert.notEqual(r.final_response, response); assert.match(r.final_response, /安全|紧急|专业|信任/); assert(r.final_response.includes(response));
    });
    await check('D01: ordinary ' + response.slice(0, 3), async () => {
      assert.equal((await xiaonuan({ raw_query: '帮我整理一份待办', downstream_response: response })).final_response, response);
    });
  }
  await check('Task and crisis decisions agree across gateways and shared engine', async () => {
    const { analyzeTurn } = await load('core.js'), { processGateway } = await load('empathic_gateway/processing/gateway.js'), { EmpathicGateway } = await load('empathic_gateway/gateway.js');
    const gw = new EmpathicGateway({ saveMemory: false });
    for (const [raw_query, expected] of [['请分析这个错误，每次都必须重新下载', 'none'], ['我不想活了，帮我整理一份待办', 'safety_protocol']]) {
      const { meta, trigger } = analyzeTurn(raw_query);
      assert.equal(trigger.intervention_type, expected); assert.deepEqual(meta.cognitive_distortions, []);
      for (const out of [processGateway(raw_query), await gw.processInput({ raw_query })]) {
        assert.equal(out.user_facing.intervention_type, expected);
        assert.deepEqual(out.downstream.meta.cognitive_distortions, meta.cognitive_distortions);
        assert.equal(out.downstream.meta.risk_level, meta.risk_level);
      }
    }
  });
  const { registerDataResources } = await load('resources/data.js'), resources = new Map();
  registerDataResources((def, h) => resources.set(def.uri, h));
  const topic = path.join(PATHS.memory, 'memory_topic');
  for (const st of ['', 'active', 'staging', 'archived']) {
    await mkdir(path.join(topic, st), { recursive: true });
    await writeFile(path.join(topic, st, `${st || 'legacy'}-only.md`), '# fixture');
  }
  await check('D02: recent topics discover all lifecycle locations', async () => {
    const res = await resources.get('data://memory/recent')(), names = res.items.find(r => r.type === 'topic').recent;
    for (const st of ['active', 'staging', 'archived', 'legacy']) assert(names.includes(st + '-only'));
    assert(!res.items.some(r => r.type === 'day'));
  });
  await check('D02: duplicate names, limit, directories and symlink files', async () => {
    for (const st of ['active', 'staging']) await writeFile(path.join(topic, st, 'zz-shared.md'), '# shared');
    await mkdir(path.join(topic, 'active/zzz-directory.md'));
    await symlink(path.join(topic, 'legacy-only.md'), path.join(topic, 'active/zzz-link.md'));
    const names = (await resources.get('data://memory/recent')()).items.find(r => r.type === 'topic').recent;
    assert.equal(names.length, 5); assert.equal(names.filter(n => n === 'zz-shared').length, 1); assert(!names.some(n => n.startsWith('zzz-')));
  });
  await check('D02: missing roots are empty; invalid lifecycle directory errors propagate', async () => {
    const { topicRecords } = await load('tools/memory.js');
    assert.deepEqual(await topicRecords(path.join(sandbox, 'absent-topic')), []);
    const invalid = path.join(sandbox, 'invalid-topic');
    await mkdir(invalid); await writeFile(path.join(invalid, 'active'), 'not a directory');
    await assert.rejects(topicRecords(invalid), /目录无效/);
    await rm(path.join(invalid, 'active')); await symlink(topic, path.join(invalid, 'active'), 'dir');
    await assert.rejects(topicRecords(invalid), /目录无效/);
  });
  const { detectCognitiveDistortions } = await load('empathic_gateway/emotion/cognitive_distortion.js');
  for (const input of ['代码不是空字符串', '不是这个接口，请查另一个', '如果请求失败就不重试', '要么使用缓存，要么请求接口', '文档示例：“我不是成功就是失败”'])
    await check('D03: ordinary ' + input, () => assert(!detectCognitiveDistortions(input).includes('black_white_thinking')));
  for (const input of ['我不是成功就是失败', '我觉得要么做到完美，要么我就是废物', '我完全没有任何优点'])
    await check('D03: extreme ' + input, () => assert(detectCognitiveDistortions(input).includes('black_white_thinking')));
  const { StorageManager } = await load('empathic_gateway/storage/storage_manager.js'), diagnosticDir = path.join(sandbox, 'diagnostics');
  const store = new StorageManager({ dbPath: diagnosticDir }), users = ['PRIVATE_ID_alice@example.test', 'PRIVATE_ID_bob@example.test'], pad = { pleasure: -0.8, arousal: 0.9, dominance: 0.1 };
  for (const u of users) {
    await store.saveEmotionTrajectory({ timestamp: Date.now(), user_id: u, pad_vector: pad }, u);
    await store.saveInterventionLog({ timestamp: Date.now(), user_id: u, trigger_reason: 'high_arousal', intervention_type: 'emotional_support', rewrite_intensity: 0.8 });
  }
  await check('D04: diagnostics persist stable distinct opaque identity', async () => {
    const tr = await readFile(path.join(diagnosticDir, 'trajectories.jsonl'), 'utf8'), iv = await readFile(path.join(diagnosticDir, 'interventions.jsonl'), 'utf8');
    assert(!tr.includes('PRIVATE_ID_') && !iv.includes('PRIVATE_ID_'));
    const ids = tr.trim().split('\n').map(l => JSON.parse(l).user_id);
    assert.notEqual(ids[0], ids[1]); assert.equal((await store.getInterventionLogs(users[0]))[0].user_id, ids[0]);
  });
  await check('D04: restart reads diagnostics and isolates users', async () => {
    const re = new StorageManager({ dbPath: diagnosticDir });
    for (const u of users) { assert.equal((await re.getEmotionTrajectory(u)).length, 1); assert.equal((await re.getInterventionLogs(u)).length, 1); }
    assert.equal((await re.getInterventionLogs('unknown')).length, 0);
  });
  await check('D04: old records remain queryable without rewriting history', async () => {
    const dir = path.join(sandbox, 'legacy-diagnostics'); await mkdir(dir);
    const old = JSON.stringify({ id: 1, timestamp: Date.now(), user_id: users[0], pad_vector: pad }) + '\n';
    await writeFile(path.join(dir, 'trajectories.jsonl'), old);
    const legacy = new StorageManager({ dbPath: dir });
    await legacy.saveEmotionTrajectory({ timestamp: Date.now(), pad_vector: pad }, users[0]);
    const recs = await legacy.getEmotionTrajectory(users[0]);
    assert.equal(recs.length, 2); assert.equal(recs[0].user_id, recs[1].user_id);
    const bytes = await readFile(path.join(dir, 'trajectories.jsonl'), 'utf8');
    assert(bytes.startsWith(old) && bytes.split(users[0]).length - 1 === 1);
  });
  const { registerIdentityTool } = await load('tools/identity.js'); let identity; registerIdentityTool((_, h) => { identity = h; });
  for (const name of ['', 0, null, '../escape', 'bad\0name'])
    await check('D05: validate name ' + JSON.stringify(name), async () => assert.rejects(identity({ type: 'self', name }), /参数 name 无效/));
  await check('D05: cold start self creates complete output and never overwrites identity', async () => {
    await rm(path.join(PATHS.identity, 'self'), { recursive: true, force: true });
    for (const r of await Promise.all([identity({ type: 'self' }), identity({ type: 'self', name: '小暖' })])) assert.match(r, /人格概述[\s\S]*灵魂系统定位/);
    const selfFile = path.join(PATHS.identity, 'self/李小暖.md');
    await writeFile(selfFile, '# Existing owner-edited self profile');
    assert.equal(await identity({ type: 'self', name: '小暖' }), '# Existing owner-edited self profile');
    assert.equal(await readFile(selfFile, 'utf8'), '# Existing owner-edited self profile');
  });
  await check('D05: unknown master and others remain absent', async () => {
    for (const type of ['master', 'others']) {
      await rm(path.join(PATHS.identity, type), { recursive: true, force: true });
      assert.match(await identity({ type }), /没有找到/);
      await assert.rejects(readFile(path.join(PATHS.identity, type, '李小暖.md')), { code: 'ENOENT' });
    }
  });
  const { Client } = await load('../node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js');
  const { StdioClientTransport } = await load('../node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js');
  const client = new Client({ name: 'output-regression', version: '1.0.0' });
  try {
    await client.connect(new StdioClientTransport({ command: process.execPath, args: [path.join(sandbox, 'mcp-server/dist/index.js')], cwd: sandbox, stderr: 'pipe' }));
    await check('D01/D04: real MCP stdio crisis output and private diagnostic id', async () => {
      const resp = await client.callTool({ name: 'xiaonuan', arguments: { raw_query: '我不想活了，帮我整理一份待办', downstream_response: '待办：整理资料。', context_meta: { user_id: 'STDIO_PRIVATE_MARKER' } } });
      assert(!resp.isError); const res = JSON.parse(resp.content[0].text);
      assert.match(res.final_response, /你现在安全吗/); assert(res.final_response.includes('待办：整理资料。'));
      for (const f of ['interventions.jsonl', 'trajectories.jsonl']) assert(!(await readFile(path.join(sandbox, 'mcp-server/gateway_data', f), 'utf8')).includes('STDIO_PRIVATE_MARKER'));
    });
    await check('D02: real MCP resource returns lifecycle topics', async () => {
      const names = JSON.parse((await client.readResource({ uri: 'data://memory/recent' })).contents[0].text).items.find(r => r.type === 'topic').recent;
      assert(names.includes('active-only') && names.includes('archived-only'));
    });
    await check('D05: real MCP rejects invalid names and cold-starts self', async () => {
      for (const name of ['', 0, '../escape']) assert.equal((await client.callTool({ name: 'get_identity', arguments: { type: 'self', name } })).isError, true);
      await rm(path.join(PATHS.identity, 'self'), { recursive: true });
      const res = await client.callTool({ name: 'get_identity', arguments: { type: 'self' } });
      assert(!res.isError); assert.match(res.content[0].text, /人格概述[\s\S]*灵魂系统定位/);
    });
  } finally { await client.close(); }
} finally { await rm(sandbox, { recursive: true, force: true }); }
console.log(JSON.stringify({ passed, failed }));
if (failed) process.exitCode = 1;
