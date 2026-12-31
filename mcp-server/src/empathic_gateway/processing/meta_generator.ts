import { PADVector, GatewayMeta, IntentType } from '../types.js';
import { getEmotionLevel, getRiskLevel } from '../emotion/emotion_classifier.js';
import { detectCognitiveDistortions } from '../emotion/cognitive_distortion.js';
import { calculateRewriteIntensity } from '../emotion/rewrite_intensity.js';
import { checkTriggerRules, TriggerResult } from './rule_engine.js';
import { classifyResponseNeed } from './intent_classifier.js';

export function generateMeta(rawQuery: string, padVector: PADVector, intentType: IntentType, triggerResult?: TriggerResult) {
    return evaluateInput(rawQuery, padVector, intentType, triggerResult).meta;
}

export function evaluateInput(rawQuery: string, padVector: PADVector, intentType: IntentType, triggerResult?: TriggerResult) {
    const emotionLevel = getEmotionLevel(padVector.arousal);
    const riskLevel = getRiskLevel(padVector, emotionLevel);
    const cognitiveDistortions = intentType === 'task' ? [] : detectCognitiveDistortions(rawQuery);
    const trigger = triggerResult || checkTriggerRules(padVector, cognitiveDistortions, emotionLevel);
    const rewriteIntensity = calculateRewriteIntensity(emotionLevel, trigger.intervention_type);
    const confidence = Math.min(1.0, 0.5 + Math.min(padVector.arousal / 0.8, 1.0) * 0.3
        + (cognitiveDistortions.length > 0 ? Math.min(cognitiveDistortions.length * 0.1, 0.2) : 0)
        + (intentType === 'emotion' ? 0.15 : intentType === 'task' ? 0.1 : 0.05)
        + (Math.abs(padVector.pleasure) > 0.5 ? 0.1 : 0));
    const meta: GatewayMeta = {
        emotion_level: emotionLevel, pad_vector: padVector, trigger_reason: trigger.trigger_reason,
        rewrite_intensity: rewriteIntensity, confidence, cognitive_distortions: cognitiveDistortions,
        risk_level: riskLevel, intent_type: intentType, response_need: classifyResponseNeed(rawQuery),
        cognition_labels: [], master_summary: '', persona_tone: '',
    };
    return { meta, trigger };
}
