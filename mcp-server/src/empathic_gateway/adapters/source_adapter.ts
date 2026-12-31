import fs from 'fs/promises';
import path from 'path';
import { projectRoot, mapXiaonuanPath } from '../../utils.js';
import { loadPersona, PersonaAI } from '../../persona.js';

export interface PersonaConfig extends PersonaAI { behavior_patterns: Record<string, any>; }
export interface MasterProfile { name: string; nicknames: string[]; timezone: string; labels: string[]; summary: string; }
export interface MemoryPolicy { time_decay_half_life: number; event_threshold: number; storage_type: 'jsonl' | 'sqlite'; week_threshold_days?: number; month_threshold_weeks?: number; year_threshold_months?: number; }
export interface SecurityPolicy { public_paths: string[]; protected_paths: string[]; sealed_paths: string[]; enforce_sealed: boolean; }
export interface SourceConfig { persona: PersonaConfig; master: MasterProfile; memory: MemoryPolicy; security: SecurityPolicy; }
export interface SourceAdapterConfig { srcPath?: string; }

const FALLBACK_SECURITY: SecurityPolicy = {
    public_paths: ['task/task_process', 'task/task_log', 'memory/memory_day', 'memory/memory_week', 'skills/skills_hot'],
    protected_paths: ['master/master_basic', 'master/master_health', 'soul/soul_configuration', 'soul/soul_variable'],
    sealed_paths: ['secure_bank/secure_key', 'secure_bank/secure_message'], enforce_sealed: true,
};
const DEFAULT_MEMORY: MemoryPolicy = { time_decay_half_life: 7 * 24 * 3600, event_threshold: 0.3, storage_type: 'jsonl', week_threshold_days: 7, month_threshold_weeks: 4, year_threshold_months: 12 };

export class SourceAdapter {
    private srcPath: string;
    private config: SourceConfig | null = null;
    constructor(config: SourceAdapterConfig = {}) { this.srcPath = config.srcPath || path.join(projectRoot, 'src'); }

    async initialize(): Promise<void> {
        const rt = await loadPersona();
        this.config = {
            persona: { ...rt.ai, behavior_patterns: {} },
            master: { name: rt.master.name, nicknames: rt.master.nickname, timezone: rt.master.timezone, labels: [], summary: '' },
            memory: await this.loadMemoryPolicy(), security: await this.loadSecurityPolicy(),
        };
    }

    private parseSectionPaths(md: string, headings: string[]): string[] {
        const lines = md.split(/\r?\n/);
        for (const h of headings) {
            const idx = lines.findIndex(l => l.trim() === h);
            if (idx === -1) continue;
            const body: string[] = [];
            for (let i = idx + 1; i < lines.length && !lines[i].trim().startsWith('#'); i++) body.push(lines[i]);
            if (body.join('\n').trim()) {
                return body.flatMap(l => {
                    const m = l.includes('|') ? l.match(/\|\s*(\/xiaonuan\/[^|]+)\s*\|/) : null;
                    return m ? [mapXiaonuanPath(m[1].trim().replace(/\/+$/, '')).replace(/\/+$/, '')] : [];
                }).filter(Boolean);
            }
        }
        return [];
    }

    private async loadSecurityPolicy(): Promise<SecurityPolicy> {
        try {
            const c = await fs.readFile(path.join(this.srcPath, 'SKILL.md'), 'utf-8');
            const pub = this.parseSectionPaths(c, ['### Level 1 — PUBLIC（公开层）', '### Level 1 - PUBLIC（公开层）', '### Level 1 — PUBLIC']);
            const prot = this.parseSectionPaths(c, ['### Level 2 — PROTECTED（保护层）', '### Level 2 - PROTECTED（保护层）', '### Level 2 — PROTECTED']);
            const seal = this.parseSectionPaths(c, ['### Level 3 — SEALED（封印层）', '### Level 3 - SEALED（封印层）', '### Level 3 — SEALED']);
            if (!pub.length && !prot.length && !seal.length) return FALLBACK_SECURITY;
            return { public_paths: pub.length ? pub : FALLBACK_SECURITY.public_paths, protected_paths: prot.length ? prot : FALLBACK_SECURITY.protected_paths, sealed_paths: seal.length ? seal : FALLBACK_SECURITY.sealed_paths, enforce_sealed: true };
        } catch { console.warn('[SourceAdapter] 加载 security 配置失败，使用默认值'); return FALLBACK_SECURITY; }
    }

    private async loadMemoryPolicy(): Promise<MemoryPolicy> {
        try {
            const c = await fs.readFile(path.join(this.srcPath, 'memory_base.md'), 'utf-8');
            const w = c.match(/周记忆[\s\S]*?≥\s*(\d+)\s*条天记忆/), m = c.match(/月记忆[\s\S]*?≥\s*(\d+)\s*条周记忆/), y = c.match(/年记忆[\s\S]*?≥\s*(\d+)\s*条月记忆/);
            return { ...DEFAULT_MEMORY, week_threshold_days: w ? Number(w[1]) : 7, month_threshold_weeks: m ? Number(m[1]) : 4, year_threshold_months: y ? Number(y[1]) : 12 };
        } catch { console.warn('[SourceAdapter] 加载 memory 配置失败，使用默认值'); return { ...DEFAULT_MEMORY }; }
    }

    getConfig(): SourceConfig { if (!this.config) throw new Error('SourceAdapter must be initialized before reading configuration'); return this.config; }
    getPersona(): PersonaConfig { return this.getConfig().persona; }
    getMaster(): MasterProfile { return this.getConfig().master; }
    getMemoryPolicy(): MemoryPolicy { return this.config?.memory ?? { ...DEFAULT_MEMORY }; }
    getSecurityPolicy(): SecurityPolicy { return this.config?.security ?? FALLBACK_SECURITY; }
    isPathAccessible(filePath: string, _op: 'read' | 'write'): boolean {
        const s = this.getSecurityPolicy(); return !(s.enforce_sealed && s.sealed_paths.some(p => filePath.includes(p)));
    }
}

export const defaultSourceAdapter = new SourceAdapter();
