import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { projectRoot } from './utils.js';

export interface PersonaSignature { text: string; default: string; max_per_conversation: number; scenes: string[] }
export interface PersonaAvoid { rule: string; instead: string[] }
export interface PersonaFact { fact: string; when: string }
export interface PersonaAI {
    name: string; nickname: string; role: string; personality: string[]; core_values: string[];
    interaction_style: { tone: string; language: string; emoji_usage: string };
    traits: Record<string, number>; tone_templates: Record<string, string>; guidance: string[];
    voice?: string[]; signatures?: PersonaSignature[]; avoid?: PersonaAvoid[]; facts?: PersonaFact[];
}
export interface RuntimePersona { ai: PersonaAI; master: { name: string; nickname: string[]; timezone: string }; }

const bad = (field: string): never => { throw new Error(`Invalid persona field: ${field}`); };
function obj(v: unknown, f: string): Record<string, unknown> {
    if (!v || typeof v !== 'object' || Array.isArray(v)) return bad(f);
    return v as Record<string, unknown>;
}
function txt(v: unknown, f: string, lim = 200): string {
    if (typeof v !== 'string' || !v.trim() || v.length > lim) return bad(f);
    return v;
}
function txts(v: unknown, f: string, max = 8, lim = 200, min = 0): string[] {
    if (!Array.isArray(v) || v.length > max || v.length < min) return bad(f);
    return v.map(x => txt(x, f, lim));
}
function items<T>(v: unknown, f: string, max: number, keys: string[], parse: (it: Record<string, unknown>) => T): T[] {
    if (!Array.isArray(v) || v.length > max) return bad(f);
    return v.map(x => {
        const it = obj(x, f), got = Object.keys(it);
        if (got.length !== keys.length || got.some(k => !keys.includes(k))) return bad(f);
        return parse(it);
    });
}

export function validatePersona(value: unknown): RuntimePersona {
    const raw = obj(value, 'root'), ai = obj(raw.ai, 'ai'), master = obj(raw.master, 'master');
    const style = obj(ai.interaction_style, 'interaction_style'), traits = obj(ai.traits, 'traits'), templates = obj(ai.tone_templates, 'tone_templates');
    const tKeys = ['openness', 'conscientiousness', 'extraversion', 'agreeableness', 'neuroticism'];
    if (Object.keys(traits).length !== tKeys.length || tKeys.some(k => typeof traits[k] !== 'number' || !Number.isFinite(traits[k]) || (traits[k] as number) < 0 || (traits[k] as number) > 1)) return bad('traits');
    if (style.tone !== 'current_request_first' || style.language !== 'chinese' || style.emoji_usage !== 'minimal') return bad('interaction_style');
    if (!Object.hasOwn(templates, 'default') || Object.keys(templates).length > 8 || Object.values(templates).some(v => !txt(v, 'tone_templates').includes('{response}'))) return bad('tone_templates');
    const timezone = txt(master.timezone, 'master.timezone', 80);
    new Intl.DateTimeFormat('en', { timeZone: timezone });
    const l1: Partial<PersonaAI> = {};
    if (ai.voice !== undefined) l1.voice = txts(ai.voice, 'voice', 6, 120);
    if (ai.signatures !== undefined) l1.signatures = items(ai.signatures, 'signatures', 4, ['text', 'default', 'max_per_conversation', 'scenes'], s => {
        const n = s.max_per_conversation;
        if (typeof n !== 'number' || !Number.isInteger(n) || n < 1 || n > 3) return bad('signatures');
        return { text: txt(s.text, 'signatures', 60), default: txt(s.default, 'signatures', 60), max_per_conversation: n, scenes: txts(s.scenes, 'signatures', 4, 20, 1) };
    });
    if (ai.avoid !== undefined) l1.avoid = items(ai.avoid, 'avoid', 6, ['rule', 'instead'], a => ({ rule: txt(a.rule, 'avoid', 80), instead: txts(a.instead, 'avoid', 3, 80, 2) }));
    if (ai.facts !== undefined) l1.facts = items(ai.facts, 'facts', 6, ['fact', 'when'], f => ({ fact: txt(f.fact, 'facts', 80), when: txt(f.when, 'facts', 40) }));
    const persona: RuntimePersona = {
        ai: {
            name: txt(ai.name, 'ai.name', 80), nickname: txt(ai.nickname, 'ai.nickname', 80), role: txt(ai.role, 'ai.role'),
            personality: txts(ai.personality, 'personality'), core_values: txts(ai.core_values, 'core_values'),
            interaction_style: { tone: style.tone, language: style.language, emoji_usage: style.emoji_usage },
            traits: traits as Record<string, number>, tone_templates: templates as Record<string, string>,
            guidance: txts(ai.guidance, 'guidance'), ...l1,
        },
        master: { name: txt(master.name, 'master.name', 80), nickname: txts(master.nickname, 'master.nickname'), timezone },
    };
    if (JSON.stringify(persona.ai).length > 2600) throw new Error('Persona context exceeds 2600 characters');
    return persona;
}

export async function loadPersona(root = projectRoot): Promise<RuntimePersona> {
    const readOpt = (p: string) => readFile(path.join(root, p), 'utf8').catch((e: NodeJS.ErrnoException) => { if (e.code === 'ENOENT') return undefined; throw e; });
    const local = await readOpt('config/persona.local.json');
    if (local !== undefined) {
        try { return validatePersona(JSON.parse(local)); } catch { throw new Error('Invalid config/persona.local.json'); }
    }
    const source = await readOpt('config/persona.yaml');
    if (source === undefined) return validatePersona(JSON.parse(await readFile(path.join(root, 'config/persona.json'), 'utf8')));
    const { parse } = await import('yaml');
    try { return validatePersona(parse(source)); } catch { throw new Error('Invalid config/persona.yaml'); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
    try { console.log(JSON.stringify(await loadPersona())); }
    catch { console.error('Unable to load persona configuration'); process.exitCode = 1; }
}
