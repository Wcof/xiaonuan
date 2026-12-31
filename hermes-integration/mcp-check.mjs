import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, readdir, writeFile, symlink } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
await mkdir(scratch, { recursive: true });
const sandbox = await mkdtemp(path.join(scratch, 'mcp-'));
try {
  await cp(path.join(root, 'mcp-server/dist'), path.join(sandbox, 'mcp-server/dist'), { recursive: true });
  await cp(path.join(root, 'mcp-server/package.json'), path.join(sandbox, 'mcp-server/package.json'));
  await cp(path.join(root, 'src'), path.join(sandbox, 'src'), { recursive: true });
  const tpl = JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8'));
  await mkdir(path.join(sandbox, 'config'), { recursive: true });
  const personaFile = path.join(sandbox, 'config/persona.yaml');
  await writeFile(personaFile, JSON.stringify(tpl));
  await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
  const load = name => import(pathToFileURL(path.join(sandbox, 'mcp-server/dist', name)).href);
  assert.equal((await load('utils.js')).projectRoot, sandbox);
  const { SourceAdapter } = await load('empathic_gateway/adapters/source_adapter.js'), ad = new SourceAdapter();
  await ad.initialize();
  assert.equal(ad.getPersona().name, tpl.ai.name); assert(ad.getSecurityPolicy().sealed_paths.length > 0);
  const custom = structuredClone(tpl);
  Object.assign(custom.ai, { name: '回归小暖', nickname: '测试昵称' });
  custom.ai.traits.agreeableness = 0.91; custom.ai.tone_templates.default = '[配置语气]{response}';
  const customJson = JSON.stringify(custom); await writeFile(personaFile, customJson);
  await mkdir(path.join(sandbox, 'fixture'));
  await writeFile(path.join(sandbox, 'fixture/soul_base.md'), '```json\n{"agreeableness_delta": +0.02}\n```\n```json\n{"agreeableness":0.9,"neuroticism":2,"unknown":0.1}\n```\n```json\n{"tone_templates":{"default":"温暖，{response}","bad":3}}\n```');
  for (const n of ['master_base.md', 'memory_base.md', 'SKILL.md']) await cp(path.join(sandbox, 'src', n), path.join(sandbox, 'fixture', n));
  const fx = new SourceAdapter({ srcPath: path.join(sandbox, 'fixture') }); await fx.initialize();
  assert.equal(fx.getPersona().name, '回归小暖'); assert.equal(fx.getPersona().traits.agreeableness, 0.91); assert.equal(fx.getPersona().traits.neuroticism, 0.3);
  assert(!('unknown' in fx.getPersona().traits) && fx.getPersona().tone_templates.default === '[配置语气]{response}' && !('bad' in fx.getPersona().tone_templates));
  for (const bad of [customJson.replace('"agreeableness":0.91', '"agreeableness":2'), customJson.replace('"default":"[配置语气]{response}"', '"default":3'), 'ai: [broken']) {
    await writeFile(personaFile, bad); await assert.rejects(new SourceAdapter().initialize(), /Invalid config\/persona.yaml/);
  }
  await writeFile(personaFile, customJson);
  const barrel = await load('empathic_gateway/index.js');
  assert.equal(Object.keys(barrel).length, 40);
  for (const sub of ['emotion', 'rewriting', 'storage', 'hooks', 'adapters', 'security']) assert(Object.keys(await load(`empathic_gateway/${sub}/index.js`)).length > 0);
  const { EmpathicGateway } = barrel;
  await new EmpathicGateway().processInput({ raw_query: '我难过，私人标记_DO_NOT_LOG' });
  const folder = path.join(sandbox, 'mcp-server/gateway_data');
  for (const f of await readdir(folder)) assert(!(await readFile(path.join(folder, f), 'utf8')).includes('DO_NOT_LOG'));
  let handler; (await load('tools/xiaonuan.js')).registerXiaonuanTool((_, fn) => { handler = fn; });
  const code = '```js\nconsole.log("code stays intact");\n```', res = await handler({ raw_query: '帮我查看时间_PRIVATE_INPUT', downstream_response: code });
  assert.equal(res.intent_type, 'task'); assert(res.final_response.includes(code));
  const dollarCode = "```js\nconst out = s.replace(/(\\w+)/g, '$& ($1) $$ $` $\\'');\n```";
  for (const q of ['我很无助，安慰我', '我好崩溃好难过，帮我看这段正则']) {
    const out = (await handler({ raw_query: q, downstream_response: dollarCode })).final_response;
    assert(out.includes(dollarCode) && !out.includes('{response}') && /(?:^|\n)```js\n/.test(out));
  }
  assert((await handler({ raw_query: '我很伤心，安慰我', downstream_response: '可用 `s.replace(/a/, "$&")` 与 `$$`' })).final_response.includes('`s.replace(/a/, "$&")` 与 `$$`'));
  assert((await handler({ raw_query: '你是谁？', downstream_response: '下游回答' })).final_response.includes('回归小暖'));
  assert.equal((await handler({ raw_query: '帮我翻译“你是谁”', downstream_response: 'Who are you?' })).final_response, 'Who are you?');
  assert.equal((await handler({ raw_query: '我很难过，先别给建议，听我说', downstream_response: '你想从哪里开始说？' })).final_response, '你想从哪里开始说？');
  assert((await handler({ raw_query: '我很无助，安慰我', downstream_response: '你愿意聊聊现在的处境吗？' })).final_response.includes('[测试昵称]'));
  const logs = await readFile(path.join(sandbox, 'logs/mcp_tool.log'), 'utf8');
  assert(!logs.includes('PRIVATE_INPUT') && !logs.includes('code stays intact') && !(await readdir(path.join(sandbox, 'mcp-server'))).includes('data'));
  console.log('PASS: cwd-independent paths, source loading, default redaction, MCP diagnostic privacy, code preservation');
} finally { await rm(sandbox, { recursive: true, force: true }); }
