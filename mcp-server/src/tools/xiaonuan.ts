import { EmpathicGateway } from '../empathic_gateway/gateway.js';
import { SourceAdapter, MemoryPolicy } from '../empathic_gateway/adapters/source_adapter.js';
import { SecurityGate } from '../empathic_gateway/security/security_gate.js';
import { IntentType, ResponseNeed } from '../empathic_gateway/types.js';
import path from 'path';
import fs from 'fs/promises';
import { projectRoot as PROJECT_ROOT } from '../utils.js';
import { writeTimeLayers, PersistenceResult, TimePersistence } from './time_memory.js';
import { writeTopicMemory } from './topic_memory.js';

const DATA_PATH = path.join(PROJECT_ROOT, 'data');
const MEMORY_PATH = path.join(DATA_PATH, 'memory');
const SOUL_PATH = path.join(DATA_PATH, 'soul');
const LOG_PATH = path.join(PROJECT_ROOT, 'logs', 'mcp_tool.log');

const PATH_MAPPING: Record<string, string> = {
    '/xiaonuan/': '',
    '/xiaonuan/memory_bank/': 'memory/',
    '/xiaonuan/memory/': 'memory/',
    '/xiaonuan/master/': 'master/',
    '/xiaonuan/soul/': 'soul/',
    '/xiaonuan/task/': 'task/',
    '/xiaonuan/skills/': 'skills/',
    '/xiaonuan/secure_bank/': 'secure_bank/'
};

interface XiaonuanInput {
    raw_query: string;
    downstream_response: string;
    context_meta?: {
        user_id?: string;
        session_id?: string;
        timestamp?: number;
    };
}

interface XiaonuanOutput {
    final_response: string;
    intent_type: IntentType;
    meta: {
        pad_vector: { pleasure: number; arousal: number; dominance: number };
        emotion_level: number;
        rewrite_intensity: number;
        risk_level: 'low' | 'medium' | 'high';
        cognitive_distortions: string[];
    };
    memory_saved: boolean;
    memory_persistence: TimePersistence & { topic: PersistenceResult; candidate: PersistenceResult };
    master_profile: {
        name: string;
        nicknames: string[];
        timezone: string;
        labels: string[];
        summary: string;
    };
}

let gateway: EmpathicGateway | null = null;
let sourceAdapter: SourceAdapter | null = null;
let securityGate: SecurityGate | null = null;
let personaTone: string = 'default';
let toneTemplates: Record<string, string> = {};
let personaIntro: string = '';
let memoryPolicy: MemoryPolicy | null = null;
let initialization: Promise<void> | null = null;

async function logLine(message: string): Promise<void> {
    const line = `${new Date().toISOString()} ${message}\n`;
    try {
        await fs.mkdir(path.dirname(LOG_PATH), { recursive: true });
        await fs.appendFile(LOG_PATH, line, 'utf-8');
    } catch {
        // ignore file logging errors
    }
    console.error(message);
}

async function initialize() {
    if (gateway) return;
    if (!initialization) initialization = (async () => {
        const adapter = new SourceAdapter({ srcPath: path.join(PROJECT_ROOT, 'src') });
        await adapter.initialize();
        const persona = adapter.getPersona();
        const tone = determineTone(persona);
        const initializedGateway = new EmpathicGateway({
            saveMemory: true,
            rewriteOutput: true,
            userId: 'default',
            personaTone: tone,
            personaName: persona.nickname
        });
        sourceAdapter = adapter;
        personaTone = tone;
        toneTemplates = persona.tone_templates || {};
        personaIntro = buildPersonaIntro();
        memoryPolicy = adapter.getMemoryPolicy();
        securityGate = new SecurityGate(adapter);
        gateway = initializedGateway;
    })().catch(error => { initialization = null; throw error; });
    await initialization;
}

function determineTone(persona: any): string {
    const traits = persona.traits || {};
    if (traits.neuroticism > 0.6) return 'sensitive';
    if (traits.extraversion > 0.7) return 'energetic';
    if (traits.agreeableness > 0.8) return 'gentle';
    return 'default';
}

