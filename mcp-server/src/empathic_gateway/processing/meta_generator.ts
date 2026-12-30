import { 
    PADVector, 
    GatewayMeta,
    IntentType 
} from '../types.js';
import { 
    getEmotionLevel, 
    getRiskLevel,
    detectCognitiveDistortions,
    calculateRewriteIntensity
} from '../emotion/index.js';
import { checkTriggerRules, TriggerResult } from './rule_engine.js';
import { classifyResponseNeed } from './intent_classifier.js';

export function generateMeta(
    rawQuery: string,
    padVector: PADVector,
    intentType: IntentType,
    triggerResult?: TriggerResult
) {
    return evaluateInput(rawQuery, padVector, intentType, triggerResult).meta;
}

export function evaluateInput(
    rawQuery: string,
    padVector: PADVector,
    intentType: IntentType,
    triggerResult?: TriggerResult
) {
    const emotionLevel = getEmotionLevel(padVector.arousal);
    const riskLevel = getRiskLevel(padVector, emotionLevel);
    // Task wording such as “必须” is not a personal appraisal. PAD safety rules still apply.
    const cognitiveDistortions = intentType === 'task' ? [] : detectCognitiveDistortions(rawQuery);

    if (!triggerResult) {
        triggerResult = checkTriggerRules(padVector, cognitiveDistortions, emotionLevel);
    }

    const rewriteIntensity = calculateRewriteIntensity(emotionLevel, triggerResult.intervention_type);

    const confidence = calculateConfidence(padVector, cognitiveDistortions, intentType);

    const meta: GatewayMeta = {
        emotion_level: emotionLevel,
        pad_vector: padVector,
        trigger_reason: triggerResult.trigger_reason,
        rewrite_intensity: rewriteIntensity,
        confidence,
        cognitive_distortions: cognitiveDistortions,
        risk_level: riskLevel,
        intent_type: intentType,
        response_need: classifyResponseNeed(rawQuery),
        cognition_labels: [],
        master_summary: '',
        persona_tone: ''
    };
    return { meta, trigger: triggerResult };
}

function calculateConfidence(
    padVector: PADVector,
    distortions: string[],
    intentType: IntentType
): number {
    let confidence = 0.5;

    const arousalConfidence = Math.min(padVector.arousal / 0.8, 1.0) * 0.3;
    confidence += arousalConfidence;

    if (distortions.length > 0) {
        confidence += Math.min(distortions.length * 0.1, 0.2);
    }

    if (intentType === 'emotion') {
        confidence += 0.15;
    } else if (intentType === 'task') {
        confidence += 0.1;
    } else {
        confidence += 0.05;
    }

    if (Math.abs(padVector.pleasure) > 0.5) {
        confidence += 0.1;
    }

    return Math.min(confidence, 1.0);
}
