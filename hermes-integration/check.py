"""Integration regression checks use an isolated temporary state directory."""
import concurrent.futures, importlib.util, json, shutil, sys, tempfile, time, types
from contextvars import ContextVar
from pathlib import Path

scope = ContextVar('test_scope', default={})
sc = types.ModuleType('gateway.session_context')
sc.get_session_env = lambda name, default='': scope.get().get(name, default)
sc.bound_session_key = lambda: scope.get().get('HERMES_SESSION_KEY', '')
sys.modules['gateway'], sys.modules['gateway.session_context'] = types.ModuleType('gateway'), sc

def load():
    spec = importlib.util.spec_from_file_location('soul_check', Path(__file__).with_name('__init__.py'))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    mod.ROOT, mod.NODE = Path(__file__).resolve().parents[1], shutil.which('node')
    return mod

m = load()
def pre(**args):
    scope.set({'HERMES_SESSION_ID': args['session_id'], 'HERMES_SESSION_PLATFORM': args['platform'], 'HERMES_SESSION_USER_ID': args['sender_id'], 'HERMES_SESSION_CHAT_TYPE': 'dm', 'HERMES_SESSION_KEY': 'route-' + args['session_id']})
    return m.pre_llm_call(**args)

scratch = m.ROOT / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='xiaonuan-check-', dir=scratch) as temp:
    m.STATE = Path(temp)
    args = {'session_id': 's1', 'turn_id': 't1', 'sender_id': 'alice', 'platform': 'weixin', 'user_message': '我今天难过，帮我整理明天的计划'}
    assert pre(**dict(args, parent_session_id='root')) is None and pre(**dict(args, user_message='x' * 200001)) is None and not list(m.STATE.iterdir())
    ctx = pre(**args)
    assert 'supportive' in ctx['context'] and 'mixed' in ctx['context'] and not list((m.STATE / 'soul_variable').glob('*.json'))
    m.post_llm_call(**args)
    path = m.STATE / 'soul_variable' / (m._identity(args) + '.json'); first = json.loads(path.read_text())
    assert first['turn_count'] == 1 and first['pad_vector']['pleasure'] < 0.5
    pre(**args); m.post_llm_call(**args); assert json.loads(path.read_text())['turn_count'] == 1
    restored = load(); restored.STATE = m.STATE; assert restored._read(path)['pad_vector'] == first['pad_vector']
    other = dict(args, sender_id='bob', session_id='s2', turn_id='t2', user_message='我很开心')
    pre(**other); m.post_llm_call(**other)
    assert m._identity(args) != m._identity(other) and len(list((m.STATE / 'soul_variable').glob('*.json'))) == 2
    def turn(i): a = dict(args, session_id=f'concurrent-{i}', turn_id=f'ct-{i}', user_message='请查看时间'); pre(**a); m.post_llm_call(**a)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: list(pool.map(turn, range(8)))
    assert json.loads(path.read_text())['turn_count'] == 9
    cur = json.loads(path.read_text()); cur['timestamp'] = time.time() - 86400; cur['pad_vector']['pleasure'] = -0.5
    m._write(path, cur); m.decay_all()
    assert -0.5 < m._read(path)['pad_vector']['pleasure'] < 0.5 and (path.stat().st_mode & 0o777) == 0o600
    for p in m.STATE.rglob('*.json*'): assert '难过' not in p.read_text() and 'alice' not in p.read_text()
    path.write_text('{broken')
    try: pre(**dict(args, turn_id='corrupt')); raise AssertionError
    except json.JSONDecodeError: assert path.read_text() == '{broken'
print('PASS: hook context, completed-turn writes, replay, restart, user isolation, concurrency, decay, privacy, corruption')
