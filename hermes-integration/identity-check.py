"""Exercise explicit API identity binding through real Soul hooks and memory tools."""
from contextvars import ContextVar
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import types

root = Path(__file__).resolve().parents[1]
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
context = ContextVar('identity_test', default={})
session = types.ModuleType('gateway.session_context')
session.bound_session_key = lambda: context.get().get('HERMES_SESSION_KEY', '')
session.get_session_env = lambda name, default='': context.get().get(name, default)
sys.modules['gateway'] = types.ModuleType('gateway')
sys.modules['gateway.session_context'] = session


def load(state):
    spec = importlib.util.spec_from_file_location('identity_test_soul', Path(__file__).with_name('__init__.py'))
    runtime = importlib.util.module_from_spec(spec); spec.loader.exec_module(runtime)
    runtime.ROOT, runtime.STATE, runtime.NODE = root, state, shutil.which('node')
    return runtime


def api_scope(sid, chat='dm', sender='api'):
    context.set({'HERMES_SESSION_KEY': 'host-api-route-' + sid, 'HERMES_SESSION_ID': sid,
                 'HERMES_SESSION_PLATFORM': 'api_server', 'HERMES_SESSION_USER_ID': sender,
                 'HERMES_SESSION_CHAT_TYPE': chat})


with tempfile.TemporaryDirectory(prefix='identity-', dir=scratch) as temp:
    home = Path(temp); state = home / 'state/xiaonuan-soul'; runtime = load(state)
    cli = dict(platform='cli', session_id='cli-one', turn_id='turn-cli')
    user = '请记住，我喜欢天文。'
    runtime.pre_llm_call(**cli, user_message=user)
    runtime.companion.perform(dict(action='remember', key='天文', evidence=user, kind='preference'), 'cli-one')
    runtime.post_llm_call(**cli, response='已保存。')
    api = dict(platform='api_server', sender_id='api', session_id='api-one', turn_id='turn-api')
    api_scope('api-one')
    assert runtime._identity(api) != runtime._identity(cli), 'No implicit cross-platform merge'
    result = subprocess.run([sys.executable, str(root / 'hermes-integration/identity-admin.py'), '--home', str(home),
                             '--owner-platform', 'cli', '--owner-id', 'local-owner'], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    binding = state / 'identity-bindings.json'
    assert binding.stat().st_mode & 0o777 == 0o600
    original = binding.read_text()
    again = subprocess.run(result.args, capture_output=True, text=True)
    assert again.returncode != 0 and binding.read_text() == original
    assert runtime._identity(api) == runtime._identity(cli)
    injected = runtime.pre_llm_call(**api, user_message='天文的事情还记得吗？')
    assert '我喜欢天文' in injected['context']
    saved = runtime.companion.perform({'action': 'list'}, 'api-one')
    assert '天文' in json.dumps(saved, ensure_ascii=False)
    api_scope('api-one', chat='group')
    assert runtime._private_scope(api) is None
    assert runtime._identity(api) != runtime._identity(cli)
    try: runtime.companion.perform({'action': 'list'}, 'api-one'); raise AssertionError('group must fail')
    except ValueError: pass
    api_scope('api-one', sender='other')
    assert runtime._private_scope(api) is None
    api_scope('api-one')
    binding.write_text(json.dumps({'version': 1, 'api_owner': {'platform': 'cli', 'sender_id': 'another-owner'}}))
    try: runtime.companion.perform({'action': 'list'}, 'api-one'); raise AssertionError('revoked binding must fail')
    except ValueError: pass
    runtime.post_llm_call(**api, response='Should not write to previous owner')
    binding.write_text('{PRIVATE_BROKEN')
    try: runtime._identity(api); raise AssertionError('corrupt binding must fail')
    except ValueError: pass
    assert binding.read_text() == '{PRIVATE_BROKEN'
    context.set({})
    assert runtime._private_scope(api) is None
    assert runtime._identity(cli), 'CLI unaffected by unusable API binding'
print('Identity binding checks passed: explicit owner, real hooks/tools, isolation, revocation, corruption, exclusive pairing.')
