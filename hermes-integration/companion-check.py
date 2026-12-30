"""Longitudinal synthetic scenarios through real hooks and the registered companion tool."""
import concurrent.futures
from contextvars import ContextVar
from datetime import datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from unittest.mock import patch
from zoneinfo import ZoneInfo

# Synthetic deployment tests must never attach an operator's real profile.
os.environ.pop('XIAONUAN_HOME', None)
root = Path(__file__).resolve().parents[1]
configured = json.loads(subprocess.run([shutil.which('node'), str(root / 'mcp-server/dist/persona.js')],
                                       text=True, capture_output=True, check=True).stdout)


def load(state):
    spec = importlib.util.spec_from_file_location('companion_check', Path(__file__).with_name('__init__.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.ROOT, m.STATE, m.NODE = root, state, shutil.which('node')
    return m


class Host:
    def __init__(self):
        self.hooks, self.tools, self.cleanup, self.messages = {}, {}, [], []
        self.accept = True

    def register_system_prompt_section(self, name, text, max_chars):
        assert len(text) <= max_chars
        if name == 'xiaonuan-soul.behavior':
            assert '核心人格保持稳定' in text and '不要假装记得' in text
            assert configured['ai']['name'] in text and configured['ai']['guidance'][0] in text
        else:
            assert name == 'xiaonuan-soul.coding' and '不能自行输入 yes' in text

    def register_hook(self, name, handler): self.hooks[name] = handler
    def register_tool(self, **kw): self.tools[kw['name']] = kw['handler']
    def on_unload(self, fn): self.cleanup.append(fn)

    def inject_message(self, text, **kw):
        self.messages.append((text, kw))
        if isinstance(self.accept, Exception): raise self.accept
        return self.accept

    def close(self):
        for fn in self.cleanup: fn()


# Only the host supplies a durable route; no real Hermes imports or messages.
approval = types.ModuleType('tools.approval_context')
approval.get_current_session_key = lambda default='': 'host-owned-route'
sys.modules['tools'] = types.ModuleType('tools')
sys.modules['tools.approval_context'] = approval
# Match Hermes gateway/session_context.py: scope is bound per executing turn.
session_scope = ContextVar('test_session_scope', default={})
session_context = types.ModuleType('gateway.session_context')
session_context.get_session_env = lambda name, default='': session_scope.get().get(name, default)
session_context.bound_session_key = lambda: session_scope.get().get('HERMES_SESSION_KEY', '')
sys.modules['gateway'] = types.ModuleType('gateway')
sys.modules['gateway.session_context'] = session_context
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)

# Delivery regressions use the real ledger/tick path, without starting a service.
delivery_errors = []
delivery_now = datetime(2026, 11, 9, 12, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
for scenario in ('unknown_none', 'unknown_number', 'unknown_object', 'corrupt',
                 'dispatching', 'uncertain', 'queued', 'expired', 'quiet', 'frequency', 'rejected'):
    with tempfile.TemporaryDirectory(prefix='delivery-', dir=scratch) as temp:
        runtime = load(Path(temp)); target = Host()
        entry = dict(evidence='明天提醒我面试', due=delivery_now - 4000, timezone='Asia/Shanghai',
                     quiet_start=22, quiet_end=8, route='test-route', status='pending', attempts=0, retry_at=0)
        with runtime._locked('test-owner') as path:
            state = runtime._read(path)
            state['companion'] = dict(memories={}, need='auto', followups={'test': entry}, last_contact=None)
            if scenario in {'dispatching', 'uncertain'}:
                entry.update(status=scenario, attempts=1)
            elif scenario == 'expired':
                entry['due'] = delivery_now - 49 * 3600
            elif scenario == 'quiet':
                entry.update(quiet_start=11, quiet_end=13)
            elif scenario == 'frequency':
                state['companion']['last_contact'] = delivery_now - 1800
            runtime._write(path, state)
        if scenario == 'corrupt':
            path.write_text('{broken')
        if scenario.startswith('unknown_'):
            target.accept = {'unknown_none': None, 'unknown_number': 1,
                             'unknown_object': {'accepted': True}}[scenario]
        if scenario == 'rejected':
            target.accept = False
        try:
            runtime.companion.tick(target, delivery_now)
            report = json.loads((runtime.STATE / 'health.json').read_text())
            if scenario.startswith('unknown_'):
                assert runtime._read(path)['companion']['followups']['test']['status'] == 'uncertain', 'Unknown acknowledgement must not retry'
                assert report['status'] == 'degraded' and report['uncertain_followups'] == 1
                runtime.companion.tick(target, delivery_now + 300)
                assert len(target.messages) == 1
            elif scenario == 'corrupt':
                assert report['status'] == 'degraded', 'Unreadable state must not report healthy'
                assert report['current_scan_errors'] == 1 and path.read_text() == '{broken'
                with runtime._locked('test-owner') as locked:
                    runtime._write(locked, state)
                runtime.companion.tick(target, delivery_now + 300)
                recovered = json.loads((runtime.STATE / 'health.json').read_text())
                assert recovered['status'] == 'ok' and recovered['current_scan_errors'] == 0
                assert recovered['scan_errors'] == 1, 'Historical errors remain visible after recovery'
            elif scenario in {'dispatching', 'uncertain'}:
                assert report['status'] == 'degraded' and not target.messages, 'Unresolved delivery requires attention'
                assert report[scenario + '_followups'] == 1
            elif scenario == 'queued':
                assert report['status'] == 'ok' and report['pending_followups'] == report['overdue_followups'] == 0, 'Health must reflect post-dispatch state'
                assert report['last_queued_at'] == delivery_now and 'last_delivery_at' not in report
                # Read v1 health without treating its misleading field as proof of delivery.
                legacy = dict(report, version=1, last_delivery_at=report['last_queued_at'])
                del legacy['last_queued_at']
                runtime._write_text(runtime.STATE / 'health.json', json.dumps(legacy))
                resumed = load(Path(temp)); resumed.companion.tick(target, delivery_now + 300)
                assert json.loads((runtime.STATE / 'health.json').read_text())['last_queued_at'] == delivery_now
            elif scenario in {'expired', 'quiet', 'frequency'}:
                assert report['status'] == 'ok' and report['overdue_followups'] == 0, 'Expired or intentionally delayed work is not stalled'
                assert not target.messages
            elif scenario == 'rejected':
                for delta in (300, 600):
                    runtime.companion.tick(target, delivery_now + delta)
                report = json.loads((runtime.STATE / 'health.json').read_text())
                assert report['status'] == 'degraded' and report['consecutive_failures'] == 3
                assert len(target.messages) == 3 and report['failed'] == 1
        except AssertionError as exc:
            delivery_errors.append(f'{scenario}: {exc}')
assert not delivery_errors, '\n'.join(delivery_errors)

# A failed/interrupted turn has no post hook. Its authorization must end anyway.
with tempfile.TemporaryDirectory(prefix='turn-cleanup-', dir=scratch) as temp:
    runtime = load(Path(temp)); target = Host(); runtime.register(target)
    try:
        memory_tool = target.tools['xiaonuan_companion']
        first = dict(session_id='cleanup', turn_id='interrupted', platform='cli',
                     user_message='请记住，旧回合的面试')
        second = dict(first, turn_id='next', user_message='请记住，新回合的散步')
        target.hooks['pre_llm_call'](**first)
        # Recover even when the preceding end callback was never delivered.
        target.hooks['pre_llm_call'](**second)
        saved = json.loads(memory_tool(dict(action='remember', key='散步', evidence=second['user_message']),
                                       session_id='cleanup'))
        assert saved['ok'], 'An abandoned turn must not block the next memory call'
        assert not json.loads(memory_tool(dict(action='remember', key='面试', evidence=first['user_message']),
                                          session_id='cleanup'))['ok'], 'Old evidence must no longer authorize writes'
        finish = target.hooks['on_session_end']
        finish(session_id='cleanup', turn_id='interrupted', completed=False, interrupted=True)
        assert json.loads(memory_tool({'action': 'list'}, session_id='cleanup'))['ok'], 'Late cleanup must not clear the next turn'
        finish(session_id='cleanup', turn_id='next', completed=False, failed=True)
        assert not json.loads(memory_tool({'action': 'list'}, session_id='cleanup'))['ok']
        target.hooks['post_llm_call'](**second)
        path = runtime.STATE / 'soul_variable' / (runtime._identity(second) + '.json')
        state = runtime._read(path)
        assert state['turn_count'] == 0 and '散步' in state['companion']['memories'], 'Cleanup preserves explicit writes without committing failed-turn PAD'
        # Session-only CLI exit and analysis failure must also revoke old evidence.
        for text in ('', 'x' * 200001, '普通新请求'):
            target.hooks['pre_llm_call'](**first)
            node = runtime.NODE
            if text == '普通新请求': runtime.NODE = None
            try: target.hooks['pre_llm_call'](**dict(second, user_message=text))
            finally: runtime.NODE = node
            assert not json.loads(memory_tool({'action': 'list'}, session_id='cleanup'))['ok']
        target.hooks['pre_llm_call'](**first)
        unrelated = dict(first, session_id='other', turn_id='other')
        target.hooks['pre_llm_call'](**unrelated)
        finish(session_id='cleanup', interrupted=True)
        assert not json.loads(memory_tool({'action': 'list'}, session_id='cleanup'))['ok']
        assert json.loads(memory_tool({'action': 'list'}, session_id='other'))['ok']
        finish(session_id='other', turn_id='other', interrupted=True)
        # An analysis callback that finishes after its host turn ended must not
        # resurrect authorization or displace the next turn's context.
        for replacement in (False, True):
            entered, release = threading.Event(), threading.Event()
            original_run = runtime.subprocess.run
            def slow_analysis(*args, **kwargs):
                if '旧回合' in json.loads(kwargs.get('input', '{}')).get('text', ''):
                    entered.set(); assert release.wait(5)
                return original_run(*args, **kwargs)
            with patch.object(runtime.subprocess, 'run', side_effect=slow_analysis):
                with concurrent.futures.ThreadPoolExecutor(1) as pool:
                    delayed = pool.submit(target.hooks['pre_llm_call'], **first)
                    assert entered.wait(2)
                    try:
                        finish(session_id='cleanup', turn_id='interrupted', interrupted=True)
                        if replacement: target.hooks['pre_llm_call'](**second)
                    finally:
                        release.set()
                    assert delayed.result() is None, 'An ended analysis cannot restore stale context'
            assert json.loads(memory_tool({'action': 'list'}, session_id='cleanup'))['ok'] is replacement
            finish(session_id='cleanup')
    finally:
        target.close()
print('PASS: interrupted/failed turn cleanup, late callbacks, stale evidence and analysis degradation')

with tempfile.TemporaryDirectory(prefix='companion-', dir=scratch) as temp:
    m = load(Path(temp)); host = Host(); m.register(host)
    tool = host.tools['xiaonuan_companion']
    sequence = 0

    def begin(text, user='alice', session='a', history=None, scope='dm'):
        global sequence
        sequence += 1
        args = dict(user_message=text, sender_id=user, platform='weixin', session_id=session,
                    turn_id=str(sequence), conversation_history=history or [])
        session_scope.set({'HERMES_SESSION_ID': session, 'HERMES_SESSION_PLATFORM': 'weixin',
                           'HERMES_SESSION_USER_ID': user, 'HERMES_SESSION_CHAT_TYPE': scope,
                           'HERMES_SESSION_KEY': 'host-owned-route'})
        result = m.pre_llm_call(**args)
        return args, json.loads(result['context'].split('\n', 1)[1]) if '\n' in result['context'] else {}

    def call(action, session='a', **kw):
        return json.loads(tool(dict(action=action, **kw), session_id=session))

    def end(args):
        # Hermes post_llm_call carries session/platform but not sender_id.
        m.post_llm_call(**{k: v for k, v in args.items() if k != 'sender_id'})

    for text, expected in [
        ('别安慰我，帮我分析这个错误', 'action'),
        ('不用解决什么，陪我坐一会儿就行', 'listen'),
        ('先别给建议，听我说', 'listen'),
        ('不用安慰我', 'auto'),
        ('我想聊聊，但现在先帮我修复代码', 'action'),
        ('帮我分析代码，算了，先听我说', 'listen'),
        ('解释“安慰我”是什么意思', 'action'),
        ('朋友说“安慰我”，请翻译这句话', 'action'),
        ('解释安慰我是什么意思', 'action'),
        ('我不想聊聊', 'auto'),
        ('不用给我建议，陪我待一会儿', 'listen'),
        ('不用给我建议', 'listen'),
    ]:
        a, ctx = begin(text)
        assert ctx['companion']['need_hint'] == expected, (text, ctx['companion']['need_hint'])
        end(a)

    a, _ = begin('请记住，我周五有面试')
    assert not call('remember', key='面试', evidence='捏造的记忆')['ok']
    assert call('remember', key='面试', evidence=a['user_message'], kind='unfinished')['ok']
    assert not call('remember', key='面试', evidence=a['user_message'])['ok']
    assert not json.loads(tool(dict(action='list', owner='alice'), session_id='a'))['ok']
    saved_path = m.STATE / 'soul_variable' / (m._identity(a) + '.json')
    previous_turns = m._read(saved_path).get('turn_count', 0)
    end(a)
    assert m._read(saved_path)['turn_count'] == previous_turns + 1, 'Actual post-hook fields must commit the private turn'
    assert not call('list')['ok'], 'Finished turns must lose tool authority'

    # Public/unknown audiences cannot obtain private facts, even through list/status.
    private_path = m.STATE / 'soul_variable' / (m._identity(a) + '.json')
    private_before = private_path.read_bytes()
    for scope in ('group', 'channel', '', 'private-unknown'):
        a, _ = begin('面试是什么时候？', session='audience', scope=scope)
        assert '周五' not in m.pre_llm_call(**a)['context']
        assert not call('list', session='audience')['ok'], 'Public or unknown scope must not read private memory'
        assert not call('status', session='audience')['ok']
        end(a)
    assert private_path.read_bytes() == private_before, 'Public turns must not update private PAD or memories'
    a, _ = begin('请记住，我周五有面试', session='audience', scope='group')
    assert not call('remember', session='audience', key='群消息', evidence=a['user_message'])['ok']
    end(a)
    # A stale private turn must not grant authority after the same session changes scope.
    a, _ = begin('面试是什么时候？', session='audience')
    assert call('list', session='audience')['ok']
    b, _ = begin('面试是什么时候？', session='audience', scope='group')
    assert not call('list', session='audience')['ok']
    end(a); end(b)
    a, _ = begin('面试是什么时候？', session='audience')
    before = (m.STATE / 'soul_variable' / (m._identity(a) + '.json')).read_bytes()
    for field, wrong in [('HERMES_SESSION_ID', 'another-session'),
                         ('HERMES_SESSION_PLATFORM', 'telegram'), ('HERMES_SESSION_USER_ID', 'bob'),
                         ('HERMES_SESSION_KEY', '')]:
        token = session_scope.set({**session_scope.get(), field: wrong})
        guarded = m.pre_llm_call(**a)
        assert '周五' not in guarded['context'] and not call('list', session='audience')['ok']
        session_scope.reset(token)
    assert (m.STATE / 'soul_variable' / (m._identity(a) + '.json')).read_bytes() == before
    end(a)
    a, _ = begin('你好', session='audience')
    token = session_scope.set({**session_scope.get(), 'HERMES_SESSION_CHAT_TYPE': 'group'})
    assert not call('list', session='audience')['ok'], 'Recheck audience at tool execution'
    end(a)
    assert private_path.read_bytes() == before, 'Changed scope must not commit the private turn'
    session_scope.reset(token)
    original_reader = session_context.bound_session_key
    del session_context.bound_session_key
    assert '未核验' in m.pre_llm_call(**a)['context'], 'Older hosts must not fall back to private access'
    session_context.bound_session_key = original_reader
    host.close()
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('还记得我的面试吗？', session='new')
    assert ctx['companion']['memories'][0]['key'] == '面试', 'Cross-session recall after restart'
    end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '上次说的面试'}])
    assert [v['key'] for v in ctx['companion']['memories']] == ['面试'], 'Resolve a recent user topic'
    end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'assistant', 'content': '你的面试怎么样？'}])
    assert ctx['companion']['memories'] == [], 'Assistant speculation must not establish a topic'
    end(a)
    a, ctx = begin('帮我写排序代码', history=[{'role': 'user', 'content': '上次说的面试'}])
    assert ctx['companion']['memories'] == [], 'An unrelated task must not recall the previous topic'
    end(a)
    a, _ = begin('请记住，我还在准备搬家')
    assert call('remember', key='搬家', evidence=a['user_message'], kind='unfinished')['ok']
    end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '面试和搬家都还没定'},
                                           {'role': 'user', 'content': '那件事有结果了'}])
    assert {v['key'] for v in ctx['companion']['memories']} == {'面试', '搬家'}
    assert '先核实' in ctx['companion']['memory_note'], 'Ambiguous references must not silently select one event'
    end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '面试安排好了'},
                                           {'role': 'user', 'content': '我想聊搬家'}])
    assert [v['key'] for v in ctx['companion']['memories']] == ['搬家'], 'Use the latest user topic'
    end(a)
    a, _ = begin('请忘掉搬家')
    assert call('forget', key='搬家', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '我想聊搬家'}])
    assert ctx['companion']['memories'] == [], 'History must not resurrect a forgotten memory'
    end(a)
    a, _ = begin('你好', user='bob', session='b')
    assert call('list', session='b')['memories'] == {}, 'No cross-user disclosure'
    assert not call('list', session='unknown')['ok']
    end(a)
    a, _ = begin('更正一下，面试改成下周一')
    assert call('correct', key='面试', evidence=a['user_message'], kind='unfinished')['ok']
    end(a)
    a, ctx = begin('面试让我紧张，只想聊聊，别给建议', history=[
        {'role': 'assistant', 'content': '我理解你的感受。'}, {'role': 'tool', 'content': 'secret tool text'}])
    assert ctx['companion']['need_hint'] == 'listen'
    assert '周五' not in json.dumps(ctx['companion']['memories'], ensure_ascii=False)
    assert ctx['companion']['recent_dialogue'] == [{'role': 'assistant', 'content': '我理解你的感受。'}]
    end(a)
    a, _ = begin('以后我难过时先听我说')
    assert call('preference', evidence=a['user_message'], need='listen')['ok']; end(a)
    a, ctx = begin('我很难过')
    assert ctx['companion']['need_hint'] == 'listen'; end(a)
    a, ctx = begin('帮我写 Python 排序代码')
    assert ctx['companion']['need_hint'] == 'action'; end(a)
    a, _ = begin('请忘掉面试这件事')
    assert call('forget', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('面试如何？')
    assert all(v['key'] != '面试' for v in ctx['companion']['memories'])
    assert any(v['kind'] == 'preference' for v in ctx['companion']['memories']); end(a)

    # Scheduling: explicit consent, route isolation, quiet hours, cancel, repeat ticks and failures.
    due = (datetime.now(ZoneInfo('Asia/Shanghai')) + timedelta(days=1)).replace(hour=23, minute=0, second=0, microsecond=0)
    a, _ = begin('不用提醒我面试')
    assert not call('schedule', key='no', evidence=a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('不要提醒我')
    assert not call('schedule', key='no', evidence='提醒我', due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('这是用户授权的单次陪伴跟进。提醒我明天再聊')
    assert not call('schedule', key='loop', evidence='提醒我', due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('面试后提醒我聊聊结果')
    assert not call('schedule', key='bad', evidence=a['user_message'], due_at='2026-01-01')['ok']
    assert not call('schedule', key='bad', evidence=a['user_message'], due_at=due.isoformat(), quiet_start=True)['ok']
    approval.get_current_session_key = lambda default='': ''
    assert not call('schedule', key='bad', evidence=a['user_message'], due_at=due.isoformat())['ok']
    approval.get_current_session_key = lambda default='': 'another-route'
    assert not call('schedule', key='bad', evidence=a['user_message'], due_at=due.isoformat())['ok']
    approval.get_current_session_key = lambda default='': 'host-owned-route'
    assert call('schedule', key='interview', evidence=a['user_message'], due_at=due.isoformat())['ok']
    assert call('schedule', key='cancel-me', evidence=a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('取消 cancel-me 的跟进')
    assert call('cancel', key='cancel-me', evidence=a['user_message'])['ok']; end(a)
    m.companion.tick(host, due.timestamp())
    assert host.messages == [], 'Quiet hours must delay delivery'
    morning = (due + timedelta(days=1)).replace(hour=8).timestamp()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: m.companion.tick(host, morning), range(2)))
    assert len(host.messages) == 1 and host.messages[0][1] == {'session_key': 'host-owned-route'}
    m.companion.tick(host, morning + 60)
    assert len(host.messages) == 1, 'No duplicate delivery'
    a, _ = begin('检查跟进')
    status = call('status')['followups']
    assert status['interview']['status'] == 'queued' and status['cancel-me']['status'] == 'cancelled'; end(a)
    path = m.STATE / 'soul_variable' / (m._identity(a) + '.json')
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        template = state['companion']['followups']['interview'].copy()
        template.update(status='pending', attempts=0, retry_at=0, due=morning)
        state['companion']['followups']['retry'] = template
        m._write(locked, state)
    m.companion.tick(host, morning + 60)
    assert len(host.messages) == 1, 'Per-user frequency cap'
    host.accept = False
    for delta in (86400, 86700, 87000): m.companion.tick(host, morning + delta)
    assert m._read(path)['companion']['followups']['retry']['status'] == 'failed'
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        state['companion']['followups']['uncertain'] = dict(template, due=morning + 86400)
        m._write(locked, state)
    host.accept = RuntimeError('host unavailable')
    m.companion.tick(host, morning + 87400)
    assert m._read(path)['companion']['followups']['uncertain']['status'] == 'uncertain'
    sent = len(host.messages); m.companion.tick(host, morning + 88000)
    assert len(host.messages) == sent
    # Interrupted claims survive restart without risking a duplicate submission; overdue requests expire.
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        state['companion']['followups']['crash'] = dict(template, status='dispatching', attempts=1)
        state['companion']['followups']['expired'] = dict(template, due=morning - 3 * 86400)
        m._write(locked, state)
    restored = load(Path(temp)); restored.companion.tick(host, morning + 88000)
    assert len(host.messages) == sent
    assert restored._read(path)['companion']['followups']['expired']['status'] == 'expired'
    a, _ = begin('请记住，牙医复诊的事情')
    assert call('remember', key='牙医', evidence=a['user_message'], kind='unfinished')['ok']; end(a)
    a, _ = begin('牙医复诊后提醒我')
    assert call('schedule', key='dentist', evidence=a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('忘掉牙医的事情')
    assert call('forget', key='牙医', evidence=a['user_message'])['ok']
    assert call('status')['followups']['dentist']['status'] == 'cancelled'; end(a)
    # Concurrent tools update separate keys under the same owner's file lock.
    a, _ = begin('请记住，我喜欢散步')
    previous_keys = set(call('list')['memories'])
    from contextvars import copy_context
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(copy_context().run, call, 'remember', key=f'散步-{i}', evidence=a['user_message']) for i in range(4)]
        results = [f.result() for f in futures]
    assert all(r['ok'] for r in results)
    assert set(call('list')['memories']) == previous_keys | {f'散步-{i}' for i in range(4)}
    end(a)
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        state['companion']['memories'] = {f'偏好-{i}': dict(text='请记住偏好', kind='preference', updated_at=i + 1) for i in range(99)}
        state['companion']['memories']['面试'] = dict(text='请记住周一面试', kind='unfinished', updated_at=0)
        # This synthetic replacement is a legacy-state fixture, not a runtime
        # write. Drop its old derived archive so migration builds matching refs.
        state['companion'].pop('archive', None)
        m._write(locked, state)
    a, ctx = begin('面试是什么时候？')
    assert ctx['companion']['memories'][0]['key'] == '面试', 'Explicit match outranks newer preferences'
    end(a)
    a, _ = begin('请记住，新事项')
    before = path.read_bytes()
    assert not call('remember', key='overflow', evidence=a['user_message'])['ok']
    assert path.read_bytes() == before, 'Capacity failure must not lose existing memories'
    end(a)
    # Health signal: an external probe must distinguish idle, stalled and degraded.
    health = m.STATE / 'health.json'
    assert health.exists(), 'Health report must be written by tick'
    m.companion._stats['consecutive_failures'] = 0
    m.companion._last_health = 0
    m.companion.tick(host, morning + 100000)
    unresolved = json.loads(health.read_text())
    assert unresolved['status'] == 'degraded' and unresolved['dispatching_followups'] == 1
    # Simulate operator reconciliation of the isolated uncertain/crashed fixtures.
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        for item in state['companion']['followups'].values():
            if item['status'] in {'uncertain', 'dispatching'}:
                item['status'] = 'failed'
        m._write(locked, state)
    m.companion._last_health = 0
    m.companion.tick(host, morning + 100000)
    assert json.loads(health.read_text())['status'] == 'ok', 'Idle system reports ok'

    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        state['companion']['last_contact'] = None
        state['companion']['followups']['stall'] = dict(template, status='pending', attempts=0,
                                                        retry_at=0, due=morning + 90000)
        m._write(locked, state)
    m.companion._last_health = 0
    host.accept = False
    m.companion.tick(host, morning + 100400)
    stalled = json.loads(health.read_text())
    assert stalled['status'] == 'stalled' and stalled['overdue_followups'] == 1, 'Overdue pending is visible'

    m.companion._stats['consecutive_failures'] = 3
    m.companion._last_health = 0
    m.companion.tick(host, morning + 100800)
    degraded = json.loads(health.read_text())
    assert degraded['status'] == 'degraded' and degraded['consecutive_failures'] >= 3
    assert health.stat().st_mode & 0o777 == 0o600, 'Health report is owner-only'

    # Counters survive a restart; a fresh process must not report a clean slate.
    resumed_mod = load(Path(temp))
    assert resumed_mod.companion._restored is False, 'Restore must be deferred until STATE is known'
    resumed_mod.companion._last_health = 0
    resumed_mod.companion.tick(host, morning + 101200)
    resumed = json.loads(health.read_text())
    assert resumed['consecutive_failures'] >= degraded['consecutive_failures'] and resumed['ticks'] > degraded['ticks'], 'Health survives restart'

    # Negative trajectories across weeks must not erode the persona.
    for day in range(1, 31):
        m.daily_reflect_all(time.time() + day * 86400)
        assert m._soul.effective_traits(m._read(path), m._traits()) == m._traits()
    for log in (m.STATE / 'soul_logs').rglob('*'):
        if log.is_file(): assert '面试' not in log.read_text() and 'host-owned-route' not in log.read_text()
    assert path.stat().st_mode & 0o777 == 0o600
    saved = m._read(path); saved['companion']['need'] = 'invalid'
    m._write(path, saved); original = path.read_bytes()
    a, _ = begin('你好', user='bob', session='b'); end(a)
    try:
        begin('你好')
        raise AssertionError('Corrupt companion state must not reset')
    except ValueError: assert path.read_bytes() == original
    host.close()
    assert not any(t.name == 'xiaonuan-followups' and t.is_alive() for t in threading.enumerate())
print('PASS: longitudinal recall, correction, forgetting, preferences, recent context, isolation, consent, quiet hours, cancellation, retries, concurrency, stable persona, privacy, unload')

with tempfile.TemporaryDirectory(prefix='memory-inventory-', dir=scratch) as temp:
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('我是谁', session='first')
    assert ctx['companion']['saved_memory_count'] == 0
    assert ctx['companion']['prior_completed_turns'] == 0
    assert not ctx['companion']['memory_paused']; end(a)
    a, ctx = begin('我是谁', session='second')
    assert ctx['companion']['saved_memory_count'] == 0
    assert ctx['companion']['prior_completed_turns'] == 1, 'A new session must not erase prior interaction evidence'
    end(a)
    a, _ = begin('请记住，我叫测试甲')
    assert call('remember', key='姓名', evidence=a['user_message'])['ok']; end(a)
    host.close()
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('我是谁', session='after-restart')
    assert ctx['companion']['memories'] == [], 'Identity wording need not lexically match a saved name'
    assert ctx['companion']['saved_memory_count'] == 1, 'No lexical hit must not mean no saved facts'
    assert ctx['companion']['prior_completed_turns'] == 3
    assert '测试甲' in call('list', session='after-restart')['memories']['姓名']['text']; end(a)
    a, ctx = begin('我是谁', user='bob', session='b')
    assert ctx['companion']['saved_memory_count'] == ctx['companion']['prior_completed_turns'] == 0
    assert call('list', session='b')['memories'] == {}; end(a)
    a, ctx = begin('我是谁', scope='group')
    assert not ctx and 'saved_memory_count' not in m.pre_llm_call(**a)['context']; end(a)
    a, _ = begin('忘了我')
    assert call('forget_all', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('我是谁', session='after-forget')
    assert ctx['companion']['saved_memory_count'] == 0 and ctx['companion']['memory_paused']
    assert ctx['companion']['prior_completed_turns'] > 0; end(a)
    for bad in (-1, True, '3'):
        try:
            m._companion.context({'turn_count': bad}, '我是谁', [], 'mixed')
            raise AssertionError('Invalid counts must not become evidence of prior interaction')
        except ValueError:
            pass
    host.close()
print('PASS: memory inventory, empty recall, cross-session interaction evidence, restart, private isolation and paused memory')

with tempfile.TemporaryDirectory(prefix='memory-revisions-', dir=scratch) as temp:
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, _ = begin('请记住，我周五有面试')
    assert call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('更正一下，面试改成周六')
    assert call('correct', key='面试', evidence=a['user_message'])['ok']
    assert '周五' in call('history', key='面试')['versions'][0]['text']; end(a)
    for text in ('不要撤销面试更正', '解释“撤销面试更正”', '能不能撤销面试更正？'):
        a, _ = begin(text)
        assert not call('undo', key='面试', evidence='撤销面试更正')['ok']; end(a)
    a, _ = begin('撤销面试更正')
    assert call('undo', key='面试', evidence=a['user_message'])['ok']
    assert '周五' in call('list')['memories']['面试']['text']; end(a)
    a, _ = begin('查询面试')
    found = call('search', query='面试')
    assert found['explanations'][0]['reason'] == 'selected'
    assert len(json.dumps(found['memories'], ensure_ascii=False)) <= 800; end(a)
    for text in ('不要忘了我', '她说“忘了我”', '忘了我是什么意思', '如果我说忘了我，你会怎样', '忘了我？'):
        a, _ = begin(text)
        assert not call('forget_all', evidence='忘了我')['ok']; end(a)
    a, _ = begin('忘了我')
    assert call('forget_all', evidence=a['user_message'])['ok']
    assert call('list')['memories'] == {} and call('list')['memory_paused']
    assert call('history', key='面试')['versions'] == []; end(a)
    a, _ = begin('请记住，我周六有面试')
    assert not call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('以后先倾听')
    assert not call('preference', need='listen', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('重新记住我')
    assert call('resume_memory', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('请记住，我周六有面试')
    assert call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    # Recall decay reduces salience without erasing facts; stable preferences remain eligible.
    memories = {'旧事': dict(text='天文 星座', kind='experience', updated_at=1),
                '新事': dict(text='天文 星座', kind='experience', updated_at=time.time()),
                '习惯': dict(text='倾听', kind='preference', updated_at=1)}
    selected, reasons = m._companion.memory.recall(memories, '天文 星座')
    assert selected[0]['key'] == '新事' and '旧事' in memories
    assert any(v['key'] == '习惯' for v in selected)
    # World archive access is independent of ordinary private memory access.
    config = {**m._life.DEFAULTS, 'owner': m._identity(a), 'archive_dialogue': True}
    m._life.atomic(m.STATE / 'life.json', config)
    a, _ = begin('查看生活状态')
    life_tool = host.tools['xiaonuan_life']
    assert 'world_id' in json.loads(life_tool({'action': 'status'}, session_id='a'))
    end(a)
    a, _ = begin('查看生活状态', user='bob', session='b')
    assert not json.loads(life_tool({'action': 'status'}, session_id='b'))['ok']; end(a)
    a, _ = begin('请暂停自主活动')
    assert json.loads(life_tool({'action': 'pause'}, session_id='a'))['ok']; end(a)
    assert m.life.store.read()['paused']
    a, _ = begin('这是归档对话')
    m.post_llm_call(**{k: v for k, v in a.items() if k != 'sender_id'}, assistant_response='真实最终回复')
    assert m.life.store.read()['dialogue'][-1]['assistant'] == '真实最终回复'
    host.close()
print('PASS: reversible memory revisions, full-request consent, pause/resume, bounded explainable decay, life owner isolation and final-response archive')

with tempfile.TemporaryDirectory(prefix='companion-contract-', dir=scratch) as temp:
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    try:
        a, _ = begin('请记住，我喜欢蓝色')
        rejected = call('remember', key='颜色', evidence=a['user_message'], query='PRIVATE_ERROR_MARK')
        assert rejected.get('error') == 'UNEXPECTED_FIELDS', rejected
        assert rejected['allowed_fields'] == ['evidence', 'field', 'key', 'kind', 'section', 'value']
        assert 'PRIVATE_ERROR_MARK' not in json.dumps(rejected), 'Request values must not leak into errors'
        saved = call('remember', key='颜色', evidence=a['user_message'], kind='preference')
        assert saved['ok'] and saved.get('memory_saved') is True and saved.get('scheduled') is False, saved
        assert saved.get('period_summary_saved') is False, 'Saving one fact must not imply persisted summaries'
        assert call('status')['followups'] == {}, 'remember must not schedule a reminder'
        end(a)
        a, ctx = begin('我是谁？')
        assert ctx['companion']['followup_status_counts']['pending'] == 0
        assert ctx['companion']['memory_capabilities']['persistent_period_summaries'] is True
        assert ctx['companion']['saved_summary_count'] == 0, 'Capability support does not mean a summary already exists'
        assert '不要把新存原话称为迁入资料' in call('list')['source_note']
        assert call('remember', key='缺证据')['error'] == 'MISSING_FIELDS'
        assert call('preference', evidence='我是谁？', need='invalid')['error'] == 'INVALID_FIELD'
        assert json.loads(tool({'action': []}, session_id='a'))['error'] == 'UNKNOWN_ACTION'
        assert json.loads(tool({'action': 'list', 'owner': 'PRIVATE_ERROR_MARK'}, session_id='a'))['error'] == 'INVALID_ARGUMENTS'
        assert call('search', query='bad' + chr(0))['error'] == 'INVALID_FIELD'
        end(a)
        a, _ = begin('请记住，我喜欢蓝色')
        denied = call('remember', key='裁剪', evidence='我喜欢蓝色')
        assert denied['error'] == 'AUTHORIZATION_REQUIRED' and '明确授权词' in denied['action']
        end(a)
        a, _ = begin('忘了我，但别删除历史')
        denied = call('forget_all', evidence='忘了我')
        assert denied['error'] == 'STANDALONE_COMMAND_REQUIRED' and '删除全部记忆' in denied['action']
        assert call('list')['memories']['颜色']['text'] == '请记住，我喜欢蓝色'
        end(a)
        a, _ = begin('删除全部记忆')
        assert call('forget_all', evidence=a['user_message'])['ok']; end(a)
        a, _ = begin('请记住，我喜欢绿色')
        paused = call('remember', key='颜色', evidence=a['user_message'])
        assert paused['error'] == 'MEMORY_PAUSED' and '恢复记录' in paused['action'], paused
        end(a)
        for text in ('恢复记录？', '不要恢复记录', '她说“恢复记录”', '恢复记录并保存其他内容'):
            a, _ = begin(text)
            denied = call('resume_memory', evidence='恢复记录')
            assert denied['error'] == 'STANDALONE_COMMAND_REQUIRED'
            assert call('list')['memory_paused']; end(a)
        a, _ = begin('恢复记录')
        assert call('resume_memory', evidence=a['user_message'])['ok']
        assert call('list')['memories'] == {}, 'Resuming must not resurrect forgotten facts'; end(a)
        a, _ = begin('请记住，我喜欢绿色')
        assert call('remember', key='颜色', evidence=a['user_message'])['memory_saved']; end(a)
        a, _ = begin('更正一下，颜色改成紫色')
        assert call('correct', key='颜色', evidence=a['user_message'])['memory_saved']
        assert '绿色' in call('history', key='颜色')['versions'][0]['text']; end(a)
        a, _ = begin('撤销颜色更正')
        assert call('undo', key='颜色', evidence=a['user_message'])['ok']
        assert '绿色' in call('list')['memories']['颜色']['text']; end(a)
        a, _ = begin('以后我难过时先听我说')
        bad = call('preference', key='多余', kind='preference', need='listen', evidence=a['user_message'])
        assert bad['error'] == 'UNEXPECTED_FIELDS' and bad['allowed_fields'] == ['evidence', 'need']
        assert call('preference', need='listen', evidence=a['user_message'])['ok']; end(a)
        a, ctx = begin('我有点难过')
        assert ctx['companion']['need_hint'] == 'listen'; end(a)
        a, _ = begin('明天上午提醒我聊聊结果')
        due = (datetime.now(ZoneInfo('Asia/Shanghai')) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
        assert call('schedule', key='时间无效', evidence=a['user_message'], due_at='PRIVATE_ERROR_MARK')['error'] == 'INVALID_DUE_TIME'
        assert call('schedule', key='时区无效', evidence=a['user_message'], due_at=due.isoformat(), timezone='PRIVATE_ERROR_MARK')['error'] == 'INVALID_QUIET_HOURS'
        scheduled = call('schedule', key='明天跟进', evidence=a['user_message'], due_at=due.isoformat())
        assert scheduled['ok'] and scheduled['scheduled'] and scheduled['followup_status'] == 'pending'
        assert scheduled['delivered'] is False and scheduled['due_at'] == due.isoformat()
        assert scheduled['quiet_start'] == 22 and scheduled['quiet_end'] == 8
        assert '不保证准点送达' in scheduled['note']
        assert call('status')['followups']['明天跟进']['status'] == 'pending'; end(a)
        a, ctx = begin('现在有提醒吗？')
        assert ctx['companion']['followup_status_counts']['pending'] == 1
        assert ctx['companion']['followup_status_counts']['queued'] == 0
        assert ctx['companion']['followup_status_counts']['uncertain'] == 0; end(a)
        a, _ = begin('取消不存在的跟进')
        assert call('cancel', key='不存在', evidence=a['user_message'])['error'] == 'FOLLOWUP_NOT_FOUND'; end(a)
        a, _ = begin('请记住，山楂是一种水果')
        with patch.object(m, '_write', side_effect=OSError('PRIVATE_ERROR_MARK')):
            failed = call('remember', key='失败', evidence=a['user_message'])
        assert failed['error'] == 'STATE_UNAVAILABLE' and 'PRIVATE_ERROR_MARK' not in json.dumps(failed)
        assert '失败' not in call('list')['memories']; end(a)
        # The published JSON Schema rejects the same extra fields and missing
        # requirements as the runtime. Field sets come from one action registry.
        schema = m._companion.SCHEMA['parameters']
        branches = {row['properties']['action']['enum'][0]: row for row in schema['oneOf']}
        assert set(branches) == set(schema['properties']['action']['enum'])
        for action, (required, optional) in m._companion.ACTIONS.items():
            branch = branches[action]
            assert branch['additionalProperties'] is False
            assert set(branch['properties']) == {'action', *required, *optional}
            assert set(branch['required']) == {'action', *required}
    finally:
        host.close()
print('PASS: action-specific tool contracts, private error codes, literal consent, fact/reminder receipts and summary/source boundaries')
