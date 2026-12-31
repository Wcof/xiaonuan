#!/usr/bin/env node
import { readFile, lstat, mkdir, open, link, unlink } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import { createInterface } from 'node:readline';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const project = fileURLToPath(new URL('.', import.meta.url));

export async function initializePersona(root, input = process.stdin, output = process.stdout) {
  const target = path.join(root, 'config/persona.local.json');
  try { await lstat(target); throw new Error('已有本地人格配置；请编辑现有文件，初始化不会覆盖它。'); }
  catch (e) { if (e.code !== 'ENOENT') throw e; }
  let validatePersona;
  try { ({ validatePersona } = await import(pathToFileURL(path.join(root, 'mcp-server/dist/persona.js')).href)); }
  catch { throw new Error('请先在 mcp-server 运行 npm ci 和 npm run build，再初始化人格。'); }
  const persona = validatePersona(JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8')));
  const lines = createInterface({ input, terminal: false }), it = lines[Symbol.asyncIterator]();
  const ask = async (label, fallback = '', limit = 200) => {
    for (;;) {
      output.write(`${label}${fallback ? ` [${fallback}]` : ''}：`);
      const ans = await it.next();
      if (ans.done) throw new Error('输入已结束；未保存人格。');
      const v = ans.value.trim() || fallback;
      if (v && v.length <= limit) return v;
      output.write(`请输入 1 至 ${limit} 个字符。\n`);
    }
  };
  try {
    output.write('为你创建独立伙伴。这里只保存人格与称呼，不导入旧记忆，也不收集 API 密钥。\n');
    persona.ai.name = await ask('伙伴叫什么名字', '', 80);
    persona.ai.nickname = await ask('平时怎样称呼它', persona.ai.name, 80);
    persona.ai.role = await ask('它的角色', persona.ai.role);
    for (;;) {
      const items = (await ask('性格关键词，使用逗号或顿号分隔', persona.ai.personality.join('、'))).split(/[,，、]/u).map(x => x.trim()).filter(Boolean);
      if (items.length > 0 && items.length <= 8) { persona.ai.personality = items; break; }
      output.write('请输入 1 至 8 个性格关键词。\n');
    }
    persona.ai.guidance.push(await ask('你希望怎样相处', '自然交流，需要做事时直接帮忙。'));
    persona.master.name = await ask('它怎样称呼你，可使用化名', '使用者', 80); persona.master.nickname = [persona.master.name];
    for (;;) {
      const zone = await ask('你的 IANA 时区', 'Asia/Shanghai', 80);
      try { new Intl.DateTimeFormat('en', { timeZone: zone }); persona.master.timezone = zone; break; }
      catch { output.write('时区无效，例如 Asia/Shanghai、Europe/London。\n'); }
    }
    const v = validatePersona(persona);
    output.write(`\n伙伴：${v.ai.name}（${v.ai.nickname}） | 角色：${v.ai.role} | 性格：${v.ai.personality.join('、')}\n相处方式：${v.ai.guidance.at(-1)} | 你的称呼：${v.master.name} | 时区：${v.master.timezone}\n确认后保存本地人格。\n`);
    if (!['yes', 'y', '是'].includes((await ask('保存？输入 yes 保存，其他输入取消', 'no', 20)).toLowerCase())) {
      output.write('已取消，未写入配置。\n'); return null;
    }
    await mkdir(path.dirname(target), { recursive: true, mode: 0o700 });
    const tmp = `${target}.${randomUUID()}.tmp`, file = await open(tmp, 'wx', 0o600);
    try {
      try { await file.writeFile(JSON.stringify(v, null, 2) + '\n', 'utf8'); await file.sync(); } finally { await file.close(); }
      await link(tmp, target);
    } finally { await unlink(tmp); }
    output.write(`已保存：${target}\n可运行 python3 -m xiaonuan_core 预览单轮上下文；Hermes 需运行 python3 hermes-integration/install.py 重新安装以采用新人格。\n`);
    return target;
  } finally { lines.close(); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  if (process.argv.includes('--help')) console.log('用法：node init-persona.mjs\n交互创建 config/persona.local.json；不覆盖已有配置，不安装宿主或启动服务。');
  else if (process.argv.length > 2) { console.error('不支持的参数；请使用 --help 查看用法。'); process.exitCode = 1; }
  else initializePersona(project).catch(e => { console.error(e.code === 'EEXIST' ? '配置已由另一个初始化过程创建，未覆盖。' : e.message); process.exitCode = 1; });
}
