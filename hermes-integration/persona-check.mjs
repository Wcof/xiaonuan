import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { loadPersona, validatePersona } from '../mcp-server/dist/persona.js';

const root = fileURLToPath(new URL('..', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
await mkdir(scratch, { recursive: true });
const sandbox = await mkdtemp(path.join(scratch, 'persona-setup-'));
try {
  await cp(path.join(root, 'mcp-server/dist'), path.join(sandbox, 'mcp-server/dist'), { recursive: true });
  await cp(path.join(root, 'mcp-server/package.json'), path.join(sandbox, 'mcp-server/package.json'));
  await cp(path.join(root, 'init-persona.mjs'), path.join(sandbox, 'init-persona.mjs'));
  await mkdir(path.join(sandbox, 'config'));
  await cp(path.join(root, 'config/persona.example.json'), path.join(sandbox, 'config/persona.example.json'));
  const privateFile = path.join(sandbox, 'config/persona.yaml'), privateMarker = 'PRIVATE_PERSONA_MUST_NOT_BE_IMPORTED';
  await writeFile(privateFile, `private: ${privateMarker}\n`);
  const memories = path.join(sandbox, 'data/existing-memory.txt');
  await mkdir(path.dirname(memories)); await writeFile(memories, 'DO_NOT_RESET_MEMORY');
  const localFile = path.join(sandbox, 'config/persona.local.json');
  const run = input => spawnSync(process.execPath, [path.join(sandbox, 'init-persona.mjs')], { input, encoding: 'utf8', timeout: 15000, cwd: root });
  const answers = ['新伙伴', '阿禾', '读书伙伴', '温和、好奇', '先听我说，需要建议时再分析。', '测试使用者', 'Invalid/Zone', 'Europe/London'];
  let res = run([...answers, 'no', ''].join('\n'));
  assert.equal(res.status, 0, res.stderr); assert.match(res.stdout, /时区无效/); await assert.rejects(stat(localFile), { code: 'ENOENT' });
  assert.notEqual(run('未完成的名字\n').status, 0); await assert.rejects(stat(localFile), { code: 'ENOENT' });
  res = run([...answers, 'yes', ''].join('\n')); assert.equal(res.status, 0, res.stderr);
  const original = await readFile(localFile, 'utf8'), persona = await loadPersona(sandbox);
  assert.equal(persona.ai.name, '新伙伴'); assert.deepEqual(persona.ai.personality, ['温和', '好奇']);
  assert.equal(persona.master.name, '测试使用者'); assert.equal(persona.master.timezone, 'Europe/London');
  assert(!original.includes(privateMarker) && ((await stat(localFile)).mode & 0o777) === 0o600);
  assert.notEqual(run([...answers, 'yes', ''].join('\n')).status, 0);
  assert.equal(await readFile(localFile, 'utf8'), original); assert.equal(await readFile(privateFile, 'utf8'), `private: ${privateMarker}\n`);
  assert.equal(await readFile(memories, 'utf8'), 'DO_NOT_RESET_MEMORY');
  await writeFile(localFile, '{broken'); await assert.rejects(loadPersona(sandbox), /Invalid config\/persona.local.json/);
  await writeFile(localFile, JSON.stringify({ ...persona, master: { ...persona.master, timezone: 'Invalid/Zone' } }));
  await assert.rejects(loadPersona(sandbox), /Invalid config\/persona.local.json/);
  const base = JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8'));
  assert.deepEqual(Object.keys(validatePersona(base).ai).filter(k => ['voice', 'signatures', 'avoid', 'facts'].includes(k)), []);
  const l1 = { voice: ['纯任务时直接给结果。'], signatures: [{ text: '小反驳', default: '场景不合适就不出现', max_per_conversation: 1, scenes: ['闲聊'] }],
    avoid: [{ rule: '不连续反问', instead: ['说出判断', '给一个具体选项'] }], facts: [{ fact: '没检索到的往事坦白说想不起来，不否认、不编。', when: '被问到旧事时' }] };
  const ok = validatePersona({ ...base, ai: { ...base.ai, ...l1 } });
  assert.deepEqual(ok.ai.avoid, l1.avoid); assert.deepEqual(ok.ai.facts, l1.facts);
  for (const patch of [{ voice: 'x' }, { voice: Array(7).fill('a') }, { voice: ['a'.repeat(121)] }, { avoid: [{ rule: 'r', instead: ['only one'] }] }, { avoid: [{ rule: 'r', instead: ['a', 'b', 'c', 'd'] }] },
    { signatures: [{ ...l1.signatures[0], max_per_conversation: 4 }] }, { signatures: [{ ...l1.signatures[0], max_per_conversation: 1.5 }] }, { signatures: [{ text: 't', max_per_conversation: 1, scenes: ['s'] }] },
    { signatures: [{ ...l1.signatures[0], scenes: [] }] }, { facts: [{ fact: 'f' }] }, { facts: [{ fact: 'f', when: 'w', extra: 1 }] },
    { voice: Array(6).fill('长'.repeat(120)), facts: Array(6).fill({ fact: '长'.repeat(80), when: '长'.repeat(40) }), avoid: Array(6).fill({ rule: '长'.repeat(80), instead: Array(3).fill('长'.repeat(80)) }) }])
    assert.throws(() => validatePersona({ ...base, ai: { ...base.ai, ...patch } }), /Invalid persona field|exceeds/);
  console.log('PASS: L1 optional fields and new persona onboarding');
} finally { await rm(sandbox, { recursive: true, force: true }); }
