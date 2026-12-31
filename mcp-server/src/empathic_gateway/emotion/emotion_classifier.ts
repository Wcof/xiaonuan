import { PADVector } from '../types.js';

export function getEmotionLevel(arousal: number): number {
    return arousal < 0.3 ? 0 : arousal < 0.6 ? 1 : arousal < 0.8 ? 2 : arousal < 0.95 ? 3 : 4;
}

export function getEmotionLevelLabel(level: number): string {
    return ({ 0: '平静', 1: '激活', 2: '高激活', 3: '极端', 4: '危机' } as Record<number, string>)[level] || '未知';
}

export function getEmotionState(pad: PADVector): string {
    if (pad.pleasure < 0.3 && pad.arousal > 0.6) return '负面高激活';
    if (pad.dominance < 0.3) return '无力感';
    if (pad.pleasure > 0.6 && pad.arousal > 0.6) return '正面高激活';
    if (pad.pleasure > 0.6 && pad.arousal < 0.4) return '平静愉悦';
    if (pad.arousal < 0.3) return '冷静';
    if (pad.arousal > 0.8) return '激动';
    return '中性';
}

export function getRiskLevel(pad: PADVector, emotionLevel: number): 'low' | 'medium' | 'high' {
    if ((emotionLevel >= 3 && pad.pleasure < -0.5) || (pad.pleasure < -0.7 && pad.arousal > 0.8)) return 'high';
    return pad.pleasure < -0.5 && pad.arousal > 0.6 ? 'medium' : 'low';
}
