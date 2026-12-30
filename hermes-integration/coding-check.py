"""CLI contracts with disposable argv fixtures; never invoke installed agent CLIs."""
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


root = Path(__file__).resolve().parents[1]
coding = load('coding_check', Path(__file__).with_name('coding.py'))
portable = load('portable_check', Path(__file__).with_name('portable.py'))
scratch = root / '.tmp/soul-regression'
scratch.mkdir(parents=True, exist_ok=True)


def rejected(callback):
    try: callback()
    except (ValueError, TypeError, OSError): return
    raise AssertionError('Expected rejection')


with tempfile.TemporaryDirectory(prefix='coding-', dir=scratch) as directory:
    base = Path(directory)
    workspace = base / 'project with 空格'
    workspace.mkdir()
    binary = base / 'argv fixture'
    # It can only report arguments; it cannot call a model or edit the workspace.
    binary.write_text('#!' + sys.executable + '\nimport sys,json\nprint(json.dumps(sys.argv[1:]))\n', encoding='utf-8')
    binary.chmod(0o700)
    config = coding.configuration(dict(version=1, enabled=True, workspace_roots=[str(workspace)],
                                      priority=list(coding.COMMANDS),
                                      providers={p: dict(enabled=True, executable=str(binary)) for p in coding.COMMANDS}))
    attack = "修复中文路径\n'; $(touch INJECTED); `touch INJECTED2`; \"& | %PATH% !"
    for provider in coding.COMMANDS:
        result = coding.prepare(config, provider, str(workspace), attack)
        assert result['status'] == 'prepared' and result['started'] is False
        args = result['terminal_args']
        assert args['background'] and args['notify_on_complete']
        assert args['pty'] is (provider != 'deepseek')
        command = shlex.split(args['command'])
        assert command[0] == str(binary) and command[-1] == attack
        # Exercise the POSIX command interpreter used by native Hermes terminal
        # against our inert argv fixture, including hostile prompt punctuation.
        if os.name != 'nt':
            output = subprocess.run(args['command'], shell=True, cwd=workspace,
                                    text=True, encoding='utf-8', capture_output=True, check=True)
            assert json.loads(output.stdout) == command[1:]
        assert not (workspace / 'INJECTED').exists() and not (workspace / 'INJECTED2').exists()
        assert not any(flag in command for flag in ('--yolo', '--yes', '--dangerously-skip-permissions', '--dangerously-bypass-approvals-and-sandbox'))
        if provider == 'kimi': assert '--print' not in command
        if provider == 'deepseek': assert ['--approval-policy', 'never'] == command[command.index('--approval-policy'):command.index('--approval-policy') + 2]
    rejected(lambda: coding.prepare(config, 'codex', str(base), 'fix'))
    rejected(lambda: coding.prepare(config, 'codex', '.', 'fix'))
    rejected(lambda: coding.prepare(config, 'deepseek', str(workspace), '--help'))
    rejected(lambda: coding.prepare(config, 'kimi', str(workspace), 'a\0b'))
    rejected(lambda: coding.prepare(config, 'codex', str(workspace), 'a' * 16001))
    escape = workspace / 'escape'
    escape.symlink_to(base, target_is_directory=True)
    rejected(lambda: coding.prepare(config, 'codex', str(escape), 'fix'))
    assert coding.prepare(config, 'hermes', None, None)['status'] == 'native'
    unavailable = {**config, 'providers': {}}
    assert coding.prepare(unavailable, 'auto', str(workspace), 'fix')['status'] == 'native'
    assert coding.prepare(unavailable, 'codex', str(workspace), 'fix')['status'] == 'unavailable'
    assert coding.prepare({**config, 'enabled': False}, 'auto', None, None)['reason'] == 'coding_disabled'
    rejected(lambda: coding.configuration({**config, 'enabled': 'true'}))
    rejected(lambda: coding.configuration({**config, 'priority': ['codex', 'codex']}))
    rejected(lambda: coding.configuration({**config, 'shell': 'sh'}))
    rejected(lambda: coding.configuration({**config, 'providers': {'codex': {'enabled': True, 'executable': './codex'}}}))
    # Windows npm .cmd is never sent through cmd.exe; use its Git Bash sibling.
    shim = base / 'codex.cmd'; shim.write_text('fixture')
    shim_config = {**config, 'providers': {'codex': dict(enabled=True, executable='codex')}}
    with patch.object(coding.shutil, 'which', return_value=str(shim)):
        rejected(lambda: coding.executable(shim_config, 'codex', windows=True))
        shim.with_suffix('').write_text('fixture')
        assert coding.executable(shim_config, 'codex', windows=True) == ['sh', str(shim.with_suffix(''))]
    # Tool registration and current private-turn authorization; no executable discovery on denial.
    state = base / 'state'; state.mkdir()
    (state / 'coding.json').write_text(json.dumps(config), encoding='utf-8')
    scope = ('cli', '', 'session', '')
    runtime = dict(STATE=state, _pending_lock=threading.Lock(),
                   _pending={('session', 'turn'): ('owner', {'_private_scope': scope, '_user_text': '修复项目'}, time.time())},
                   _private_scope=lambda _: scope, _identity=lambda _: 'owner')
    service = coding.Coding(runtime)
    registered = {}
    service.register(SimpleNamespace(register_system_prompt_section=lambda *a, **k: None,
                                     register_tool=lambda **k: registered.update(k)))
    assert registered['name'] == 'xiaonuan_coding'
    assert not json.loads(service.handle({'action': 'status'}, session_id='other'))['ok']
    assert json.loads(service.handle({'action': 'status'}, session_id='session'))['ok']
    terminal = SimpleNamespace(_get_env_config=lambda: {'env_type': 'local'})
    with patch.dict(sys.modules, {'tools.terminal_tool': terminal}):
        request = dict(action='prepare', provider='codex', workdir=str(workspace), prompt='修复')
        assert json.loads(service.handle(request, session_id='session'))['status'] == 'prepared'
        terminal._get_env_config = lambda: {'env_type': 'docker'}
        assert not json.loads(service.handle(request, session_id='session'))['ok']
    runtime['_private_scope'] = lambda _: None
    assert not json.loads(service.handle({'action': 'status'}, session_id='session'))['ok']
    runtime['_private_scope'] = lambda _: scope
    runtime['_pending'][('session', 'turn')][1]['_user_text'] = ''
    assert not json.loads(service.handle({'action': 'status'}, session_id='session'))['ok']
    runtime['_pending'][('session', 'turn')][1]['_user_text'] = 'fix'
    (state / 'coding.json').write_text('{bad')
    assert not json.loads(service.handle({'action': 'status'}, session_id='session'))['ok']
    # Real process contention verifies that independent imports/processes cannot
    # both acquire a runner lock, and exceptions/close release it.
    lockpath = base / 'state.lock'
    first = portable.acquire_lock(lockpath)
    assert portable.acquire_lock(lockpath, blocking=False) is None
    rejected(lambda: portable.acquire_lock(lockpath, timeout=.04))
    code = "from portable import acquire_lock; import sys; f=acquire_lock(sys.argv[1],blocking=False); print('busy' if f is None else 'locked'); f and f.close()"
    env = dict(os.environ, PYTHONPATH=str(root / 'hermes-integration'))
    assert subprocess.check_output([sys.executable, '-c', code, str(lockpath)], env=env, text=True).strip() == 'busy'
    first.close()
    assert subprocess.check_output([sys.executable, '-c', code, str(lockpath)], env=env, text=True).strip() == 'locked'
    # Exercise Windows dispatch without pretending this is a native Windows run.
    calls = []
    fake_os = SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if k != 'name'}, name='nt')
    fake_msvcrt = SimpleNamespace(LK_NBLCK=2, locking=lambda fd, mode, count: calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, count)))
    with patch.object(portable.locks, 'os', fake_os), patch.dict(sys.modules, {'msvcrt': fake_msvcrt}):
        portable.acquire_lock(base / 'windows.lock').close()
    assert calls == [(0, 2, 1)]
    assert str(portable.default_home({'HERMES_HOME': str(base)}, 'nt')) == str(base)
    assert portable.default_home({'LOCALAPPDATA': str(base)}, 'nt') == base / 'hermes'

print('PASS: four CLI argv fixtures, quoting, roots, unavailable fallback, private scope, backend gate, Windows shim/lock branches, real process lock contention; no agent CLI launched')
