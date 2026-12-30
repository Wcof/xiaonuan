import { readFileSync } from 'node:fs';
import { analyzeTurn } from '../mcp-server/dist/core.js';

const { text } = JSON.parse(readFileSync(0, 'utf8'));
const { meta, trigger } = analyzeTurn(text);
const result = {
    pad_vector: meta.pad_vector, intent_type: meta.intent_type, response_need: meta.response_need,
    emotion_level: meta.emotion_level, risk_level: meta.risk_level,
    cognitive_hints: meta.cognitive_distortions, intervention: trigger.intervention_type,
};
if (process.argv.includes('--with-persona')) {
    const { loadPersona } = await import('../mcp-server/dist/persona.js');
    result.ai = (await loadPersona()).ai;
}
console.log(JSON.stringify(result));
