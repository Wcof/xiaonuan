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
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# Synthetic deployment tests must never attach an operator's real profile.
os.environ.pop('XIAONUAN_HOME', None)
root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'
scratch.mkdir(parents=True, exist_ok=True)
installer = load('soul_installer', Path(__file__).with_name('install.py'))
assert installer.systemd_quote('/srv/中文 %n') == '"/srv/中文 %%n"'
with tempfile.TemporaryDirectory(dir=scratch) as temp:
    home = Path(temp) / 'hermes home'
    units = Path(temp) / 'systemd units'
    try:
        installer.install(home, units, None)
        raise AssertionError('Missing Node must fail before installation')
    except RuntimeError:
        assert not home.exists()
    installer.install(home, units, shutil.which('node'), 'systemd')
    plugin = home / 'plugins/xiaonuan-soul/__init__.py'
    runtime = load('installed_soul', plugin)._runtime
    hooks = {}
    tools = {}
    unload = []
    sections = []
    class Context:
        def register_system_prompt_section(self, name, text, max_chars):
            assert len(text) <= max_chars
            sections.append(text)
        def register_hook(self, name, callback): hooks[name] = callback
        def register_tool(self, **kwargs): tools[kwargs['name']] = kwargs['handler']
        def on_unload(self, callback): unload.append(callback)
    runtime.register(Context())
    snapshot = runtime.ROOT / 'config/persona.json'
    configured = json.loads(subprocess.run([shutil.which('node'), str(root / 'mcp-server/dist/persona.js')],
                                           check=True, text=True, capture_output=True).stdout)
    assert json.loads(snapshot.read_text()) == configured
    assert snapshot.stat().st_mode & 0o777 == 0o600
    assert not (runtime.ROOT / 'mcp-server/node_modules').exists()
    assert configured['ai']['name'] in sections[0] and configured['ai']['guidance'][0] in sections[0]
    assert sections[0].startswith('你在当前对话中的名字是' + json.dumps(configured['ai']['name'], ensure_ascii=False))
    assert 'Hermes 是执行宿主' in sections[0] and '依据真实运行信息如实说明' in sections[0]
    assert json.dumps(configured['master'], ensure_ascii=False) not in sections[0], 'A local owner profile must not leak into remote users\' persona context'
    assert runtime._traits() == configured['ai']['traits']
    override = dict(configured['ai']['traits'], agreeableness=0.77)
    override_file = runtime.STATE / 'soul_configuration/traits_ocean.json'
    override_file.parent.mkdir(parents=True)
    override_file.write_text(json.dumps(override))
    runtime.register(Context())
    assert any('"agreeableness": 0.77' in section for section in sections[-2:]), 'Prompt and effective parameters must honor the existing override'
    assert 'xiaonuan_companion' in tools
    for callback in unload: callback()
    args = dict(session_id='installed', turn_id='t1', user_message='我今天超级开心！！！')
    assert 'risk_hint' in hooks['pre_llm_call'](**args)['context']
    hooks['post_llm_call'](**args)
    memory_args = dict(args, turn_id='memory', user_message='请记住，我喜欢安静的陪伴')
    hooks['pre_llm_call'](**memory_args)
    result = tools['xiaonuan_companion'](dict(action='remember', key='陪伴偏好', kind='preference',
                                             evidence=memory_args['user_message']), session_id='installed')
    assert json.loads(result)['ok'], 'Installed companion module must be callable'
    hooks['post_llm_call'](**memory_args)
    interrupted = dict(args, turn_id='interrupted', user_message='请记住，取消前的事项')
    hooks['pre_llm_call'](**interrupted)
    hooks['on_session_end'](session_id='installed', turn_id='interrupted', completed=False, interrupted=True)
    assert not json.loads(tools['xiaonuan_companion']({'action': 'list'}, session_id='installed'))['ok']
    assert 'on_session_end' in (plugin.parent / 'plugin.yaml').read_text()
    state = runtime.STATE / 'soul_variable' / (runtime._identity(args) + '.json')
    before = state.read_bytes()
    installer.install(home, units, shutil.which('node'), 'systemd')
    assert state.read_bytes() == before, 'Reinstall must preserve user state'
    assert json.loads(override_file.read_text()) == override, 'Reinstall must preserve the existing personality override'
    assert list((home / 'backups').iterdir())
    timer = (units / 'xiaonuan-soul-reflection.timer').read_text()
    assert '02:00:00 Asia/Shanghai' in timer and 'Persistent=true' in timer
    service = (units / 'xiaonuan-soul-reflection.service').read_text()
    assert json.dumps(sys.executable) in service and ' daily\n' in service
    # Exercise the actual installed maintenance entry point.
    env = dict(os.environ, HERMES_HOME=str(home))
    subprocess.run([sys.executable, str(runtime.ROOT / 'hermes-integration/maintenance.py'), 'daily'],
                   env=env, check=True, capture_output=True)
    assert not (home / 'config.yaml').exists() and not (home / 'SOUL.md').exists()

    # Exercise a different user's local identity through the actual installer and runtime.
    independent = Path(temp) / 'new-user-source'
    shutil.copytree(root / 'hermes-integration', independent / 'hermes-integration',
                    ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(root / 'xiaonuan_core', independent / 'xiaonuan_core',
                    ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copytree(root / 'mcp-server/dist', independent / 'mcp-server/dist')
    shutil.copy2(root / 'mcp-server/package.json', independent / 'mcp-server/package.json')
    (independent / 'config').mkdir()
    shutil.copy2(root / 'config/life.example.json', independent / 'config/life.example.json')
    shutil.copy2(root / 'config/coding.example.json', independent / 'config/coding.example.json')
    shutil.copy2(root / 'config/memory.example.json', independent / 'config/memory.example.json')
    new_persona = json.loads((root / 'config/persona.example.json').read_text())
    new_persona['ai']['name'] = '独立伙伴'
    new_persona['master']['name'] = '新使用者'
    (independent / 'config/persona.local.json').write_text(json.dumps(new_persona, ensure_ascii=False))
    (independent / 'config/persona.yaml').write_text('private: MUST_NOT_INHERIT')
    new_installer = load('new_user_installer', independent / 'hermes-integration/install.py')
    new_home = Path(temp) / 'new-home'
    # A partial core build must fail before touching the target home.
    engine = independent / 'mcp-server/dist/core.js'
    engine.rename(engine.with_suffix('.missing'))
    try:
        new_installer.install(new_home, Path(temp) / 'new-units', shutil.which('node'))
        raise AssertionError('Missing core accepted')
    except RuntimeError:
        assert not new_home.exists()
    engine.with_suffix('.missing').rename(engine)
    new_installer.install(new_home, Path(temp) / 'new-units', shutil.which('node'))
    new_runtime = load('new_user_plugin', new_home / 'plugins/xiaonuan-soul/__init__.py')._runtime
    assert json.loads((new_runtime.ROOT / 'config/persona.json').read_text()) == new_persona
    assert not (new_home / 'state/xiaonuan-soul/soul_variable').exists(), 'No former owner memories are imported'
    new_sections = []
    class NewContext(Context):
        def register_system_prompt_section(self, name, text, max_chars): new_sections.append(text)
    new_runtime.register(NewContext())
    assert '独立伙伴' in new_sections[0] and '新使用者' not in new_sections[0]
    assert new_sections[0].startswith('你在当前对话中的名字是"独立伙伴"'), 'Identity must use the installed persona, not a hard-coded name'
    # Same first-turn policy through the installed host and the standalone entry.
    probe = '请分析这个错误，每次都必须重新下载'
    preview = subprocess.run([sys.executable, '-m', 'xiaonuan_core'], cwd=new_runtime.ROOT,
                             input=json.dumps({'text': probe}), check=True, capture_output=True, encoding='utf-8')
    plan = json.loads(preview.stdout)
    hosted = hooks['pre_llm_call'](session_id='core-test', turn_id='first', user_message=probe)
    context = json.loads(hosted['context'].split('\n', 1)[1])
    del context['companion']
    assert context == plan['xiaonuan_soul_context']
    assert '独立伙伴' in plan['system_prompt'] and '新使用者' not in preview.stdout
    assert 'Hermes' not in plan['system_prompt'] and 'xiaonuan_companion' not in preview.stdout
    for callback in unload: callback()
    portable_home = Path(temp) / 'portable-home'
    unused_units = Path(temp) / 'must-not-create-units'
    installer.install(portable_home, unused_units, shutil.which('node'), 'portable')
    assert not unused_units.exists(), 'Portable installation must not create systemd files'
    portable_runtime = load('portable_plugin', portable_home / 'plugins/xiaonuan-soul/__init__.py')._runtime
    assert (portable_runtime.ROOT / 'maintenance.json').is_file()
    assert (portable_runtime.ROOT / 'config/coding.example.json').is_file()
    assert (portable_runtime.ROOT / 'config/memory.example.json').is_file()
    assert 'xiaonuan_coding' in tools
    assert not (portable_home / 'state/xiaonuan-soul/coding.json').exists(), 'No administrator policy is enabled by installation'
print('PASS: installer preflight, installed hooks, Node path, repeat install, state preservation, backups, timer, maintenance')

# Source checks must select the same sender as the runtime and retain hook/trust
# requirements when upstream moves modules. These fixtures never import Hermes.
checker = load('host_contract_check', Path(__file__).with_name('host-check.py'))
sources = {
    'context': '\n'.join('def ' + name + '(): pass' for name in
                         ('register_tool', 'register_hook', 'on_unload', 'dispatch_tool', 'inject_message')),
    'llm': ('class PluginLlmTrustError(PermissionError): pass\n'
            'def complete(messages, *, provider, model, timeout, max_tokens, purpose): pass\n'
            'cost_usd = input_tokens = output_tokens = provider = model = None\n'),
    'session': 'def bound_session_key(): pass\ndef get_session_env(): pass\n',
    'finalizer': ('hook("post_llm_call", session_id=1, turn_id=1, user_message=1, assistant_response=1, platform=1)\n'
                  'hook("on_session_end", session_id=1, turn_id=1)\n'),
    'send': 'def send_message_tool(args): return _authorize_relay_target(args)\n',
    'web': 'char_limit = urls = limit = query = None\n',
    'x': 'allowed_x_handles = citations = degraded = None\n',
}
for snapshots in (False, True):
    for legacy in (False, True):
        with tempfile.TemporaryDirectory(prefix='host-contract-', dir=scratch) as temp:
            folder = Path(temp)
            for key, relative in (checker.SNAPSHOTS if snapshots else checker.FILES).items():
                if key == 'send' and legacy:
                    relative = 'tools_send_message_tool.py' if snapshots else 'tools/send_message_tool.py'
                path = folder / relative; path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(sources[key])
            report = checker.check(folder, snapshots)
            assert report['ok']
            context = folder / (checker.SNAPSHOTS if snapshots else checker.FILES)['context']
            combined = folder / ('hermes_cli_plugins.py' if snapshots else 'hermes_cli/plugins.py')
            context.rename(combined)
            combined_report = checker.check(folder, snapshots)
            assert combined_report['ok']
            assert any(row['file'] == 'hermes_cli/plugins.py' for row in combined_report['files'])
            context.write_text('broken = True\n')
            assert not checker.check(folder, snapshots)['ok'], 'A present incompatible split context must fail'
            context.unlink()
            combined.rename(context)
            terminal = folder / ('terminal_tool.py' if snapshots else 'tools/terminal_tool.py')
            terminal.parent.mkdir(parents=True, exist_ok=True)
            terminal.write_text('def _get_env_config(): return {"env_type": "local"}\n'
                                'def terminal_tool(command, workdir, background, pty, notify_on_complete): pass\n')
            assert checker.check(folder, snapshots, coding=True)['ok']
            terminal.write_text('def terminal_tool(command): pass\n')
            assert not checker.check(folder, snapshots, coding=True)['ok']
            expected = 'tools/send_message_tool.py' if legacy else 'gateway/outbound/send.py'
            assert next(row for row in report['files'] if row['file'] == expected)
            if legacy:
                newer = folder / (checker.SNAPSHOTS if snapshots else checker.FILES)['send']
                newer.parent.mkdir(parents=True, exist_ok=True); newer.write_text('broken = True\n')
                assert not checker.check(folder, snapshots)['ok'], 'A present but incompatible new sender must fail'
            finalizer = folder / (checker.SNAPSHOTS if snapshots else checker.FILES)['finalizer']
            finalizer.write_text(sources['finalizer'].splitlines()[0] + '\n')
            assert not checker.check(folder, snapshots)['checks']['end_hook.fields']
print('PASS: current/legacy host source layouts, snapshot metadata and end-hook requirements')
