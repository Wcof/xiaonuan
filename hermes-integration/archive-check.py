"""Result-level checks for the private structured memory and semantic archive."""
from datetime import datetime
import importlib.util, json, shutil, tempfile
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)

def load(folder):
    spec = importlib.util.spec_from_file_location('archive_check_runtime', Path(__file__).with_name('__init__.py'))
    rt = importlib.util.module_from_spec(spec); spec.loader.exec_module(rt)
    rt.ROOT, rt.STATE, rt.NODE = ROOT, folder, shutil.which('node')
    return rt

with tempfile.TemporaryDirectory(prefix='archive-', dir=SCRATCH) as temp:
    rt = load(Path(temp)); session = dict(session_id='archive-fixture', turn_id='turn-1', platform='cli')
    assert rt.pre_llm_call(user_message='请记住，合成项目样稿完成，复核待完成。', **session)
    assert rt.companion.perform(dict(action='remember', key='合成项目', evidence='请记住，合成项目样稿完成，复核待完成。', kind='unfinished'), session['session_id'])['memory_saved']
    docs = rt.companion.perform(dict(action='documents'), session['session_id'])
    assert docs['ok'] and set(docs['documents']) == {'Dialogue', 'Events', 'Facts', 'Open Loops'}
    assert docs['documents']['Facts'][0]['key'] == '合成项目' and '复核待完成' in docs['documents']['Open Loops'][0]['text'] and docs['documents']['Dialogue'][0]['ref'] in docs['sources']
    print('PASS structured authorized memory through the real companion entry')

    rt.on_session_end(**session); session['turn_id'] = 'turn-2'
    rt.pre_llm_call(user_message='更正合成项目：样稿与复核都已完成。', **session)
    rt.companion.perform(dict(action='correct', key='合成项目', kind='experience', evidence='更正合成项目：样稿与复核都已完成。'), session['session_id'])
    docs = rt.companion.perform(dict(action='documents'), session['session_id'])
    assert not docs['documents']['Open Loops'] and '都已完成' in docs['documents']['Facts'][0]['text'] and len(docs['documents']['Dialogue']) == 2 and not docs['documents']['Dialogue'][0]['current']
    sm = rt.companion.perform(dict(action='summary', level='day', period='2026-12-02'), session['session_id'])
    assert sm['ok'] and sm['status'] == 'not_generated'
    print('PASS correction and honest missing-summary output')

    rt.on_session_end(**session); session['turn_id'] = 'topic-archive'
    rt.pre_llm_call(user_message='请归档合成项目，原因是这阶段已经结束。', **session)
    assert rt.companion.perform(dict(action='topic_update', key='合成项目', operation='archive', evidence='请归档合成项目，原因是这阶段已经结束。'), session['session_id'])['ok']
    it = rt.companion.perform(dict(action='topic', key='合成项目'), session['session_id'])
    assert it['state'] == 'archived' and it['occurrences'] == 2 and 'review' not in it
    rt.on_session_end(**session); session['turn_id'] = 'topic-reopen'
    rt.pre_llm_call(user_message='请重新开启合成项目。', **session)
    rt.companion.perform(dict(action='topic_update', key='合成项目', operation='reopen', evidence='请重新开启合成项目。'), session['session_id'])
    it = rt.companion.perform(dict(action='topic', key='合成项目'), session['session_id'])
    assert it['state'] == 'active' and len(it['episodes']) == 1 and it['occurrences'] == 2
    print('PASS topic archival, frozen provenance and explicit reopening')

    a = rt._companion.archive
    assert a.label_at('week', datetime(2027, 1, 1, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp(), 'Asia/Shanghai') == '2026-W53'
    assert a.span('day', '2026-03-08', 'America/New_York')[1] - a.span('day', '2026-03-08', 'America/New_York')[0] == 23 * 3600
    assert a.span('day', '2026-11-01', 'America/New_York')[1] - a.span('day', '2026-11-01', 'America/New_York')[0] == 25 * 3600
    for lv, lb in [('week', '2025-W53'), ('day', '2026-02-30'), ('month', '../2026'), ('year', '9999')]:
        try: a.span(lv, lb, 'Asia/Shanghai'); raise AssertionError('Invalid calendar period was accepted')
        except (ValueError, OverflowError): pass
    rt.on_session_end(**session); session['turn_id'] = 'forget'
    rt.pre_llm_call(user_message='忘掉合成项目。', **session)
    rt.companion.perform(dict(action='forget', key='合成项目', evidence='忘掉合成项目。'), session['session_id'])
    docs = rt.companion.perform(dict(action='documents'), session['session_id'])
    assert not docs['sources'] and not docs['documents']['Facts']
    with rt._locked(rt._identity(session)) as path: assert '合成项目' not in path.read_text()
    print('PASS ISO year boundary, DST, invalid periods and complete source erasure')

    rt.on_session_end(**session); session['turn_id'] = 'search-source'
    rt.pre_llm_call(user_message='请记住，我偏好先给结论再给步骤。', **session)
    rt.companion.perform(dict(action='remember', key='表达方式', kind='preference', evidence='请记住，我偏好先给结论再给步骤。'), session['session_id'])
    (rt.STATE / 'memory.json').write_text(json.dumps(dict(rt._archive_runner.DEFAULTS, enabled=True, min_call_interval_seconds=0, expires_at=4000000000)))
    class SearchHost:
        def __init__(self): self.llm, self.calls, self.mode = self, 0, 'valid'
        def register_auxiliary_task(self, key, **kw): assert key == 'xiaonuan_memory'
        def complete(self, messages, **kw):
            self.calls += 1
            if self.mode == 'unknown': raise TimeoutError('tool outcome unknown')
            data = json.loads(messages[-1]['content'].split('\n', 1)[1]); ref, row = next(iter(data['sources'].items()))
            return SimpleNamespace(text=json.dumps(dict(matches=[dict(ref=ref if self.mode != 'forged' else 'unknown-ref', quote=row['text'], reason='回应顺序偏好与查询相关。', score=.9)])))
    host = SearchHost(); rt.memory_archive.register(host)
    res = rt.companion.perform(dict(action='semantic_search', query='希望怎样组织回答？'), session['session_id'])
    assert res['method'] == 'model_semantic_current_facts' and res['matches'][0]['key'] == '表达方式' and 'spent_cny' not in rt.memory_archive.status()
    host.mode = 'forged'
    assert not json.loads(rt.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))['ok'] and rt.memory_archive.status()['inflight'] is None
    host.mode = 'unknown'
    assert not json.loads(rt.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))['ok'] and rt.memory_archive.status()['inflight'] is not None
    calls = host.calls
    assert json.loads(rt.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))['error'] == 'MEMORY_RESULT_UNKNOWN' and calls == host.calls
    assert rt.companion.perform(dict(action='list'), session['session_id'])['memories']
    print('PASS semantic retrieval protocol, citation rejection and unresolved-call suspension')

    def turn(text, action, **args):
        rt.on_session_end(**session); session['turn_id'] += '-next'; rt.pre_llm_call(user_message=text, **session)
        return json.loads(rt.companion.handle(dict(action=action, evidence=text, **args), session['session_id']))
    assert turn('以后我难过时先听我说。', 'preference', need='listen')['ok']
    assert any(r['text'] == '以后我难过时先听我说。' for r in rt.companion.perform(dict(action='documents'), session['session_id'])['documents']['Facts'])
    assert turn('请记住，我现在住在合成城市。', 'remember', key='居住城市', section='basic', field='city', value='合成城市')['ok']
    view = rt.companion.perform(dict(action='profile'), session['session_id'])
    assert view['basic']['city']['value'] == '合成城市' and view['basic']['city']['ref'] in rt.companion.perform(dict(action='documents'), session['session_id'])['sources']
    assert turn('更正居住城市，我现在住在另一合成城市。', 'correct', key='居住城市', section='basic', field='city', value='另一合成城市')['ok']
    assert rt.companion.perform(dict(action='profile'), session['session_id'])['basic']['city']['value'] == '另一合成城市'
    assert turn('撤销居住城市更正', 'undo', key='居住城市')['ok']
    assert rt.companion.perform(dict(action='profile'), session['session_id'])['basic']['city']['value'] == '合成城市'
    assert turn('忘掉居住城市。', 'forget', key='居住城市')['ok'] and not rt.companion.perform(dict(action='profile'), session['session_id'])['basic']
    assert not turn('请记住，我只是说头疼。', 'remember', key='身体情况', section='health', field='checkup', value='确诊疾病')['ok']
    assert '身体情况' not in rt.companion.perform(dict(action='list'), session['session_id'])['memories']
    assert turn('以后请直接完成任务。', 'preference', need='action')['ok'] and rt.companion.perform(dict(action='list'), session['session_id'])['need'] == 'action'
    assert turn('撤销@response_preference更正', 'undo', key='@response_preference')['ok'] and rt.companion.perform(dict(action='list'), session['session_id'])['need'] == 'listen'
    assert turn('忘掉@response_preference。', 'forget', key='@response_preference')['ok'] and rt.companion.perform(dict(action='list'), session['session_id'])['need'] == 'auto'
    print('PASS profile and response preference corrections, undo, forgetting and invented-field rejection')
