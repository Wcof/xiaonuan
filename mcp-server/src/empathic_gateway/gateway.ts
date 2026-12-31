import type { GatewayInput, GatewayOutput, GatewayMeta, PADVector, EmotionTrajectory } from './types.js';
import { analyzeTurn } from '../core.js';
import { extractMemoryCandidate } from './emotion/memory_weight.js';
import { rewriteResponse } from './rewriting/response_rewriter.js';
import { storageManager } from './storage/storage_manager.js';

export interface EmpathicGatewayConfig {
    saveMemory?: boolean;
    rewriteOutput?: boolean;
    userId?: string;
    redactRawQuery?: boolean;
    personaTone?: string;
    personaName?: string;
}

export class EmpathicGateway {
    private config: EmpathicGatewayConfig;

    constructor(config: EmpathicGatewayConfig = {}) {
        this.config = { saveMemory: true, rewriteOutput: true, userId: 'default', redactRawQuery: true, ...config };
    }

    async process(rawQuery: string, downstreamResponse: string, contextMeta?: GatewayInput['context_meta']): Promise<GatewayOutput> {
        const output = await this.processInput({ raw_query: rawQuery, context_meta: contextMeta });
        const finalResponse = await this.processOutput(downstreamResponse, output.downstream.meta);
        return { ...output, user_facing: { ...output.user_facing, final_response: finalResponse } };
    }

    async processInput(input: GatewayInput): Promise<GatewayOutput> {
        const { raw_query, context_meta } = input;
        const userId = context_meta?.user_id || this.config.userId || 'default';
        const { meta, trigger } = analyzeTurn(raw_query);
        meta.persona_tone = this.config.personaTone;
        let memorySaved = false;

        if (this.config.saveMemory) {
            const candidate = extractMemoryCandidate(raw_query, '', meta.pad_vector, meta.emotion_level, meta.intent_type === 'emotion' ? 0.8 : 0.5);
            if (candidate) {
                if (this.config.redactRawQuery) candidate.summary = candidate.summary.split(' - ')[0];
                await storageManager.saveMemory(candidate, userId);
                memorySaved = true;
                await storageManager.saveEmotionTrajectory({
                    user_id: userId, timestamp: Date.now(), pad_vector: meta.pad_vector,
                    context: this.config.redactRawQuery ? undefined : raw_query,
                }, userId);
            }
        }
        if (trigger.triggered && trigger.intervention_type !== 'none') {
            await storageManager.saveInterventionLog({
                user_id: userId, timestamp: Date.now(), trigger_reason: trigger.trigger_reason,
                intervention_type: trigger.intervention_type, rewrite_intensity: meta.rewrite_intensity,
            });
        }
        return {
            downstream: { raw_query, meta },
            user_facing: { final_response: '', intervention_type: trigger.intervention_type, memory_saved: memorySaved },
        };
    }

    async processOutput(originalResponse: string, meta: GatewayMeta, currentPADState?: PADVector): Promise<string> {
        if (!this.config.rewriteOutput) return originalResponse;
        const mode = meta.risk_level === 'high' ? 'safety_protocol' : (meta.rewrite_intensity > 0.3 ? 'emotional_support' : 'none');
        return rewriteResponse(originalResponse, currentPADState || meta.pad_vector, mode, meta, {
            personaTone: this.config.personaTone, personaName: this.config.personaName,
        });
    }

    async getEmotionTrajectory(userId?: string): Promise<PADVector[]> {
        const list = await storageManager.getEmotionTrajectory(userId || this.config.userId || 'default');
        return list.map((t: EmotionTrajectory) => t.pad_vector);
    }

    async getMemories(userId?: string, _days?: number) { return storageManager.getMemories(userId || this.config.userId || 'default'); }
    async getInterventionLogs(userId?: string) { return storageManager.getInterventionLogs(userId || this.config.userId || 'default'); }
}

export const defaultGateway = new EmpathicGateway();
export function createGateway(config?: EmpathicGatewayConfig): EmpathicGateway { return new EmpathicGateway(config); }
