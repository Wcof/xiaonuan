/** Shared turn analysis. No host, storage, model or transport dependencies. */
import { calculatePADVector } from './empathic_gateway/emotion/pad_calculator.js';
import { classifyIntent } from './empathic_gateway/processing/intent_classifier.js';
import { evaluateInput } from './empathic_gateway/processing/meta_generator.js';

export function analyzeTurn(text: string) {
    if (typeof text !== 'string' || text.length > 200000) throw new Error('Invalid input');
    return evaluateInput(text, calculatePADVector(text), classifyIntent(text));
}
