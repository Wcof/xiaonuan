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
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)
spec = importlib.util.spec_from_file_location('life_checks', Path(__file__).with_name('life.py'))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
NOW = datetime(2026, 11, 9, 10, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()


class Host:
    def __init__(self): self.llm, self.calls, self.tools, self.plan_count, self.interceptor = self, [], [], 0, None
    def complete(self, messages, **kw):
        self.calls.append((messages, kw))
        if self.interceptor: self.interceptor(messages, kw)
        prompt = messages[-1]['content']; data = json.loads(prompt.split('\n资料：', 1)[1])
        if '安排一项' in prompt:
            self.plan_count += 1
            res = dict(action='read' if self.plan_count == 1 else 'rest', tool='web_search', input='星空', plan='查阅天文资料', wake_in=600)
        else:
            res = dict(text='我看到了一则天文搜索摘要，还没有打开正文。', refs=[v['ref'] for v in data['observations']], self_summary='我喜欢查阅天文资料。', share_target=None)
        return SimpleNamespace(text=json.dumps(res, ensure_ascii=False))
    def dispatch_tool(self, name, args):
        self.tools.append((name, args))
        return json.dumps(dict(success=True, data={'web': [dict(title='星空', url='https://example.org/sky', description='天文摘要'), dict(title='越界', url='https://other.org/sky', description='不可召回')]}))


@contextlib.contextmanager
def fixture(**overrides):
    with tempfile.TemporaryDirectory(prefix='life-', dir=SCRATCH) as folder:
        root, clock, host, sent = Path(folder), [NOW], Host(), []
        config = {**mod.DEFAULTS, 'enabled': True, 'expires_at': NOW + 86400, 'domains': ['example.org'], **overrides}
        mod.atomic(root / 'life.json', config)
        life = mod.Life({'STATE': root, '_persona': lambda: {'ai': {'name': '测试伙伴'}}, 'LOG': logging.getLogger('life-check')},
                        host, lambda: clock[0], lambda target, text: sent.append((target, text)) or {'success': True, 'message_id': 'm1'})
        try: yield life, host, config, clock, sent
        finally: life.close()


def cycle(life):
    life.tick()
    if life._worker: life._worker.join(5); assert not life._worker.is_alive()

grant = lambda target='100': dict(platform='telegram', target=target, account='default', daily_limit=2, hourly_limit=1, expires_at=NOW + 3 * 86400)
source = lambda life: life._source({'id': 'test'}, 'observed', '实际工具结果', 'fixture')

official = ModuleType('agent.plugin_llm')
class PluginLlmTrustError(PermissionError): pass
official.PluginLlmTrustError = PluginLlmTrustError
for err in (PluginLlmTrustError, PermissionError, TimeoutError):
    with fixture() as (life, host, config, clock, _):
        orig = host.complete; host.complete = lambda *a, **kw: (_ for _ in ()).throw(err('PRIVATE_DENIAL_DETAILS'))
        with patch.dict('sys.modules', {'agent': ModuleType('agent'), 'agent.plugin_llm': official}): cycle(life)
        st, td = life.store.read(), (err is PluginLlmTrustError)
        assert st['paused'] is not td and 'spent_cny' not in st and 'unknown_cost' not in st and not host.tools
        assert st['last_error'] == ('host_permission_denied' if td else 'tool_result_unknown') and 'PRIVATE_DENIAL_DETAILS' not in (life.store.root / 'state.json').read_text()
        host.complete = orig; clock[0] += config['wake_interval'] + 1; cycle(life); assert bool(host.tools) is td

with fixture() as (life, host, *_):
    host.interceptor = lambda *_: (_ for _ in ()).throw(PluginLlmTrustError('revoked')) if len(host.calls) > 1 else None
    with patch.dict('sys.modules', {'agent': ModuleType('agent'), 'agent.plugin_llm': official}): cycle(life)
    st = life.store.read(); assert len(st['sources']) == 1 and not st['paused'] and st['last_error'] == 'host_permission_denied'

for layout in ('new', 'legacy', 'broken_dependency', 'send_failure'):
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        life.outbox.enqueue('compatibility', 'owner', '来源化分享', [source(life)]); calls = []
        def send(args):
            calls.append(args)
            if layout == 'send_failure': raise TimeoutError('unknown delivery')
            return {'success': True, 'message_id': 'host-message'}
        def imp(name):
            if name == 'gateway.outbound.send' and layout in {'legacy', 'broken_dependency'}:
                raise ModuleNotFoundError('missing', name='gateway.outbound' if layout == 'legacy' else 'sender_dependency')
            if name == 'tools.send_message_tool': assert layout == 'legacy'
            return SimpleNamespace(send_message_tool=send)
        life.outbox.sender = mod._outbox.host_send
        with patch('importlib.import_module', side_effect=imp): life.outbox.tick()
        row = life.store.read()['outbox'][0]
        if layout in {'new', 'legacy'}: assert row['status'] == 'delivered' and calls == [dict(action='send', target='telegram:100', message='来源化分享')]
        else: assert row['status'] == 'uncertain' and len(calls) == (1 if layout == 'send_failure' else 0)
        clock[0] += 3601; life.outbox.tick(); assert len(calls) <= 1
print('PASS: host trust denial accounting and current/legacy sender compatibility')

with fixture(archive_dialogue=True) as (life, host, config, clock, sent):
    cycle(life); st = life.store.read()
    assert st['active'] is None and st['activities'][0]['status'] == 'completed' and len(host.calls) == 3 and len(host.tools) == 1
    assert st['sources'][0]['status'] == 'search_results' and 'other.org' not in st['sources'][0]['text']
    assert st['sources'][1]['source_kind'] == 'interpreted' and st['sources'][1]['refs'] == [st['sources'][0]['ref']]
    assert 'spent_cny' not in st and 'unknown_cost' not in st and not st['paused'] and not sent
    cycle(life); assert len(host.calls) == 3
    life.record_dialogue(config['owner'], 't1', '私有问候', '你好'); life.record_dialogue(config['owner'], 't1', '重复入站', '重复回复'); life.record_dialogue('another-owner', 't2', '不可泄露', '回复')
    assert len(life.store.read()['dialogue']) == 1 and ((life.store.root / 'state.json').stat().st_mode & 0o777) == 0o600
    clock[0] = datetime(2026, 11, 9, 23, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp(); cycle(life); assert len(life.store.read()['diaries']) == 1
    clock[0] += 360; cycle(life); assert len(life.store.read()['diaries']) == 1 and life.store.read()['diaries'][0]['refs']

for chg, exp in [({'expires_at': None}, 'expiry_required'), ({'expires_at': NOW - 1}, 'grant_expired')]:
    with fixture(**chg) as (life, host, *_): cycle(life); assert not host.calls and life.store.read()['last_error'] == exp
with fixture() as (life, host, config, clock, _):
    clock[0] = datetime(2026, 11, 9, 2, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp(); cycle(life); assert not host.calls
    clock[0] = NOW
    with life.store.edit() as s: s['energy'], s['energy_at'] = .1, NOW
    cycle(life); assert not host.calls

with fixture() as (life, host, *_):
    host.interceptor = lambda *_: (_ for _ in ()).throw(RuntimeError('PRIVATE_PROVIDER_SECRET'))
    cycle(life); s = life.store.read()
    assert s['paused'] and s['last_error'] == 'tool_result_unknown' and not host.tools and 'PRIVATE_PROVIDER_SECRET' not in (life.store.root / 'state.json').read_text()
    cycle(life); assert len(host.calls) == 1

with fixture(provider='legacy', model='legacy', daily_budget_cny=10, usd_cny=7, prices={'legacy/legacy': {'input_cny_per_million': 1, 'output_cny_per_million': 2}}, tool_costs={'web_search': .02}) as (life, host, *_):
    raw = life.store.read(); raw.update(spent_cny=1.2, unknown_cost=True); mod.atomic(life.store.root / 'state.json', raw)
    mig = life.store.read(); assert mig['paused'] and mig['last_error'] == 'tool_result_unknown' and 'spent_cny' not in mig and 'unknown_cost' not in mig
    cycle(life); assert not host.calls

with fixture() as (life, host, config, *_):
    entered, release = threading.Event(), threading.Event()
    host.interceptor = lambda *_: (entered.set(), release.wait(4))
    life.tick(); assert entered.wait(2)
    other = mod.Life(life.runtime, host, life.clock); other.tick(); assert other._worker is None and not life.store.read()['paused']
    config['enabled'] = False; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
    release.set(); life._worker.join(4); assert not host.tools and life.store.read()['activities'][0]['error'] == 'paused'; other.close()

with fixture() as (life, host, *_):
    with life.store.edit() as s: s['active'] = dict(id='crashed', world_id='companion', started_at=NOW - 10, deadline=NOW + 60)
    cycle(life); assert life.store.read()['paused'] and life.store.read()['active']['id'] == 'crashed' and not host.calls
    admin = ['python3', str(ROOT / 'hermes-integration/life-admin.py'), '--state', str(life.runtime['STATE'])]
    assert subprocess.run([*admin, 'review-run', '--run-id', 'crashed'], capture_output=True).returncode == 0
    assert life.store.read()['active'] is None and life.store.read()['paused'] and life.store.read()['activities'][-1]['status'] == 'interrupted'
    assert subprocess.run([*admin, 'resume'], capture_output=True).returncode == 0 and not life.store.read()['paused']

for issue in ('tool', 'url', 'reference'):
    with fixture(max_steps=1) as (life, host, *_):
        orig = host.complete
        def mal(messages, **kw):
            r = orig(messages, **kw); d = json.loads(r.text)
            if issue == 'tool' and 'action' in d: d['tool'] = 'terminal'
            if issue == 'url' and 'action' in d: d.update(tool='web_extract', input='https://127.0.0.1/private')
            if issue == 'reference' and 'refs' in d: d['refs'] = ['fabricated']
            r.text = json.dumps(d); return r
        host.complete = mal; cycle(life); s = life.store.read()
        assert s['activities'][0]['status'] == 'stopped' and (not host.tools if issue != 'reference' else not s['self_versions'])

with fixture() as (life, host, *_):
    with life.store.edit() as s: s['self_versions'] = [dict(text='旧自述', refs=[], at=NOW)] * 100
    cycle(life); assert not host.calls and life.store.read()['last_error'] == 'archive_full'
    p = life.store.root / 'state.json'; p.write_text('{broken')
    try: life.store.read(); raise AssertionError
    except ValueError: assert p.read_text() == '{broken'

with fixture(targets={'owner': grant(), 'other': grant('200')}) as (life, host, config, clock, sent):
    ref = source(life); msg = life.outbox.enqueue('stable', 'owner', '来源化分享', [ref])
    assert life.outbox.enqueue('stable', 'owner', '不可覆盖', [ref]) == msg
    life.outbox.enqueue('second', 'other', '第二条', [ref]); life.outbox.tick(); life.outbox.tick()
    assert len(sent) == 1 and life.store.read()['outbox'][0]['status'] == 'delivered' and life.store.read()['outbox'][0]['message_id'] == 'm1'
    clock[0] += 3601; life.outbox.tick(); assert len(sent) == 2

for resp in (None, True, {}, {'success': True}, {'success': True, 'message_id': '1', 'partial_success': True}, {'success': True, 'skipped': True, 'message_id': '1'}, {'error': 'network error'}):
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        life.outbox.enqueue('stable', 'owner', '内容', [source(life)]); calls = []
        life.outbox.sender = lambda *a: calls.append(a) or resp
        life.outbox.tick(); clock[0] += 4000; life.outbox.tick()
        assert len(calls) == 1 and life.store.read()['outbox'][0]['status'] == 'uncertain'

for chg, exp in [('revoke', 'cancelled'), ('expire', 'expired'), ('crash', 'uncertain'), ('quiet', 'pending'), ('backoff', 'pending')]:
    with fixture(targets={'owner': grant()}) as (life, host, config, clock, sent):
        life.outbox.enqueue('stable', 'owner', '内容', [source(life)])
        if chg == 'revoke': config['targets'] = {}; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
        elif chg == 'expire': clock[0] += 86401
        elif chg == 'crash':
            with life.store.edit() as s: s['outbox'][0]['status'] = 'dispatching'
        elif chg == 'quiet': clock[0] = datetime(2026, 11, 10, 1, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
        elif chg == 'backoff': life.outbox.sender = lambda *_: {'success': False, 'sent': False, 'retry_after': 120}
        life.outbox.tick(); assert not sent and life.store.read()['outbox'][0]['status'] == exp
        if chg == 'backoff': assert life.store.read()['outbox'][0]['retry_at'] == NOW + 120
print('PASS: autonomous lifecycle, source provenance, diary, unknown-result pause, revocation, single runner, crash recovery, archives, account quota, durable outbox, receipts and no uncertain retry')

with fixture(targets={'owner': grant()}) as (life, host, config, *_):
    ref = source(life)
    for txt in ('MEDIA:/private/file.txt', '[[as_document]] 私有文件', 'media: /private/image.png'):
        try: life.outbox.enqueue('attachment', 'owner', txt, [ref]); raise AssertionError
        except ValueError: pass
    assert life.store.read()['outbox'] == []; cycle(life)
    config['owner'] = 'a' * 24; mod.atomic(Path(life.runtime['STATE']) / 'life.json', config)
    try: life.status(); raise AssertionError
    except ValueError: pass
print('PASS: text-only outbound grants and immutable archive ownership')
