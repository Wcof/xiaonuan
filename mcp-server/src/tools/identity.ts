import fs from 'fs/promises';
import path from 'path';
import { randomUUID } from 'node:crypto';
import { PATHS, projectRoot, isSafeSegment } from '../utils.js';

const IDENTITY_TYPES = new Set(['self', 'master', 'others']);
const DEFAULT_SELF_NAMES = new Set(['李小暖', '小暖', 'xiaonuan', 'XiaoNuan']);

function extractSection(md: string, headings: string[]): string | null {
    const lines = md.split(/\r?\n/);
    for (const h of headings) {
        const idx = lines.findIndex(l => l.trim() === h);
        if (idx === -1) continue;
        const body: string[] = [];
        for (let i = idx + 1; i < lines.length && !(lines[i].trim().startsWith('# ') || (lines[i].trim().startsWith('## ') && lines[i].trim() !== h)); i++) body.push(lines[i]);
        if (body.join('\n').trim()) return body.join('\n').trim();
    }
    return null;
}

const extractIntro = (md: string, max = 12) =>
    (md.startsWith('---') && md.indexOf('\n---', 3) !== -1 ? md.slice(md.indexOf('\n---', 3) + 4).trim() : md)
        .split(/\r?\n/).map(l => l.trim()).filter(l => l && !l.startsWith('# ')).slice(0, max).join('\n').trim();

async function buildSelfIdentityFromSrc(): Promise<string | null> {
    const skill = await fs.readFile(path.join(projectRoot, 'src', 'SKILL.md'), 'utf-8').catch(() => '');
    const soul = await fs.readFile(path.join(projectRoot, 'src', 'soul_base.md'), 'utf-8').catch(() => '');
    if (!skill && !soul) return null;
    const sOv = extractSection(skill, ['## 概述', '## Overview']) ?? extractIntro(skill);
    const lOv = extractSection(soul, ['## 1. 文件系统映射 (File System Mapping)', '## 1. 文件系统映射']) ?? extractIntro(soul);
    return `# 李小暖 · 自身身份档案（自动生成）\n\n> 来源：src/SKILL.md、src/soul_base.md（自动汇总）\n\n## 人格概述\n${sOv || '（未提取到概述内容）'}\n\n## 灵魂系统定位\n${lOv || '（未提取到灵魂系统内容）'}`.trim();
}

async function identityStats(file: string) {
    try {
        const st = await fs.lstat(file);
        if (st.isSymbolicLink()) throw new Error('身份路径不能是符号链接。');
        return st;
    } catch (e: any) { if (e.code === 'ENOENT') return null; throw e; }
}

async function ensureSelfIdentity(targetDir: string): Promise<string | null> {
    const defFile = path.join(targetDir, '李小暖.md');
    if (await identityStats(defFile)) return fs.readFile(defFile, 'utf8');
    const gen = await buildSelfIdentityFromSrc();
    if (!gen) return null;
    await fs.mkdir(targetDir, { recursive: true, mode: 0o700 });
    const tmp = path.join(targetDir, `.self-${randomUUID()}.tmp`);
    try {
        await fs.writeFile(tmp, gen, { encoding: 'utf8', flag: 'wx', mode: 0o600 });
        try { await fs.link(tmp, defFile); } catch (e: any) { if (e.code !== 'EEXIST') throw e; }
        await identityStats(defFile); return await fs.readFile(defFile, 'utf8');
    } finally { await fs.unlink(tmp).catch(() => {}); }
}

export function registerIdentityTool(registerTool: (def: any, handler: any) => void) {
    registerTool({
        name: 'get_identity', description: '获取身份数据档案',
        inputSchema: { type: 'object', required: ['type'], properties: {
            type: { type: 'string', enum: ['self', 'master', 'others'], description: '身份类型' },
            name: { type: 'string', description: '具体人员名称（可选）' },
        } },
    }, async (params: any) => {
        const { type, name } = params ?? {};
        if (typeof type !== 'string' || !IDENTITY_TYPES.has(type)) throw new Error('参数 type 无效，必须是 self/master/others。');
        if (name !== undefined && (typeof name !== 'string' || !isSafeSegment(name))) throw new Error('参数 name 无效，不能包含路径分隔符或空值。');
        const dir = path.join(PATHS.identity, type);
        try {
            const st = await identityStats(dir);
            if (!st || !st.isDirectory()) {
                if (!st && type === 'self' && (name === undefined || DEFAULT_SELF_NAMES.has(name))) { const g = await ensureSelfIdentity(dir); if (g) return g; }
                return `没有找到关于 ${type} 的身份信息文档区。`;
            }
            if (name !== undefined) {
                const tf = path.join(dir, `${name}.md`), fst = await identityStats(tf);
                if (!fst || !fst.isFile()) {
                    if (type === 'self' && DEFAULT_SELF_NAMES.has(name)) { const g = await ensureSelfIdentity(dir); if (g) return g; }
                    return `没有找到关于人物 "${name}" 的身份数据。`;
                }
                return await fs.readFile(tf, 'utf-8');
            }
            const files = (await fs.readdir(dir, { withFileTypes: true })).filter(f => f.isFile() && f.name.endsWith('.md')).map(f => f.name);
            if (!files.length) {
                if (type === 'self') { const g = await ensureSelfIdentity(dir); if (g) return g; }
                return `身份类型 ${type} 下没有任何档案。`;
            }
            return `身份类型 ${type} 下有以下档案：\n` + files.map(f => `- ${f.replace('.md', '')}\n`).join('');
        } catch (e: any) { throw new Error(`读取身份数据时发生错误: ${e.message}`); }
    });
}
