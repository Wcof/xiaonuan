"""Verify deployment in a synthetic Hermes home; never enable or restart services."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

os.environ.pop('XIAONUAN_HOME', None)
root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
installer = load('soul_installer', Path(__file__).with_name('install.py'))
assert installer.systemd_quote('/srv/中文 %n') == '"/srv/中文 %%n"'

with tempfile.TemporaryDirectory(dir=scratch) as temp:
    home, units, node = Path(temp) / 'hermes home', Path(temp) / 'systemd units', shutil.which('node')
    try: installer.install(home, units, None); raise AssertionError
    except RuntimeError: assert not home.exists()
    installer.install(home, units, node, 'systemd')
    plugin = home / 'plugins/xiaonuan-soul/__init__.py'
    runtime = load('installed_soul', plugin)._runtime
    hooks, tools, unload, sections = {}, {}, [], []
    class Context:
        def register_system_prompt_section(self, name, text, max_chars): assert len(text) <= max_chars; sections.append(text)
        def register_hook(self, name, cb): hooks[name] = cb
        def register_tool(self, **kw): tools[kw['name']] = kw['handler']
        def on_unload(self, cb): unload.append(cb)
    runtime.register(Context())
    snapshot = runtime.ROOT / 'config/persona.json'
    configured = json.loads(subprocess.run([node, str(root / 'mcp-server/dist/persona.js')], check=True, text=True, capture_output=True).stdout)
    assert json.loads(snapshot.read_text()) == configured and (snapshot.stat().st_mode & 0o777) == 0o600 and not (runtime.ROOT / 'mcp-server/node_modules').exists()
    assert configured['ai']['name'] in sections[0] and configured['ai']['guidance'][0] in sections[0]
    assert sections[0].startswith('你在当前对话中的名字是' + json.dumps(configured['ai']['name'], ensure_ascii=False))
    assert 'Hermes 是执行宿主' in sections[0] and '依据真实运行信息如实说明' in sections[0] and json.dumps(configured['master'], ensure_ascii=False) not in sections[0]
    assert runtime._traits() == configured['ai']['traits']
    override = dict(configured['ai']['traits'], agreeableness=0.77)
    override_file = runtime.STATE / 'soul_configuration/traits_ocean.json'; override_file.parent.mkdir(parents=True); override_file.write_text(json.dumps(override))
    runtime.register(Context())
    assert any('"agreeableness": 0.77' in s for s in sections[-2:]) and 'xiaonuan_companion' in tools
    for cb in unload: cb()
    args = dict(session_id='installed', turn_id='t1', user_message='我今天超级开心！！！')
    assert 'risk_hint' in hooks['pre_llm_call'](**args)['context']; hooks['post_llm_call'](**args)
    mem_args = dict(args, turn_id='memory', user_message='请记住，我喜欢安静的陪伴')
    hooks['pre_llm_call'](**mem_args)
    assert json.loads(tools['xiaonuan_companion'](dict(action='remember', key='陪伴偏好', kind='preference', evidence=mem_args['user_message']), session_id='installed'))['ok']
    hooks['post_llm_call'](**mem_args)
    hooks['pre_llm_call'](**dict(args, turn_id='interrupted', user_message='请记住，取消前的事项'))
    hooks['on_session_end'](session_id='installed', turn_id='interrupted', completed=False, interrupted=True)
    assert not json.loads(tools['xiaonuan_companion']({'action': 'list'}, session_id='installed'))['ok'] and 'on_session_end' in (plugin.parent / 'plugin.yaml').read_text()
    state = runtime.STATE / 'soul_variable' / (runtime._identity(args) + '.json'); before = state.read_bytes()
    installer.install(home, units, node, 'systemd')
    assert state.read_bytes() == before and json.loads(override_file.read_text()) == override and list((home / 'backups').iterdir())
    assert '02:00:00 Asia/Shanghai' in (units / 'xiaonuan-soul-reflection.timer').read_text() and json.dumps(sys.executable) in (units / 'xiaonuan-soul-reflection.service').read_text()
    subprocess.run([sys.executable, str(runtime.ROOT / 'hermes-integration/maintenance.py'), 'daily'], env=dict(os.environ, HERMES_HOME=str(home)), check=True, capture_output=True)
    assert not (home / 'config.yaml').exists() and not (home / 'SOUL.md').exists()

    ind = Path(temp) / 'new-user-source'
    for d in ('hermes-integration', 'xiaonuan_core'): shutil.copytree(root / d, ind / d, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(root / 'mcp-server/dist', ind / 'mcp-server/dist'); shutil.copy2(root / 'mcp-server/package.json', ind / 'mcp-server/package.json')
    (ind / 'config').mkdir()
    for n in ('life.example.json', 'coding.example.json', 'memory.example.json'): shutil.copy2(root / 'config' / n, ind / 'config' / n)
    np = json.loads((root / 'config/persona.example.json').read_text()); np['ai']['name'], np['master']['name'] = '独立伙伴', '新使用者'
    (ind / 'config/persona.local.json').write_text(json.dumps(np, ensure_ascii=False)); (ind / 'config/persona.yaml').write_text('private: MUST_NOT_INHERIT')
    new_inst, new_home, eng = load('new_user_installer', ind / 'hermes-integration/install.py'), Path(temp) / 'new-home', ind / 'mcp-server/dist/core.js'
    eng.rename(eng.with_suffix('.missing'))
    try: new_inst.install(new_home, Path(temp) / 'new-units', node); raise AssertionError
    except RuntimeError: assert not new_home.exists()
    eng.with_suffix('.missing').rename(eng); new_inst.install(new_home, Path(temp) / 'new-units', node)
    new_rt = load('new_user_plugin', new_home / 'plugins/xiaonuan-soul/__init__.py')._runtime
    assert json.loads((new_rt.ROOT / 'config/persona.json').read_text()) == np and not (new_home / 'state/xiaonuan-soul/soul_variable').exists()
    new_secs = []
    class NewCtx(Context):
        def register_system_prompt_section(self, name, text, max_chars): new_secs.append(text)
    new_rt.register(NewCtx())
    assert new_secs[0].startswith('你在当前对话中的名字是"独立伙伴"') and '新使用者' not in new_secs[0]
    probe = '请分析这个错误，每次都必须重新下载'
    prev = subprocess.run([sys.executable, '-m', 'xiaonuan_core'], cwd=new_rt.ROOT, input=json.dumps({'text': probe}), check=True, capture_output=True, encoding='utf-8')
    plan, hosted = json.loads(prev.stdout), hooks['pre_llm_call'](session_id='core-test', turn_id='first', user_message=probe)
    ctx = json.loads(hosted['context'].split('\n', 1)[1]); del ctx['companion']
    assert ctx == plan['xiaonuan_soul_context'] and '独立伙伴' in plan['system_prompt'] and '新使用者' not in prev.stdout and 'Hermes' not in plan['system_prompt']
    for cb in unload: cb()
    p_home, unused = Path(temp) / 'portable-home', Path(temp) / 'must-not-create-units'
    installer.install(p_home, unused, node, 'portable'); assert not unused.exists()
    p_rt = load('portable_plugin', p_home / 'plugins/xiaonuan-soul/__init__.py')._runtime
    assert all((p_rt.ROOT / f).is_file() for f in ('maintenance.json', 'config/coding.example.json', 'config/memory.example.json')) and 'xiaonuan_coding' in tools and not (p_home / 'state/xiaonuan-soul/coding.json').exists()
print('PASS: installer preflight, installed hooks, Node path, repeat install, state preservation, backups, timer, maintenance')

checker = load('host_contract_check', Path(__file__).with_name('host-check.py'))
sources = {
    'context': '\n'.join(f'def {n}(): pass' for n in ('register_tool', 'register_hook', 'on_unload', 'dispatch_tool', 'inject_message')),
    'llm': 'class PluginLlmTrustError(PermissionError): pass\ndef complete(messages, *, provider, model, timeout, max_tokens, purpose): pass\n',
    'session': 'def bound_session_key(): pass\ndef get_session_env(): pass\n',
    'finalizer': 'hook("post_llm_call", session_id=1, turn_id=1, user_message=1, assistant_response=1, platform=1)\nhook("on_session_end", session_id=1, turn_id=1)\n',
    'send': 'def send_message_tool(args): return _authorize_relay_target(args)\n',
    'web': 'char_limit = urls = limit = query = None\n', 'x': 'allowed_x_handles = citations = degraded = None\n',
}
for snapshots in (False, True):
    for legacy in (False, True):
        with tempfile.TemporaryDirectory(prefix='host-contract-', dir=scratch) as temp:
            folder, layout = Path(temp), (checker.SNAPSHOTS if snapshots else checker.FILES)
            for k, rel in layout.items():
                if k == 'send' and legacy: rel = 'tools_send_message_tool.py' if snapshots else 'tools/send_message_tool.py'
                p = folder / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(sources[k])
            rep = checker.check(folder, snapshots); assert rep['ok']
            ctx_f, comb = folder / layout['context'], folder / ('hermes_cli_plugins.py' if snapshots else 'hermes_cli/plugins.py')
            ctx_f.rename(comb); assert checker.check(folder, snapshots)['ok']
            ctx_f.write_text('broken = True\n'); assert not checker.check(folder, snapshots)['ok']
            ctx_f.unlink(); comb.rename(ctx_f)
            term = folder / ('terminal_tool.py' if snapshots else 'tools/terminal_tool.py'); term.parent.mkdir(parents=True, exist_ok=True)
            term.write_text('def _get_env_config(): return {"env_type": "local"}\ndef terminal_tool(command, workdir, background, pty, notify_on_complete): pass\n')
            assert checker.check(folder, snapshots, coding=True)['ok']
            term.write_text('def terminal_tool(command): pass\n'); assert not checker.check(folder, snapshots, coding=True)['ok']
            assert any(r['file'] == ('tools/send_message_tool.py' if legacy else 'gateway/outbound/send.py') for r in rep['files'])
            if legacy:
                newer = folder / layout['send']; newer.parent.mkdir(parents=True, exist_ok=True); newer.write_text('broken = True\n')
                assert not checker.check(folder, snapshots)['ok']
            (folder / layout['finalizer']).write_text(sources['finalizer'].splitlines()[0] + '\n')
            assert not checker.check(folder, snapshots)['checks']['end_hook.fields']
print('PASS: current/legacy host source layouts, snapshot metadata and end-hook requirements')
