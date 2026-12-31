import { PADVector, GatewayMeta } from '../types.js';
import { appendFile, mkdir, readFile, writeFile } from 'fs/promises';
import path from 'path';
import { projectRoot } from '../../utils.js';

export interface EndOfTurnConfig { dataPath?: string; enablePADPersistence?: boolean; enableMemorySync?: boolean; enableTaskSync?: boolean; }
export interface EndOfTurnResult { pad_persisted: boolean; memory_synced: boolean; task_synced: boolean; errors: string[]; }

export class EndOfTurnHook {
    private config: EndOfTurnConfig;
    private initialized = false;

    constructor(config: EndOfTurnConfig = {}) {
        this.config = { dataPath: path.join(projectRoot, 'data'), enablePADPersistence: true, enableMemorySync: false, enableTaskSync: false, ...config };
    }
    private memoryDir(kind: 'memory_day' | 'memory_week' | 'memory_month' | 'memory_topic') { return `${this.config.dataPath}/memory/${kind}`; }
    private soulVarDir() { return `${this.config.dataPath}/soul/soul_variable`; }

    async initialize(): Promise<void> {
        if (this.initialized) return;
        await Promise.all([mkdir(this.memoryDir('memory_day'), { recursive: true }), mkdir(this.soulVarDir(), { recursive: true })]).catch(() => {});
        this.initialized = true;
    }

    async execute(padVector: PADVector, meta: GatewayMeta, context?: { rawQuery?: string; response?: string; userId?: string }): Promise<EndOfTurnResult> {
        await this.initialize();
        const res: EndOfTurnResult = { pad_persisted: false, memory_synced: false, task_synced: false, errors: [] };
        if (this.config.enablePADPersistence) {
            await writeFile(`${this.soulVarDir()}/state_vector.json`, JSON.stringify({ user_id: context?.userId || 'default', pad_vector: padVector, timestamp: Date.now(), updated_at: new Date().toISOString() }, null, 2), 'utf-8')
                .then(() => { res.pad_persisted = true; }).catch(e => { res.errors.push(`PAD persistence failed: ${e}`); });
        }
        if (this.config.enableMemorySync && context?.rawQuery) {
            const now = new Date(), local = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString();
            const d = local.slice(0, 10), t = local.slice(11, 19), dayFile = `${this.memoryDir('memory_day')}/${d}.md`;
            const entry = `## ${d} ${t}\n- **Event**: ${context.rawQuery.slice(0, 100)}${context.rawQuery.length > 100 ? '...' : ''}\n- **Emotion**: ${meta.pad_vector.pleasure > 0 ? '正面' : '负面'} (P=${meta.pad_vector.pleasure.toFixed(2)}, A=${meta.pad_vector.arousal.toFixed(2)}, D=${meta.pad_vector.dominance.toFixed(2)})\n- **Risk**: ${meta.risk_level}\n`;
            await readFile(dayFile, 'utf-8').catch(() => `# Day Memory — ${d}\n\n## Timeline\n`)
                .then(c => writeFile(dayFile, `${(c.includes('## Timeline') ? c : `# Day Memory — ${d}\n\n## Timeline\n${c}`).trim()}\n${entry}\n`, 'utf-8'))
                .then(() => { res.memory_synced = true; }).catch(e => { res.errors.push(`Memory sync failed: ${e}`); });
        }
        if (this.config.enableTaskSync && context?.response) {
            await appendFile(`${this.config.dataPath}/task_sync.log`, JSON.stringify({ type: 'task_sync', response_preview: context.response.slice(0, 100), timestamp: Date.now(), user_id: context?.userId || 'default' }) + '\n', 'utf-8')
                .then(() => { res.task_synced = true; }).catch(e => { res.errors.push(`Task sync failed: ${e}`); });
        }
        return res;
    }

    async readCurrentPADState(userId?: string): Promise<PADVector | null> {
        try { const s = JSON.parse(await readFile(`${this.soulVarDir()}/state_vector.json`, 'utf-8')); return (userId && s.user_id !== userId) ? null : s.pad_vector; } catch { return null; }
    }
    async readMemoryHistory(_days = 7, _userId?: string): Promise<any[]> { return []; }
}

export const defaultEndOfTurnHook = new EndOfTurnHook();
