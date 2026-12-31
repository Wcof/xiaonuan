import fs from 'fs/promises';
import path from 'path';
import { PATHS } from '../utils.js';
import { topicRecords } from '../tools/memory.js';

async function listMarkdownNames(dir: string): Promise<string[]> {
    return (await fs.readdir(dir).catch(() => [])).filter(f => f.endsWith('.md')).sort((a, b) => b.localeCompare(a));
}

export function registerDataResources(registerResource: (def: any, handler: any) => void) {
    for (const [scope, name, description] of [
        ['self', 'AI Identity Data', '李小暖自身认知档案（仅返回摘要）'],
        ['master', 'Master Identity Data', '关于主人的认知档案（仅返回摘要）'],
    ] as const) {
        registerResource({ uri: `data://identity/${scope}`, name, mimeType: 'application/json', description }, async () => ({
            scope, files: (await listMarkdownNames(path.join(PATHS.identity, scope))).map(f => f.replace(/\.md$/, '')),
        }));
    }
    registerResource(
        { uri: 'data://memory/recent', name: 'Recent Memory', mimeType: 'application/json', description: '近期脱敏记忆索引（不暴露 memory_day）' },
        async () => ({
            security: 'memory_day is intentionally excluded',
            items: await Promise.all(['memory_week', 'memory_month', 'memory_topic'].map(async kind => {
                const dir = path.join(PATHS.memory, kind);
                const files = kind === 'memory_topic'
                    ? [...new Set((await topicRecords(dir)).map(r => r.name + '.md'))].sort((a, b) => b.localeCompare(a))
                    : await listMarkdownNames(dir);
                return { type: kind.replace('memory_', ''), recent: files.slice(0, 5).map(f => f.replace(/\.md$/, '')) };
            })),
        })
    );
}