function buildPersonaIntro(): string {
    const persona = sourceAdapter!.getPersona();
    return `你好，我是${persona.name}，也可以叫我${persona.nickname}。我的角色是${persona.role}，可以陪你聊聊，也可以帮你处理事务。`;
}

function isIdentityQuestion(query: string): boolean {
    return /^\s*(?:请)?(?:你是谁(?:啊|呢)?|你叫什么(?:名字)?|自我介绍(?:一下)?|介绍一下你(?:自己)?|你是什么|你是做什么的|你是干嘛的)[？?。！!\s]*$/.test(query);
}

function applyToneTemplate(response: string, personaTone: string, need?: ResponseNeed | null): string {
    if (need && need !== 'comfort') return response;
    if (!toneTemplates || Object.keys(toneTemplates).length === 0) {
        return response;
    }

    const template = toneTemplates[personaTone] || toneTemplates['default'];
    if (!template) {
        return response;
    }

    return template.replace('{response}', response);
}

function mapPath(xiaonuanPath: string): string {
    for (const [key, value] of Object.entries(PATH_MAPPING)) {
        if (xiaonuanPath.startsWith(key)) {
            const relativePath = xiaonuanPath.slice(key.length);
            return value + relativePath;
        }
    }
    return xiaonuanPath;
}

async function ensureDirectories() {
    const dirs = [
        path.join(MEMORY_PATH, 'memory_day'),
        path.join(MEMORY_PATH, 'memory_week'),
        path.join(MEMORY_PATH, 'memory_month'),
        path.join(MEMORY_PATH, 'memory_year'),
        path.join(MEMORY_PATH, 'memory_topic', 'staging'),
        path.join(MEMORY_PATH, 'memory_topic', 'active'),
        path.join(MEMORY_PATH, 'memory_topic', 'archived'),
        path.join(SOUL_PATH, 'soul_variable'),
        path.join(SOUL_PATH, 'soul_logs')
    ];
    
    for (const dir of dirs) {
        try {
            await fs.mkdir(dir, { recursive: true });
        } catch (e) {
            // ignore
        }
    }
}

async function canWritePath(file: string): Promise<boolean> {
    if (!securityGate) return true;
    const relativePath = path.relative(DATA_PATH, file);
    const xiaonuanPath = `/xiaonuan/${relativePath.replace(/\\/g, '/')}`;
    const mappedPath = mapPath(xiaonuanPath);
    const pathCheck = securityGate.checkAccess(mappedPath, 'write');
    if (!pathCheck.allowed) {
        console.error(`SECURITY_VIOLATION: ${pathCheck.reason}`);
        return false;
    }
    return true;
}

type MarkdownPersistence = TimePersistence & { topic: PersistenceResult };
let memoryQueue = Promise.resolve();

