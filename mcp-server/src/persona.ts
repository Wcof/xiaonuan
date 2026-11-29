import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { projectRoot } from './utils.js';

export interface PersonaAI {
    name: string;
    nickname: string;
    role: string;
    personality: string[];
    core_values: string[];
    interaction_style: { tone: string; language: string; emoji_usage: string };
    traits: Record<string, number>;
    tone_templates: Record<string, string>;
    guidance: string[];
}

export interface RuntimePersona {
    ai: PersonaAI;
    master: { name: string; nickname: string[]; timezone: string };
}

function object(value: unknown, field: string): Record<string, unknown> {
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`Invalid persona field: ${field}`);
    return value as Record<string, unknown>;
}

function text(value: unknown, field: string, limit = 200): string {
    if (typeof value !== 'string' || !value.trim() || value.length > limit) throw new Error(`Invalid persona field: ${field}`);
    return value;
}

function texts(value: unknown, field: string): string[] {
    if (!Array.isArray(value) || value.length > 8) throw new Error(`Invalid persona field: ${field}`);
    return value.map(v => text(v, field));
}

export function validatePersona(value: unknown): RuntimePersona {
    const raw = object(value, 'root'), ai = object(raw.ai, 'ai'), master = object(raw.master, 'master');
    const style = object(ai.interaction_style, 'interaction_style');
    const traits = object(ai.traits, 'traits'), templates = object(ai.tone_templates, 'tone_templates');
    const keys = ['openness', 'conscientiousness', 'extraversion', 'agreeableness', 'neuroticism'];
    if (Object.keys(traits).length !== keys.length || keys.some(k => typeof traits[k] !== 'number' ||
        !Number.isFinite(traits[k]) || (traits[k] as number) < 0 || (traits[k] as number) > 1)) {
        throw new Error('Invalid persona field: traits');
    }
    if (style.tone !== 'current_request_first' || style.language !== 'chinese' || style.emoji_usage !== 'minimal') {
        throw new Error('Invalid persona field: interaction_style');
    }
    if (!Object.hasOwn(templates, 'default') || Object.keys(templates).length > 8) throw new Error('Invalid persona field: tone_templates');
    for (const value of Object.values(templates)) {
        if (!text(value, 'tone_templates').includes('{response}')) throw new Error('Invalid persona field: tone_templates');
    }
    const timezone = text(master.timezone, 'master.timezone', 80);
    new Intl.DateTimeFormat('en', { timeZone: timezone });
    const persona: RuntimePersona = {
        ai: {
            name: text(ai.name, 'ai.name', 80), nickname: text(ai.nickname, 'ai.nickname', 80), role: text(ai.role, 'ai.role'),
            personality: texts(ai.personality, 'personality'), core_values: texts(ai.core_values, 'core_values'),
            interaction_style: { tone: style.tone, language: style.language, emoji_usage: style.emoji_usage },
            traits: traits as Record<string, number>, tone_templates: templates as Record<string, string>,
            guidance: texts(ai.guidance, 'guidance'),
        },
        master: { name: text(master.name, 'master.name', 80), nickname: texts(master.nickname, 'master.nickname'), timezone },
    };
    if (JSON.stringify(persona.ai).length > 2000) throw new Error('Persona context exceeds 2000 characters');
    return persona;
}

export async function loadPersona(root = projectRoot): Promise<RuntimePersona> {
    let local: string | undefined;
    try { local = await readFile(path.join(root, 'config/persona.local.json'), 'utf8'); }
    catch (error) { if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error; }
    if (local !== undefined) {
        try { return validatePersona(JSON.parse(local)); }
        catch { throw new Error('Invalid config/persona.local.json'); }
    }
    let source: string;
    try {
        source = await readFile(path.join(root, 'config/persona.yaml'), 'utf8');
    } catch (error) {
        if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
        // Installed Hermes copies use validated JSON and need no YAML package.
        return validatePersona(JSON.parse(await readFile(path.join(root, 'config/persona.json'), 'utf8')));
    }
    const { parse } = await import('yaml');
    try { return validatePersona(parse(source)); }
    catch { throw new Error('Invalid config/persona.yaml'); }
}

// Installer preflight: emit only validated configuration, before writing anything.
if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
    try { console.log(JSON.stringify(await loadPersona())); }
    catch { console.error('Unable to load persona configuration'); process.exitCode = 1; }
}
