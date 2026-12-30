"""Offline integration checks: real files/locks/hooks, fake model and platform only."""
import contextlib
from datetime import datetime
import importlib.util
import json
import logging
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from types import ModuleType
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location('life_checks', Path(__file__).with_name('life.py'))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
NOW = datetime(2026, 11, 9, 10, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()


class Host:
    def __init__(self):
        self.llm = self; self.calls = []; self.tools = []; self.plan_count = 0
        self.interceptor = None
    def complete(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        if self.interceptor: self.interceptor(messages, kwargs)
        prompt = messages[-1]['content']; data = json.loads(prompt.split('\n资料：', 1)[1])
        if '安排一项' in prompt:
            self.plan_count += 1
            result = dict(action='read' if self.plan_count == 1 else 'rest', tool='web_search', input='星空', plan='查阅天文资料', wake_in=600)
        else:
            refs = [v['ref'] for v in data['observations']]
            result = dict(text='我看到了一则天文搜索摘要，还没有打开正文。', refs=refs,
                          self_summary='我喜欢查阅天文资料。', share_target=None)
        return SimpleNamespace(text=json.dumps(result, ensure_ascii=False))
    def dispatch_tool(self, name, args):
        self.tools.append((name, args))
        return json.dumps(dict(success=True, data={'web': [dict(title='星空', url='https://example.org/sky', description='天文摘要'),
                                                          dict(title='越界', url='https://other.org/sky', description='不可召回')]}))


@contextlib.contextmanager
def fixture(**overrides):
    with tempfile.TemporaryDirectory(prefix='life-', dir=SCRATCH) as folder:
        root = Path(folder); clock = [NOW]; host = Host(); sent = []
        config = {**mod.DEFAULTS, 'enabled': True, 'expires_at': NOW + 86400, 'domains': ['example.org'], **overrides}
        mod.atomic(root / 'life.json', config)
        life = mod.Life({'STATE': root, '_persona': lambda: {'ai': {'name': '测试伙伴'}}, 'LOG': logging.getLogger('life-check')},
                        host, lambda: clock[0], lambda target, text: sent.append((target, text)) or {'success': True, 'message_id': 'm1'})
        try: yield life, host, config, clock, sent
        finally: life.close()


def cycle(life):
    life.tick()
    if life._worker:
        life._worker.join(5)
        assert not life._worker.is_alive(), 'Fixture worker must finish'


def grant(target='100'):
    return dict(platform='telegram', target=target, account='default', daily_limit=2, hourly_limit=1, expires_at=NOW + 3 * 86400)


def source(life):
    return life._source({'id': 'test'}, 'observed', '实际工具结果', 'fixture')


# Mirror the host's public exception identity; ordinary permission/network errors
# cannot prove that a provider call was never made.
official = ModuleType('agent.plugin_llm')
class PluginLlmTrustError(PermissionError): pass
official.PluginLlmTrustError = PluginLlmTrustError
for error_type in (PluginLlmTrustError, PermissionError, TimeoutError):
    with fixture() as (life, host, config, clock, _):
        original = host.complete
        calls = []
        def denied(*args, **kwargs):
            calls.append(True)
            raise error_type('PRIVATE_DENIAL_DETAILS')
        host.complete = denied
        with patch.dict('sys.modules', {'agent': ModuleType('agent'), 'agent.plugin_llm': official}):
            cycle(life)
        state = life.store.read()
        trust_denied = error_type is PluginLlmTrustError
        assert state['paused'] is not trust_denied, 'Only a host trust denial is known not to have invoked a tool'
        assert 'spent_cny' not in state and 'unknown_cost' not in state and not host.tools
        assert state['last_error'] == ('host_permission_denied' if trust_denied else 'tool_result_unknown')
        assert 'PRIVATE_DENIAL_DETAILS' not in (life.store.root / 'state.json').read_text()
        host.complete = original; clock[0] += config['wake_interval'] + 1
        cycle(life)
        assert bool(host.tools) is trust_denied, 'Fixing host permissions needs no manual run recovery'

with fixture() as (life, host, config, clock, _):
    def deny_after_plan(*_):
        if len(host.calls) > 1: raise PluginLlmTrustError('permission revoked between calls')
    host.interceptor = deny_after_plan
    with patch.dict('sys.modules', {'agent': ModuleType('agent'), 'agent.plugin_llm': official}):
        cycle(life)
    state = life.store.read()
    assert len(state['sources']) == 1 and not state['paused'], 'A later denial preserves recorded observations without pausing'
    assert state['last_error'] == 'host_permission_denied'

# Use the actual import boundary, never a real platform sender. The old module is
# used only when the new path itself is absent, not when its dependencies fail.
for layout in ('new', 'legacy', 'broken_dependency', 'send_failure'):
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        ref = source(life); life.outbox.enqueue('compatibility', 'owner', '来源化分享', [ref])
        calls = []
        def send(args):
            calls.append(args)
            if layout == 'send_failure': raise TimeoutError('unknown delivery')
            return {'success': True, 'message_id': 'host-message'}
        def import_sender(name):
            if name == 'gateway.outbound.send' and layout in {'legacy', 'broken_dependency'}:
                missing = 'gateway.outbound' if layout == 'legacy' else 'sender_dependency'
                raise ModuleNotFoundError('missing dependency', name=missing)
            if name == 'tools.send_message_tool':
                assert layout == 'legacy', 'Do not bypass a failed new sender using the old implementation'
            return SimpleNamespace(send_message_tool=send)
        life.outbox.sender = mod._outbox.host_send
        with patch('importlib.import_module', side_effect=import_sender):
            life.outbox.tick()
        row = life.store.read()['outbox'][0]
        if layout in {'new', 'legacy'}:
            assert row['status'] == 'delivered' and len(calls) == 1
            assert calls[0] == dict(action='send', target='telegram:100', message='来源化分享')
        else:
            assert row['status'] == 'uncertain'
            assert len(calls) == (1 if layout == 'send_failure' else 0)
        clock[0] += 3601
        life.outbox.tick()
        assert len(calls) <= 1, 'Unknown delivery must never retry'
print('PASS: host trust denial accounting and current/legacy sender compatibility')

with fixture(archive_dialogue=True) as (life, host, config, clock, sent):
    cycle(life); state = life.store.read()
    assert state['active'] is None and state['activities'][0]['status'] == 'completed'
    assert len(host.calls) == 3 and len(host.tools) == 1
    assert state['sources'][0]['status'] == 'search_results'
    assert 'other.org' not in state['sources'][0]['text']
    assert state['sources'][1]['source_kind'] == 'interpreted' and state['sources'][1]['refs'] == [state['sources'][0]['ref']]
    assert 'spent_cny' not in state and 'unknown_cost' not in state and not state['paused'] and not sent
    cycle(life); assert len(host.calls) == 3, 'Alarm must prevent another activity'
    life.record_dialogue(config['owner'], 't1', '私有问候', '你好')
    life.record_dialogue(config['owner'], 't1', '重复入站', '重复回复')
    life.record_dialogue('another-owner', 't2', '不可泄露', '回复')
    assert len(life.store.read()['dialogue']) == 1
    assert (life.store.root / 'state.json').stat().st_mode & 0o777 == 0o600
    clock[0] = datetime(2026, 11, 9, 23, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
    cycle(life); assert len(life.store.read()['diaries']) == 1
    clock[0] += 360; cycle(life); assert len(life.store.read()['diaries']) == 1
    assert life.store.read()['diaries'][0]['refs']

for changes, expected in [({'expires_at': None}, 'expiry_required'),
                           ({'expires_at': NOW - 1}, 'grant_expired')]:
    with fixture(**changes) as (life, host, *_):
        cycle(life); assert not host.calls and life.store.read()['last_error'] == expected
with fixture() as (life, host, config, clock, _):
    clock[0] = datetime(2026, 11, 9, 2, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
    cycle(life); assert not host.calls
    clock[0] = NOW
    with life.store.edit() as s: s['energy'] = .1; s['energy_at'] = NOW
    cycle(life); assert not host.calls

with fixture() as (life, host, *_):
    def fail(*args): raise RuntimeError('PRIVATE_PROVIDER_SECRET')
    host.interceptor = fail
    cycle(life); s = life.store.read()
    assert s['paused'] and s['last_error'] == 'tool_result_unknown' and not host.tools
    assert 'PRIVATE_PROVIDER_SECRET' not in (life.store.root / 'state.json').read_text()
    cycle(life); assert len(host.calls) == 1

with fixture(provider='legacy', model='legacy', daily_budget_cny=10, usd_cny=7,
             prices={'legacy/legacy': {'input_cny_per_million': 1, 'output_cny_per_million': 2}},
             tool_costs={'web_search': .02}) as (life, host, *_):
    raw_state = life.store.read()
    raw_state.update(spent_cny=1.2, unknown_cost=True)
    mod.atomic(life.store.root / 'state.json', raw_state)
    migrated = life.store.read()
    assert migrated['paused'] and migrated['last_error'] == 'tool_result_unknown'
    assert 'spent_cny' not in migrated and 'unknown_cost' not in migrated
    cycle(life); assert not host.calls

with fixture() as (life, host, config, clock, _):
    entered, release = threading.Event(), threading.Event()
    def wait(*_): entered.set(); assert release.wait(4)
    host.interceptor = wait
    life.tick(); assert entered.wait(2)
    other = mod.Life(life.runtime, host, life.clock)
    other.tick(); assert other._worker is None, 'Cross-instance lock must protect an in-flight call'
    assert not life.store.read()['paused']
    config['enabled'] = False; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
    release.set(); life._worker.join(4)
    assert not host.tools and life.store.read()['activities'][0]['error'] == 'paused'
    other.close()

with fixture() as (life, host, *_):
    with life.store.edit() as s:
        s['active'] = dict(id='crashed', world_id='companion', started_at=NOW - 10, deadline=NOW + 60)
    cycle(life)
    assert life.store.read()['paused'] and life.store.read()['active']['id'] == 'crashed' and not host.calls
    result = subprocess.run(['python3', str(ROOT / 'hermes-integration/life-admin.py'), '--state', str(life.runtime['STATE']),
                             'review-run', '--run-id', 'crashed'], capture_output=True)
    assert result.returncode == 0, result.stdout
    assert life.store.read()['active'] is None and life.store.read()['paused']
    assert life.store.read()['activities'][-1]['status'] == 'interrupted'
    resumed = subprocess.run(['python3', str(ROOT / 'hermes-integration/life-admin.py'), '--state', str(life.runtime['STATE']),
                              'resume'], capture_output=True)
    assert resumed.returncode == 0, resumed.stdout
    assert not life.store.read()['paused']

for issue in ('tool', 'url', 'reference'):
    with fixture(max_steps=1) as (life, host, *_):
        original = host.complete
        def malicious(messages, **kwargs):
            result = original(messages, **kwargs); data = json.loads(result.text)
            if issue == 'tool' and 'action' in data: data['tool'] = 'terminal'
            if issue == 'url' and 'action' in data: data.update(tool='web_extract', input='https://127.0.0.1/private')
            if issue == 'reference' and 'refs' in data: data['refs'] = ['fabricated']
            result.text = json.dumps(data); return result
        host.complete = malicious
        cycle(life); s = life.store.read()
        assert s['activities'][0]['status'] == 'stopped'
        if issue != 'reference': assert not host.tools
        else: assert not s['self_versions']

with fixture() as (life, host, *_):
    with life.store.edit() as s: s['self_versions'] = [dict(text='旧自述', refs=[], at=NOW)] * 100
    cycle(life); assert not host.calls and life.store.read()['last_error'] == 'archive_full'
    path = life.store.root / 'state.json'; path.write_text('{broken')
    try: life.store.read(); raise AssertionError('Corruption must fail')
    except ValueError: assert path.read_text() == '{broken'

with fixture(targets={'owner': grant(), 'other': grant('200')}) as (life, host, config, clock, sent):
    ref = source(life)
    message = life.outbox.enqueue('stable', 'owner', '来源化分享', [ref])
    assert life.outbox.enqueue('stable', 'owner', '不可覆盖', [ref]) == message
    life.outbox.enqueue('second', 'other', '第二条', [ref])
    life.outbox.tick(); life.outbox.tick()
    assert len(sent) == 1, 'Different target aliases share the account quota'
    assert life.store.read()['outbox'][0]['status'] == 'delivered'
    assert life.store.read()['outbox'][0]['message_id'] == 'm1'
    clock[0] += 3601; life.outbox.tick(); assert len(sent) == 2

for response in (None, True, {}, {'success': True}, {'success': True, 'message_id': '1', 'partial_success': True},
                 {'success': True, 'skipped': True, 'message_id': '1'}, {'error': 'network error'}):
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        ref = source(life); life.outbox.enqueue('stable', 'owner', '内容', [ref])
        calls = []
        life.outbox.sender = lambda *args: calls.append(args) or response
        life.outbox.tick(); clock[0] += 4000; life.outbox.tick()
        assert len(calls) == 1 and life.store.read()['outbox'][0]['status'] == 'uncertain'

for change in ('revoke', 'expire', 'crash', 'quiet', 'backoff'):
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        ref = source(life); life.outbox.enqueue('stable', 'owner', '内容', [ref])
        if change == 'revoke': config['targets'] = {}; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
        if change == 'expire': clock[0] += 86401
        if change == 'crash':
            with life.store.edit() as s: s['outbox'][0]['status'] = 'dispatching'
        if change == 'quiet': clock[0] = datetime(2026, 11, 10, 1, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
        if change == 'backoff': life.outbox.sender = lambda *_: {'success': False, 'sent': False, 'retry_after': 120}
        life.outbox.tick()
        assert not sent
        expected = {'revoke': 'cancelled', 'expire': 'expired', 'crash': 'uncertain', 'quiet': 'pending', 'backoff': 'pending'}[change]
        assert life.store.read()['outbox'][0]['status'] == expected
        if change == 'backoff': assert life.store.read()['outbox'][0]['retry_at'] == NOW + 120

print('PASS: autonomous lifecycle, source provenance, diary, unknown-result pause, revocation, single runner, crash recovery, archives, account quota, durable outbox, receipts and no uncertain retry')

with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
    ref = source(life)
    for text in ('MEDIA:/private/file.txt', '[[as_document]] 私有文件', 'media: /private/image.png'):
        try: life.outbox.enqueue('attachment', 'owner', text, [ref]); raise AssertionError('No attachment grant')
        except ValueError: pass
    assert life.store.read()['outbox'] == []
    cycle(life)
    config['owner'] = 'a' * 24; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
    try: life.status(); raise AssertionError('Cannot reassign archive owner')
    except ValueError: pass
print('PASS: text-only outbound grants and immutable archive ownership')
