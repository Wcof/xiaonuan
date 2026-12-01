import { createHash, randomUUID } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import type { IntentType } from '../empathic_gateway/types.js';
import { extractTimeline, mergeTimelines } from './memory_markdown.js';

interface TopicOptions {
    memoryPath: string;
    intentType: IntentType;
    rawQuery: string;
    response: string;
    meta: { cognitive_distortions: string[]; risk_level: string; emotion_level: number };
    now: Date;
    entry: string;
    canWritePath: (file: string) => Promise<boolean>;
}

function problem(code: string): never {
    throw Object.assign(new Error(code), { code });
}

export function generateTopicName(intentType: IntentType, rawQuery: string, distortions: string[]): string {
    const base = distortions.length ? distortions[0] :
        rawQuery.split(/[\s,，.]+/).filter(word => word.length > 1).slice(0, 2).join('_') || 'general';
    const normalized = base.normalize('NFC');
    const safe = normalized.replace(/[^\p{L}\p{N}_-]/gu, '_');
    const prefix = [...safe].slice(0, 50).join('');
    const suffix = safe !== normalized || safe !== prefix ?
        `_${createHash('sha256').update(normalized).digest('hex').slice(0, 16)}` : '';
    return `topic_${distortions.length ? '' : `${intentType}_`}${prefix}${suffix}`;
}

async function readCurrent(file: string): Promise<string | null> {
    try {
        if (!(await fs.lstat(file)).isFile()) problem('TOPIC_STATE_INVALID');
        return await fs.readFile(file, 'utf8');
    } catch (error: any) {
        if (error.code === 'ENOENT') return null;
        problem('TOPIC_STATE_UNAVAILABLE');
    }
}

async function atomicWrite(file: string, content: string): Promise<void> {
    const temporary = `${file}.${randomUUID()}.tmp`;
    let created = false;
    try {
        const handle = await fs.open(temporary, 'wx', 0o600);
        created = true;
        try { await handle.writeFile(content, 'utf8'); await handle.sync(); }
        finally { await handle.close(); }
        await fs.rename(temporary, file);
        created = false;
    } finally {
        if (created) await fs.unlink(temporary);
    }
}

export async function writeTopicMemory(options: TopicOptions): Promise<string> {
    const { memoryPath, intentType, rawQuery, response, meta, now, entry, canWritePath } = options;
    const name = generateTopicName(intentType, rawQuery, meta.cognitive_distortions);
    const root = path.join(memoryPath, 'memory_topic');
    const staging = path.join(root, 'staging', `${name}.md`);
    const active = path.join(root, 'active', `${name}.md`);
    const legacy = path.join(root, `${name}.md`);
    await fs.mkdir(root, { recursive: true });
    if (!(await fs.lstat(root)).isDirectory()) problem('TOPIC_STATE_INVALID');
    for (const state of ['staging', 'active', 'archived']) {
        const directory = path.join(root, state);
        await fs.mkdir(directory, { recursive: true });
        if (!(await fs.lstat(directory)).isDirectory()) problem('TOPIC_STATE_INVALID');
    }
    const lockFile = path.join(root, `${name}.lock`);
    let lock;
    try { lock = await fs.open(lockFile, 'wx', 0o600); }
    catch (error: any) { problem(error.code === 'EEXIST' ? 'TOPIC_BUSY' : 'TOPIC_WRITE_FAILED'); }
    try {
        const previous: Array<{ file: string; content: string }> = [];
        for (const file of [active, staging, legacy]) {
            const content = await readCurrent(file);
            if (content !== null) {
                if (!/^## Timeline[ \t]*\r?$/m.test(content)) problem('TOPIC_STATE_INVALID');
                previous.push({ file, content });
            }
        }
        const nowIso = now.toISOString();
        const dates = previous.flatMap(({ content }) => {
            const match = content.match(/\*\*(?:First Seen|Created)\*\*:\s*([^\n]+)/);
            return match && Number.isFinite(Date.parse(match[1].trim())) ? [match[1].trim()] : [];
        });
        const firstSeen = [...dates, nowIso].sort((a, b) => Date.parse(a) - Date.parse(b))[0];
        const lastDates = previous.flatMap(({ content }) => {
            const match = content.match(/\*\*Last Seen\*\*:\s*([^\n]+)/);
            return match && Number.isFinite(Date.parse(match[1].trim())) ? [match[1].trim()] : [];
        });
        const lastSeen = [...lastDates, nowIso].sort((a, b) => Date.parse(b) - Date.parse(a))[0];
        const timelines = previous.map(({ content }) => extractTimeline(content));
        const priorTimeline = mergeTimelines(...timelines);
        const knownCounts = previous.map(({ content }) => Number(content.match(/\*\*Occurrences\*\*:\s*(\d+)/)?.[1] || 0));
        if (knownCounts.some(count => !Number.isSafeInteger(count) || count < 0 || count >= Number.MAX_SAFE_INTEGER)) {
            problem('TOPIC_STATE_INVALID');
        }
        const eventCount = (priorTimeline.match(/^## \d{4}-\d{2}-\d{2}(?:[ T]|$)/gm) || []).length;
        const occurrences = Math.max(0, eventCount, ...knownCounts) + 1;
        const spanDays = (Date.parse(lastSeen) - Date.parse(firstSeen)) / 86400000;
        const promoted = previous.some(row => row.file === active || /\*\*Status\*\*:\s*active\b/.test(row.content)) ||
            meta.risk_level === 'high' || meta.emotion_level >= 3 || (occurrences >= 3 && spanDays >= 2);
        const destination = promoted ? active : staging;
        for (const file of new Set([destination, ...previous.map(row => row.file)])) {
            if (!(await canWritePath(file))) problem('TOPIC_WRITE_DENIED');
        }
        const content = `# Topic Memory -- ${name}

## Metadata
- **Created**: ${firstSeen}
- **First Seen**: ${firstSeen}
- **Last Seen**: ${lastSeen}
- **Occurrences**: ${occurrences}
- **Intent Type**: ${intentType}
- **Status**: ${promoted ? 'active' : 'staging'}

## Timeline
${[priorTimeline, entry.trim()].filter(Boolean).join('\n')}

## Summary
${response.substring(0, 200)}${response.length > 200 ? '...' : ''}

## Tags
intent:${intentType}, risk:${meta.risk_level}, distortions:${meta.cognitive_distortions.join(',')}
`;
        await atomicWrite(destination, content);
        for (const row of previous) if (row.file !== destination) await fs.unlink(row.file);
        return destination;
    } catch (error: any) {
        if (typeof error.code === 'string' && error.code.startsWith('TOPIC_')) throw error;
        problem('TOPIC_WRITE_FAILED');
    } finally {
        await lock!.close();
        await fs.unlink(lockFile);
    }
}
