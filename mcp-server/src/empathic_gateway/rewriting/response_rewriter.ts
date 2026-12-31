import { PADVector, GatewayMeta } from '../types.js';
import { selectTemplate } from './strategy.js';

export interface RewriteOptions {
    preserveTechnical?: boolean;
    addEmotionalWrapper?: boolean;
    maxWrapperLength?: number;
    personaTone?: string;
    personaName?: string;
}

const TONE_AFFIX: Record<string, [string, string]> = {
    sensitive: ['嗯...', ''], energetic: ['嘿嘿！', '！'], gentle: ['好的呢～', '～'], strict: ['', '。'],
};

const WARM_PHRASES: Record<string, string[]> = {
    sensitive: ['嗯...好的', '嗯...明白了', '嗯...我来看看'],
    energetic: ['好呀！', '没问题！', '交给我吧！'],
    gentle: ['好的呢～', '明白啦～', '我来帮你看看～'],
    strict: ['好的', '明白', '收到'],
    default: ['好的呢', '明白啦', '没问题', '我来帮你看看', '好的，让我帮你'],
};

export function rewriteResponse(
    originalResponse: string, padVector: PADVector,
    interventionType: 'none' | 'emotional_support' | 'safety_protocol',
    meta: GatewayMeta, options: RewriteOptions = {}
): string {
    const { preserveTechnical = true, addEmotionalWrapper = true, personaTone = 'default', personaName = '小暖' } = options;
    if (interventionType !== 'safety_protocol' && (meta.intent_type === 'task' || (meta.response_need && meta.response_need !== 'comfort'))) {
        return originalResponse;
    }
    const hasCodeBlocks = /```[\s\S]*?```/.test(originalResponse);
    let intensity = meta.rewrite_intensity;
    if (meta.intent_type === 'mixed') intensity = Math.min(intensity, 0.9);
    else if (hasCodeBlocks) intensity = Math.min(intensity, 0.1);
    if (interventionType === 'none' && intensity < 0.15) return originalResponse;

    let wrapper = addEmotionalWrapper ? selectTemplate(padVector) : '';
    if (personaTone && personaTone !== 'default' && wrapper && TONE_AFFIX[personaTone]?.[0]) {
        wrapper = TONE_AFFIX[personaTone][0] + wrapper + TONE_AFFIX[personaTone][1];
    }
    if (interventionType === 'safety_protocol') {
        return `[${personaName} - 情感陪护] ${wrapper}\n你现在安全吗？如果你有立即伤害自己的危险，请联系当地急救服务，并找可信任的人陪着你。\n\n` + originalResponse;
    }
    if (intensity < 0.2) {
        const phrases = WARM_PHRASES[personaTone] || WARM_PHRASES.default;
        const phrase = phrases[Math.floor(Math.random() * phrases.length)];
        return (originalResponse.startsWith(phrase) || originalResponse.startsWith('好的')) ? originalResponse : `${phrase}，${originalResponse}`;
    }
    if (!wrapper) return originalResponse;
    if (preserveTechnical || hasCodeBlocks) {
        const codeBlocks: string[] = [];
        const masked = originalResponse.replace(/```[\s\S]*?```/g, m => `__CODE_BLOCK_${codeBlocks.push(m) - 1}__`);
        const wrapped = intensity > 0.7 ? `[${personaName}] ${wrapper}\n\n${masked}` : `${masked}\n\n[${personaName}] ${wrapper}`;
        return codeBlocks.reduce((acc, block, i) => acc.replace(`__CODE_BLOCK_${i}__`, block), wrapped);
    }
    const cut = Math.floor(originalResponse.length * (1 - intensity));
    return `${originalResponse.slice(0, cut)}\n\n[${personaName}] ${wrapper} ${originalResponse.slice(cut)}`;
}

export function injectEmotionFeedback(taskResult: string, pad: PADVector): string {
    if (pad.pleasure > 0.3 && pad.arousal > 0.6) return taskResult + '\n\n太棒了！为你高兴！';
    if (pad.pleasure > 0.3) return taskResult + '\n\n很高兴能帮到你～';
    return pad.dominance < 0.3 ? taskResult + '\n\n你已经很棒了，别给自己太大压力。' : taskResult;
}
