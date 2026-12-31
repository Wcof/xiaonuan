import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { extractTimeline, mergeTimelines, replaceTimeline } from './memory_markdown.js';

export interface PersistenceResult { status: 'saved' | 'skipped' | 'failed'; code?: string; }
export type TimePersistence = Record<'day' | 'week' | 'month' | 'year', PersistenceResult>;

export async function atomicWriteMemory(file: string, content: string): Promise<void> {
    const tmp = `${file}.${randomUUID()}.tmp`;
    let handle;
    try {
        const ex = await fs.lstat(file).catch((e: any) => { if (e.code === 'ENOENT') return null; throw e; });
        if (ex && !ex.isFile()) throw new Error('INVALID_MEMORY_TARGET');
        handle = await fs.open(tmp, 'wx', 0o600);
        await handle.writeFile(content, 'utf8'); await handle.sync(); await handle.close(); handle = undefined;
        await fs.rename(tmp, file);
    } finally {
        await handle?.close();
        await fs.unlink(tmp).catch((e: any) => { if (e.code !== 'ENOENT') throw e; });
    }
}

const readOpt = (file: string) => fs.readFile(file, 'utf8').catch((e: any) => { if (e.code === 'ENOENT') return ''; throw e; });

function weekKey(now: Date): string {
    const start = new Date(Date.UTC(now.getUTCFullYear(), 0, 1));
    const days = Math.floor((now.getTime() - start.getTime()) / 86400000);
    return `${now.getUTCFullYear()}-W${String(Math.ceil((days + start.getUTCDay() + 1) / 7)).padStart(2, '0')}`;
}

function filterTimeline(tl: string): string {
    return tl.split(/(?=^## \d{4}-\d{2}-\d{2}(?:[ T]|$))/m).filter(e =>
        !(e.match(/- \*\*Intent\*\*:\s*(\w+)/)?.[1] === 'task' && e.match(/- \*\*Risk\*\*:\s*(\w+)/)?.[1] === 'low')
    ).join('\n').trim();
}

export async function writeTimeLayers(options: {
    memoryPath: string; now: Date; entry: string; shouldAggregate: boolean;
    policy: { week_threshold_days?: number; month_threshold_weeks?: number; year_threshold_months?: number };
    canWritePath: (file: string) => Promise<boolean>;
}): Promise<TimePersistence> {
    const { memoryPath, now, entry, shouldAggregate, policy, canWritePath } = options;
    const day = now.toISOString().slice(0, 10);
    const keys = { day, week: weekKey(now), month: day.slice(0, 7), year: day.slice(0, 4) };
    const res: TimePersistence = {
        day: { status: 'skipped' }, week: { status: 'skipped', code: 'BELOW_THRESHOLD' },
        month: { status: 'skipped', code: 'BELOW_THRESHOLD' }, year: { status: 'skipped', code: 'BELOW_THRESHOLD' },
    };
    const dayFile = path.join(memoryPath, 'memory_day', `${day}.md`);
    try {
        if (!await canWritePath(dayFile)) throw new Error('ACCESS_DENIED');
        const body = (await readOpt(dayFile)) || `# Day Memory -- ${day}\n\n## Timeline\n`;
        await atomicWriteMemory(dayFile, replaceTimeline(body, [extractTimeline(body), entry].filter(Boolean).join('\n')));
        res.day = { status: 'saved' };
    } catch { res.day = { status: 'failed', code: 'DAY_WRITE_FAILED' }; }
    if (!shouldAggregate) {
        for (const l of ['week', 'month', 'year'] as const) res[l] = { status: 'skipped', code: 'NOT_ELIGIBLE' };
        return res;
    }
    for (const [lower, upper, th] of [['day', 'week', policy.week_threshold_days ?? 7], ['week', 'month', policy.month_threshold_weeks ?? 4], ['month', 'year', policy.year_threshold_months ?? 12]] as const) {
        try {
            const dir = path.join(memoryPath, `memory_${lower}`);
            const files = (await fs.readdir(dir, { withFileTypes: true })).filter(f => f.isFile() && f.name.endsWith('.md') && f.name <= keys[lower] + '.md').map(f => f.name).sort();
            if (files.length < th) continue;
            const sources = files.slice(-th);
            const timelines = await Promise.all(sources.map(async n => filterTimeline(extractTimeline(await fs.readFile(path.join(dir, n), 'utf8')))));
            if (!timelines.some(Boolean)) { res[upper] = { status: 'skipped', code: 'NO_SOURCE_EVENTS' }; continue; }
            const target = path.join(memoryPath, `memory_${upper}`, `${keys[upper]}.md`);
            if (!await canWritePath(target)) throw new Error('ACCESS_DENIED');
            const old = await readOpt(target);
            const body = old || `# ${upper[0].toUpperCase() + upper.slice(1)} Memory -- ${keys[upper]}\n\n## Timeline\n`;
            let content = replaceTimeline(body, mergeTimelines(extractTimeline(body), ...timelines));
            const prior = old.match(/^## Sources\n([\s\S]*?)(?=^#{1,2} |$(?![\s\S]))/m)?.[1]?.trim().split('\n') ?? [];
            const srcLines = [...new Set([...prior, ...sources.map(n => `- memory_${lower}/${n}`)])].filter(Boolean);
            const meta = `## Aggregation\nMode: deterministic_timeline_rollup (not a semantic summary)\nUpdated: ${new Date().toISOString()}\n\n## Sources\n${srcLines.join('\n')}\n`;
            content = /^## Aggregation$/m.test(content) ? content.replace(/^## Aggregation\n[\s\S]*?(?=^## (?!Sources)|$(?![\s\S]))/m, meta + '\n') : content.trim() + '\n\n' + meta;
            await atomicWriteMemory(target, content);
            res[upper] = { status: 'saved' };
        } catch { res[upper] = { status: 'failed', code: `${upper.toUpperCase()}_WRITE_FAILED` }; }
    }
    return res;
}
