// Only the AI projection crosses this boundary. Never persist an owner profile here.
import { readFileSync } from 'node:fs';
import { loadPersona, validatePersona } from '../mcp-server/dist/persona.js';

try {
    const input = JSON.parse(readFileSync(0, 'utf8'));
    const ai = input.current ? (await loadPersona()).ai : input.ai;
    const clean = validatePersona({ai, master: {name: 'local', nickname: [], timezone: 'UTC'}}).ai;
    console.log(JSON.stringify(clean));
} catch {
    console.error('Invalid identity snapshot');
    process.exitCode = 1;
}
