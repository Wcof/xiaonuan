import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import test from 'node:test';
import { createRequire } from 'node:module';

test('build uses the new user identity for prompt and preset label without bundling the owner', async () => {
  const root = fileURLToPath(new URL('../..', import.meta.url));
  const scratch = path.join(root, '.tmp/soul-regression');
  await mkdir(scratch, { recursive: true });
  const sandbox = await mkdtemp(path.join(scratch, 'dsh-new-persona-'));
  try {
    await mkdir(path.join(sandbox, 'config'));
    const persona = JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8'));
    persona.ai.name = '独立伙伴'; persona.ai.nickname = '阿禾';
    persona.master.name = 'PRIVATE_OWNER_DO_NOT_BUNDLE';
    await writeFile(path.join(sandbox, 'config/persona.local.json'), JSON.stringify(persona));
    await writeFile(path.join(sandbox, 'config/persona.yaml'), 'private: MUST_NOT_INHERIT');
    for (const item of ['dist', 'src', 'package.json']) {
      await cp(path.join(root, 'mcp-server', item), path.join(sandbox, 'mcp-server', item), { recursive: true });
    }
    await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
    await mkdir(path.join(sandbox, 'dsh-plugin'));
    await cp(path.join(root, 'dsh-plugin/lib'), path.join(sandbox, 'dsh-plugin/lib'), { recursive: true });
    for (const name of ['build.mjs', 'engine.mjs', 'cordis.patch.yml']) {
      await cp(path.join(root, 'dsh-plugin', name), path.join(sandbox, 'dsh-plugin', name));
    }
    const build = () => spawnSync(process.execPath, [path.join(sandbox, 'dsh-plugin/build.mjs')], {
      encoding: 'utf8', timeout: 15000, cwd: root,
    });
    const result = build(); assert.equal(result.status, 0, result.stderr);
    const source = await readFile(path.join(sandbox, 'dsh-plugin/dist/persona.json'), 'utf8');
    assert.deepEqual(JSON.parse(source), persona.ai);
    assert(!source.includes(persona.master.name));
    const require = createRequire(new URL('../../mcp-server/package.json', import.meta.url));
    const patch = require('yaml').parse(await readFile(path.join(sandbox, 'dsh-plugin/dist/cordis.patch.yml'), 'utf8'));
    assert.equal(patch[0].insert.find(row => row.config?.id === 'xiaonuan').config.name, '阿禾 · Hermes 日常');
    assert.equal(patch[0].insert.find(row => row.config?.id === 'xiaonuan-coding').config.name, '阿禾 · DSH 编程');
    await writeFile(path.join(sandbox, 'config/persona.local.json'), '{broken');
    assert.notEqual(build().status, 0, 'A broken local identity must not fall back or produce another persona');
    assert.equal(await readFile(path.join(sandbox, 'dsh-plugin/dist/persona.json'), 'utf8'), source);
  } finally { await rm(sandbox, { recursive: true, force: true }); }
});
