import { MemoryCandidate, InterventionLog, EmotionTrajectory, PADVector } from '../types.js';
import fs from 'fs/promises';
import path from 'path';
import { createHash } from 'node:crypto';
import { projectRoot } from '../../utils.js';

export interface StorageConfig {
    dbPath?: string;
    storageType?: 'memory' | 'jsonl';
}

function diagnosticIdentity(userId: string): string {
    return 'sha256:' + createHash('sha256').update('xiaonuan-diagnostic-v1\0' + userId).digest('hex');
}

async function readLog(file: string): Promise<string> {
    try { return await fs.readFile(file, 'utf8'); }
    catch (error: any) { if (error.code === 'ENOENT') return ''; throw error; }
}

export class StorageManager {
    private dbPath: string;
    private storageType: 'memory' | 'jsonl';
    private memories: Map<string, MemoryCandidate[]> = new Map();
    private interventionLogs: InterventionLog[] = [];
    private emotionTrajectories: Map<string, EmotionTrajectory[]> = new Map();
    private memoryIdCounter: Map<string, number> = new Map();
    private logIdCounter: number = 0;
    private trajectoryIdCounter: Map<string, number> = new Map();
    private initialized: boolean = false;

    constructor(config: StorageConfig = {}) {
        this.dbPath = config.dbPath || path.join(projectRoot, 'mcp-server', 'gateway_data');
        this.storageType = config.storageType || 'jsonl';
    }

    async initialize(): Promise<void> {
        if (this.initialized) return;
        
        if (this.storageType === 'jsonl') {
            await this.ensureDirectory();
            await this.loadFromDisk();
        }
        this.initialized = true;
    }

    private async ensureDirectory(): Promise<void> {
        try {
            await fs.mkdir(this.dbPath, { recursive: true });
        } catch (error) {
            // Directory may already exist
        }
    }

    private getFilePath(type: 'memories' | 'interventions' | 'trajectories'): string {
        return path.join(this.dbPath, `${type}.jsonl`);
    }

    private async loadFromDisk(): Promise<void> {
        try {
            const memoriesPath = this.getFilePath('memories');
            const memoriesData = await readLog(memoriesPath);
            const memoriesLines = memoriesData.split('\n').filter(line => line.trim());
            
            for (const line of memoriesLines) {
                try {
                    const data = JSON.parse(line);
                    const userId = data.user_id || 'default';
                    if (!this.memories.has(userId)) {
                        this.memories.set(userId, []);
                    }
                    this.memories.get(userId)!.push(data);
                    const id = data.id || 0;
                    const currentMax = this.memoryIdCounter.get(userId) || 0;
                    this.memoryIdCounter.set(userId, Math.max(currentMax, id));
                } catch (e) {
                    // Skip invalid lines
                }
            }

            const interventionsPath = this.getFilePath('interventions');
            const interventionsData = await readLog(interventionsPath);
            const interventionsLines = interventionsData.split('\n').filter(line => line.trim());
            
            for (const line of interventionsLines) {
                try {
                    const data = JSON.parse(line);
                    this.interventionLogs.push(data);
                    const id = data.id || 0;
                    this.logIdCounter = Math.max(this.logIdCounter, id);
                } catch (e) {
                    // Skip invalid lines
                }
            }

            const trajectoriesPath = this.getFilePath('trajectories');
            const trajectoriesData = await readLog(trajectoriesPath);
            const trajectoriesLines = trajectoriesData.split('\n').filter(line => line.trim());
            
            for (const line of trajectoriesLines) {
                try {
                    const data = JSON.parse(line);
                    const userId = data.user_id || 'default';
                    if (!this.emotionTrajectories.has(userId)) {
                        this.emotionTrajectories.set(userId, []);
                    }
                    this.emotionTrajectories.get(userId)!.push(data);
                    const id = data.id || 0;
                    const currentMax = this.trajectoryIdCounter.get(userId) || 0;
                    this.trajectoryIdCounter.set(userId, Math.max(currentMax, id));
                } catch (e) {
                    // Skip invalid lines
                }
            }
        } catch (error) {
            throw error;
        }
    }

    private async appendToFile(type: 'memories' | 'interventions' | 'trajectories', data: object): Promise<void> {
        if (this.storageType !== 'jsonl') return;
        
        const filePath = this.getFilePath(type);
        const line = JSON.stringify(data) + '\n';
        await fs.appendFile(filePath, line, 'utf-8');
    }

    async saveMemory(memory: MemoryCandidate, userId: string = 'default'): Promise<number> {
        await this.initialize();
        
        const currentMax = this.memoryIdCounter.get(userId) || 0;
        const id = currentMax + 1;
        this.memoryIdCounter.set(userId, id);
        
        const savedMemory = {
            ...memory,
            id,
            user_id: userId,
            created_at: Date.now()
        };

        if (this.storageType === 'jsonl') {
            await this.appendToFile('memories', savedMemory);
        }
        
        if (!this.memories.has(userId)) {
            this.memories.set(userId, []);
        }
        this.memories.get(userId)!.push(savedMemory);
        
        return id;
    }

