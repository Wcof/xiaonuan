import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, symlink, writeFile } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import test from 'node:test';
import { createRequire } from 'node:module';

test('build uses the new user identity for prompt and preset label without bundling the owner', async () => {
  const root = fileURLToPath(new URL('../..', import.meta.url)), scratch = path.join(root, '.tmp/soul-regression');
  await mkdir(scratch, { recursive: true }); const sandbox = await mkdtemp(path.join(scratch, 'dsh-new-persona-'));
  try {
    await mkdir(path.join(sandbox, 'config'));
    const persona = JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8'));
    Object.assign(persona.ai, { name: '独立伙伴', nickname: '阿禾' }); persona.master.name = 'PRIVATE_OWNER_DO_NOT_BUNDLE';
    await writeFile(path.join(sandbox, 'config/persona.local.json'), JSON.stringify(persona));
    await writeFile(path.join(sandbox, 'config/persona.yaml'), 'private: MUST_NOT_INHERIT');
    for (const it of ['dist', 'src', 'package.json']) await cp(path.join(root, 'mcp-server', it), path.join(sandbox, 'mcp-server', it), { recursive: true });
    await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
    await cp(path.join(root, 'dsh-plugin/lib'), path.join(sandbox, 'dsh-plugin/lib'), { recursive: true });
    for (const n of ['build.mjs', 'engine.mjs', 'cordis.patch.yml']) await cp(path.join(root, 'dsh-plugin', n), path.join(sandbox, 'dsh-plugin', n));
    const build = () => spawnSync(process.execPath, [path.join(sandbox, 'dsh-plugin/build.mjs')], { encoding: 'utf8', timeout: 15000, cwd: root });
    const res = build(); assert.equal(res.status, 0, res.stderr);
    const src = await readFile(path.join(sandbox, 'dsh-plugin/dist/persona.json'), 'utf8');
    assert.deepEqual(JSON.parse(src), persona.ai); assert(!src.includes(persona.master.name));
    const patch = createRequire(new URL('../../mcp-server/package.json', import.meta.url))('yaml').parse(await readFile(path.join(sandbox, 'dsh-plugin/dist/cordis.patch.yml'), 'utf8'));
    assert.equal(patch[0].insert.find(r => r.config?.id === 'xiaonuan').config.name, '阿禾 · Hermes 日常');
    assert.equal(patch[0].insert.find(r => r.config?.id === 'xiaonuan-coding').config.name, '阿禾 · DSH 编程');
    await writeFile(path.join(sandbox, 'config/persona.local.json'), '{broken');
    assert.notEqual(build().status, 0); assert.equal(await readFile(path.join(sandbox, 'dsh-plugin/dist/persona.json'), 'utf8'), src);
  } finally { await rm(sandbox, { recursive: true, force: true }); }
});