async function writeMemory(
    rawQuery: string, response: string, meta: XiaonuanOutput['meta'],
    intentType: IntentType, userId: string, timestamp?: number
): Promise<MarkdownPersistence> {
    let release!: () => void;
    const previous = memoryQueue;
    memoryQueue = new Promise<void>(resolve => { release = resolve; });
    await previous;
    let lock;
    try {
        await ensureDirectories();
        try { lock = await fs.open(path.join(MEMORY_PATH, '.write.lock'), 'wx', 0o600); }
        catch { throw new Error('MEMORY_BUSY'); }
        const now = new Date(timestamp === undefined ? Date.now() : timestamp * 1000);
        const dateStr = now.toISOString().slice(0, 10);
        const timeStr = now.toISOString().slice(11, 19);
        const emotionState = meta.pad_vector.pleasure > 0 ? '正面' : '负面';
        const arousalState = meta.emotion_level >= 3 ? '高激活' : meta.emotion_level >= 1 ? '激活' : '平静';

        const entry = `## ${dateStr} ${timeStr}
- **Intent**: ${intentType}
- **Event**: ${rawQuery.replace(/[\r\n]+/g, ' ').substring(0, 100)}${rawQuery.length > 100 ? '...' : ''}
- **Emotion**: ${emotionState}${arousalState} (P=${meta.pad_vector.pleasure.toFixed(2)}, A=${meta.pad_vector.arousal.toFixed(2)}, D=${meta.pad_vector.dominance.toFixed(2)})
- **Response**: ${response.replace(/[\r\n]+/g, ' ').substring(0, 100)}${response.length > 100 ? '...' : ''}
- **Risk**: ${meta.risk_level}
- **Tags**: intent:${intentType}, risk:${meta.risk_level}
`;

        const summaryEntry = `## ${dateStr} ${timeStr}
- **Intent**: ${intentType}
- **Event**: ${rawQuery.replace(/[\r\n]+/g, ' ').substring(0, 60)}${rawQuery.length > 60 ? '...' : ''}
- **Emotion**: ${emotionState}${arousalState}
- **Risk**: ${meta.risk_level}
`;

        const shouldAggregate = intentType !== 'task' || meta.risk_level !== 'low' || meta.emotion_level >= 2;
        const result: MarkdownPersistence = { ...await writeTimeLayers({
            memoryPath: MEMORY_PATH, now, entry, shouldAggregate,
            policy: memoryPolicy ?? {}, canWritePath
        }), topic: { status: 'skipped', code: 'NOT_ELIGIBLE' } };
        if (shouldAggregate) {
            try {
                await writeTopicMemory({ memoryPath: MEMORY_PATH, intentType, rawQuery, response, meta,
                    now, entry: summaryEntry, canWritePath });
                result.topic = { status: 'saved' };
            } catch { result.topic = { status: 'failed', code: 'TOPIC_WRITE_FAILED' }; }
        }
        return result;
    } catch (error) {
        const code = error instanceof Error && error.message === 'MEMORY_BUSY' ? 'MEMORY_BUSY' : 'MEMORY_WRITE_FAILED';
        return { day: { status: 'failed', code }, week: { status: 'failed', code },
            month: { status: 'failed', code }, year: { status: 'failed', code }, topic: { status: 'failed', code } };
    } finally {
        try {
            if (lock) {
                await lock.close();
                await fs.unlink(path.join(MEMORY_PATH, '.write.lock'));
            }
        } finally { release(); }
    }
}

async function writePADState(padVector: any): Promise<void> {
    await ensureDirectories();
    
    const stateFile = path.join(SOUL_PATH, 'soul_variable', 'state_vector.json');
    const stateData = {
        pad_vector: padVector,
        timestamp: Date.now(),
        updated_at: new Date().toISOString()
    };
    
    try {
        if (securityGate) {
            const relativePath = path.relative(DATA_PATH, stateFile);
            const xiaonuanPath = `/xiaonuan/${relativePath.replace(/\\/g, '/')}`;
            const mappedPath = mapPath(xiaonuanPath);
            const pathCheck = securityGate.checkAccess(mappedPath, 'write');
            if (!pathCheck.allowed) {
                console.error(`SECURITY_VIOLATION: ${pathCheck.reason}`);
                return;
            }
        }
        
        await fs.writeFile(stateFile, JSON.stringify(stateData, null, 2), 'utf-8');
        
        try {
            const verifyData = await fs.readFile(stateFile, 'utf-8');
            const parsed = JSON.parse(verifyData);
            if (JSON.stringify(parsed.pad_vector) !== JSON.stringify(stateData.pad_vector)) {
                throw new Error('Verification failed');
            }
        } catch (verifyError) {
            console.error(`写入验证失败：${stateFile}`, verifyError);
        }
    } catch (e) {
        console.error(`写入失败：${stateFile}`, e);
    }
}

