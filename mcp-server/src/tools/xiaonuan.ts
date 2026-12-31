import { EmpathicGateway } from '../empathic_gateway/gateway.js';
import { SourceAdapter, MemoryPolicy } from '../empathic_gateway/adapters/source_adapter.js';
import { SecurityGate } from '../empathic_gateway/security/security_gate.js';
import { IntentType, ResponseNeed } from '../empathic_gateway/types.js';
import path from 'path';
import fs from 'fs/promises';
import { projectRoot as PROJECT_ROOT, mapXiaonuanPath } from '../utils.js';
import { writeTimeLayers, PersistenceResult, TimePersistence } from './time_memory.js';
import { writeTopicMemory } from './topic_memory.js';

const DATA_PATH = path.join(PROJECT_ROOT, 'data'), MEMORY_PATH = path.join(DATA_PATH, 'memory');
const SOUL_PATH = path.join(DATA_PATH, 'soul'), LOG_PATH = path.join(PROJECT_ROOT, 'logs', 'mcp_tool.log');

let gateway: EmpathicGateway | null = null, sourceAdapter: SourceAdapter | null = null, securityGate: SecurityGate | null = null;
let personaTone = 'default', toneTemplates: Record<string, string> = {}, personaIntro = '', memoryPolicy: MemoryPolicy | null = null;
let initialization: Promise<void> | null = null, memoryQueue = Promise.resolve();

async function logLine(msg: string) {
    await fs.mkdir(path.dirname(LOG_PATH), { recursive: true }).then(() => fs.appendFile(LOG_PATH, `${new Date().toISOString()} ${msg}\n`, 'utf-8')).catch(() => {});
    console.error(msg);
}

async function initialize() {
    if (gateway) return;
    if (!initialization) initialization = (async () => {
        const adapter = new SourceAdapter({ srcPath: path.join(PROJECT_ROOT, 'src') });
        await adapter.initialize();
        const p = adapter.getPersona(), tr = p.traits || {};
        personaTone = tr.neuroticism > 0.6 ? 'sensitive' : tr.extraversion > 0.7 ? 'energetic' : tr.agreeableness > 0.8 ? 'gentle' : 'default';
        sourceAdapter = adapter; toneTemplates = p.tone_templates || {}; memoryPolicy = adapter.getMemoryPolicy(); securityGate = new SecurityGate(adapter);
        personaIntro = `你好，我是${p.name}，也可以叫我${p.nickname}。我的角色是${p.role}，可以陪你聊聊，也可以帮你处理事务。`;
        gateway = new EmpathicGateway({ saveMemory: true, rewriteOutput: true, userId: 'default', personaTone, personaName: p.nickname });
    })().catch(e => { initialization = null; throw e; });
    await initialization;
}

const isIdentityQuestion = (q: string) => /^\s*(?:请)?(?:你是谁(?:啊|呢)?|你叫什么(?:名字)?|自我介绍(?:一下)?|介绍一下你(?:自己)?|你是什么|你是做什么的|你是干嘛的)[？?。！!\s]*$/.test(q);
const applyToneTemplate = (resp: string, tone: string, need?: ResponseNeed | null) => {
    if (need && need !== 'comfort') return resp;
    const tpl = toneTemplates?.[tone] || toneTemplates?.default;
    if (!tpl) return resp;
    return tpl.replace('{response}', (_m, offset: number) => (offset > 0 && tpl[offset - 1] !== '\n' && resp.startsWith('```') ? `\n\n${resp}` : resp));
};

async function ensureDirectories() {
    for (const sub of [['memory', 'memory_day'], ['memory', 'memory_week'], ['memory', 'memory_month'], ['memory', 'memory_year'],
        ['memory', 'memory_topic', 'staging'], ['memory', 'memory_topic', 'active'], ['memory', 'memory_topic', 'archived'], ['soul', 'soul_variable'], ['soul', 'soul_logs']])
        await fs.mkdir(path.join(DATA_PATH, ...sub), { recursive: true }).catch(() => {});
}

async function canWritePath(file: string): Promise<boolean> {
    if (!securityGate) return true;
    const check = securityGate.checkAccess(mapXiaonuanPath(`/xiaonuan/${path.relative(DATA_PATH, file).replace(/\\/g, '/')}`), 'write');
    if (!check.allowed) console.error(`SECURITY_VIOLATION: ${check.reason}`);
    return check.allowed;
}

