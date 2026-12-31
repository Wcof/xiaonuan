import { createHash } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import type { IntentType } from '../empathic_gateway/types.js';
import { extractTimeline, mergeTimelines } from './memory_markdown.js';
import { atomicWriteMemory } from './time_memory.js';

interface TopicOptions {
    memoryPath: string; intentType: IntentType; rawQuery: string; response: string;
    meta: { cognitive_distortions: string[]; risk_level: string; emotion_level: number };
    now: Date; entry: string; canWritePath: (file: string) => Promise<boolean>;
}

const problem = (code: string): never => { throw Object.assign(new Error(code), { code }); };

export function generateTopicName(intentType: IntentType, rawQuery: string, distortions: string[]): string {
    const base = distortions.length ? distortions[0] : (rawQuery.split(/[\s,，.]+/).filter(w => w.length > 1).slice(0, 2).join('_') || 'general');
    const norm = base.normalize('NFC'), safe = norm.replace(/[^\p{L}\p{N}_-]/gu, '_'), prefix = [...safe].slice(0, 50).join('');
    const suffix = safe !== norm || safe !== prefix ? `_${createHash('sha256').update(norm).digest('hex').slice(0, 16)}` : '';
    return `topic_${distortions.length ? '' : `${intentType}_`}${prefix}${suffix}`;
}

async function readCurrent(file: string): Promise<string | null> {
    try {
        if (!(await fs.lstat(file)).isFile()) return problem('TOPIC_STATE_INVALID');
        return await fs.readFile(file, 'utf8');
    } catch (e: any) { return e.code === 'ENOENT' ? null : problem('TOPIC_STATE_UNAVAILABLE'); }
}

export async function writeTopicMemory(options: TopicOptions): Promise<string> {
    const { memoryPath, intentType, rawQuery, response, meta, now, entry, canWritePath } = options;
    const name = generateTopicName(intentType, rawQuery, meta.cognitive_distortions);
    const root = path.join(memoryPath, 'memory_topic');
    const [staging, active, legacy] = [path.join(root, 'staging', `${name}.md`), path.join(root, 'active', `${name}.md`), path.join(root, `${name}.md`)];
    for (const dir of [root, ...['staging', 'active', 'archived'].map(s => path.join(root, s))]) {
        await fs.mkdir(dir, { recursive: true });
        if (!(await fs.lstat(dir)).isDirectory()) return problem('TOPIC_STATE_INVALID');
    }
    const lockFile = path.join(root, `${name}.lock`);
    let lock;
    try { lock = await fs.open(lockFile, 'wx', 0o600); }
    catch (e: any) { return problem(e.code === 'EEXIST' ? 'TOPIC_BUSY' : 'TOPIC_WRITE_FAILED'); }
    try {
        const prev: Array<{ file: string; content: string }> = [];
        for (const file of [active, staging, legacy]) {
            const c = await readCurrent(file);
            if (c !== null) {
                if (!/^## Timeline[ \t]*\r?$/m.test(c)) return problem('TOPIC_STATE_INVALID');
                prev.push({ file, content: c });
            }
        }
        const nowIso = now.toISOString();
        const parseDates = (re: RegExp) => prev.flatMap(({ content }) => {
            const m = content.match(re);
            return m && Number.isFinite(Date.parse(m[1].trim())) ? [m[1].trim()] : [];
        });
        const firstSeen = [...parseDates(/\*\*(?:First Seen|Created)\*\*:\s*([^\n]+)/), nowIso].sort((a, b) => Date.parse(a) - Date.parse(b))[0];
        const lastSeen = [...parseDates(/\*\*Last Seen\*\*:\s*([^\n]+)/), nowIso].sort((a, b) => Date.parse(b) - Date.parse(a))[0];
        const priorTimeline = mergeTimelines(...prev.map(p => extractTimeline(p.content)));
        const counts = prev.map(p => Number(p.content.match(/\*\*Occurrences\*\*:\s*(\d+)/)?.[1] || 0));
        if (counts.some(c => !Number.isSafeInteger(c) || c < 0 || c >= Number.MAX_SAFE_INTEGER)) return problem('TOPIC_STATE_INVALID');
        const occurrences = Math.max(0, (priorTimeline.match(/^## \d{4}-\d{2}-\d{2}(?:[ T]|$)/gm) || []).length, ...counts) + 1;
        const promoted = prev.some(r => r.file === active || /\*\*Status\*\*:\s*active\b/.test(r.content))
            || meta.risk_level === 'high' || meta.emotion_level >= 3 || (occurrences >= 3 && (Date.parse(lastSeen) - Date.parse(firstSeen)) / 86400000 >= 2);
        const dest = promoted ? active : staging;
        for (const f of new Set([dest, ...prev.map(r => r.file)])) if (!(await canWritePath(f))) return problem('TOPIC_WRITE_DENIED');
        const content = `# Topic Memory -- ${name}\n\n## Metadata\n- **Created**: ${firstSeen}\n- **First Seen**: ${firstSeen}\n- **Last Seen**: ${lastSeen}\n- **Occurrences**: ${occurrences}\n- **Intent Type**: ${intentType}\n- **Status**: ${promoted ? 'active' : 'staging'}\n\n## Timeline\n${[priorTimeline, entry.trim()].filter(Boolean).join('\n')}\n\n## Summary\n${response.substring(0, 200)}${response.length > 200 ? '...' : ''}\n\n## Tags\nintent:${intentType}, risk:${meta.risk_level}, distortions:${meta.cognitive_distortions.join(',')}\n`;
        await atomicWriteMemory(dest, content);
        for (const r of prev) if (r.file !== dest) await fs.unlink(r.file);
        return dest;
    } catch (e: any) {
        if (typeof e.code === 'string' && e.code.startsWith('TOPIC_')) throw e;
        return problem('TOPIC_WRITE_FAILED');
    } finally { await lock!.close(); await fs.unlink(lockFile); }
}
