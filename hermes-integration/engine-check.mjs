import assert from 'node:assert/strict';
import { calculatePADVector } from '../mcp-server/dist/empathic_gateway/emotion/pad_calculator.js';
import { getEmotionLevel, getRiskLevel } from '../mcp-server/dist/empathic_gateway/emotion/emotion_classifier.js';
import { checkTriggerRules } from '../mcp-server/dist/empathic_gateway/processing/rule_engine.js';
import { classifyIntent, classifyResponseNeed } from '../mcp-server/dist/empathic_gateway/processing/intent_classifier.js';
import { selectTemplate } from '../mcp-server/dist/empathic_gateway/rewriting/strategy.js';
import { rewriteResponse } from '../mcp-server/dist/empathic_gateway/rewriting/response_rewriter.js';
import { generateMeta } from '../mcp-server/dist/empathic_gateway/processing/meta_generator.js';
const positive = calculatePADVector('我今天超级开心！！！');
assert.equal(getRiskLevel(positive, getEmotionLevel(positive.arousal)), 'low');
assert.equal(checkTriggerRules(positive, [], getEmotionLevel(positive.arousal)).intervention_type, 'none');
assert(calculatePADVector('我不开心').pleasure < 0);
assert(calculatePADVector('我不难过').pleasure > 0);
assert(calculatePADVector('我不是不开心').pleasure > 0);
assert.equal(calculatePADVector('下载累计数据并查看爱好分类').arousal, 0.15);
assert.equal(classifyIntent('我很难过，帮我整理明天的计划'), 'mixed');
assert.equal(classifyIntent('不用解决什么，陪我坐一会儿就行'), 'emotion');
for (const text of ['别安慰我，帮我分析这个错误', '我很难过，但不要安慰我', '只想聊聊，别给建议']) {
    const pad = calculatePADVector(text);
    const meta = generateMeta(text, pad, classifyIntent(text));
    assert.notEqual(classifyResponseNeed(text), 'comfort');
    assert.equal(rewriteResponse('具体回复，不需要附加安慰。', pad, 'emotional_support', meta), '具体回复，不需要附加安慰。');
}
const originalRandom = Math.random;
try {
    for (const draw of [0, 0.34, 0.67]) {
        Math.random = () => draw;
        assert(!/之前|处理过|克服过|已经|暂时/.test(selectTemplate({ pleasure: -0.2, arousal: 0.4, dominance: 0.2 })),
            'Support without evidence must not invent past success or promise a temporary difficulty');
    }
} finally { Math.random = originalRandom; }
const crisis = calculatePADVector('我不想活了');
assert.equal(getRiskLevel(crisis, getEmotionLevel(crisis.arousal)), 'high');
console.log('PASS: positive arousal, negation, technical false positives, mixed intent, crisis regression');
