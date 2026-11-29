import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

// Reuse the project's existing build dependency; no second emotion implementation.
const require = createRequire(new URL('../mcp-server/package.json', import.meta.url));
const { build } = require('esbuild');
const { parse, stringify } = require('yaml');
const { loadPersona } = await import('../mcp-server/dist/persona.js');
const root = fileURLToPath(new URL('..', import.meta.url));
const { ai } = await loadPersona(root);
const output = new URL('./dist/', import.meta.url);
await mkdir(output, { recursive: true });
await build({
  entryPoints: [fileURLToPath(new URL('./engine.mjs', import.meta.url))],
  outfile: fileURLToPath(new URL('engine.js', output)),
  bundle: true, format: 'esm', platform: 'node', target: 'node24',
});
await build({
  entryPoints: [fileURLToPath(new URL('./lib/bridge-client-entry.js', import.meta.url))],
  outfile: fileURLToPath(new URL('client.js', output)),
  bundle: true, format: 'iife', platform: 'browser', target: 'es2022',
});
// The distributable deliberately contains no master profile or runtime state.
await writeFile(new URL('persona.json', output), JSON.stringify(ai, null, 2) + '\n');
const patch = parse(await readFile(new URL('./cordis.patch.yml', import.meta.url), 'utf8'));
for (const row of patch[0].insert) {
  if (row.config?.id === 'xiaonuan') row.config.name = `${ai.nickname} · Hermes 日常`;
  if (row.config?.id === 'xiaonuan-coding') row.config.name = `${ai.nickname} · DSH 编程`;
}
await writeFile(new URL('cordis.patch.yml', output), stringify(patch));
console.log('Built dsh-xiaonuan engine and AI persona snapshot.');
