"""Longitudinal synthetic scenarios through real hooks and the registered companion tool."""
import concurrent.futures, importlib.util, json, os, shutil, subprocess, sys, tempfile, threading, time, types
from contextvars import ContextVar, copy_context
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

os.environ.pop('XIAONUAN_HOME', None)
root = Path(__file__).resolve().parents[1]
configured = json.loads(subprocess.run([shutil.which('node'), str(root / 'mcp-server/dist/persona.js')], text=True, capture_output=True, check=True).stdout)

def load(state):
    spec = importlib.util.spec_from_file_location('companion_check', Path(__file__).with_name('__init__.py'))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.ROOT, m.STATE, m.NODE = root, state, shutil.which('node')
    return m

class Host:
    def __init__(self): self.hooks, self.tools, self.cleanup, self.messages, self.accept = {}, {}, [], [], True
    def register_system_prompt_section(self, name, text, max_chars):
        assert len(text) <= max_chars
        assert ('核心人格保持稳定' in text and '不要假装记得' in text and configured['ai']['name'] in text and configured['ai']['guidance'][0] in text) if name == 'xiaonuan-soul.behavior' else (name == 'xiaonuan-soul.coding' and '不能自行输入 yes' in text)
    def register_hook(self, name, handler): self.hooks[name] = handler
    def register_tool(self, **kw): self.tools[kw['name']] = kw['handler']
    def on_unload(self, fn): self.cleanup.append(fn)
    def inject_message(self, text, **kw):
        self.messages.append((text, kw))
        if isinstance(self.accept, Exception): raise self.accept
        return self.accept
    def close(self):
        for fn in self.cleanup: fn()

approval = types.ModuleType('tools.approval_context'); approval.get_current_session_key = lambda default='': 'host-owned-route'
sys.modules['tools'], sys.modules['tools.approval_context'] = types.ModuleType('tools'), approval
session_scope = ContextVar('test_session_scope', default={})
session_context = types.ModuleType('gateway.session_context')
session_context.get_session_env = lambda name, default='': session_scope.get().get(name, default)
session_context.bound_session_key = lambda: session_scope.get().get('HERMES_SESSION_KEY', '')
sys.modules['gateway'], sys.modules['gateway.session_context'] = types.ModuleType('gateway'), session_context
scratch = root / '.tmp/soul-regression'; scratch.mkdir(parents=True, exist_ok=True)

