import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { extractTimeline, mergeTimelines, replaceTimeline } from './memory_markdown.js';

export interface PersistenceResult {
    status: 'saved' | 'skipped' | 'failed';
    code?: string;
}
export type TimePersistence = Record<'day' | 'week' | 'month' | 'year', PersistenceResult>;

export async function atomicWriteMemory(file: string, content: string): Promise<void> {
    const temporary = `${file}.${randomUUID()}.tmp`;
    let handle;
    try {
        const existing = await fs.lstat(file).catch(error => {
            if (error.code === 'ENOENT') return null;
            throw error;
        });
        if (existing && !existing.isFile()) throw new Error('INVALID_MEMORY_TARGET');
        handle = await fs.open(temporary, 'wx', 0o600);
        await handle.writeFile(content, 'utf8');
        await handle.sync();
        await handle.close();
        handle = undefined;
        await fs.rename(temporary, file);
    } finally {
        await handle?.close();
        await fs.unlink(temporary).catch(error => { if (error.code !== 'ENOENT') throw error; });
    }
}

async function readOptional(file: string): Promise<string> {
    return fs.readFile(file, 'utf8').catch(error => {
        if (error.code === 'ENOENT') return '';
        throw error;
    });
}

function weekKey(now: Date): string {
    // Keep the existing Jan-1 week convention, consistently in UTC like day keys.
    const start = new Date(Date.UTC(now.getUTCFullYear(), 0, 1));
    const days = Math.floor((now.getTime() - start.getTime()) / 86400000);
    return `${now.getUTCFullYear()}-W${String(Math.ceil((days + start.getUTCDay() + 1) / 7)).padStart(2, '0')}`;
}

function filterTimeline(timeline: string): string {
    return timeline.split(/(?=^## \d{4}-\d{2}-\d{2}(?:[ T]|$))/m).filter(entry => {
        const intent = entry.match(/- \*\*Intent\*\*:\s*(\w+)/)?.[1];
        const risk = entry.match(/- \*\*Risk\*\*:\s*(\w+)/)?.[1];
        return !(intent === 'task' && risk === 'low');
    }).join('\n').trim();
}

export async function writeTimeLayers(options: {
    memoryPath: string; now: Date; entry: string; shouldAggregate: boolean;
    policy: { week_threshold_days?: number; month_threshold_weeks?: number; year_threshold_months?: number };
    canWritePath: (file: string) => Promise<boolean>;
}): Promise<TimePersistence> {
    const { memoryPath, now, entry, shouldAggregate, policy, canWritePath } = options;
    const day = now.toISOString().slice(0, 10);
    const keys = { day, week: weekKey(now), month: day.slice(0, 7), year: day.slice(0, 4) };
    const result: TimePersistence = {
        day: { status: 'skipped' }, week: { status: 'skipped', code: 'BELOW_THRESHOLD' },
        month: { status: 'skipped', code: 'BELOW_THRESHOLD' }, year: { status: 'skipped', code: 'BELOW_THRESHOLD' }
    };
    const dayFile = path.join(memoryPath, 'memory_day', `${day}.md`);
    try {
        if (!await canWritePath(dayFile)) throw new Error('ACCESS_DENIED');
        const previous = await readOptional(dayFile);
        const content = previous || `# Day Memory -- ${day}\n\n## Timeline\n`;
        await atomicWriteMemory(dayFile, replaceTimeline(content, [extractTimeline(content), entry].filter(Boolean).join('\n')));
        result.day = { status: 'saved' };
    } catch { result.day = { status: 'failed', code: 'DAY_WRITE_FAILED' }; }
    if (!shouldAggregate) {
        for (const layer of ['week', 'month', 'year'] as const) result[layer] = { status: 'skipped', code: 'NOT_ELIGIBLE' };
        return result;
    }
    for (const [lower, upper, threshold] of [
        ['day', 'week', policy.week_threshold_days ?? 7],
        ['week', 'month', policy.month_threshold_weeks ?? 4],
        ['month', 'year', policy.year_threshold_months ?? 12]
    ] as const) {
        try {
            const dir = path.join(memoryPath, `memory_${lower}`);
            const files = (await fs.readdir(dir, { withFileTypes: true }))
                .filter(file => file.isFile() && file.name.endsWith('.md') && file.name <= keys[lower] + '.md')
                .map(file => file.name).sort();
            if (files.length < threshold) continue;
            const sources = files.slice(-threshold);
            const timelines = await Promise.all(sources.map(async name => filterTimeline(extractTimeline(await fs.readFile(path.join(dir, name), 'utf8')))));
            if (!timelines.some(Boolean)) { result[upper] = { status: 'skipped', code: 'NO_SOURCE_EVENTS' }; continue; }
            const target = path.join(memoryPath, `memory_${upper}`, `${keys[upper]}.md`);
            if (!await canWritePath(target)) throw new Error('ACCESS_DENIED');
            const old = await readOptional(target);
            const body = old || `# ${upper[0].toUpperCase() + upper.slice(1)} Memory -- ${keys[upper]}\n\n## Timeline\n`;
            const merged = mergeTimelines(extractTimeline(body), ...timelines);
            let content = replaceTimeline(body, merged);
            const priorSources = old.match(/^## Sources\n([\s\S]*?)(?=^#{1,2} |$(?![\s\S]))/m)?.[1]?.trim().split('\n') ?? [];
            const sourceLines = [...new Set([...priorSources, ...sources.map(name => `- memory_${lower}/${name}`)])].filter(Boolean);
            const metadata = `## Aggregation\nMode: deterministic_timeline_rollup (not a semantic summary)\nUpdated: ${new Date().toISOString()}\n\n## Sources\n${sourceLines.join('\n')}\n`;
            if (/^## Aggregation$/m.test(content)) {
                content = content.replace(/^## Aggregation\n[\s\S]*?(?=^## (?!Sources)|$(?![\s\S]))/m, metadata + '\n');
            } else { content = content.trim() + '\n\n' + metadata; }
            await atomicWriteMemory(target, content);
            result[upper] = { status: 'saved' };
        } catch { result[upper] = { status: 'failed', code: `${upper.toUpperCase()}_WRITE_FAILED` }; }
    }
    return result;
}
