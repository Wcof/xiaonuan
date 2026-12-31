import { MemoryCandidate, InterventionLog, EmotionTrajectory, PADVector } from '../types.js';
import fs from 'fs/promises';
import path from 'path';
import { createHash } from 'node:crypto';
import { projectRoot } from '../../utils.js';

export interface StorageConfig { dbPath?: string; storageType?: 'memory' | 'jsonl'; }

const diagnosticIdentity = (u: string) => 'sha256:' + createHash('sha256').update('xiaonuan-diagnostic-v1\0' + u).digest('hex');

async function readJsonLines(file: string): Promise<any[]> {
    const raw = await fs.readFile(file, 'utf8').catch((e: any) => { if (e.code === 'ENOENT') return ''; throw e; });
    return raw.split('\n').flatMap(l => { if (!l.trim()) return []; try { return [JSON.parse(l)]; } catch { return []; } });
}

export class StorageManager {
    private dbPath: string;
    private storageType: 'memory' | 'jsonl';
    private memories = new Map<string, MemoryCandidate[]>();
    private interventionLogs: InterventionLog[] = [];
    private emotionTrajectories = new Map<string, EmotionTrajectory[]>();
    private memoryIds = new Map<string, number>();
    private logId = 0;
    private trajIds = new Map<string, number>();
    private initialized = false;

    constructor(config: StorageConfig = {}) {
        this.dbPath = config.dbPath || path.join(projectRoot, 'mcp-server', 'gateway_data');
        this.storageType = config.storageType || 'jsonl';
    }

    async initialize(): Promise<void> {
        if (this.initialized) return;
        if (this.storageType === 'jsonl') {
            await fs.mkdir(this.dbPath, { recursive: true }).catch(() => {});
            for (const r of await readJsonLines(path.join(this.dbPath, 'memories.jsonl'))) {
                const u = r.user_id || 'default';
                if (!this.memories.has(u)) this.memories.set(u, []);
                this.memories.get(u)!.push(r); this.memoryIds.set(u, Math.max(this.memoryIds.get(u) || 0, r.id || 0));
            }
            for (const r of await readJsonLines(path.join(this.dbPath, 'interventions.jsonl'))) {
                this.interventionLogs.push(r); this.logId = Math.max(this.logId, r.id || 0);
            }
            for (const r of await readJsonLines(path.join(this.dbPath, 'trajectories.jsonl'))) {
                const u = r.user_id || 'default';
                if (!this.emotionTrajectories.has(u)) this.emotionTrajectories.set(u, []);
                this.emotionTrajectories.get(u)!.push(r); this.trajIds.set(u, Math.max(this.trajIds.get(u) || 0, r.id || 0));
            }
        }
        this.initialized = true;
    }

    private async append(type: 'memories' | 'interventions' | 'trajectories', data: object) {
        if (this.storageType === 'jsonl') await fs.appendFile(path.join(this.dbPath, `${type}.jsonl`), JSON.stringify(data) + '\n', 'utf-8');
    }

    async saveMemory(memory: MemoryCandidate, userId = 'default'): Promise<number> {
        await this.initialize();
        const id = (this.memoryIds.get(userId) || 0) + 1; this.memoryIds.set(userId, id);
        const saved = { ...memory, id, user_id: userId, created_at: Date.now() };
        await this.append('memories', saved);
        if (!this.memories.has(userId)) this.memories.set(userId, []);
        this.memories.get(userId)!.push(saved); return id;
    }

    async getMemories(userId = 'default', startTime?: number, endTime?: number, _emotionLevel?: number): Promise<MemoryCandidate[]> {
        await this.initialize();
        return (this.memories.get(userId) || []).filter(m => (!startTime || m.timestamp >= startTime) && (!endTime || m.timestamp <= endTime));
    }

    async getMemory(id: number, userId = 'default'): Promise<MemoryCandidate | null> {
        await this.initialize(); return (this.memories.get(userId) || []).find(m => m.id === id) || null;
    }

    async updateMemory(id: number, updates: Partial<MemoryCandidate>, userId = 'default'): Promise<boolean> {
        await this.initialize();
        const list = this.memories.get(userId) || [], i = list.findIndex(m => m.id === id);
        if (i === -1) return false;
        list[i] = { ...list[i], ...updates, updated_at: Date.now() }; return true;
    }

    async deleteMemory(id: number, userId = 'default'): Promise<boolean> {
        await this.initialize();
        const list = this.memories.get(userId) || [], i = list.findIndex(m => m.id === id);
        if (i === -1) return false;
        list.splice(i, 1); return true;
    }

    async saveInterventionLog(log: Omit<InterventionLog, 'id'>): Promise<number> {
        await this.initialize();
        const id = ++this.logId, saved = { ...log, user_id: diagnosticIdentity(log.user_id || 'default'), id, created_at: Date.now() };
        await this.append('interventions', saved); this.interventionLogs.push(saved); return id;
    }

    async getInterventionLogs(userId = 'default', limit = 50): Promise<InterventionLog[]> {
        await this.initialize(); const ident = diagnosticIdentity(userId);
        return this.interventionLogs.filter(l => l.user_id === userId || l.user_id === ident).slice(-limit).map(l => ({ ...l, user_id: ident }));
    }

    async saveEmotionTrajectory(trajectory: Omit<EmotionTrajectory, 'id'>, userId = 'default'): Promise<number> {
        await this.initialize(); const ident = diagnosticIdentity(userId);
        const id = (this.trajIds.get(ident) || 0) + 1; this.trajIds.set(ident, id);
        const saved = { ...trajectory, id, user_id: ident, created_at: Date.now() };
        await this.append('trajectories', saved);
        if (!this.emotionTrajectories.has(ident)) this.emotionTrajectories.set(ident, []);
        this.emotionTrajectories.get(ident)!.push(saved); return id;
    }

    async getEmotionTrajectory(userId = 'default', days = 7): Promise<EmotionTrajectory[]> {
        await this.initialize(); const ident = diagnosticIdentity(userId), cutoff = Date.now() - days * 86400000;
        return [...(this.emotionTrajectories.get(userId) || []), ...(this.emotionTrajectories.get(ident) || [])]
            .filter(t => t.timestamp >= cutoff).sort((a, b) => a.timestamp - b.timestamp).map(t => ({ ...t, user_id: ident }));
    }

    async getRecentPADState(userId = 'default'): Promise<PADVector | null> {
        const list = await this.getEmotionTrajectory(userId, 1); return list.length ? list[list.length - 1].pad_vector : null;
    }

    async clearUserData(userId = 'default'): Promise<void> {
        await this.initialize(); const ident = diagnosticIdentity(userId);
        this.memories.delete(userId); this.emotionTrajectories.delete(userId); this.emotionTrajectories.delete(ident);
        this.interventionLogs = this.interventionLogs.filter(l => l.user_id !== userId && l.user_id !== ident);
    }
}

export const storageManager = new StorageManager();
