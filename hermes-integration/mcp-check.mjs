import assert from 'node:assert/strict';
import { cp, mkdir, mkdtemp, readFile, rm, readdir, writeFile, symlink } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const scratch = path.join(root, '.tmp/soul-regression');
await mkdir(scratch, { recursive: true });
const sandbox = await mkdtemp(path.join(scratch, 'mcp-'));
try {
    await cp(path.join(root, 'mcp-server/dist'), path.join(sandbox, 'mcp-server/dist'), { recursive: true });
    await cp(path.join(root, 'mcp-server/package.json'), path.join(sandbox, 'mcp-server/package.json'));
    await cp(path.join(root, 'src'), path.join(sandbox, 'src'), { recursive: true });
    const template = JSON.parse(await readFile(path.join(root, 'config/persona.example.json'), 'utf8'));
    await mkdir(path.join(sandbox, 'config'), { recursive: true });
    await writeFile(path.join(sandbox, 'config/persona.yaml'), JSON.stringify(template));
    await symlink(path.join(root, 'mcp-server/node_modules'), path.join(sandbox, 'mcp-server/node_modules'), 'dir');
    const load = (name) => import(pathToFileURL(path.join(sandbox, 'mcp-server/dist', name)).href);
    const { projectRoot } = await load('utils.js');
    assert.equal(projectRoot, sandbox);
    const { SourceAdapter } = await load('empathic_gateway/adapters/source_adapter.js');
    const adapter = new SourceAdapter();
    await adapter.initialize();
    assert.equal(adapter.getPersona().name, template.ai.name, 'MCP must load the configured identity');
    assert(adapter.getSecurityPolicy().sealed_paths.length > 0);
    const personaFile = path.join(sandbox, 'config/persona.yaml');
    const custom = structuredClone(template);
    Object.assign(custom.ai, { name: '回归小暖', nickname: '测试昵称' });
    custom.ai.traits.agreeableness = 0.91;
    custom.ai.tone_templates.default = '[配置语气]{response}';
    const customPersona = JSON.stringify(custom);
    await writeFile(personaFile, customPersona);
    await mkdir(path.join(sandbox, 'fixture'));
    await writeFile(path.join(sandbox, 'fixture/soul_base.md'),
        '```json\n{"agreeableness_delta": +0.02}\n```\n' +
        '```json\n{"agreeableness":0.9,"neuroticism":2,"unknown":0.1}\n```\n' +
        '```json\n{"tone_templates":{"default":"温暖，{response}","bad":3}}\n```');
    const fixture = new SourceAdapter({ srcPath: path.join(sandbox, 'fixture') });
    // Keep other source readers on their actual paths.
    for (const name of ['master_base.md', 'memory_base.md', 'SKILL.md']) {
        await cp(path.join(sandbox, 'src', name), path.join(sandbox, 'fixture', name));
    }
    await fixture.initialize();
    assert.equal(fixture.getPersona().name, '回归小暖');
    assert.equal(fixture.getPersona().traits.agreeableness, 0.91);
    assert.equal(fixture.getPersona().traits.neuroticism, 0.3);
    assert(!('unknown' in fixture.getPersona().traits));
    assert.equal(fixture.getPersona().tone_templates.default, '[配置语气]{response}');
    assert(!('bad' in fixture.getPersona().tone_templates));
    for (const invalid of [customPersona.replace('"agreeableness":0.91', '"agreeableness":2'),
        customPersona.replace('"default":"[配置语气]{response}"', '"default":3'), 'ai: [broken']) {
        await writeFile(personaFile, invalid);
        await assert.rejects(new SourceAdapter().initialize(), /Invalid config\/persona.yaml/);
    }
    await writeFile(personaFile, customPersona);
    const { EmpathicGateway } = await load('empathic_gateway/gateway.js');
    const gateway = new EmpathicGateway();
    const privateText = '我难过，私人标记_DO_NOT_LOG';
    await gateway.processInput({ raw_query: privateText });
    const folder = path.join(sandbox, 'mcp-server/gateway_data');
    for (const file of await readdir(folder)) {
        assert(!(await readFile(path.join(folder, file), 'utf8')).includes('DO_NOT_LOG'));
    }
    let handler;
    const { registerXiaonuanTool } = await load('tools/xiaonuan.js');
    registerXiaonuanTool((_, fn) => { handler = fn; });
    const code = '```js\nconsole.log("code stays intact");\n```';
    const result = await handler({ raw_query: '帮我查看时间_PRIVATE_INPUT', downstream_response: code });
    assert.equal(result.intent_type, 'task');
    assert(result.final_response.includes(code));
    const identity = await handler({ raw_query: '你是谁？', downstream_response: '下游回答' });
    assert(identity.final_response.includes('回归小暖'), 'Actual MCP output must use configured identity');
    const quoted = await handler({ raw_query: '帮我翻译“你是谁”', downstream_response: 'Who are you?' });
    assert.equal(quoted.final_response, 'Who are you?');
    const listening = await handler({ raw_query: '我很难过，先别给建议，听我说', downstream_response: '你想从哪里开始说？' });
    assert.equal(listening.final_response, '你想从哪里开始说？', 'MCP must not append generic advice or a second persona wrapper');
    const support = await handler({ raw_query: '我很无助，安慰我', downstream_response: '你愿意聊聊现在的处境吗？' });
    assert(support.final_response.includes('[测试昵称]'), 'Emotional output must use the configured nickname');
    const logs = await readFile(path.join(sandbox, 'logs/mcp_tool.log'), 'utf8');
    assert(!logs.includes('PRIVATE_INPUT') && !logs.includes('code stays intact'));
    assert(!(await readdir(path.join(sandbox, 'mcp-server'))).includes('data'));
    console.log('PASS: cwd-independent paths, source loading, default redaction, MCP diagnostic privacy, code preservation');
} finally {
    await rm(sandbox, { recursive: true, force: true });
}
