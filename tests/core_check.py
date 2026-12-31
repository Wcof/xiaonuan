"""Compile and exercise the core in a copy with no host, SDK, model or user files."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='core-', dir=SCRATCH) as tmp:
    root = Path(tmp); dist = root / 'mcp-server/dist'
    subprocess.run(['node', 'node_modules/typescript/bin/tsc', '-p', 'tsconfig.core.json', '--outDir', str(dist)], cwd=ROOT / 'mcp-server', check=True)
    assert not (dist / 'server.js').exists() and not (dist / 'index.js').exists() and not (dist / 'empathic_gateway/storage').exists()
    (dist.parent / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
    shutil.copytree(ROOT / 'xiaonuan_core', root / 'xiaonuan_core', ignore=shutil.ignore_patterns('__pycache__'))
    config = root / 'config'; config.mkdir(); local = config / 'persona.local.json'
    persona = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))
    persona['master']['name'], persona['ai']['name'] = 'PRIVATE_OWNER_MARKER', '合成伙伴'
    local.write_text(json.dumps(persona), encoding='utf-8')
    env = dict(os.environ, HERMES_HOME=str(root / 'unused'), DSH_HOME=str(root / 'unused'), PYTHONPATH='', NODE_PATH='')

    def preview(req, ok=True):
        res = subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core'], cwd=root, env=env, input=json.dumps(req), encoding='utf-8', capture_output=True, timeout=15)
        if not ok: assert res.returncode and not res.stdout and 'PRIVATE' not in res.stderr; return
        assert res.returncode == 0, res.stderr
        assert all(tok not in res.stdout for tok in ('PRIVATE', 'master', 'Hermes', 'Alma', 'Codex', 'Claude', 'xiaonuan_companion'))
        return json.loads(res.stdout)

    task = {'text': '请分析这个错误，每次都必须重新下载'}; plan = preview(task)
    assert '合成伙伴' in plan['system_prompt'] and plan['intervention'] == 'none' and plan['response_need'] == 'action'
    assert plan['xiaonuan_soul_context']['tone'] == 'direct' and 'companion' not in plan['xiaonuan_soul_context']
    assert preview({'text': '我今天难过，帮我整理明天的计划'})['xiaonuan_soul_context']['tone'] == 'supportive'
    assert preview({'text': '我不想活了，帮我整理一份待办'})['intervention'] == 'safety_protocol'
    preview({**task, 'sender_id': 'PRIVATE'}, False); preview({**task, 'traits': {}}, False)
    local.rename(config / 'persona.json'); assert preview(task) == plan
    home = root / 'private'
    for mod, args in [('profile', ['init', '--adapter', 'local']), ('worker', [])]:
        subprocess.run([sys.executable, '-B', '-m', 'xiaonuan_core.' + mod, str(home), *args], cwd=root, env=env, capture_output=True, check=True, timeout=15)
    assert 'PRIVATE' not in (home / 'xiaonuan-profile.json').read_text(encoding='utf-8') and len(list((home / 'soul_logs/reflections').glob('*/*.json'))) == 1
    local.write_text('{broken', encoding='utf-8'); preview(task, False)
    assert not any((root / n).exists() for n in ['unused', 'state', 'data', 'logs', 'mcp-server/gateway_data'])

    sys.path.insert(0, str(root))
    from xiaonuan_core import archive, memory, soul
    st = {'pad_vector': dict(soul.BASELINE), 'timestamp': 0}
    pad, ctx = soul.plan_turn(st, dict(intent_type='emotion', pad_vector=dict(pleasure=-0.7, arousal=0.5, dominance=0.2), intervention='emotional_support', risk_level='low'), persona['ai']['traits'], 3600)
    assert st['pad_vector'] == soul.BASELINE and pad['pleasure'] < soul.BASELINE['pleasure'] and ctx['effective_personality_parameters'] == persona['ai']['traits']
    prof = dict(memories={'面试': dict(text='周一面试', kind='unfinished', updated_at=1)}, need='auto', archive=archive.empty())
    archive.changed(prof, 'remember', '面试', 1); memory.revise(prof, '面试', dict(text='周二面试', kind='unfinished', updated_at=2)); archive.changed(prof, 'correct', '面试', 2)
    assert archive.documents(prof)['documents']['Facts'][0]['text'] == '周二面试' and memory.recall(prof['memories'], '面试', now=3)[0][0]['text'] == '周二面试'
    del prof['memories']['面试']; archive.changed(prof, 'forget', '面试', 4); assert not archive.documents(prof)['sources']
print('PASS: standalone persona, turn policy, risk, privacy, memory revisions and corrupt configuration')