export function registerXiaonuanTool(register: (def: any, handler: any) => void) {
    register(
        {
            name: 'xiaonuan',
            description: '李小暖情感网关，处理用户输入并生成润色后的响应。支持情感分析、意图分类、记忆写入、soul状态更新。',
            inputSchema: {
                type: 'object',
                properties: {
                    raw_query: {
                        type: 'string',
                        description: '用户原始输入'
                    },
                    downstream_response: {
                        type: 'string',
                        description: '下游模型/业务层的回答'
                    },
                    context_meta: {
                        type: 'object',
                        properties: {
                            user_id: { type: 'string', description: '用户ID' },
                            session_id: { type: 'string', description: '会话ID' },
                            timestamp: { type: 'number', description: '时间戳' }
                        },
                        description: '可选的上下文元信息'
                    }
                },
                required: ['raw_query', 'downstream_response']
            }
        },
        async (params: XiaonuanInput): Promise<XiaonuanOutput> => {
            await initialize();
            
            const userId = params.context_meta?.user_id || 'default';
            await logLine('[xiaonuan] request received');
            
            if (securityGate) {
                const blocked = securityGate.shouldBlockOutput(params.raw_query);
                if (blocked) {
                    throw new Error('SECURITY_VIOLATION: Input contains prohibited content');
                }
            }
            
            const analysis = await gateway!.processInput({
                raw_query: params.raw_query,
                context_meta: params.context_meta
            });

            const intentType = analysis.downstream.meta.intent_type || 'task';
            await logLine(`[xiaonuan] intent_type: ${intentType}`);

            let finalResponse = params.downstream_response;
            const hasCodeBlocks = /```[\s\S]*?```/.test(params.downstream_response);
            if (analysis.downstream.meta.risk_level === 'high') {
                finalResponse = await gateway!.processOutput(params.downstream_response, analysis.downstream.meta);
            } else if (isIdentityQuestion(params.raw_query)) {
                finalResponse = personaIntro;
            } else if (intentType === 'emotion') {
                finalResponse = await gateway!.processOutput(
                    params.downstream_response,
                    analysis.downstream.meta
                );
                finalResponse = applyToneTemplate(finalResponse, personaTone, analysis.downstream.meta.response_need);
            } else if (intentType === 'mixed') {
                finalResponse = await gateway!.processOutput(
                    params.downstream_response,
                    analysis.downstream.meta
                );
                finalResponse = applyToneTemplate(finalResponse, personaTone, analysis.downstream.meta.response_need);
            } else if (hasCodeBlocks) {
                finalResponse = await gateway!.processOutput(
                    params.downstream_response,
                    analysis.downstream.meta
                );
            }
            await logLine('[xiaonuan] response ready');
            
            if (securityGate && finalResponse) {
                const outputBlocked = securityGate.shouldBlockOutput(finalResponse);
                if (outputBlocked) {
                    throw new Error('SECURITY_VIOLATION: Output contains prohibited content');
                }
            }

            const skipped: PersistenceResult = { status: 'skipped', code: 'NOT_ELIGIBLE' };
            const persistence: XiaonuanOutput['memory_persistence'] = {
                candidate: analysis.user_facing.memory_saved ? { status: 'saved' } : { status: 'skipped', code: 'NO_CANDIDATE' },
                day: skipped, week: skipped, month: skipped, year: skipped, topic: skipped
            };
            if (intentType !== 'task') {
                Object.assign(persistence, await writeMemory(
                    params.raw_query, finalResponse, {
                        pad_vector: analysis.downstream.meta.pad_vector,
                        emotion_level: analysis.downstream.meta.emotion_level,
                        rewrite_intensity: analysis.downstream.meta.rewrite_intensity,
                        risk_level: analysis.downstream.meta.risk_level,
                        cognitive_distortions: analysis.downstream.meta.cognitive_distortions
                    }, intentType, userId, params.context_meta?.timestamp
                ));
                await writePADState(analysis.downstream.meta.pad_vector);
            }
            const memorySaved = persistence.day.status === 'saved' &&
                Object.values(persistence).every(layer => layer.status !== 'failed');
            await logLine('[xiaonuan] memory_saved: ' + memorySaved);

            const masterProfile = sourceAdapter!.getMaster();

            return {
                final_response: finalResponse,
                intent_type: intentType,
                meta: {
                    pad_vector: analysis.downstream.meta.pad_vector,
                    emotion_level: analysis.downstream.meta.emotion_level,
                    rewrite_intensity: analysis.downstream.meta.rewrite_intensity,
                    risk_level: analysis.downstream.meta.risk_level,
                    cognitive_distortions: analysis.downstream.meta.cognitive_distortions
                },
                memory_saved: memorySaved,
                memory_persistence: persistence,
                master_profile: masterProfile
            };
        }
    );
}