    async getMemories(
        userId: string = 'default',
        startTime?: number,
        endTime?: number,
        emotionLevel?: number
    ): Promise<MemoryCandidate[]> {
        await this.initialize();
        
        let memories = this.memories.get(userId) || [];

        if (startTime) {
            memories = memories.filter(m => m.timestamp >= startTime);
        }
        if (endTime) {
            memories = memories.filter(m => m.timestamp <= endTime);
        }

        return memories;
    }

    async getMemory(id: number, userId: string = 'default'): Promise<MemoryCandidate | null> {
        await this.initialize();
        const memories = this.memories.get(userId) || [];
        return memories.find(m => m.id === id) || null;
    }

    async updateMemory(id: number, updates: Partial<MemoryCandidate>, userId: string = 'default'): Promise<boolean> {
        await this.initialize();
        const memories = this.memories.get(userId) || [];
        const index = memories.findIndex(m => m.id === id);
        
        if (index === -1) {
            return false;
        }

        memories[index] = { ...memories[index], ...updates, updated_at: Date.now() };
        return true;
    }

    async deleteMemory(id: number, userId: string = 'default'): Promise<boolean> {
        await this.initialize();
        const memories = this.memories.get(userId) || [];
        const index = memories.findIndex(m => m.id === id);
        
        if (index === -1) {
            return false;
        }

        memories.splice(index, 1);
        return true;
    }

    async saveInterventionLog(log: Omit<InterventionLog, 'id'>): Promise<number> {
        await this.initialize();
        
        this.logIdCounter++;
        const id = this.logIdCounter;
        
        const savedLog = {
            ...log,
            user_id: diagnosticIdentity(log.user_id || 'default'),
            id,
            created_at: Date.now()
        };

        if (this.storageType === 'jsonl') {
            await this.appendToFile('interventions', savedLog);
        }
        
        this.interventionLogs.push(savedLog);
        return id;
    }

    async getInterventionLogs(
        userId: string = 'default',
        limit: number = 50
    ): Promise<InterventionLog[]> {
        await this.initialize();
        const identity = diagnosticIdentity(userId);
        return this.interventionLogs
            .filter(log => log.user_id === userId || log.user_id === identity)
            .slice(-limit)
            .map(log => ({ ...log, user_id: identity }));
    }

    async saveEmotionTrajectory(trajectory: Omit<EmotionTrajectory, 'id'>, userId: string = 'default'): Promise<number> {
        await this.initialize();
        userId = diagnosticIdentity(userId);
        
        const currentMax = this.trajectoryIdCounter.get(userId) || 0;
        const id = currentMax + 1;
        this.trajectoryIdCounter.set(userId, id);
        
        const savedTrajectory = {
            ...trajectory,
            id,
            user_id: userId,
            created_at: Date.now()
        };

        if (this.storageType === 'jsonl') {
            await this.appendToFile('trajectories', savedTrajectory);
        }
        
        if (!this.emotionTrajectories.has(userId)) {
            this.emotionTrajectories.set(userId, []);
        }
        this.emotionTrajectories.get(userId)!.push(savedTrajectory);
        
        return id;
    }

    async getEmotionTrajectory(
        userId: string = 'default',
        days: number = 7
    ): Promise<EmotionTrajectory[]> {
        await this.initialize();
        const identity = diagnosticIdentity(userId);
        const trajectories = [...(this.emotionTrajectories.get(userId) || []),
            ...(this.emotionTrajectories.get(identity) || [])];
        const now = Date.now();
        const cutoff = now - (days * 24 * 60 * 60 * 1000);

        return trajectories.filter(t => t.timestamp >= cutoff)
            .sort((a, b) => a.timestamp - b.timestamp)
            .map(t => ({ ...t, user_id: identity }));
    }

    async getRecentPADState(userId: string = 'default'): Promise<PADVector | null> {
        const trajectories = await this.getEmotionTrajectory(userId, 1);
        if (trajectories.length === 0) {
            return null;
        }
        return trajectories[trajectories.length - 1].pad_vector;
    }

    async clearUserData(userId: string = 'default'): Promise<void> {
        await this.initialize();
        this.memories.delete(userId);
        this.emotionTrajectories.delete(userId);
        const identity = diagnosticIdentity(userId);
        this.emotionTrajectories.delete(identity);
        this.interventionLogs = this.interventionLogs.filter(log => log.user_id !== userId && log.user_id !== identity);
    }
}

export const storageManager = new StorageManager();
