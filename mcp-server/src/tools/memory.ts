import fs from 'fs/promises';
import path from 'path';
import { PATHS } from '../utils.js';

const MEMORY_TYPES = new Set(['week', 'month', 'topic']);
const TOPIC_STATES = ['active', 'staging', 'legacy', 'archived'] as const;
type TopicState = typeof TOPIC_STATES[number];

export async function topicRecords(root: string, state?: TopicState) {
    const records: Array<{ name: string; file: string; state: TopicState }> = [];
    for (const current of state ? [state] : TOPIC_STATES) {
        const dir = current === 'legacy' ? root : path.join(root, current);
        let entries;
        try {
            if (!(await fs.lstat(dir)).isDirectory()) throw new Error('Topic 记忆目录无效。');
            entries = await fs.readdir(dir, { withFileTypes: true });
        }
        catch (error: any) { if (error.code === 'ENOENT') continue; throw error; }
        for (const entry of entries) {
            if (entry.isFile() && entry.name.endsWith('.md')) {
                records.push({ name: entry.name.slice(0, -3), file: path.join(dir, entry.name), state: current });
            }
        }
    }
    return records;
}

function isSafeSegment(value: string): boolean {
    return !value.includes('..') && !value.includes('/') && !value.includes('\\') && !value.includes('\0') && value.trim().length > 0;
}

export function registerMemoryTool(registerTool: (def: any, handler: any) => void) {
    registerTool(
        {
            name: 'get_memory',
            description: '获取记忆数据',
            inputSchema: {
                type: 'object',
                properties: {
                    type: {
                        type: 'string',
                        enum: ['week', 'month', 'topic'],
                        description: '记忆类型，对应：memory_week, memory_month, memory_topic（不暴露 memory_day）'
                    },
                    date: {
                        type: 'string',
                        description: '具体日期或主题名称（如 2026-03-09 或 AI_Plan）。可选，不填则列出近期相关记忆。'
                    },
                    state: {
                        type: 'string',
                        enum: TOPIC_STATES,
                        description: '仅用于 topic；可选，指定 active、staging、archived 或旧根目录 legacy。不填时优先读取当前 active／staging。'
                    }
                },
                required: ['type']
            }
        },
        async (params: any) => {
            const { type, date, state } = params ?? {};
            if (typeof type !== 'string' || !MEMORY_TYPES.has(type)) {
                throw new Error('参数 type 无效，必须是 week/month/topic。');
            }
            if (date !== undefined && (typeof date !== 'string' || !isSafeSegment(date))) {
                throw new Error('参数 date 无效，不能包含路径分隔符或空值。');
            }
            if (state !== undefined && (type !== 'topic' || !TOPIC_STATES.includes(state))) {
                throw new Error('参数 state 无效，仅支持 topic 的 active/staging/legacy/archived。');
            }
            const dirName = `memory_${type}`;
            const targetDir = path.join(PATHS.memory, dirName);

            try {
                if (type === 'topic') {
                    const records = await topicRecords(targetDir, state);
                    if (date !== undefined) {
                        const record = records.find(row => row.name === date);
                        return record ? await fs.readFile(record.file, 'utf8') :
                            `没有在 ${dirName} 下找到关于 "${date}" 的记忆记录。`;
                    }
                    if (!records.length) return `${dirName} 记忆库中暂时没有记录。`;
                    const names = [...new Set(records.map(row => row.name))].sort((a, b) => b.localeCompare(a));
                    let overview = `${dirName} 记忆库中最近的记录有：\n`;
                    for (const name of names.slice(0, 10)) {
                        const states = records.filter(row => row.name === name).map(row => row.state);
                        overview += `- ${name} [${states.join(', ')}]\n`;
                    }
                    if (names.length > 10) overview += '\n...还有更多。可以使用具体 date 参数读取。';
                    return overview;
                }
                const stats = await fs.stat(targetDir).catch(() => null);
                if (!stats || !stats.isDirectory()) {
                    return `没有找到名为 ${dirName} 的记忆库。`;
                }

                if (date !== undefined) {
                    const targetFile = path.join(targetDir, `${date}.md`);
                    const fileStats = await fs.stat(targetFile).catch(() => null);
                    if (!fileStats || !fileStats.isFile()) {
                        return `没有在 ${dirName} 下找到关于 "${date}" 的记忆记录。`;
                    }
                    const content = await fs.readFile(targetFile, 'utf-8');
                    return content;
                } else {
                    const files = await fs.readdir(targetDir);
                    const markdownFiles = files.filter(f => f.endsWith('.md'))
                        .sort((a, b) => b.localeCompare(a)); // sort descending

                    if (markdownFiles.length === 0) {
                        return `${dirName} 记忆库中暂时没有记录。`;
                    }

                    let overview = `${dirName} 记忆库中最近的记录有：\n`;
                    for (const file of markdownFiles.slice(0, 10)) {
                        overview += `- ${file.replace('.md', '')}\n`;
                    }
                    if (markdownFiles.length > 10) {
                        overview += `\n...还有更多。可以使用具体 date 参数读取。`;
                    }
                    return overview;
                }
            } catch (error: any) {
                throw new Error(`读取记忆数据时发生错误: ${error.message}`);
            }
        }
    );
}