delivery_errors, delivery_now = [], datetime(2026, 11, 9, 12, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
for sc in ('unknown_none', 'unknown_number', 'unknown_object', 'corrupt', 'dispatching', 'uncertain', 'queued', 'expired', 'quiet', 'frequency', 'rejected'):
    with tempfile.TemporaryDirectory(prefix='delivery-', dir=scratch) as temp:
        rt, target = load(Path(temp)), Host()
        entry = dict(evidence='明天提醒我面试', due=delivery_now - 4000, timezone='Asia/Shanghai', quiet_start=22, quiet_end=8, route='test-route', status='pending', attempts=0, retry_at=0)
        with rt._locked('test-owner') as path:
            st = rt._read(path); st['companion'] = dict(memories={}, need='auto', followups={'test': entry}, last_contact=None)
            if sc in {'dispatching', 'uncertain'}: entry.update(status=sc, attempts=1)
            elif sc == 'expired': entry['due'] = delivery_now - 49 * 3600
            elif sc == 'quiet': entry.update(quiet_start=11, quiet_end=13)
            elif sc == 'frequency': st['companion']['last_contact'] = delivery_now - 1800
            rt._write(path, st)
        if sc == 'corrupt': path.write_text('{broken')
        if sc.startswith('unknown_'): target.accept = {'unknown_none': None, 'unknown_number': 1, 'unknown_object': {'accepted': True}}[sc]
        if sc == 'rejected': target.accept = False
        try:
            rt.companion.tick(target, delivery_now); rep = json.loads((rt.STATE / 'health.json').read_text())
            if sc.startswith('unknown_'):
                assert rt._read(path)['companion']['followups']['test']['status'] == 'uncertain' and rep['status'] == 'degraded' and rep['uncertain_followups'] == 1
                rt.companion.tick(target, delivery_now + 300); assert len(target.messages) == 1
            elif sc == 'corrupt':
                assert rep['status'] == 'degraded' and rep['current_scan_errors'] == 1 and path.read_text() == '{broken'
                with rt._locked('test-owner') as lk: rt._write(lk, st)
                rt.companion.tick(target, delivery_now + 300); rec = json.loads((rt.STATE / 'health.json').read_text())
                assert rec['status'] == 'ok' and rec['current_scan_errors'] == 0 and rec['scan_errors'] == 1
            elif sc in {'dispatching', 'uncertain'}: assert rep['status'] == 'degraded' and not target.messages and rep[sc + '_followups'] == 1
            elif sc == 'queued':
                assert rep['status'] == 'ok' and rep['pending_followups'] == rep['overdue_followups'] == 0 and rep['last_queued_at'] == delivery_now and 'last_delivery_at' not in rep
                rt._write_text(rt.STATE / 'health.json', json.dumps({k: v for k, v in dict(rep, version=1, last_delivery_at=rep['last_queued_at']).items() if k != 'last_queued_at'}))
                load(Path(temp)).companion.tick(target, delivery_now + 300); assert json.loads((rt.STATE / 'health.json').read_text())['last_queued_at'] == delivery_now
            elif sc in {'expired', 'quiet', 'frequency'}: assert rep['status'] == 'ok' and rep['overdue_followups'] == 0 and not target.messages
            elif sc == 'rejected':
                for d in (300, 600): rt.companion.tick(target, delivery_now + d)
                rep = json.loads((rt.STATE / 'health.json').read_text())
                assert rep['status'] == 'degraded' and rep['consecutive_failures'] == 3 and len(target.messages) == 3 and rep['failed'] == 1
        except AssertionError as exc: delivery_errors.append(f'{sc}: {exc}')
assert not delivery_errors, '\n'.join(delivery_errors)

with tempfile.TemporaryDirectory(prefix='turn-cleanup-', dir=scratch) as temp:
    rt, target = load(Path(temp)), Host(); rt.register(target)
    try:
        mtool, finish = target.tools['xiaonuan_companion'], target.hooks['on_session_end']
        first = dict(session_id='cleanup', turn_id='interrupted', platform='cli', user_message='请记住，旧回合的面试')
        second = dict(first, turn_id='next', user_message='请记住，新回合的散步')
        target.hooks['pre_llm_call'](**first); target.hooks['pre_llm_call'](**second)
        assert json.loads(mtool(dict(action='remember', key='散步', evidence=second['user_message']), session_id='cleanup'))['ok']
        assert not json.loads(mtool(dict(action='remember', key='面试', evidence=first['user_message']), session_id='cleanup'))['ok']
        finish(session_id='cleanup', turn_id='interrupted', completed=False, interrupted=True)
        assert json.loads(mtool({'action': 'list'}, session_id='cleanup'))['ok']
        finish(session_id='cleanup', turn_id='next', completed=False, failed=True)
        assert not json.loads(mtool({'action': 'list'}, session_id='cleanup'))['ok']
        target.hooks['post_llm_call'](**second)
        st = rt._read(rt.STATE / 'soul_variable' / (rt._identity(second) + '.json'))
        assert st['turn_count'] == 0 and '散步' in st['companion']['memories']
        for txt in ('', 'x' * 200001, '普通新请求'):
            target.hooks['pre_llm_call'](**first); node = rt.NODE
            if txt == '普通新请求': rt.NODE = None
            try: target.hooks['pre_llm_call'](**dict(second, user_message=txt))
            finally: rt.NODE = node
            assert not json.loads(mtool({'action': 'list'}, session_id='cleanup'))['ok']
        target.hooks['pre_llm_call'](**first); target.hooks['pre_llm_call'](**dict(first, session_id='other', turn_id='other'))
        finish(session_id='cleanup', interrupted=True)
        assert not json.loads(mtool({'action': 'list'}, session_id='cleanup'))['ok'] and json.loads(mtool({'action': 'list'}, session_id='other'))['ok']
        finish(session_id='other', turn_id='other', interrupted=True)
        for rep in (False, True):
            entered, release, orig_run = threading.Event(), threading.Event(), rt.subprocess.run
            def slow(*a, **kw):
                if '旧回合' in json.loads(kw.get('input', '{}')).get('text', ''): entered.set(); assert release.wait(5)
                return orig_run(*a, **kw)
            with patch.object(rt.subprocess, 'run', side_effect=slow), concurrent.futures.ThreadPoolExecutor(1) as pool:
                delayed = pool.submit(target.hooks['pre_llm_call'], **first); assert entered.wait(2)
                try:
                    finish(session_id='cleanup', turn_id='interrupted', interrupted=True)
                    if rep: target.hooks['pre_llm_call'](**second)
                finally: release.set()
                assert delayed.result() is None
            assert json.loads(mtool({'action': 'list'}, session_id='cleanup'))['ok'] is rep; finish(session_id='cleanup')
    finally: target.close()
print('PASS: interrupted/failed turn cleanup, late callbacks, stale evidence and analysis degradation')

with tempfile.TemporaryDirectory(prefix='companion-', dir=scratch) as temp:
    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']; sequence = 0
    def begin(text, user='alice', session='a', history=None, scope='dm'):
        global sequence; sequence += 1
        args = dict(user_message=text, sender_id=user, platform='weixin', session_id=session, turn_id=str(sequence), conversation_history=history or [])
        session_scope.set({'HERMES_SESSION_ID': session, 'HERMES_SESSION_PLATFORM': 'weixin', 'HERMES_SESSION_USER_ID': user, 'HERMES_SESSION_CHAT_TYPE': scope, 'HERMES_SESSION_KEY': 'host-owned-route'})
        res = m.pre_llm_call(**args)
        return args, (json.loads(res['context'].split('\n', 1)[1]) if '\n' in res['context'] else {})
    call = lambda action, session='a', **kw: json.loads(tool(dict(action=action, **kw), session_id=session))
    end = lambda args: m.post_llm_call(**{k: v for k, v in args.items() if k != 'sender_id'})

    for txt, exp in [('别安慰我，帮我分析这个错误', 'action'), ('不用解决什么，陪我坐一会儿就行', 'listen'), ('先别给建议，听我说', 'listen'),
                     ('不用安慰我', 'auto'), ('我想聊聊，但现在先帮我修复代码', 'action'), ('帮我分析代码，算了，先听我说', 'listen'),
                     ('解释“安慰我”是什么意思', 'action'), ('朋友说“安慰我”，请翻译这句话', 'action'), ('解释安慰我是什么意思', 'action'),
                     ('我不想聊聊', 'auto'), ('不用给我建议，陪我待一会儿', 'listen'), ('不用给我建议', 'listen')]:
        a, ctx = begin(txt); assert ctx['companion']['need_hint'] == exp; end(a)

    a, _ = begin('请记住，我周五有面试')
    assert not call('remember', key='面试', evidence='捏造的记忆')['ok'] and call('remember', key='面试', evidence=a['user_message'], kind='unfinished')['ok']
    assert not call('remember', key='面试', evidence=a['user_message'])['ok'] and not json.loads(tool(dict(action='list', owner='alice'), session_id='a'))['ok']
    saved_path = m.STATE / 'soul_variable' / (m._identity(a) + '.json'); prev_turns = m._read(saved_path).get('turn_count', 0); end(a)
    assert m._read(saved_path)['turn_count'] == prev_turns + 1 and not call('list')['ok']

    private_before = saved_path.read_bytes()
    for sc in ('group', 'channel', '', 'private-unknown'):
        a, _ = begin('面试是什么时候？', session='audience', scope=sc)
        assert '周五' not in m.pre_llm_call(**a)['context'] and not call('list', session='audience')['ok'] and not call('status', session='audience')['ok']; end(a)
    assert saved_path.read_bytes() == private_before
    a, _ = begin('请记住，我周五有面试', session='audience', scope='group'); assert not call('remember', session='audience', key='群消息', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('面试是什么时候？', session='audience'); assert call('list', session='audience')['ok']
    b, _ = begin('面试是什么时候？', session='audience', scope='group'); assert not call('list', session='audience')['ok']; end(a); end(b)
    a, _ = begin('面试是什么时候？', session='audience'); before = saved_path.read_bytes()
    for field, wrong in [('HERMES_SESSION_ID', 'another-session'), ('HERMES_SESSION_PLATFORM', 'telegram'), ('HERMES_SESSION_USER_ID', 'bob'), ('HERMES_SESSION_KEY', '')]:
        tok = session_scope.set({**session_scope.get(), field: wrong})
        assert '周五' not in m.pre_llm_call(**a)['context'] and not call('list', session='audience')['ok']; session_scope.reset(tok)
    assert saved_path.read_bytes() == before; end(a)
    a, _ = begin('你好', session='audience'); tok = session_scope.set({**session_scope.get(), 'HERMES_SESSION_CHAT_TYPE': 'group'})
    assert not call('list', session='audience')['ok']; end(a); assert saved_path.read_bytes() == before; session_scope.reset(tok)
    orig_reader = session_context.bound_session_key; del session_context.bound_session_key
    assert '未核验' in m.pre_llm_call(**a)['context']; session_context.bound_session_key = orig_reader; host.close()

    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('还记得我的面试吗？', session='new'); assert ctx['companion']['memories'][0]['key'] == '面试'; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '上次说的面试'}]); assert [v['key'] for v in ctx['companion']['memories']] == ['面试']; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'assistant', 'content': '你的面试怎么样？'}]); assert ctx['companion']['memories'] == []; end(a)
    a, ctx = begin('帮我写排序代码', history=[{'role': 'user', 'content': '上次说的面试'}]); assert ctx['companion']['memories'] == []; end(a)
    a, _ = begin('请记住，我还在准备搬家'); assert call('remember', key='搬家', evidence=a['user_message'], kind='unfinished')['ok']; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '面试和搬家都还没定'}, {'role': 'user', 'content': '那件事有结果了'}])
    assert {v['key'] for v in ctx['companion']['memories']} == {'面试', '搬家'} and '先核实' in ctx['companion']['memory_note']; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '面试安排好了'}, {'role': 'user', 'content': '我想聊搬家'}]); assert [v['key'] for v in ctx['companion']['memories']] == ['搬家']; end(a)
    a, _ = begin('请忘掉搬家'); assert call('forget', key='搬家', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('那件事有结果了', history=[{'role': 'user', 'content': '我想聊搬家'}]); assert ctx['companion']['memories'] == []; end(a)
    a, _ = begin('你好', user='bob', session='b'); assert call('list', session='b')['memories'] == {} and not call('list', session='unknown')['ok']; end(a)
    a, _ = begin('更正一下，面试改成下周一'); assert call('correct', key='面试', evidence=a['user_message'], kind='unfinished')['ok']; end(a)
    a, ctx = begin('面试让我紧张，只想聊聊，别给建议', history=[{'role': 'assistant', 'content': '我理解你的感受。'}, {'role': 'tool', 'content': 'secret tool text'}])
    assert ctx['companion']['need_hint'] == 'listen' and '周五' not in json.dumps(ctx['companion']['memories'], ensure_ascii=False) and ctx['companion']['recent_dialogue'] == [{'role': 'assistant', 'content': '我理解你的感受。'}]; end(a)
    a, _ = begin('以后我难过时先听我说'); assert call('preference', evidence=a['user_message'], need='listen')['ok']; end(a)
    a, ctx = begin('我很难过'); assert ctx['companion']['need_hint'] == 'listen'; end(a)
    a, ctx = begin('帮我写 Python 排序代码'); assert ctx['companion']['need_hint'] == 'action'; end(a)
    a, _ = begin('请忘掉面试这件事'); assert call('forget', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('面试如何？'); assert all(v['key'] != '面试' for v in ctx['companion']['memories']) and any(v['kind'] == 'preference' for v in ctx['companion']['memories']); end(a)

    due = (datetime.now(ZoneInfo('Asia/Shanghai')) + timedelta(days=1)).replace(hour=23, minute=0, second=0, microsecond=0)
    for msg_txt, ev in [('不用提醒我面试', None), ('不要提醒我', '提醒我'), ('这是用户授权的单次陪伴跟进。提醒我明天再聊', '提醒我')]:
        a, _ = begin(msg_txt); assert not call('schedule', key='no', evidence=ev or a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('面试后提醒我聊聊结果')
    assert not call('schedule', key='bad', evidence=a['user_message'], due_at='2026-01-01')['ok'] and not call('schedule', key='bad', evidence=a['user_message'], due_at=due.isoformat(), quiet_start=True)['ok']
    for r in ('', 'another-route'):
        approval.get_current_session_key = lambda default='', r=r: r; assert not call('schedule', key='bad', evidence=a['user_message'], due_at=due.isoformat())['ok']
    approval.get_current_session_key = lambda default='': 'host-owned-route'
    assert call('schedule', key='interview', evidence=a['user_message'], due_at=due.isoformat())['ok'] and call('schedule', key='cancel-me', evidence=a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('取消 cancel-me 的跟进'); assert call('cancel', key='cancel-me', evidence=a['user_message'])['ok']; end(a)
    m.companion.tick(host, due.timestamp()); assert host.messages == []
    morning = (due + timedelta(days=1)).replace(hour=8).timestamp()
    with concurrent.futures.ThreadPoolExecutor(2) as pool: list(pool.map(lambda _: m.companion.tick(host, morning), range(2)))
    assert len(host.messages) == 1 and host.messages[0][1] == {'session_key': 'host-owned-route'}
    m.companion.tick(host, morning + 60); assert len(host.messages) == 1
    a, _ = begin('检查跟进'); st = call('status')['followups']; assert st['interview']['status'] == 'queued' and st['cancel-me']['status'] == 'cancelled'; end(a)
    path = m.STATE / 'soul_variable' / (m._identity(a) + '.json')
    with m._locked(m._identity(a)) as lk:
        state = m._read(lk); tpl = dict(state['companion']['followups']['interview'], status='pending', attempts=0, retry_at=0, due=morning)
        state['companion']['followups']['retry'] = tpl; m._write(lk, state)
    m.companion.tick(host, morning + 60); assert len(host.messages) == 1
    host.accept = False
    for d in (86400, 86700, 87000): m.companion.tick(host, morning + d)
    assert m._read(path)['companion']['followups']['retry']['status'] == 'failed'
    with m._locked(m._identity(a)) as lk: state = m._read(lk); state['companion']['followups']['uncertain'] = dict(tpl, due=morning + 86400); m._write(lk, state)
    host.accept = RuntimeError('host unavailable'); m.companion.tick(host, morning + 87400); assert m._read(path)['companion']['followups']['uncertain']['status'] == 'uncertain'
    sent = len(host.messages); m.companion.tick(host, morning + 88000); assert len(host.messages) == sent
    with m._locked(m._identity(a)) as lk: state = m._read(lk); state['companion']['followups'].update(crash=dict(tpl, status='dispatching', attempts=1), expired=dict(tpl, due=morning - 3 * 86400)); m._write(lk, state)
    restored = load(Path(temp)); restored.companion.tick(host, morning + 88000)
    assert len(host.messages) == sent and restored._read(path)['companion']['followups']['expired']['status'] == 'expired'
    a, _ = begin('请记住，牙医复诊的事情'); assert call('remember', key='牙医', evidence=a['user_message'], kind='unfinished')['ok']; end(a)
    a, _ = begin('牙医复诊后提醒我'); assert call('schedule', key='dentist', evidence=a['user_message'], due_at=due.isoformat())['ok']; end(a)
    a, _ = begin('忘掉牙医的事情'); assert call('forget', key='牙医', evidence=a['user_message'])['ok'] and call('status')['followups']['dentist']['status'] == 'cancelled'; end(a)
    a, _ = begin('请记住，我喜欢散步'); prev_keys = set(call('list')['memories'])
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = [f.result() for f in [pool.submit(copy_context().run, call, 'remember', key=f'散步-{i}', evidence=a['user_message']) for i in range(4)]]
    assert all(r['ok'] for r in results) and set(call('list')['memories']) == prev_keys | {f'散步-{i}' for i in range(4)}; end(a)
    with m._locked(m._identity(a)) as lk:
        state = m._read(lk); state['companion']['memories'] = {**{f'偏好-{i}': dict(text='请记住偏好', kind='preference', updated_at=i + 1) for i in range(99)}, '面试': dict(text='请记住周一面试', kind='unfinished', updated_at=0)}
        state['companion'].pop('archive', None); m._write(lk, state)
    a, ctx = begin('面试是什么时候？'); assert ctx['companion']['memories'][0]['key'] == '面试'; end(a)
    a, _ = begin('请记住，新事项'); before = path.read_bytes(); assert not call('remember', key='overflow', evidence=a['user_message'])['ok'] and path.read_bytes() == before; end(a)

    health = m.STATE / 'health.json'; assert health.exists()
    m.companion._stats['consecutive_failures'], m.companion._last_health = 0, 0; m.companion.tick(host, morning + 100000)
    assert json.loads(health.read_text())['status'] == 'degraded' and json.loads(health.read_text())['dispatching_followups'] == 1
    with m._locked(m._identity(a)) as lk:
        state = m._read(lk)
        for it in state['companion']['followups'].values():
            if it['status'] in {'uncertain', 'dispatching'}: it['status'] = 'failed'
        m._write(lk, state)
    m.companion._last_health = 0; m.companion.tick(host, morning + 100000); assert json.loads(health.read_text())['status'] == 'ok'
    with m._locked(m._identity(a)) as lk:
        state = m._read(lk); state['companion']['last_contact'] = None; state['companion']['followups']['stall'] = dict(tpl, status='pending', attempts=0, retry_at=0, due=morning + 90000); m._write(lk, state)
    m.companion._last_health, host.accept = 0, False; m.companion.tick(host, morning + 100400)
    assert json.loads(health.read_text())['status'] == 'stalled' and json.loads(health.read_text())['overdue_followups'] == 1
    m.companion._stats['consecutive_failures'], m.companion._last_health = 3, 0; m.companion.tick(host, morning + 100800)
    degraded = json.loads(health.read_text()); assert degraded['status'] == 'degraded' and degraded['consecutive_failures'] >= 3 and (health.stat().st_mode & 0o777) == 0o600
    resumed_mod = load(Path(temp)); assert resumed_mod.companion._restored is False
    resumed_mod.companion._last_health = 0; resumed_mod.companion.tick(host, morning + 101200)
    resumed = json.loads(health.read_text()); assert resumed['consecutive_failures'] >= degraded['consecutive_failures'] and resumed['ticks'] > degraded['ticks']
    for day in range(1, 31): m.daily_reflect_all(time.time() + day * 86400); assert m._soul.effective_traits(m._read(path), m._traits()) == m._traits()
    for lg in (m.STATE / 'soul_logs').rglob('*'):
        if lg.is_file(): assert '面试' not in lg.read_text() and 'host-owned-route' not in lg.read_text()
    assert (path.stat().st_mode & 0o777) == 0o600
    saved = m._read(path); saved['companion']['need'] = 'invalid'; m._write(path, saved); orig = path.read_bytes()
    a, _ = begin('你好', user='bob', session='b'); end(a)
    try: begin('你好'); raise AssertionError
    except ValueError: assert path.read_bytes() == orig
    host.close(); assert not any(t.name == 'xiaonuan-followups' and t.is_alive() for t in threading.enumerate())
print('PASS: longitudinal recall, correction, forgetting, preferences, recent context, isolation, consent, quiet hours, cancellation, retries, concurrency, stable persona, privacy, unload')

with tempfile.TemporaryDirectory(prefix='memory-inventory-', dir=scratch) as temp:
    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('我是谁', session='first'); assert ctx['companion']['saved_memory_count'] == 0 and ctx['companion']['prior_completed_turns'] == 0 and not ctx['companion']['memory_paused']; end(a)
    a, ctx = begin('我是谁', session='second'); assert ctx['companion']['saved_memory_count'] == 0 and ctx['companion']['prior_completed_turns'] == 1; end(a)
    a, _ = begin('请记住，我叫测试甲'); assert call('remember', key='姓名', evidence=a['user_message'])['ok']; end(a); host.close()
    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, ctx = begin('我是谁', session='after-restart')
    assert ctx['companion']['memories'] == [] and ctx['companion']['saved_memory_count'] == 1 and ctx['companion']['prior_completed_turns'] == 3 and '测试甲' in call('list', session='after-restart')['memories']['姓名']['text']; end(a)
    a, ctx = begin('我是谁', user='bob', session='b'); assert ctx['companion']['saved_memory_count'] == ctx['companion']['prior_completed_turns'] == 0 and call('list', session='b')['memories'] == {}; end(a)
    a, ctx = begin('我是谁', scope='group'); assert not ctx and 'saved_memory_count' not in m.pre_llm_call(**a)['context']; end(a)
    a, _ = begin('忘了我'); assert call('forget_all', evidence=a['user_message'])['ok']; end(a)
    a, ctx = begin('我是谁', session='after-forget'); assert ctx['companion']['saved_memory_count'] == 0 and ctx['companion']['memory_paused'] and ctx['companion']['prior_completed_turns'] > 0; end(a)
    for bad in (-1, True, '3'):
        try: m._companion.context({'turn_count': bad}, '我是谁', [], 'mixed'); raise AssertionError
        except ValueError: pass
    host.close()
print('PASS: memory inventory, empty recall, cross-session interaction evidence, restart, private isolation and paused memory')

with tempfile.TemporaryDirectory(prefix='memory-revisions-', dir=scratch) as temp:
    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    a, _ = begin('请记住，我周五有面试'); assert call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('更正一下，面试改成周六'); assert call('correct', key='面试', evidence=a['user_message'])['ok'] and '周五' in call('history', key='面试')['versions'][0]['text']; end(a)
    for txt in ('不要撤销面试更正', '解释“撤销面试更正”', '能不能撤销面试更正？'):
        a, _ = begin(txt); assert not call('undo', key='面试', evidence='撤销面试更正')['ok']; end(a)
    a, _ = begin('撤销面试更正'); assert call('undo', key='面试', evidence=a['user_message'])['ok'] and '周五' in call('list')['memories']['面试']['text']; end(a)
    a, _ = begin('查询面试'); found = call('search', query='面试'); assert found['explanations'][0]['reason'] == 'selected' and len(json.dumps(found['memories'], ensure_ascii=False)) <= 800; end(a)
    for txt in ('不要忘了我', '她说“忘了我”', '忘了我是什么意思', '如果我说忘了我，你会怎样', '忘了我？'):
        a, _ = begin(txt); assert not call('forget_all', evidence='忘了我')['ok']; end(a)
    a, _ = begin('忘了我'); assert call('forget_all', evidence=a['user_message'])['ok'] and call('list')['memories'] == {} and call('list')['memory_paused'] and call('history', key='面试')['versions'] == []; end(a)
    a, _ = begin('请记住，我周六有面试'); assert not call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('以后先倾听'); assert not call('preference', need='listen', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('重新记住我'); assert call('resume_memory', evidence=a['user_message'])['ok']; end(a)
    a, _ = begin('请记住，我周六有面试'); assert call('remember', key='面试', evidence=a['user_message'])['ok']; end(a)
    memories = {'旧事': dict(text='天文 星座', kind='experience', updated_at=1), '新事': dict(text='天文 星座', kind='experience', updated_at=time.time()), '习惯': dict(text='倾听', kind='preference', updated_at=1)}
    sel, _ = m._companion.memory.recall(memories, '天文 星座'); assert sel[0]['key'] == '新事' and '旧事' in memories and any(v['key'] == '习惯' for v in sel)
    m._life.atomic(m.STATE / 'life.json', {**m._life.DEFAULTS, 'owner': m._identity(a), 'archive_dialogue': True})
    ltool = host.tools['xiaonuan_life']
    a, _ = begin('查看生活状态'); assert 'world_id' in json.loads(ltool({'action': 'status'}, session_id='a')); end(a)
    a, _ = begin('查看生活状态', user='bob', session='b'); assert not json.loads(ltool({'action': 'status'}, session_id='b'))['ok']; end(a)
    a, _ = begin('请暂停自主活动'); assert json.loads(ltool({'action': 'pause'}, session_id='a'))['ok'] and m.life.store.read()['paused']; end(a)
    a, _ = begin('这是归档对话'); m.post_llm_call(**{k: v for k, v in a.items() if k != 'sender_id'}, assistant_response='真实最终回复')
    assert m.life.store.read()['dialogue'][-1]['assistant'] == '真实最终回复'; host.close()
print('PASS: reversible memory revisions, full-request consent, pause/resume, bounded explainable decay, life owner isolation and final-response archive')

with tempfile.TemporaryDirectory(prefix='companion-contract-', dir=scratch) as temp:
    m, host = load(Path(temp)), Host(); m.register(host); tool = host.tools['xiaonuan_companion']
    try:
        a, _ = begin('请记住，我喜欢蓝色')
        rej = call('remember', key='颜色', evidence=a['user_message'], query='PRIVATE_ERROR_MARK')
        assert rej.get('error') == 'UNEXPECTED_FIELDS' and rej['allowed_fields'] == ['evidence', 'field', 'key', 'kind', 'section', 'value'] and 'PRIVATE_ERROR_MARK' not in json.dumps(rej)
        saved = call('remember', key='颜色', evidence=a['user_message'], kind='preference')
        assert saved['ok'] and saved.get('memory_saved') is True and saved.get('scheduled') is False and saved.get('period_summary_saved') is False and call('status')['followups'] == {}; end(a)
        a, ctx = begin('我是谁？')
        assert ctx['companion']['followup_status_counts']['pending'] == 0 and ctx['companion']['memory_capabilities']['persistent_period_summaries'] is True and ctx['companion']['saved_summary_count'] == 0
        assert '不要把新存原话称为迁入资料' in call('list')['source_note'] and call('remember', key='缺证据')['error'] == 'MISSING_FIELDS' and call('preference', evidence='我是谁？', need='invalid')['error'] == 'INVALID_FIELD'
        assert json.loads(tool({'action': []}, session_id='a'))['error'] == 'UNKNOWN_ACTION' and json.loads(tool({'action': 'list', 'owner': 'PRIVATE_ERROR_MARK'}, session_id='a'))['error'] == 'INVALID_ARGUMENTS' and call('search', query='bad' + chr(0))['error'] == 'INVALID_FIELD'; end(a)
        a, _ = begin('请记住，我喜欢蓝色'); den = call('remember', key='裁剪', evidence='我喜欢蓝色'); assert den['error'] == 'AUTHORIZATION_REQUIRED' and '明确授权词' in den['action']; end(a)
        a, _ = begin('忘了我，但别删除历史'); den = call('forget_all', evidence='忘了我'); assert den['error'] == 'STANDALONE_COMMAND_REQUIRED' and '删除全部记忆' in den['action'] and call('list')['memories']['颜色']['text'] == '请记住，我喜欢蓝色'; end(a)
        a, _ = begin('删除全部记忆'); assert call('forget_all', evidence=a['user_message'])['ok']; end(a)
        a, _ = begin('请记住，我喜欢绿色'); p = call('remember', key='颜色', evidence=a['user_message']); assert p['error'] == 'MEMORY_PAUSED' and '恢复记录' in p['action']; end(a)
        for txt in ('恢复记录？', '不要恢复记录', '她说“恢复记录”', '恢复记录并保存其他内容'):
            a, _ = begin(txt); assert call('resume_memory', evidence='恢复记录')['error'] == 'STANDALONE_COMMAND_REQUIRED' and call('list')['memory_paused']; end(a)
        a, _ = begin('恢复记录'); assert call('resume_memory', evidence=a['user_message'])['ok'] and call('list')['memories'] == {}; end(a)
        a, _ = begin('请记住，我喜欢绿色'); assert call('remember', key='颜色', evidence=a['user_message'])['memory_saved']; end(a)
        a, _ = begin('更正一下，颜色改成紫色'); assert call('correct', key='颜色', evidence=a['user_message'])['memory_saved'] and '绿色' in call('history', key='颜色')['versions'][0]['text']; end(a)
        a, _ = begin('撤销颜色更正'); assert call('undo', key='颜色', evidence=a['user_message'])['ok'] and '绿色' in call('list')['memories']['颜色']['text']; end(a)
        a, _ = begin('以后我难过时先听我说')
        bad = call('preference', key='多余', kind='preference', need='listen', evidence=a['user_message'])
        assert bad['error'] == 'UNEXPECTED_FIELDS' and bad['allowed_fields'] == ['evidence', 'need'] and call('preference', need='listen', evidence=a['user_message'])['ok']; end(a)
        a, ctx = begin('我有点难过'); assert ctx['companion']['need_hint'] == 'listen'; end(a)
        a, _ = begin('明天上午提醒我聊聊结果'); due = (datetime.now(ZoneInfo('Asia/Shanghai')) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
        assert call('schedule', key='时间无效', evidence=a['user_message'], due_at='PRIVATE_ERROR_MARK')['error'] == 'INVALID_DUE_TIME' and call('schedule', key='时区无效', evidence=a['user_message'], due_at=due.isoformat(), timezone='PRIVATE_ERROR_MARK')['error'] == 'INVALID_QUIET_HOURS'
        sch = call('schedule', key='明天跟进', evidence=a['user_message'], due_at=due.isoformat())
        assert sch['ok'] and sch['scheduled'] and sch['followup_status'] == 'pending' and sch['delivered'] is False and sch['due_at'] == due.isoformat() and sch['quiet_start'] == 22 and sch['quiet_end'] == 8 and '不保证准点送达' in sch['note'] and call('status')['followups']['明天跟进']['status'] == 'pending'; end(a)
        a, ctx = begin('现在有提醒吗？'); c = ctx['companion']['followup_status_counts']; assert c['pending'] == 1 and c['queued'] == 0 and c['uncertain'] == 0; end(a)
        a, _ = begin('取消不存在的跟进'); assert call('cancel', key='不存在', evidence=a['user_message'])['error'] == 'FOLLOWUP_NOT_FOUND'; end(a)
        a, _ = begin('请记住，山楂是一种水果')
        with patch.object(m, '_write', side_effect=OSError('PRIVATE_ERROR_MARK')): failed = call('remember', key='失败', evidence=a['user_message'])
        assert failed['error'] == 'STATE_UNAVAILABLE' and 'PRIVATE_ERROR_MARK' not in json.dumps(failed) and '失败' not in call('list')['memories']; end(a)
        schema = m._companion.SCHEMA['parameters']; branches = {r['properties']['action']['enum'][0]: r for r in schema['oneOf']}
        assert set(branches) == set(schema['properties']['action']['enum'])
        for act, (req, opt) in m._companion.ACTIONS.items():
            br = branches[act]; assert br['additionalProperties'] is False and set(br['properties']) == {'action', *req, *opt} and set(br['required']) == {'action', *req}
    finally: host.close()
print('PASS: action-specific tool contracts, private error codes, literal consent, fact/reminder receipts and summary/source boundaries')
