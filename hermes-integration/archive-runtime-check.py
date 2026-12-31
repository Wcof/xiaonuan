"""Result-level archive scheduling, persistence, unresolved-call safety and race checks."""
import copy
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)


class Host:
    def __init__(self): self.llm, self.calls, self.invalid, self.callback, self.tasks = self, [], False, None, {}
    def register_auxiliary_task(self, key, **kw): self.tasks[key] = kw
    def complete(self, messages, **kw):
        purpose, raw = messages[-1]['content'].split('\n', 1)
        data = json.loads(raw); self.calls.append(purpose)
        if self.callback: cb, self.callback = self.callback, None; cb()
        if purpose == 'verify': val = dict(approved=True, issues=[])
        else:
            secs = {k: [] for k in ('Dialogue', 'Events', 'Facts', 'Open Loops', 'Progress', 'Trends', 'Milestones', 'Unknowns')}
            for ref, row in data['sources'].items():
                cl = dict(text=row['text'], refs=[ref], quotes=[dict(ref=ref, quote=row['text'])], status='reported')
                if not row.get('context_only'): secs['Events'].append(cl)
                if row.get('current'): secs['Facts'].append(copy.deepcopy(cl))
            if self.invalid: secs['Events'][0]['refs'] = ['forged-reference']
            val = dict(sections=secs)
        return SimpleNamespace(text=json.dumps(val, ensure_ascii=False))


class RuntimeChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='archive-runtime-', dir=SCRATCH); self.addCleanup(self.temp.cleanup)
        spec = importlib.util.spec_from_file_location('archive_runtime_checks', Path(__file__).with_name('__init__.py'))
        self.r = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.r)
        self.r.ROOT, self.r.STATE, self.r.NODE = ROOT, Path(self.temp.name), shutil.which('node')
        self.session = dict(session_id='archive-runtime', turn_id='zero', platform='cli')
        self.now = datetime(2027, 1, 3, 12, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
        self.r.memory_archive.clock = lambda: self.now
        self.host = Host(); self.r.memory_archive.register(self.host)
        (self.r.STATE / 'memory.json').write_text(json.dumps(dict(self.r._archive_runner.DEFAULTS, enabled=True, max_jobs=32, min_call_interval_seconds=0, expires_at=4000000000)))
        self.owner = self.r._identity(self.session)

    def turn(self, text, action, stamp=None, **args):
        with patch('time.time', return_value=self.now if stamp is None else stamp):
            self.r.on_session_end(**self.session); self.session['turn_id'] += '-next'
            self.r.pre_llm_call(user_message=text, **self.session)
            return self.r.companion.perform(dict(action=action, evidence=text, **args), self.session['session_id'])

    def seed(self):
        st = datetime(2026, 12, 31, 10, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
        self.turn('请记住，合成任务初稿已完成，复核尚未完成。', 'remember', stamp=st, key='合成任务', kind='unfinished')
        self.turn('更正合成任务，初稿和复核全部完成，最终结果未知。', 'correct', stamp=st + 86400, key='合成任务')

    def read(self):
        with self.r._locked(self.owner) as path: return self.r._companion.profile(self.r._read(path))

    def test_four_levels_persist_real_results_and_use_lower_layer_lineage(self):
        self.seed()
        for _ in range(5): self.r.memory_archive.run_once(self.owner)
        p = self.read(); a = p['archive']
        self.assertEqual({it['level'] for it in a['periods'].values()}, {'day', 'week', 'month', 'year'})
        for k in ('week:2026-W53', 'year:2026', 'year:2027'): self.assertIn(k, a['periods'])
        for it in a['periods'].values():
            self.assertTrue(it['sections']['Events'] and it['digest']); self.assertEqual(it['method'], 'semantic_evidence_reviewed'); self.assertEqual(it['revision'], a['revision'])
            if it['level'] != 'day': self.assertTrue(it['children'])
        yr = self.r._companion.archive.summary(p, 'year', '2026', 'Asia/Shanghai')
        self.assertEqual(yr['status'], 'ready'); self.assertIn('source-', yr['markdown']); self.assertEqual(self.r.memory_archive.run_once(self.owner)['jobs'], [])
        before = len(self.host.calls)
        it = copy.deepcopy(a['periods']['year:2026']); it['sections']['Events'][0]['text'] = '伪造内容'; a['periods']['year:2026'] = it
        with self.assertRaises(ValueError): self.r._companion.archive.validate(a)
        self.assertEqual(len(self.host.calls), before)

    def test_targeted_request_resolves_dependencies_and_returns_target(self):
        self.seed(); batch = self.r.memory_archive.request(self.owner, 'year', '2026')
        self.assertTrue(any(it.get('level') == 'year' and it['status'] == 'generated' for it in batch['jobs']))
        self.assertEqual(self.r._companion.archive.summary(self.read(), 'year', '2026', 'Asia/Shanghai')['status'], 'ready')

    def test_year_refreshes_lower_digests_after_an_open_day_closes(self):
        self.turn('请记住，我喜欢合成蓝色。', 'remember', key='颜色')
        self.r.memory_archive.request(self.owner, 'year', '2027'); self.now += 86400
        batch = self.r.memory_archive.request(self.owner, 'year', '2027'); periods = self.read()['archive']['periods']
        self.assertTrue(periods['day:2027-01-03']['closed']); self.assertEqual(batch['jobs'][-1]['status'], 'generated')
        for p in periods.values():
            for c in p['children']: self.assertEqual(c['digest'], periods[f"{c['level']}:{c['period']}"]['digest'])

    def test_upper_layer_retains_current_fact_when_child_only_describes_version_change(self):
        st = datetime(2026, 12, 1, 10, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()
        self.turn('请记住，合成资料尚未提交。', 'remember', stamp=st, key='资料'); self.turn('更正合成资料，已经提交。', 'correct', stamp=st + 3600, key='资料')
        def complete(messages, **kw):
            purpose, raw = messages[-1]['content'].split('\n', 1); data = json.loads(raw)
            val = dict(approved=True, issues=[])
            if purpose == 'summary':
                secs = {n: [] for n in self.r._archive_runner.module('semantic').SECTIONS}
                secs['Progress'] = [dict(text='资料从未提交更正为已提交。', refs=list(data['sources']), quotes=[dict(ref=r, quote=row['text']) for r, row in data['sources'].items()], status='reported')]
                val = dict(sections=secs)
            return SimpleNamespace(text=json.dumps(val), provider='fixture', model='fixture', usage=SimpleNamespace(input_tokens=100, output_tokens=50))
        self.host.complete = complete; self.r.memory_archive.request(self.owner, 'day', '2026-12-01')
        a = self.r._companion.archive; snap = a.material(self.read(), 'week', '2026-W49', 'Asia/Shanghai', self.now)
        sources, cur, exp = a.model_material(snap)
        self.assertTrue(cur); self.assertEqual({l for r in cur for l in exp[r]['refs']}, set(snap['current_refs'])); self.assertEqual({r['key'] for r in sources.values()}, {'资料'})

    def test_topic_change_cannot_extract_authorization_from_negation_or_quotation(self):
        self.seed(); before = self.read()
        for txt in ['不要归档合成任务。', '“请归档合成任务”只是举例。', '是否应该归档合成任务？']:
            with self.subTest(text=txt), self.assertRaises(self.r._companion.RequestError): self.turn(txt, 'topic_update', key='合成任务', operation='archive')
            self.assertEqual(self.read(), before)

    def test_model_receives_calendar_window_and_native_memory_task(self):
        self.seed(); self.assertEqual(set(self.host.tasks), {'xiaonuan_memory'}); self.assertNotIn('defaults', self.host.tasks['xiaonuan_memory'])
        orig, observed = self.host.complete, []
        def inspect(messages, **kw):
            purpose, raw = messages[-1]['content'].split('\n', 1); data = json.loads(raw); observed.append(purpose)
            self.assertEqual(kw.get('task'), 'xiaonuan_memory'); ctx = data['context']
            self.assertEqual((ctx['period'], ctx['timezone'], ctx['start'], ctx['end'], ctx['closed']), ('2026-12-31', 'Asia/Shanghai', '2026-12-31T00:00:00+08:00', '2027-01-01T00:00:00+08:00', True))
            self.assertEqual({r['at'] for r in data['sources'].values()}, {'2026-12-31T10:00:00+08:00', '2027-01-01T10:00:00+08:00'})
            return orig(messages, **kw)
        self.host.complete = inspect; self.r.memory_archive.request(self.owner, 'day', '2026-12-31'); self.assertEqual(observed, ['summary', 'verify'])

    def test_missing_host_task_support_fails_before_any_metered_call(self):
        self.seed(); self.host.register_auxiliary_task = None; self.r.memory_archive.register(self.host)
        with self.assertRaisesRegex(ValueError, '^memory_host_task_unavailable$'): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        self.assertEqual(self.host.calls, []); self.assertIsNone(self.r.memory_archive.status()['inflight'])

    def test_period_persists_when_unrelated_current_facts_are_outside_its_sources(self):
        self.seed(); self.turn('请记住，我喜欢合成绿色。', 'remember', key='颜色', kind='preference')
        self.assertEqual(self.r.memory_archive.request(self.owner, 'day', '2026-12-31')['jobs'][0]['status'], 'generated')
        res = self.r._companion.archive.summary(self.read(), 'day', '2026-12-31', 'Asia/Shanghai')
        self.assertEqual(res['status'], 'ready'); self.assertNotIn('合成绿色', res['markdown'])

    def test_known_bad_output_is_bounded_and_explicitly_resettable(self):
        self.seed(); self.host.invalid = True
        for _ in range(3):
            with self.assertRaises(ValueError): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        cnt = len(self.host.calls)
        self.assertEqual(self.r.memory_archive.request(self.owner, 'day', '2026-12-31')['jobs'][0]['status'], 'failed_retry_required')
        self.assertEqual(len(self.host.calls), cnt); self.assertIsNone(self.r.memory_archive.status()['inflight']); self.assertFalse(self.read()['archive']['periods'])

    def test_forgetting_during_generation_discards_stale_result(self):
        self.seed(); self.host.callback = lambda: self.turn('忘掉合成任务。', 'forget', key='合成任务')
        self.assertEqual(self.r.memory_archive.request(self.owner, 'day', '2026-12-31')['jobs'][0]['status'], 'discarded_stale_revision')
        self.assertEqual(self.host.calls, ['summary']); self.assertFalse(self.read()['archive']['records']); self.assertFalse(self.read()['archive']['periods'])
        with self.r._locked(self.owner) as path: self.assertNotIn('初稿', path.read_text())

    def test_runner_lock_prevents_duplicate_calls(self):
        self.seed()
        with self.r._portable.acquire_lock(self.r.STATE / 'memory-runner.lock'):
            self.assertEqual(self.r.memory_archive.request(self.owner, 'year', '2026')['status'], 'busy')
        self.assertEqual(self.host.calls, [])

    def test_model_requests_are_spaced_across_review_and_runner_restart(self):
        self.seed(); runner, path = self.r.memory_archive, self.r.STATE / 'memory.json'
        cfg = json.loads(path.read_text()); cfg.pop('min_call_interval_seconds', None); path.write_text(json.dumps(cfg))
        calls, orig = [], self.host.complete
        self.host.complete = lambda *a, **kw: (calls.append(self.now), orig(*a, **kw))[1]
        for period in ['2026-12-31', '2027-01-01']:
            runner = self.r._archive_runner.ArchiveRunner(vars(self.r)); runner.register(self.host); runner.clock = lambda: self.now
            def adv(d): self.assertIsNone(runner.status()['inflight']); self.now += d
            with patch.object(runner._stop, 'wait', side_effect=adv): runner.request(self.owner, 'day', period)
        self.assertEqual(len(calls), 4); self.assertTrue(all(b - a >= 65 for a, b in zip(calls, calls[1:])))

    def test_429_with_unresolved_call_preserves_reason_without_consuming_content_retries(self):
        self.seed()
        class RateLimitError(Exception): status_code = 429
        self.host.callback = lambda: (_ for _ in ()).throw(RateLimitError('private upstream diagnostic'))
        with self.assertRaises((RateLimitError, ValueError)): self.r.memory_archive.run_once(self.owner)
        before = self.r.memory_archive.status(); self.assertIsNotNone(before['inflight'])
        with self.assertRaisesRegex(ValueError, '^memory_result_unknown$'): self.r.memory_archive.run_once(self.owner)
        after = self.r.memory_archive.status()
        self.assertEqual((after['last_error'], after['inflight'], self.host.calls), ('memory_upstream_rate_limit', before['inflight'], ['summary']))
        self.assertFalse(self.read()['archive']['failures'])

    def test_forgetting_while_waiting_withholds_review_and_releases_reservation(self):
        self.seed(); runner, path = self.r.memory_archive, self.r.STATE / 'memory.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), min_call_interval_seconds=65)))
        def forget(d): self.now += d; self.turn('忘掉合成任务。', 'forget', key='合成任务')
        with patch.object(runner._stop, 'wait', side_effect=forget): res = runner.request(self.owner, 'day', '2026-12-31')
        self.assertEqual((self.host.calls, res['jobs'][0]['status']), (['summary'], 'discarded_stale_revision'))
        self.assertIsNone(runner.status()['inflight']); self.assertFalse(self.read()['archive']['periods'])

    def test_legacy_config_and_ledger_carry_over_unresolved_call_without_billing(self):
        self.seed()
        (self.r.STATE / 'memory.json').write_text(json.dumps(dict(self.r._archive_runner.DEFAULTS, enabled=True, expires_at=4000000000, provider='legacy-provider', model='legacy-model', max_tokens=2000, daily_budget_cny=10., usd_cny=7., input_cny_per_million=1., output_cny_per_million=2.)))
        (self.r.STATE / 'memory-ledger.json').write_text(json.dumps(dict(version=1, day='2026-12-31', spent_cny=.4, jobs=3, last_success=100, last_error='memory_cost_unknown', inflight=dict(id='a' * 32, at=120, reserve_cny=.2))))
        st = self.r.memory_archive.status()
        self.assertNotIn('spent_cny', st); self.assertNotIn('daily_budget_cny', st)
        self.assertEqual((st['inflight'], st['last_error']), (dict(id='a' * 32, at=120), 'memory_result_unknown'))
        with self.assertRaisesRegex(ValueError, '^memory_result_unknown$'): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        self.assertEqual(self.host.calls, []); self.assertFalse(self.read()['archive']['periods'])

    def test_disabled_and_expired_requests_do_not_call_models_or_change_facts(self):
        self.seed(); before, cp_path = self.read(), self.r.STATE / 'memory.json'
        orig = json.loads(cp_path.read_text())
        for chg, code in [({'enabled': False}, 'memory_summaries_disabled'), ({'expires_at': self.now - 1}, 'memory_grant_expired'), ({'expires_at': None}, 'memory_expiry_required')]:
            cp_path.write_text(json.dumps(dict(orig, **chg)))
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, '^' + code + '$'): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
            self.assertEqual((self.host.calls, self.read()), ([], before))

    def test_timeout_keeps_reservation_and_second_request_never_replays_the_call(self):
        self.seed(); self.host.callback = lambda: (_ for _ in ()).throw(TimeoutError('fixture-upstream-unknown'))
        with self.assertRaises(TimeoutError): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        self.assertIsNotNone(self.r.memory_archive.status()['inflight'])
        with self.assertRaisesRegex(ValueError, '^memory_result_unknown$'): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        self.assertEqual(self.host.calls, ['summary']); self.assertFalse(self.read()['archive']['periods'])

    def test_unload_during_model_call_prevents_review_and_persistence(self):
        self.seed(); before = self.read(); self.host.callback = self.r.memory_archive.close
        with self.assertRaisesRegex(ValueError, '^memory_summaries_disabled$'): self.r.memory_archive.request(self.owner, 'day', '2026-12-31')
        self.assertEqual(self.host.calls, ['summary']); self.assertIsNone(self.r.memory_archive.status()['inflight']); self.assertEqual(self.read(), before)

    def test_topic_reason_is_a_source_and_review_survives_reopen(self):
        self.seed(); self.turn('请归档合成任务，原因是当前阶段结束。', 'topic_update', key='合成任务', operation='archive')
        self.assertEqual(self.r.memory_archive.summarize(self.owner, 'topic', '合成任务')['status'], 'generated')
        t = self.r._companion.archive.topic(self.read(), '合成任务', self.now)
        self.assertIn('review', t); self.assertTrue(any('阶段结束' in s['text'] for s in t['review']['evidence'].values()))
        self.turn('请重新开启合成任务。', 'topic_update', key='合成任务', operation='reopen')
        ep = self.r._companion.archive.topic(self.read(), '合成任务', self.now)['episodes'][0]
        self.assertEqual(ep['review_status'], 'ready'); self.assertTrue(ep['review']['sections']['Events'])
        self.turn('更正合成任务，进入新阶段。', 'correct', key='合成任务')
        ep = self.r._companion.archive.topic(self.read(), '合成任务', self.now)['episodes'][0]
        self.assertNotIn('review', ep); self.assertEqual(ep['review_status'], 'invalidated')

    def test_calendar_clipping_and_deterministic_chinese_rendering(self):
        self.seed(); self.r.memory_archive.request(self.owner, 'month', '2026-12')
        it = self.read()['archive']['periods']['month:2026-12']
        for cl in it['sections']['Events']:
            for r in cl['refs']: self.assertLess(it['evidence'][r]['at'], datetime(2027, 1, 1, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp())
        self.assertEqual(self.r._companion.archive.format_text('完成12页,等待GPT复核。`x=1`'), '完成 12 页，等待 GPT 复核。`x=1`')


if __name__ == '__main__': unittest.main()
