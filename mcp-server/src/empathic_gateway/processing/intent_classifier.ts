import { IntentType, ResponseNeed } from '../types.js';

const TASK_INDICATORS = {
    verbs: ['查', '找', '看', '请', '帮', '计算', '翻译', '写', '制作', '创建', '生成', '获取', '提供', '告诉', '解释', '分析', '整理', '汇总', '搜索', '下载', '发送', '安排', '提醒', '计划', '预约', '预订'],
    questionWords: ['什么', '怎么', '如何', '为什么', '哪里', '多少', '几', '是不是', '有没有', '能否', '可以', '会不会', '是不是'],
    explicitTask: [/^\s*(帮我|请|麻烦|能不能|可以|帮我一下)/, /[吗\?？]$/, /^(帮我|帮我查|帮我找|帮我看)/, /^(请|请问|麻烦)/],
};

const EMOTION_VERBS = ['觉得', '感到', '感觉', '认为', '心情', '情绪', '难过', '开心', '生气', '害怕', '担心', '郁闷', '压抑', '焦虑', '烦躁', '累', '疲惫', '无力'];
const SELF_REFS = ['我', '我的', '我们', '我们的', '我自己'];
const EMOTION_WORDS = ['难过', '伤心', '沮丧', '失望', '绝望', '痛苦', '悲伤', '开心', '高兴', '快乐', '兴奋', '愉快', '喜悦', '生气', '愤怒', '恼火', '火大', '不爽', '害怕', '恐惧', '担心', '焦虑', '紧张', '不安', '累', '疲惫', '疲倦', '困', '乏', '孤独', '寂寞', '孤单', '没人陪', '压抑', '烦躁', '郁闷', '烦', '无奈', '无力', '爱', '喜欢', '幸福', '温暖', '感动', '感激', '感慨', '感慨万千'];
const TASK_STRIP_WORDS = ['难过', '伤心', '沮丧', '失望', '绝望', '痛苦', '悲伤', '开心', '高兴', '快乐', '兴奋', '愉快', '喜悦', '生气', '愤怒', '恼火', '火大', '不爽', '害怕', '恐惧', '担心', '焦虑', '紧张', '不安', '累', '疲惫', '疲倦', '困', '乏', '好累', '好烦', '孤独', '寂寞', '孤单', '压抑', '烦躁', '郁闷', '无奈', '无力', '烦', '压力大', '崩溃'];

function unquoted(query: string): string {
    return query.replace(/```[\s\S]*?```|`[^`]*`|“[^”]*”|「[^」]*」|‘[^’]*’|"[^"]*"|'[^']*'/g, ' ');
}

export function classifyResponseNeed(query: string): ResponseNeed | null {
    let need: ResponseNeed | null = null;
    const patterns: [ResponseNeed, RegExp][] = [
        ['listen', /(?:只想|想)(?:说说|聊聊)|听我说|陪我(?:坐|待|呆|聊|一会|一下)|(?:别|不要|不用)(?:再)?(?:给(?:我)?建议|分析|解决)/g],
        ['comfort', /安慰我|抱抱(?:我)?/g],
        ['advice', /给我(?:一些|一点|具体)?建议|我该怎么办/g],
        ['action', /(?:帮我|请你?|麻烦你?|直接)(?:先|再)?(?:写|做|查|整理|修复|分析|解释|翻译|计算|生成|搜索|总结|检查|安排|完成|执行)|^(?:解释|翻译|分析|计算|检查)/g],
    ];
    for (const clause of unquoted(query).split(/[，,。.!！?？;；\n]|但是|不过|算了/)) {
        if (/如果|假如|假设|比如|例如|(?:朋友|他|她|别人)(?:说|让|要)/.test(clause)) continue;
        const matches = patterns.flatMap(([value, pattern]) =>
            [...clause.matchAll(pattern)].map(m => ({ value, index: m.index!, text: m[0] }))
        ).sort((a, b) => a.index - b.index);
        let matchedEnd = -1, taskRequested = false;
        for (const match of matches) {
            if (match.index < matchedEnd || taskRequested) continue;
            matchedEnd = match.index + match.text.length;
            const negated = /(?:别|不|不要|不用|不必|不太想|不想|不需要|无需|不是)(?:再|先|急着|你|给我|让你|想|要|来|去|帮我|\s)*$/.test(clause.slice(0, match.index));
            need = negated ? 'auto' : match.value;
            taskRequested = need === 'action';
        }
    }
    return need;
}

export function classifyIntent(query: string): IntentType {
    const need = classifyResponseNeed(query);
    if (need === 'listen' || need === 'comfort') return 'emotion';
    query = unquoted(query);
    const taskScore = calculateTaskScore(query), emotionScore = calculateEmotionScore(query);
    const hasExplicitTask = TASK_INDICATORS.explicitTask.some(p => p.test(query));
    const hasEmotionWords = EMOTION_VERBS.some(w => query.includes(w));
    if (hasExplicitTask && taskScore > 0.3) return (hasEmotionWords && /我|心情|情绪/.test(query)) ? 'mixed' : 'task';
    if (hasEmotionWords && SELF_REFS.some(w => query.includes(w))) return taskScore > 0.4 ? 'mixed' : 'emotion';
    if ((query.includes('我') || query.includes('我们')) && emotionScore > taskScore + 0.2) return 'mixed';
    if (taskScore > emotionScore + 0.3) return 'task';
    return emotionScore > 0.5 ? 'emotion' : 'task';
}

function calculateTaskScore(query: string): number {
    let score = 0;
    for (const v of TASK_INDICATORS.verbs) if (query.includes(v)) score += 0.15;
    for (const w of TASK_INDICATORS.questionWords) if (query.includes(w)) score += 0.1;
    for (const p of TASK_INDICATORS.explicitTask) if (p.test(query)) score += 0.3;
    for (const w of ['能不能', '可以帮我', '请帮我', '麻烦帮', '帮我查', '帮我找']) if (query.includes(w)) score += 0.2;
    return Math.min(score, 1.0);
}

function calculateEmotionScore(query: string): number {
    let score = query.includes('感动') ? 0.2 : 0; // preserve historical duplicate weight for '感动'
    for (const w of EMOTION_WORDS) if (query.includes(w)) score += 0.2;
    const selfCount = (query.match(/我|我的|我们|我们的/g) || []).length;
    if (selfCount > 0) score += Math.min(selfCount * 0.1, 0.3);
    if (/^我|^我们|^我的/.test(query.trim())) score += 0.2;
    for (const p of ['真的很', '特别', '非常', '极其', '相当', '很', '好', '太', '真心']) if (query.includes(p)) score += 0.1;
    return Math.min(score, 1.0);
}

export function extractPureTask(query: string): string {
    let task = query;
    for (const w of [...TASK_STRIP_WORDS, '真的很', '特别', '非常', '极其', '相当']) task = task.replace(new RegExp(w, 'g'), '');
    task = task.replace(/\s+/g, ' ').trim();
    return (!task || task.length < 3) ? query : task;
}

export function extractEmotionContext(query: string): string {
    return TASK_STRIP_WORDS.filter(w => query.includes(w)).join(', ');
}

export type { IntentType } from '../types.js';
