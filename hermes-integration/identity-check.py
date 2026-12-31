"""Exercise explicit API identity binding through real Soul hooks and memory tools."""
from contextvars import ContextVar
import importlib.util, json, shutil, subprocess, sys, tempfile, types
from pathlib import Path

root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
context = ContextVar('identity_test', default={})
sess = types.ModuleType('gateway.session_context')
sess.bound_session_key = lambda: context.get().get('HERMES_SESSION_KEY', '')
sess.get_session_env = lambda name, default='': context.get().get(name, default)
sys.modules['gateway'], sys.modules['gateway.session_context'] = types.ModuleType('gateway'), sess

def load(state):
    spec = importlib.util.spec_from_file_location('identity_test_soul', Path(__file__).with_name('__init__.py'))
    rt = importlib.util.module_from_spec(spec); spec.loader.exec_module(rt)
    rt.ROOT, rt.STATE, rt.NODE = root, state, shutil.which('node')
    return rt

api_scope = lambda sid, chat='dm', sender='api': context.set({'HERMES_SESSION_KEY': 'host-api-route-' + sid, 'HERMES_SESSION_ID': sid, 'HERMES_SESSION_PLATFORM': 'api_server', 'HERMES_SESSION_USER_ID': sender, 'HERMES_SESSION_CHAT_TYPE': chat})

with tempfile.TemporaryDirectory(prefix='identity-', dir=scratch) as temp:
    home = Path(temp); state = home / 'state/xiaonuan-soul'; rt = load(state)
    cli, user = dict(platform='cli', session_id='cli-one', turn_id='turn-cli'), '请记住，我喜欢天文。'
    rt.pre_llm_call(**cli, user_message=user); rt.companion.perform(dict(action='remember', key='天文', evidence=user, kind='preference'), 'cli-one'); rt.post_llm_call(**cli, response='已保存。')
    api = dict(platform='api_server', sender_id='api', session_id='api-one', turn_id='turn-api'); api_scope('api-one')
    assert rt._identity(api) != rt._identity(cli)
    res = subprocess.run([sys.executable, str(root / 'hermes-integration/identity-admin.py'), '--home', str(home), '--owner-platform', 'cli', '--owner-id', 'local-owner'], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    binding = state / 'identity-bindings.json'; assert (binding.stat().st_mode & 0o777) == 0o600
    orig = binding.read_text()
    assert subprocess.run(res.args, capture_output=True, text=True).returncode != 0 and binding.read_text() == orig and rt._identity(api) == rt._identity(cli)
    assert '我喜欢天文' in rt.pre_llm_call(**api, user_message='天文的事情还记得吗？')['context']
    assert '天文' in json.dumps(rt.companion.perform({'action': 'list'}, 'api-one'), ensure_ascii=False)
    api_scope('api-one', chat='group'); assert rt._private_scope(api) is None and rt._identity(api) != rt._identity(cli)
    try: rt.companion.perform({'action': 'list'}, 'api-one'); raise AssertionError
    except ValueError: pass
    api_scope('api-one', sender='other'); assert rt._private_scope(api) is None
    api_scope('api-one'); binding.write_text(json.dumps({'version': 1, 'api_owner': {'platform': 'cli', 'sender_id': 'another-owner'}}))
    try: rt.companion.perform({'action': 'list'}, 'api-one'); raise AssertionError
    except ValueError: pass
    rt.post_llm_call(**api, response='Should not write to previous owner'); binding.write_text('{PRIVATE_BROKEN')
    try: rt._identity(api); raise AssertionError
    except ValueError: assert binding.read_text() == '{PRIVATE_BROKEN'
    context.set({}); assert rt._private_scope(api) is None and rt._identity(cli)
print('Identity binding checks passed: explicit owner, real hooks/tools, isolation, revocation, corruption, exclusive pairing.')