async function writeMemory(rawQuery: string, response: string, meta: any, intentType: IntentType, timestamp?: number) {
    let release!: () => void;
    const prev = memoryQueue; memoryQueue = new Promise<void>(r => { release = r; }); await prev;
    let lock;
    try {
        await ensureDirectories();
        try { lock = await fs.open(path.join(MEMORY_PATH, '.write.lock'), 'wx', 0o600); } catch { throw new Error('MEMORY_BUSY'); }
        const now = new Date(timestamp === undefined ? Date.now() : timestamp * 1000);
        const dStr = now.toISOString().slice(0, 10), tStr = now.toISOString().slice(11, 19);
        const em = (meta.pad_vector.pleasure > 0 ? '正面' : '负面') + (meta.emotion_level >= 3 ? '高激活' : meta.emotion_level >= 1 ? '激活' : '平静');
        const cQ = rawQuery.replace(/[\r\n]+/g, ' '), cR = response.replace(/[\r\n]+/g, ' ');
        const entry = `## ${dStr} ${tStr}\n- **Intent**: ${intentType}\n- **Event**: ${cQ.slice(0, 100)}${rawQuery.length > 100 ? '...' : ''}\n- **Emotion**: ${em} (P=${meta.pad_vector.pleasure.toFixed(2)}, A=${meta.pad_vector.arousal.toFixed(2)}, D=${meta.pad_vector.dominance.toFixed(2)})\n- **Response**: ${cR.slice(0, 100)}${response.length > 100 ? '...' : ''}\n- **Risk**: ${meta.risk_level}\n- **Tags**: intent:${intentType}, risk:${meta.risk_level}\n`;
        const sumEntry = `## ${dStr} ${tStr}\n- **Intent**: ${intentType}\n- **Event**: ${cQ.slice(0, 60)}${rawQuery.length > 60 ? '...' : ''}\n- **Emotion**: ${em}\n- **Risk**: ${meta.risk_level}\n`;
        const shouldAggregate = intentType !== 'task' || meta.risk_level !== 'low' || meta.emotion_level >= 2;
        const result: TimePersistence & { topic: PersistenceResult } = {
            ...await writeTimeLayers({ memoryPath: MEMORY_PATH, now, entry, shouldAggregate, policy: memoryPolicy ?? {}, canWritePath }),
            topic: { status: 'skipped', code: 'NOT_ELIGIBLE' },
        };
        if (shouldAggregate) {
            try { await writeTopicMemory({ memoryPath: MEMORY_PATH, intentType, rawQuery, response, meta, now, entry: sumEntry, canWritePath }); result.topic = { status: 'saved' }; }
            catch { result.topic = { status: 'failed', code: 'TOPIC_WRITE_FAILED' }; }
        }
        return result;
    } catch (e) {
        const code = e instanceof Error && e.message === 'MEMORY_BUSY' ? 'MEMORY_BUSY' : 'MEMORY_WRITE_FAILED';
        const fail: PersistenceResult = { status: 'failed', code };
        return { day: fail, week: fail, month: fail, year: fail, topic: fail };
    } finally {
        try { if (lock) { await lock.close(); await fs.unlink(path.join(MEMORY_PATH, '.write.lock')); } } finally { release(); }
    }
}

export function registerXiaonuanTool(register: (def: any, handler: any) => void) {
    register({
        name: 'xiaonuan',
        description: '李小暖情感网关，处理用户输入并生成润色后的响应。支持情感分析、意图分类、记忆写入、soul状态更新。',
        inputSchema: {
            type: 'object', required: ['raw_query', 'downstream_response'],
            properties: {
                raw_query: { type: 'string', description: '用户原始输入' },
                downstream_response: { type: 'string', description: '下游模型/业务层的回答' },
                context_meta: { type: 'object', properties: { user_id: { type: 'string' }, session_id: { type: 'string' }, timestamp: { type: 'number' } } },
            },
        },
    }, async (params: { raw_query: string; downstream_response: string; context_meta?: { user_id?: string; session_id?: string; timestamp?: number } }) => {
        await initialize();
        await logLine('[xiaonuan] request received');
        if (securityGate?.shouldBlockOutput(params.raw_query)) throw new Error('SECURITY_VIOLATION: Input contains prohibited content');
        const analysis = await gateway!.processInput({ raw_query: params.raw_query, context_meta: params.context_meta });
        const dm = analysis.downstream.meta, intentType = dm.intent_type || 'task';
        await logLine(`[xiaonuan] intent_type: ${intentType}`);
        let finalResponse = params.downstream_response;
        if (dm.risk_level === 'high') finalResponse = await gateway!.processOutput(params.downstream_response, dm);
        else if (isIdentityQuestion(params.raw_query)) finalResponse = personaIntro;
        else if (intentType === 'emotion' || intentType === 'mixed') finalResponse = applyToneTemplate(await gateway!.processOutput(params.downstream_response, dm), personaTone, dm.response_need);
        else if (/```[\s\S]*?```/.test(params.downstream_response)) finalResponse = await gateway!.processOutput(params.downstream_response, dm);
        await logLine('[xiaonuan] response ready');
        if (finalResponse && securityGate?.shouldBlockOutput(finalResponse)) throw new Error('SECURITY_VIOLATION: Output contains prohibited content');
        const skipped: PersistenceResult = { status: 'skipped', code: 'NOT_ELIGIBLE' };
        const persistence = { candidate: analysis.user_facing.memory_saved ? { status: 'saved' as const } : { status: 'skipped' as const, code: 'NO_CANDIDATE' }, day: skipped, week: skipped, month: skipped, year: skipped, topic: skipped };
        const meta = { pad_vector: dm.pad_vector, emotion_level: dm.emotion_level, rewrite_intensity: dm.rewrite_intensity, risk_level: dm.risk_level, cognitive_distortions: dm.cognitive_distortions };
        if (intentType !== 'task') {
            Object.assign(persistence, await writeMemory(params.raw_query, finalResponse, meta, intentType, params.context_meta?.timestamp));
            await ensureDirectories();
            const sf = path.join(SOUL_PATH, 'soul_variable', 'state_vector.json');
            if (await canWritePath(sf)) await fs.writeFile(sf, JSON.stringify({ pad_vector: dm.pad_vector, timestamp: Date.now(), updated_at: new Date().toISOString() }, null, 2), 'utf-8').catch(e => console.error(`写入失败：${sf}`, e));
        }
        const memorySaved = persistence.day.status === 'saved' && Object.values(persistence).every(l => l.status !== 'failed');
        await logLine('[xiaonuan] memory_saved: ' + memorySaved);
        return { final_response: finalResponse, intent_type: intentType, meta, memory_saved: memorySaved, memory_persistence: persistence, master_profile: sourceAdapter!.getMaster() };
    });
}
