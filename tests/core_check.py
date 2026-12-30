"""Compile and exercise the core in a copy with no host, SDK, model or user files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='core-', dir=SCRATCH) as tmp:
    root = Path(tmp)
    dist = root / 'mcp-server/dist'
    subprocess.run(['node', 'node_modules/typescript/bin/tsc', '-p', 'tsconfig.core.json',
                    '--outDir', str(dist)], cwd=ROOT / 'mcp-server', check=True)
    assert not (dist / 'server.js').exists() and not (dist / 'index.js').exists()
    assert not (dist / 'empathic_gateway/storage').exists()
    (dist.parent / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
    shutil.copytree(ROOT / 'xiaonuan_core', root / 'xiaonuan_core',
                    ignore=shutil.ignore_patterns('__pycache__'))
    config = root / 'config'
    config.mkdir()
    local = config / 'persona.local.json'
    persona = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))
    persona['master']['name'] = 'PRIVATE_OWNER_MARKER'
    persona['ai']['name'] = '合成伙伴'
    local.write_text(json.dumps(persona), encoding='utf-8')
    env = dict(os.environ, HERMES_HOME=str(root / 'unused'), DSH_HOME=str(root / 'unused'),
               PYTHONPATH='', NODE_PATH='')

    def preview(request, ok=True):
        result = subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core'], cwd=root, env=env,
                                input=json.dumps(request), encoding='utf-8', capture_output=True, timeout=15)
        if not ok:
            assert result.returncode and not result.stdout and 'PRIVATE' not in result.stderr
            return
        assert result.returncode == 0, result.stderr
        for token in ('PRIVATE', 'master', 'Hermes', 'Alma', 'Codex', 'Claude', 'xiaonuan_companion'):
            assert token not in result.stdout
        return json.loads(result.stdout)

    task = {'text': '请分析这个错误，每次都必须重新下载'}
    plan = preview(task)
    assert '合成伙伴' in plan['system_prompt']
    assert plan['intervention'] == 'none' and plan['response_need'] == 'action'
    assert plan['xiaonuan_soul_context']['tone'] == 'direct'
    assert 'companion' not in plan['xiaonuan_soul_context']
    assert preview({'text': '我今天难过，帮我整理明天的计划'})['xiaonuan_soul_context']['tone'] == 'supportive'
    assert preview({'text': '我不想活了，帮我整理一份待办'})['intervention'] == 'safety_protocol'
    preview({**task, 'sender_id': 'PRIVATE'}, False)
    preview({**task, 'traits': {}}, False)
    local.rename(config / 'persona.json')
    assert preview(task) == plan
    home = root / 'private'
    for module, args in [('profile', ['init', '--adapter', 'local']), ('worker', [])]:
        subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core.' + module, str(home), *args],
                       cwd=root, env=env, capture_output=True, check=True, timeout=15)
    assert 'PRIVATE' not in (home / 'xiaonuan-profile.json').read_text(encoding='utf-8')
    assert len(list((home / 'soul_logs/reflections').glob('*/*.json'))) == 1
    local.write_text('{broken', encoding='utf-8')
    preview(task, False)
    assert not any((root / name).exists() for name in ['unused', 'state', 'data', 'logs', 'mcp-server/gateway_data'])

    sys.path.insert(0, str(root))
    from xiaonuan_core import archive, memory, semantic, soul
    state = {'pad_vector': dict(soul.BASELINE), 'timestamp': 0}
    analysis = dict(intent_type='emotion', pad_vector=dict(pleasure=-0.7, arousal=0.5, dominance=0.2),
                    intervention='emotional_support', risk_level='low')
    pad, context = soul.plan_turn(state, analysis, persona['ai']['traits'], 3600)
    assert state['pad_vector'] == soul.BASELINE and pad['pleasure'] < soul.BASELINE['pleasure']
    assert context['effective_personality_parameters'] == persona['ai']['traits']
    profile = dict(memories={}, need='auto', archive=archive.empty())
    profile['memories']['面试'] = dict(text='周一面试', kind='unfinished', updated_at=1)
    archive.changed(profile, 'remember', '面试', 1)
    memory.revise(profile, '面试', dict(text='周二面试', kind='unfinished', updated_at=2))
    archive.changed(profile, 'correct', '面试', 2)
    assert archive.documents(profile)['documents']['Facts'][0]['text'] == '周二面试'
    assert memory.recall(profile['memories'], '面试', now=3)[0][0]['text'] == '周二面试'
    del profile['memories']['面试']
    archive.changed(profile, 'forget', '面试', 4)
    assert not archive.documents(profile)['sources']

print('PASS: standalone persona, turn policy, risk, privacy, memory revisions and corrupt configuration')
