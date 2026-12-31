import { PADVector, MemoryCandidate } from '../types.js';

const TIME_DECAY_HALF_LIFE = 7 * 24 * 3600;

export function calculateMemoryWeight(emotionIntensity: number, timeSinceEvent: number, userEngagement = 0.5): number {
    return Math.min(emotionIntensity * Math.exp(-timeSinceEvent / TIME_DECAY_HALF_LIFE) * (0.5 + 0.5 * userEngagement), 1.0);
}

export function extractMemoryCandidate(
    rawQuery: string, _response: string, padVector: PADVector, emotionLevel: number, userEngagement = 0.7
): MemoryCandidate | null {
    const intensity = (Math.abs(padVector.pleasure) + padVector.arousal + padVector.dominance) / 3;
    if (intensity < 0.2 && emotionLevel < 2) return null;
    const state = padVector.pleasure < -0.5 && padVector.arousal > 0.6 ? '负面情绪'
        : padVector.pleasure > 0.5 && padVector.arousal > 0.5 ? '积极情绪'
        : padVector.dominance < 0.3 ? '低支配感'
        : padVector.arousal < 0.3 ? '平静状态' : '中性状态';
    const preview = rawQuery.length > 50 ? rawQuery.substring(0, 50) + '...' : rawQuery;
    const type = emotionLevel >= 3 || Math.abs(padVector.pleasure) > 0.6 || padVector.arousal > 0.7 ? 'event'
        : (padVector.dominance < 0.3 && padVector.pleasure < 0 ? 'emotion_trajectory' : 'insight');
    return {
        type, summary: `${state} - ${preview}`, emotion_trajectory: padVector,
        timestamp: Date.now(), weight: calculateMemoryWeight(intensity, 0, userEngagement),
    };
}
