#!/usr/bin/env node
import { readFile, lstat, mkdir, open, link, unlink } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const project = fileURLToPath(new URL('.', import.meta.url));

export async function initializePersona(root, input = process.stdin, output = process.stdout) {
  const target = path.join(root, 'config/persona.local.json');
  try {
    await lstat(target);
    throw new Error('已有本地人格配置；请编辑现有文件，初始化不会覆盖它。');
  } catch (error) { if (error.code !== 'ENOENT') throw error; }
  let validatePersona;
  try { ({ validatePersona } = await import(pathToFileURL(path.join(root, 'mcp-server/dist/persona.js')).href)); }
  catch { throw new Error('请先在 mcp-server 运行 npm ci 和 npm run build，再初始化人格。'); }
  // A new identity starts from a neutral template, never from the owner's private configuration.
  const persona = validatePersona(JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8')));
  const lines = createInterface({ input, terminal: false });
  const iterator = lines[Symbol.asyncIterator]();
  const ask = async (label, fallback = '', limit = 200) => {
    for (;;) {
      output.write(`${label}${fallback ? ` [${fallback}]` : ''}：`);
      const answer = await iterator.next();
      if (answer.done) throw new Error('输入已结束；未保存人格。');
      const value = answer.value.trim() || fallback;
      if (value && value.length <= limit) return value;
      output.write(`请输入 1 至 ${limit} 个字符。\n`);
    }
  };
  try {
    output.write('为你创建独立伙伴。这里只保存人格与称呼，不导入旧记忆，也不收集 API 密钥。\n');
    persona.ai.name = await ask('伙伴叫什么名字', '', 80);
    persona.ai.nickname = await ask('平时怎样称呼它', persona.ai.name, 80);
    persona.ai.role = await ask('它的角色', persona.ai.role);
    for (;;) {
      const value = await ask('性格关键词，使用逗号或顿号分隔', persona.ai.personality.join('、'));
      const items = value.split(/[,，、]/u).map(x => x.trim()).filter(Boolean);
      if (items.length > 0 && items.length <= 8) { persona.ai.personality = items; break; }
      output.write('请输入 1 至 8 个性格关键词。\n');
    }
    persona.ai.guidance.push(await ask('你希望怎样相处', '自然交流，需要做事时直接帮忙。'));
    persona.master.name = await ask('它怎样称呼你，可使用化名', '使用者', 80);
    persona.master.nickname = [persona.master.name];
    for (;;) {
      const zone = await ask('你的 IANA 时区', 'Asia/Shanghai', 80);
      try { new Intl.DateTimeFormat('en', { timeZone: zone }); persona.master.timezone = zone; break; }
      catch { output.write('时区无效，例如 Asia/Shanghai、Europe/London。\n'); }
    }
    const validated = validatePersona(persona);
    output.write(`\n伙伴：${validated.ai.name}（${validated.ai.nickname}）\n角色：${validated.ai.role}\n` +
      `性格：${validated.ai.personality.join('、')}\n相处方式：${validated.ai.guidance.at(-1)}\n` +
      `你的称呼：${validated.master.name}\n时区：${validated.master.timezone}\n` +
      '确认后保存本地人格。基础人格参数沿用中性模板，可在文件中进一步编辑。\n');
    const confirmed = await ask('保存？输入 yes 保存，其他输入取消', 'no', 20);
    if (!['yes', 'y', '是'].includes(confirmed.toLowerCase())) {
      output.write('已取消，未写入配置。\n');
      return null;
    }
    await mkdir(path.dirname(target), { recursive: true, mode: 0o700 });
    const temporary = `${target}.${randomUUID()}.tmp`;
    const file = await open(temporary, 'wx', 0o600);
    try {
      try {
        await file.writeFile(JSON.stringify(validated, null, 2) + '\n', 'utf8');
        await file.sync();
      } finally { await file.close(); }
      // Atomic publication with exclusive destination: concurrent setup cannot replace an identity.
      await link(temporary, target);
    } finally { await unlink(temporary); }
    output.write(`已保存：${target}\n可直接运行 python3 -m xiaonuan_core，通过标准输入传入 {"text":"你好"} 预览单轮上下文。\n如选用 Hermes，在目标服务器运行 python3 hermes-integration/install.py，默认准备基础和邮箱 skills，账号授权单独完成。\n已安装的 Hermes 实例需重新安装才采用新人格。本次初始化没有安装宿主或扩展。\n`);
    return target;
  } finally { lines.close(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  if (process.argv.includes('--help')) {
    console.log('用法：node init-persona.mjs\n交互创建 config/persona.local.json；不覆盖已有配置，不安装宿主或启动服务。');
  } else if (process.argv.length > 2) {
    console.error('不支持的参数；请使用 --help 查看用法。'); process.exitCode = 1;
  } else {
    try { await initializePersona(project); }
    catch (error) { console.error(error.code === 'EEXIST' ? '配置已由另一个初始化过程创建，未覆盖。' : error.message); process.exitCode = 1; }
  }
}
