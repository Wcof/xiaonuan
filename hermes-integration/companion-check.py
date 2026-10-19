"""Longitudinal synthetic scenarios through real hooks and the registered companion tool."""
import concurrent.futures
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import types
from zoneinfo import ZoneInfo

root = Path(__file__).resolve().parents[1]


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
        assert '核心人格保持稳定' in text and '不要假装记得' in text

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
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(prefix='companion-', dir=scratch) as temp:
    m = load(Path(temp)); host = Host(); m.register(host)
    tool = host.tools['xiaonuan_companion']
    sequence = 0

    def begin(text, user='alice', session='a', history=None):
        global sequence
        sequence += 1
        args = dict(user_message=text, sender_id=user, platform='weixin', session_id=session,
                    turn_id=str(sequence), conversation_history=history or [])
        result = m.pre_llm_call(**args)
        return args, json.loads(result['context'].split('\n', 1)[1])

    def call(action, session='a', **kw):
        return json.loads(tool(dict(action=action, **kw), session_id=session))

    def end(args): m.post_llm_call(**args)

    a, _ = begin('请记住，我周五有面试')
    assert not call('remember', key='面试', evidence='捏造的记忆')['ok']
    assert call('remember', key='面试', evidence=a['user_message'], kind='unfinished')['ok']
    assert not call('remember', key='面试', evidence=a['user_message'])['ok']
    assert not json.loads(tool(dict(action='list', owner='alice'), session_id='a'))['ok']
    end(a)
    assert not call('list')['ok'], 'Finished turns must lose tool authority'
    host.close()
    m = load(Path(temp)); host = Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('还记得我的面试吗？', session='new')
    assert ctx['companion']['memories'][0]['key'] == '面试', 'Cross-session recall after restart'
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
    assert ctx['companion']['memories'] == []; end(a)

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
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda i: call('remember', key=f'散步-{i}', evidence=a['user_message']), range(4)))
    assert all(r['ok'] for r in results) and len(call('list')['memories']) == 4
    end(a)
    with m._locked(m._identity(a)) as locked:
        state = m._read(locked)
        state['companion']['memories'] = {f'偏好-{i}': dict(text='请记住偏好', kind='preference', updated_at=i + 1) for i in range(99)}
        state['companion']['memories']['面试'] = dict(text='请记住周一面试', kind='unfinished', updated_at=0)
        m._write(locked, state)
    a, ctx = begin('面试是什么时候？')
    assert ctx['companion']['memories'][0]['key'] == '面试', 'Explicit match outranks newer preferences'
    end(a)
    a, _ = begin('请记住，新事项')
    before = path.read_bytes()
    assert not call('remember', key='overflow', evidence=a['user_message'])['ok']
    assert path.read_bytes() == before, 'Capacity failure must not lose existing memories'
    end(a)
    # Negative trajectories across weeks must not erode the persona.
    for day in range(1, 31):
        m.daily_reflect_all(time.time() + day * 86400)
        assert m._effective_traits(m._read(path)) == m.TRAITS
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
