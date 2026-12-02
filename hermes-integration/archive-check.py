"""Result-level checks for the private structured memory and semantic archive."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)


def load(folder):
    spec = importlib.util.spec_from_file_location('archive_check_runtime', Path(__file__).with_name('__init__.py'))
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    runtime.ROOT, runtime.STATE, runtime.NODE = ROOT, folder, shutil.which('node')
    return runtime


with tempfile.TemporaryDirectory(prefix='archive-', dir=SCRATCH) as temp:
    runtime = load(Path(temp))
    session = dict(session_id='archive-fixture', turn_id='turn-1', platform='cli')
    context = runtime.pre_llm_call(user_message='请记住，合成项目样稿完成，复核待完成。', **session)
    assert context
    result = runtime.companion.perform(dict(action='remember', key='合成项目',
        evidence='请记住，合成项目样稿完成，复核待完成。', kind='unfinished'), session['session_id'])
    assert result['memory_saved']
    documents = runtime.companion.perform(dict(action='documents'), session['session_id'])
    assert documents['ok']
    assert set(documents['documents']) == {'Dialogue', 'Events', 'Facts', 'Open Loops'}
    assert documents['documents']['Facts'][0]['key'] == '合成项目'
    assert '复核待完成' in documents['documents']['Open Loops'][0]['text']
    assert documents['documents']['Dialogue'][0]['ref'] in documents['sources']
    print('PASS structured authorized memory through the real companion entry')
    # Correcting a fact must invalidate every derived representation before
    # another session is allowed to retrieve anything.
    runtime.on_session_end(**session)
    session['turn_id'] = 'turn-2'
    runtime.pre_llm_call(user_message='更正合成项目：样稿与复核都已完成。', **session)
    runtime.companion.perform(dict(action='correct', key='合成项目', kind='experience',
        evidence='更正合成项目：样稿与复核都已完成。'), session['session_id'])
    documents = runtime.companion.perform(dict(action='documents'), session['session_id'])
    assert not documents['documents']['Open Loops']
    assert '都已完成' in documents['documents']['Facts'][0]['text']
    assert len(documents['documents']['Dialogue']) == 2
    old = documents['documents']['Dialogue'][0]
    assert not old['current']
    # The summary interface is a real result query, not a model promise.
    summary = runtime.companion.perform(dict(action='summary', level='day', period='2026-12-02'), session['session_id'])
    assert summary['ok'] and summary['status'] == 'not_generated'
    print('PASS correction and honest missing-summary output')
    # Topic changes use the same current-turn authorization and persisted state.
    runtime.on_session_end(**session); session['turn_id'] = 'topic-archive'
    runtime.pre_llm_call(user_message='请归档合成项目，原因是这阶段已经结束。', **session)
    result = runtime.companion.perform(dict(action='topic_update', key='合成项目', operation='archive',
        evidence='请归档合成项目，原因是这阶段已经结束。'), session['session_id'])
    assert result['ok']
    item = runtime.companion.perform(dict(action='topic', key='合成项目'), session['session_id'])
    assert item['state'] == 'archived' and item['occurrences'] == 2 and 'review' not in item
    runtime.on_session_end(**session); session['turn_id'] = 'topic-reopen'
    runtime.pre_llm_call(user_message='请重新开启合成项目。', **session)
    runtime.companion.perform(dict(action='topic_update', key='合成项目', operation='reopen',
        evidence='请重新开启合成项目。'), session['session_id'])
    item = runtime.companion.perform(dict(action='topic', key='合成项目'), session['session_id'])
    assert item['state'] == 'active' and len(item['episodes']) == 1 and item['occurrences'] == 2
    print('PASS topic archival, frozen provenance and explicit reopening')
    a = runtime._companion.archive
    assert a.label_at('week', datetime(2027, 1, 1, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp(), 'Asia/Shanghai') == '2026-W53'
    # DST days are calendar days, not fixed 86,400-second windows.
    start, end = a.span('day', '2026-03-08', 'America/New_York')
    assert end - start == 23 * 3600
    start, end = a.span('day', '2026-11-01', 'America/New_York')
    assert end - start == 25 * 3600
    for level, label in [('week', '2025-W53'), ('day', '2026-02-30'), ('month', '../2026'), ('year', '9999')]:
        try: a.span(level, label, 'Asia/Shanghai')
        except (ValueError, OverflowError): pass
        else: raise AssertionError('Invalid calendar period was accepted')
    runtime.on_session_end(**session); session['turn_id'] = 'forget'
    runtime.pre_llm_call(user_message='忘掉合成项目。', **session)
    runtime.companion.perform(dict(action='forget', key='合成项目', evidence='忘掉合成项目。'), session['session_id'])
    documents = runtime.companion.perform(dict(action='documents'), session['session_id'])
    assert not documents['sources'] and not documents['documents']['Facts']
    owner = runtime._identity(session)
    with runtime._locked(owner) as path:
        assert '合成项目' not in path.read_text()
    print('PASS ISO year boundary, DST, invalid periods and complete source erasure')
    runtime.on_session_end(**session); session['turn_id'] = 'search-source'
    runtime.pre_llm_call(user_message='请记住，我偏好先给结论再给步骤。', **session)
    runtime.companion.perform(dict(action='remember', key='表达方式', kind='preference',
        evidence='请记住，我偏好先给结论再给步骤。'), session['session_id'])
    config = dict(runtime._archive_runner.DEFAULTS, enabled=True, provider='fixture', model='fixture-model',
                  input_cny_per_million=1, output_cny_per_million=2, daily_budget_cny=1,
                  min_call_interval_seconds=0, expires_at=4000000000)
    (runtime.STATE / 'memory.json').write_text(json.dumps(config))
    class SearchHost:
        def __init__(self): self.llm = self; self.calls = 0; self.mode = 'valid'
        def register_auxiliary_task(self, key, **kwargs): assert key == 'xiaonuan_memory'
        def complete(self, messages, **kwargs):
            self.calls += 1
            data = json.loads(messages[-1]['content'].split(chr(10), 1)[1])
            ref, row = next(iter(data['sources'].items()))
            result = dict(matches=[dict(ref=ref if self.mode != 'forged' else 'unknown-ref',
                           quote=row['text'], reason='回应顺序偏好与查询相关。', score=.9)])
            usage = SimpleNamespace(input_tokens=100, output_tokens=50) if self.mode != 'unknown' else None
            return SimpleNamespace(text=json.dumps(result), usage=usage, provider='fixture', model='fixture-model')
    host = SearchHost(); runtime.memory_archive.register(host)
    result = runtime.companion.perform(dict(action='semantic_search', query='希望怎样组织回答？'), session['session_id'])
    assert result['method'] == 'model_semantic_current_facts' and result['matches'][0]['key'] == '表达方式'
    assert runtime.memory_archive.status()['spent_cny'] > 0
    host.mode = 'forged'
    result = json.loads(runtime.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))
    assert not result['ok']
    assert runtime.memory_archive.status()['inflight'] is None, 'Rejected content still has known charges'
    host.mode = 'unknown'
    result = json.loads(runtime.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))
    assert result['error'] == 'MEMORY_COST_UNKNOWN'
    calls = host.calls
    result = json.loads(runtime.companion.handle(dict(action='semantic_search', query='表达方式'), session['session_id']))
    assert result['error'] == 'MEMORY_COST_UNKNOWN' and calls == host.calls
    assert runtime.companion.perform(dict(action='list'), session['session_id'])['memories']
    print('PASS semantic retrieval protocol, citation rejection, charging and unknown-cost suspension')
    runtime.on_session_end(**session); session['turn_id'] = 'preference'
    runtime.pre_llm_call(user_message='以后我难过时先听我说。', **session)
    runtime.companion.perform(dict(action='preference', need='listen', evidence='以后我难过时先听我说。'), session['session_id'])
    documents = runtime.companion.perform(dict(action='documents'), session['session_id'])
    assert any(row['text'] == '以后我难过时先听我说。' for row in documents['documents']['Facts'])
    print('PASS response preference has authorized provenance in structured Facts')
    runtime.on_session_end(**session); session['turn_id'] = 'profile-field'
    runtime.pre_llm_call(user_message='请记住，我现在住在合成城市。', **session)
    result = runtime.companion.handle(dict(action='remember', key='居住城市', evidence='请记住，我现在住在合成城市。',
        section='basic', field='city', value='合成城市'), session['session_id'])
    assert json.loads(result)['ok'], result
    view = runtime.companion.perform(dict(action='profile'), session['session_id'])
    assert view['basic']['city']['value'] == '合成城市'
    assert view['basic']['city']['ref'] in runtime.companion.perform(dict(action='documents'), session['session_id'])['sources']
    print('PASS structured profile is a source-linked projection of authorized current Facts')
    def turn(text, action, **args):
        runtime.on_session_end(**session)
        session['turn_id'] += '-next'
        runtime.pre_llm_call(user_message=text, **session)
        return json.loads(runtime.companion.handle(dict(action=action, evidence=text, **args), session['session_id']))
    assert turn('更正居住城市，我现在住在另一合成城市。', 'correct', key='居住城市',
                section='basic', field='city', value='另一合成城市')['ok']
    assert runtime.companion.perform(dict(action='profile'), session['session_id'])['basic']['city']['value'] == '另一合成城市'
    assert turn('撤销居住城市更正', 'undo', key='居住城市')['ok']
    assert runtime.companion.perform(dict(action='profile'), session['session_id'])['basic']['city']['value'] == '合成城市'
    assert turn('忘掉居住城市。', 'forget', key='居住城市')['ok']
    assert not runtime.companion.perform(dict(action='profile'), session['session_id'])['basic']
    result = turn('请记住，我只是说头疼。', 'remember', key='身体情况', section='health', field='checkup', value='确诊疾病')
    assert not result['ok']
    assert '身体情况' not in runtime.companion.perform(dict(action='list'), session['session_id'])['memories']
    assert turn('以后请直接完成任务。', 'preference', need='action')['ok']
    assert runtime.companion.perform(dict(action='list'), session['session_id'])['need'] == 'action'
    assert turn('撤销@response_preference更正', 'undo', key='@response_preference')['ok']
    assert runtime.companion.perform(dict(action='list'), session['session_id'])['need'] == 'listen'
    assert turn('忘掉@response_preference。', 'forget', key='@response_preference')['ok']
    assert runtime.companion.perform(dict(action='list'), session['session_id'])['need'] == 'auto'
    print('PASS profile and response preference corrections, undo, forgetting and invented-field rejection')
