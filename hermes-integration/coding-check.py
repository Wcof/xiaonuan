"""CLI contracts with disposable argv fixtures; never invoke installed agent CLIs."""
import importlib.util, json, os, shlex, subprocess, sys, tempfile, threading, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m

root = Path(__file__).resolve().parents[1]
coding, portable = load('coding_check', Path(__file__).with_name('coding.py')), load('portable_check', Path(__file__).with_name('portable.py'))
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)

def rejected(cb):
    try: cb()
    except (ValueError, TypeError, OSError): return
    raise AssertionError('Expected rejection')

with tempfile.TemporaryDirectory(prefix='coding-', dir=scratch) as directory:
    base = Path(directory); workspace = base / 'project with 空格'; workspace.mkdir()
    binary = base / 'argv fixture'
    binary.write_text('#!' + sys.executable + '\nimport sys,json\nprint(json.dumps(sys.argv[1:]))\n', encoding='utf-8'); binary.chmod(0o700)
    config = coding.configuration(dict(version=1, enabled=True, workspace_roots=[str(workspace)], priority=list(coding.COMMANDS),
                                       providers={p: dict(enabled=True, executable=str(binary)) for p in coding.COMMANDS}))
    attack = "修复中文路径\n'; $(touch INJECTED); `touch INJECTED2`; \"& | %PATH% !"
    for provider in coding.COMMANDS:
        res = coding.prepare(config, provider, str(workspace), attack)
        assert res['status'] == 'prepared' and res['started'] is False
        args = res['terminal_args']; assert args['background'] and args['notify_on_complete'] and args['pty'] is (provider != 'deepseek')
        cmd = shlex.split(args['command']); assert cmd[0] == str(binary) and cmd[-1] == attack
        if os.name != 'nt':
            out = subprocess.run(args['command'], shell=True, cwd=workspace, text=True, encoding='utf-8', capture_output=True, check=True)
            assert json.loads(out.stdout) == cmd[1:]
        assert not (workspace / 'INJECTED').exists() and not (workspace / 'INJECTED2').exists()
        assert not any(f in cmd for f in ('--yolo', '--yes', '--dangerously-skip-permissions', '--dangerously-bypass-approvals-and-sandbox'))
        if provider == 'kimi': assert '--print' not in cmd
        if provider == 'deepseek': assert ['--approval-policy', 'never'] == cmd[cmd.index('--approval-policy'):cmd.index('--approval-policy') + 2]
    for p, wd, pr in [('codex', str(base), 'fix'), ('codex', '.', 'fix'), ('deepseek', str(workspace), '--help'), ('kimi', str(workspace), 'a\0b'), ('codex', str(workspace), 'a' * 16001)]:
        rejected(lambda p=p, wd=wd, pr=pr: coding.prepare(config, p, wd, pr))
    escape = workspace / 'escape'; escape.symlink_to(base, target_is_directory=True)
    rejected(lambda: coding.prepare(config, 'codex', str(escape), 'fix'))
    assert coding.prepare(config, 'hermes', None, None)['status'] == 'native'
    unavail = {**config, 'providers': {}}
    assert coding.prepare(unavail, 'auto', str(workspace), 'fix')['status'] == 'native'
    assert coding.prepare(unavail, 'codex', str(workspace), 'fix')['status'] == 'unavailable'
    assert coding.prepare({**config, 'enabled': False}, 'auto', None, None)['reason'] == 'coding_disabled'
    for bad in ({'enabled': 'true'}, {'priority': ['codex', 'codex']}, {'shell': 'sh'}, {'providers': {'codex': {'enabled': True, 'executable': './codex'}}}):
        rejected(lambda bad=bad: coding.configuration({**config, **bad}))
    shim = base / 'codex.cmd'; shim.write_text('fixture'); shim_cfg = {**config, 'providers': {'codex': dict(enabled=True, executable='codex')}}
    with patch.object(coding.shutil, 'which', return_value=str(shim)):
        rejected(lambda: coding.executable(shim_cfg, 'codex', windows=True))
        shim.with_suffix('').write_text('fixture'); assert coding.executable(shim_cfg, 'codex', windows=True) == ['sh', str(shim.with_suffix(''))]
    state = base / 'state'; state.mkdir(); (state / 'coding.json').write_text(json.dumps(config), encoding='utf-8')
    scope = ('cli', '', 'session', '')
    runtime = dict(STATE=state, _pending_lock=threading.Lock(), _pending={('session', 'turn'): ('owner', {'_private_scope': scope, '_user_text': '修复项目'}, time.time())}, _private_scope=lambda _: scope, _identity=lambda _: 'owner')
    svc, reg = coding.Coding(runtime), {}
    svc.register(SimpleNamespace(register_system_prompt_section=lambda *a, **k: None, register_tool=lambda **k: reg.update(k)))
    assert reg['name'] == 'xiaonuan_coding' and not json.loads(svc.handle({'action': 'status'}, session_id='other'))['ok'] and json.loads(svc.handle({'action': 'status'}, session_id='session'))['ok']
    term = SimpleNamespace(_get_env_config=lambda: {'env_type': 'local'})
    with patch.dict(sys.modules, {'tools.terminal_tool': term}):
        req = dict(action='prepare', provider='codex', workdir=str(workspace), prompt='修复')
        assert json.loads(svc.handle(req, session_id='session'))['status'] == 'prepared'
        term._get_env_config = lambda: {'env_type': 'docker'}
        assert not json.loads(svc.handle(req, session_id='session'))['ok']
    runtime['_private_scope'] = lambda _: None; assert not json.loads(svc.handle({'action': 'status'}, session_id='session'))['ok']
    runtime['_private_scope'] = lambda _: scope; runtime['_pending'][('session', 'turn')][1]['_user_text'] = ''
    assert not json.loads(svc.handle({'action': 'status'}, session_id='session'))['ok']
    runtime['_pending'][('session', 'turn')][1]['_user_text'] = 'fix'; (state / 'coding.json').write_text('{bad')
    assert not json.loads(svc.handle({'action': 'status'}, session_id='session'))['ok']
    lockpath = base / 'state.lock'; first = portable.acquire_lock(lockpath)
    assert portable.acquire_lock(lockpath, blocking=False) is None; rejected(lambda: portable.acquire_lock(lockpath, timeout=.04))
    code = "from portable import acquire_lock; import sys; f=acquire_lock(sys.argv[1],blocking=False); print('busy' if f is None else 'locked'); f and f.close()"
    env = dict(os.environ, PYTHONPATH=str(root / 'hermes-integration'))
    assert subprocess.check_output([sys.executable, '-c', code, str(lockpath)], env=env, text=True).strip() == 'busy'
    first.close(); assert subprocess.check_output([sys.executable, '-c', code, str(lockpath)], env=env, text=True).strip() == 'locked'
    calls, fake_os = [], SimpleNamespace(**{k: getattr(os, k) for k in dir(os) if k != 'name'}, name='nt')
    fake_msvcrt = SimpleNamespace(LK_NBLCK=2, locking=lambda fd, mode, cnt: calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, cnt)))
    with patch.object(portable.locks, 'os', fake_os), patch.dict(sys.modules, {'msvcrt': fake_msvcrt}): portable.acquire_lock(base / 'windows.lock').close()
    assert calls == [(0, 2, 1)] and str(portable.default_home({'HERMES_HOME': str(base)}, 'nt')) == str(base) and portable.default_home({'LOCALAPPDATA': str(base)}, 'nt') == base / 'hermes'
print('PASS: four CLI argv fixtures, quoting, roots, unavailable fallback, private scope, backend gate, Windows shim/lock branches, real process lock contention; no agent CLI launched')
