"""Real core, portable store, and fake Alma CLI. Never contacts a user's Bot or real home."""
import json, os, shutil, stat, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from alma_integration import bot, hooks, migrate
from tests.portable_check import PortableTest  # noqa: F401 - executed together in unittest
from xiaonuan_adapters import sync
from xiaonuan_adapters.__main__ import main as adapter_cli
from xiaonuan_core import archive, portable, profile, state
from xiaonuan_core.runtime import LocalSession

ORIGINAL_HOST_SOUL = hooks.host_soul
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)
ANSWERS = dict(name='小暖', role='董事长秘书', personality=['温柔', '独立'], address='老板', guidance='先说结论，再给出判断依据。')


class BotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='alma-', dir=SCRATCH); self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.adapter_home, self.legacy_home, self.profile_home = self.work / 'adapters', self.work / 'legacy-bots', self.work / 'personal'
        self.runner, self.hooks_cfg, self.host_mem_dir = self.work / 'bin/alma-hook-runner.sh', self.work / 'hooks.json', self.work / 'fake-alma-memory'
        self.host_mem_dir.mkdir(parents=True, exist_ok=True)
        self.bots, self.calls, self.lost, self.fail_propose, self.forbid_writes = {}, 0, False, False, False
        for scope in (
            patch.object(bot, 'ADAPTER_HOME', self.adapter_home), patch.object(bot, 'LEGACY_HOME', self.legacy_home),
            patch.object(bot, 'DEFAULT_PROFILE', self.profile_home), patch.object(hooks, 'CONFIG', self.hooks_cfg),
            patch.object(hooks, 'RUNNER_PATH', self.runner), patch.object(bot, 'alma', self.cli),
            patch.object(hooks, 'host_soul', self.read_soul), patch.object(hooks, 'host_memory_show', self.read_memory_show),
            patch.object(hooks, 'host_memory_note', self.read_memory_note),
            patch.dict(os.environ, ALMA_BOT_ID='b1', ALMA_THREAD_ID='t1', ALMA_MESSAGE_ID='m1', ALMA_TURN_FILE='', XIAONUAN_HOME=''),
        ):
            scope.start(); self.addCleanup(scope.stop)

    def read_soul(self, _cli, slug): return self.bots.get(slug, {}).get('soul', '(empty)')
    def read_memory_note(self, _cli, slug, day): return self.bots.get(slug, {}).get('notes', {}).get(day, '')
    def read_memory_show(self, _cli, slug):
        b = self.bots.get(slug, {})
        return {'dir': str(self.host_mem_dir), 'memoryPath': str(self.host_mem_dir / 'MEMORY.md'), 'memory': b.get('memory', ''),
                'notes': [{'date': d} for d in sorted(b.get('notes', {}))], 'people': []}

    def cli(self, action, *args, **kwargs):
        if action == 'list':
            self.assertEqual(args, ('--all', '--json')); return json.dumps({'bots': list(self.bots.values())})
        if action == 'propose':
            if self.fail_propose: raise subprocess.CalledProcessError(1, ['alma', 'bot', 'propose'], stderr='HTTP 500 server error')
            self.proposed = dict(name=args[0], slug=args[2], description=args[4], id='b1', dmThreadId='t1',
                                 enabled=True, soul=f'# {args[0]}\n{args[4]}', memory='', notes={})
            return 'waiting'
        if action == 'create':
            self.calls += 1; name, flag, slug, option, prompt = args
            self.assertEqual((flag, option), ('--slug', '--soul')); self.assertNotIn(slug, self.bots)
            self.bots[slug] = dict(slug=slug, name=name, id='b1', dmThreadId='t1', enabled=True, soul=prompt, memory='', notes={})
            if self.lost: raise subprocess.TimeoutExpired('alma', 30)
            return ''
        if action == 'show': return json.dumps(self.bots[args[0]])
        if action in ('soul', 'memory') and len(args) == 3 and args[1] == 'set':
            if self.forbid_writes: raise subprocess.CalledProcessError(1, ['alma', 'bot', action], stderr='HTTP 403 Forbidden')
            self.bots[args[0]][action] = args[2]; return 'Updated'
        if action == 'soul': return self.bots[args[0]].get('soul', '(empty)')
        if action == 'memory': return json.dumps(self.read_memory_show('alma', args[0]))
        self.fail(f'Unexpected alma bot subcommand: {action} {args}')

    def create(self):
        with patch.dict(os.environ, ALMA_THREAD_ID='', ALMA_TURN_FILE=''): return bot.run('create', 'warm', ANSWERS)

    def manual(self):
        self.bots['warm'] = dict(id='b1', slug='warm', enabled=True, dmThreadId='t1', description='原始职责', soul='原始人格', memory='原始记忆', notes={})
        return dict(id='t1', messagesTotal=1, metadata=dict(activePath=['m1'], botDm=dict(slug='warm', botId='b1')))

    def test_onboarding(self):
        self.assertEqual(bot.run('status', 'warm')['status'], 'empty')
        self.assertEqual(self.create()['status'], 'ready')
        prompt = self.bots['warm']['soul']
        for v in ('老板', '董事长秘书', '独立', ANSWERS['guidance'], 'xiaonuan_soul_context'): self.assertIn(v, prompt)
        for v in ('master', '本机使用者', 'python3 -m'): self.assertNotIn(v, prompt)
        self.assertEqual(self.create()['status'], 'ready')
        self.bots['warm']['soul'] += '\n## 研究助手\n注明来源。'
        self.assertEqual(bot.run('status', 'warm')['status'], 'ready')
        self.bots['warm']['soul'] = 'edited' + self.bots['warm']['soul']
        with self.assertRaises(RuntimeError): self.create()
        self.assertEqual(self.calls, 1)

    def test_conflict_and_bad_input(self):
        for args in ({}, dict(ANSWERS, master='private'), dict(ANSWERS, personality=[]), dict(ANSWERS, name='--slug')):
            with self.assertRaises((KeyError, ValueError)): bot.run('create', 'warm', args)
        with self.assertRaises(ValueError): bot.run('create', '../warm', ANSWERS)
        self.bots['warm'] = dict(slug='warm', id='other')
        with self.assertRaises(RuntimeError): self.create()
        self.assertFalse(bot.state_file().exists()); self.assertEqual(self.calls, 0)

    def test_propose_failure_recoverable_and_reset_proposal(self):
        self.fail_propose = True
        with self.assertRaises(subprocess.CalledProcessError): bot.run('propose', 'warm', ANSWERS)
        self.assertFalse(bot.state_file().exists()); self.assertEqual(bot.run('status', 'warm')['status'], 'empty')
        self.fail_propose = False
        self.assertEqual(bot.run('propose', 'warm', ANSWERS)['status'], 'awaiting_approval')
        self.assertEqual(bot.run('status', 'warm')['status'], 'approval_unconfirmed')
        self.assertEqual(bot.run('reset-proposal', 'warm')['status'], 'proposal_reset')
        self.assertFalse(bot.state_file().exists()); self.assertTrue((self.profile_home / profile.FILE).exists())
        # Unbound / already-detached sync.detach is idempotent and does not fail on pull.
        self.assertEqual(sync.detach(self.profile_home, 'alma-bot')['status'], 'already_detached')
        self.assertEqual(bot.run('propose', 'warm', ANSWERS)['status'], 'awaiting_approval')
        self.assertEqual(sync.detach(self.profile_home, 'alma-bot')['status'], 'detached')
        self.assertEqual(bot.run('propose', 'warm', ANSWERS)['status'], 'awaiting_approval')
        self.bots['warm'] = dict(self.proposed)
        with patch('shutil.which', return_value='/usr/bin/example'): self.assertEqual(bot.run('connect', 'warm')['status'], 'ready')
        with self.assertRaises(RuntimeError): bot.run('reset-proposal', 'warm')

    def test_unknown_result(self):
        self.lost = True
        with self.assertRaises(subprocess.TimeoutExpired): self.create()
        with patch.dict(self.bots, clear=True), self.assertRaises(RuntimeError): self.create()
        self.assertEqual(bot.run('status', 'warm')['status'], 'ready'); self.assertEqual(self.calls, 1)

    def test_full_lifecycle_pull_detach_discard_host_and_push_to_second_host(self):
        original_hooks = {'hooks': {hooks.EVENT: [{'id': 'other', 'hooks': []}]}, 'version': 1}
        hooks.CONFIG.write_text(json.dumps(original_hooks), encoding='utf-8')
        self.assertEqual(bot.run('propose', 'warm', ANSWERS)['status'], 'awaiting_approval')
        self.bots['warm'] = dict(self.proposed)
        with patch('shutil.which', return_value='/usr/bin/example'):
            conn = bot.run('connect', 'warm'); self.assertTrue(conn['hook_registered'] and conn['profile_active'])

        rec = profile.load(self.profile_home)
        with state.locked(self.profile_home, rec['owner'], existing=True) as spath:
            st = state.read(spath)
            st['companion'] = {'memories': {'战略': {'text': '先做好中间层', 'kind': 'experience', 'updated_at': 10}},
                               'need': 'auto', 'followups': {}, 'last_contact': None, 'archive': archive.empty()}
            archive.changed(st['companion'], 'remember', '战略', 10); state.write(spath, st)
            expected_archive = st['companion']['archive']

        # Before user edits SOUL.md in Alma, unedited XiaoNuan-<hex> proposal stub must NOT pollute portable/SOUL.md.
        info0 = dict(id='t1', messagesTotal=1, metadata=dict(activePath=['m0'], botDm=dict(slug='warm', botId='b1')))
        row0 = dict(id='m0', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='你好')]))
        with patch.object(hooks, 'query', side_effect=[info0, dict(total=1, messages=[row0])]):
            r0 = hooks.transform(dict(hook=hooks.EVENT, input=dict(threadId='t1', systemPrompt='stub')), 'warm', 't1', 'alma', 'node')
        self.assertIn('董事长秘书', r0['updatedInput']['systemPrompt'])
        self.assertIsNone(portable.read_bundle(self.profile_home)['soul'])

        self.bots['warm'].update(name='小暖·首席秘书', description='私人首席秘书兼唯一任务协调人',
                                 soul='# 外显灵魂\n我是小暖，称呼用户为董事长。', memory='# 永久记忆\n结论先行，简报叫北斗简报。',
                                 notes={'2026-12-30': '昨天对齐了架构', '2026-12-31': '今天上线生产中间层'})
        (self.host_mem_dir / 'MEMORY.md').write_text(self.bots['warm']['memory'], encoding='utf-8')
        info = dict(id='t1', messagesTotal=2, metadata=dict(activePath=['m0', 'm1'], botDm=dict(slug='warm', botId='b1')))
        row1 = dict(id='m1', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='我今天好难过，心里非常伤心')]))
        event = dict(hook=hooks.EVENT, input=dict(threadId='t1', systemPrompt=self.bots['warm']['soul']))
        with patch.object(hooks, 'query', side_effect=[info, dict(total=2, messages=[row1]), info, dict(total=2, messages=[row1])]):
            res1 = hooks.transform(event, 'warm', 't1', 'alma', 'node')
            self.assertEqual(hooks.transform(event, 'warm', 't1', 'alma', 'node'), res1)
        prompt = res1['updatedInput']['systemPrompt']
        self.assertIn('supportive', prompt); self.assertIn('保留原有身份、职责、称呼、记忆和表达边界', prompt)
        self.assertNotIn('effective_personality_parameters', prompt)
        self.assertNotIn('我今天好难过', bot.state_file().read_text(encoding='utf-8'))
        self.assertEqual(bot.read_core_turns(self.profile_home)[0], 2)

        # Even if host_soul times out on next turn, previously pulled custom SOUL keeps host_managed=True.
        info2 = dict(id='t1', messagesTotal=3, metadata=dict(activePath=['m0', 'm1', 'm2'], botDm=dict(slug='warm', botId='b1')))
        row2 = dict(id='m2', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='帮我看看今天进度')]))
        with patch.object(hooks, 'query', side_effect=[info2, dict(total=3, messages=[row2])]), \
             patch.object(hooks, 'host_soul', side_effect=subprocess.TimeoutExpired('alma', 1.5)):
            res2 = hooks.transform(event, 'warm', 't1', 'alma', 'node')
        self.assertIn('direct', res2['updatedInput']['systemPrompt'])
        self.assertNotIn('董事长秘书', res2['updatedInput']['systemPrompt'])
        self.assertEqual(bot.read_core_turns(self.profile_home)[0], 3)

        with self.assertRaises(SystemExit): adapter_cli(['switch', str(self.profile_home), 'codex'])
        detached = sync.detach(self.profile_home, 'alma-bot')
        self.assertTrue(detached['status'] == 'detached' and detached['core_profile_preserved'] and not bot.state_file().exists())
        self.assertEqual(json.loads(hooks.CONFIG.read_text(encoding='utf-8')), original_hooks)

        self.bots.clear(); shutil.rmtree(self.host_mem_dir); self.host_mem_dir.mkdir()
        bundle = portable.read_bundle(self.profile_home)
        self.assertIn('董事长', bundle['soul']); self.assertIn('北斗简报', bundle['memory'])
        self.assertEqual(bundle['day_memory'], {'2026-12-30': '昨天对齐了架构', '2026-12-31': '今天上线生产中间层'})
        with state.locked(self.profile_home, rec['owner'], existing=True) as spath:
            self.assertEqual(state.read(spath)['companion']['archive'], expected_archive)

        adapter_cli(['switch', str(self.profile_home), 'codex'])
        with LocalSession(self.profile_home, 'codex') as sess:
            plan = sess.prepare('继续昨天的事')
            self.assertTrue('董事长' in plan['system_prompt'] and '北斗简报' in plan['system_prompt'])
            sess.cancel()

        adapter_cli(['switch', str(self.profile_home), 'alma-bot'])
        self.bots['warm-new'] = dict(id='b9', slug='warm-new', enabled=True, dmThreadId='t9', description='新号', soul='(empty)', memory='', notes={})
        info_new = dict(id='t9', messagesTotal=0, metadata=dict(activePath=[], botDm=dict(slug='warm-new', botId='b9')))
        with patch.dict(os.environ, ALMA_BOT_ID='b9', ALMA_THREAD_ID='t9'), patch.object(hooks, 'query', return_value=info_new), patch('shutil.which', return_value='/usr/bin/example'):
            self.assertEqual(bot.run('attach')['turns'], 3)

        (self.profile_home / 'portable/SOUL.md').write_text('# 核心优化版\n称呼董事长，更加简洁。', encoding='utf-8')
        with self.assertRaises(PermissionError): sync.push(self.profile_home, 'alma-bot', confirm=False)
        pushed = sync.push(self.profile_home, 'alma-bot', confirm=True)
        self.assertTrue(pushed['soul']['pushed'] and pushed['memory']['pushed'] and not pushed['day_memory']['pushed'])
        self.assertEqual((pushed['day_memory']['reason'], pushed['day_memory']['retained_in_core']), ('unsupported_by_host', 2))
        self.assertIn('核心优化版', self.bots['warm-new']['soul']); self.assertIn('北斗简报', self.bots['warm-new']['memory'])

        self.forbid_writes = True
        with self.assertRaisesRegex(RuntimeError, 'host_write_forbidden_in_chat_run_in_local_terminal'):
            sync.push(self.profile_home, 'alma-bot', confirm=True)

    def test_attach_preserves_host_and_pulls_into_core(self):
        info, before = self.manual(), self.bots['warm'].copy()
        row = dict(id='m1', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='我今天好难过，心里非常伤心')]))
        event = dict(hook=hooks.EVENT, input=dict(threadId='t1', systemPrompt='原始人格'))
        with patch.object(hooks, 'query', return_value=info), patch('shutil.which', return_value='/bin/example'):
            self.assertTrue(bot.run('attach')['hook_registered'])
            with patch.object(hooks, 'query', side_effect=[info, dict(total=1, messages=[row])]):
                prompt = hooks.transform(event, 'warm', 't1', 'alma', 'node')['updatedInput']['systemPrompt']
            self.assertTrue(prompt.startswith('原始人格') and 'supportive' in prompt and '未命名伙伴' not in prompt)
            self.assertEqual(bot.run('attach', 'warm')['turns'], 1)
            self.assertEqual(bot.run('disconnect')['status'], 'disconnected')
            self.assertFalse(bot.run('status')['hook_registered'])
            self.assertTrue(bot.run('connect')['hook_registered'])
        self.assertEqual(self.bots['warm'], before)
        bundle = portable.read_bundle(self.profile_home)
        self.assertEqual((bundle['soul'], bundle['memory']), ('原始人格', '原始记忆'))
        self.assertNotIn('伤心', bot.state_file().read_text(encoding='utf-8'))

    def test_attach_denies_wrong_identity(self):
        info = self.manual()
        with patch.object(hooks, 'query', return_value=info):
            for k in ('ALMA_THREAD_ID', 'ALMA_BOT_ID'):
                with patch.dict(os.environ, {k: 'other'}), self.assertRaises(RuntimeError): bot.run('attach')
            with self.assertRaises(RuntimeError): bot.run('attach', 'other')
            for chg in (dict(enabled=False), dict(isDefault=True), dict(dmThreadId='room'), dict(id='other')):
                with patch.dict(self.bots['warm'], chg), self.assertRaises(RuntimeError): bot.run('attach')
            for chg in (dict(parentThreadId='room'), dict(metadata={})):
                with patch.dict(info, chg), self.assertRaises(RuntimeError): bot.run('attach')
        self.assertFalse(bot.state_file().exists() or hooks.CONFIG.exists())

    def test_inactive_adapter_unrelated_hook_and_health_observability(self):
        info = self.manual()
        with patch.object(hooks, 'query', return_value=info), patch('shutil.which', return_value='/bin/example'): bot.run('attach')
        with patch.object(hooks, 'query') as q:
            self.assertEqual(hooks.transform(dict(hook=hooks.EVENT, input=dict(threadId='other', systemPrompt='p')), 'warm', 't1', 'alma', 'node'), {})
            q.assert_not_called()
        profile.configure(self.profile_home, 'switch', 'codex')
        event = dict(hook=hooks.EVENT, input=dict(threadId='t1', systemPrompt='原始人格'))
        with patch.object(hooks, 'query') as q:
            self.assertEqual(hooks.transform(event, 'warm', 't1', 'alma', 'node'), {}); q.assert_not_called()
        self.assertEqual(bot.read_core_turns(self.profile_home)[0], 0)
        profile.configure(self.profile_home, 'switch', 'alma-bot')

        row = dict(id='m1', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='非常私密的对话原文XYZ')]))
        with patch.object(hooks, 'query', side_effect=[info, dict(total=1, messages=[row])]), \
             patch.object(hooks, 'host_soul', side_effect=subprocess.TimeoutExpired('alma', 1.5)):
            self.assertIn('updatedInput', hooks.transform(event, 'warm', 't1', 'alma', 'node'))
        self.assertEqual(sync.status(self.profile_home, 'alma-bot')['hook_health']['last_error'], 'pull_subprocess_timeout')
        self.assertNotIn('非常私密的对话原文XYZ', bot.state_file().read_text(encoding='utf-8'))

        completed = subprocess.CompletedProcess(['alma', 'bot', 'soul', 'warm'], 0, stdout='  # Custom  \n')
        with patch.object(subprocess, 'run', return_value=completed) as sp:
            self.assertEqual(ORIGINAL_HOST_SOUL('/stable/alma', 'warm'), '# Custom')
            self.assertEqual(sp.call_args[0][0], ['/stable/alma', 'bot', 'soul', 'warm'])

    def test_stable_runner_script_without_hardcoded_nvm_in_hooks_json(self):
        scratch = Path.home() / '.config/alma/scratch/cli-1/alma'
        with patch('shutil.which', side_effect=['/Users/demo/.nvm/versions/node/v22.9.0/bin/node', str(scratch), '/stable/alma']):
            hooks.install('warm', 't1')
        command = hooks.read_config()[2][0]['hooks'][0]['command']
        self.assertTrue('alma-hook-runner.sh' in command and '.nvm' not in command and 'scratch' not in command and self.runner.is_file())
        if os.name != 'nt': self.assertEqual(stat.S_IMODE(self.runner.stat().st_mode), 0o700)
        script = self.runner.read_text(encoding='utf-8')
        self.assertTrue('FALLBACK_ALMA=/stable/alma' in script and 'cli-1/alma' not in script and 'versions/node' in script)

    def test_legacy_migration_both_modes_and_corruption_guard(self):
        self.legacy_home.mkdir(parents=True, exist_ok=True)
        traits = dict(profile.checked_json(ROOT / 'config/persona.example.json')['ai']['traits'], agreeableness=0.91)
        state.write(self.legacy_home / 'warm.json', {
            'version': 2, 'mode': 'attached', 'binding': ['b1', 't1'], 'traits': traits, 'timestamp': time.time() - 60,
            'pad_vector': {'pleasure': 0.72, 'arousal': 0.31, 'dominance': 0.65},
            'completed_turns': [bot.digest('m1'), bot.digest('m2')], 'turn_count': 2,
        })
        self.manual()
        with self.assertRaisesRegex(RuntimeError, 'legacy_state_requires_migration'): bot.run('status', 'warm')
        with patch('shutil.which', return_value='/usr/bin/example'):
            res = migrate.migrate(self.profile_home, slug='warm', pull_now=True)
        self.assertTrue(res['migrated'] and res['turns_preserved'] == 2 and Path(res['backup_file']).is_file())
        self.assertFalse((self.legacy_home / 'warm.json').exists())
        self.assertEqual((bot.read_core_turns(self.profile_home)[0], profile.load(self.profile_home)['ai']['traits']['agreeableness']), (2, 0.91))
        bundle = portable.read_bundle(self.profile_home)
        self.assertEqual((bundle['soul'], bundle['memory']), ('原始人格', '原始记忆'))
        # Post-migration detach must not deadlock back into legacy_state_requires_migration.
        sync.detach(self.profile_home, 'alma-bot')
        self.bots.clear()
        self.assertEqual(bot.run('status', 'warm')['status'], 'empty')

        bad_home = self.work / 'bad-profile'
        (self.legacy_home / 'broken.json').write_text('{corrupt', encoding='utf-8')
        with self.assertRaises(ValueError): migrate.migrate(bad_home, slug='broken')
        self.assertFalse(bad_home.exists())

    def test_private_turns(self):
        self.create()
        text = {'text': '我今天好难过，心里非常伤心'}
        first = bot.run('turn', 'warm', text)
        self.assertEqual(first['xiaonuan_soul_context']['tone'], 'supportive')
        self.assertNotIn('effective_personality_parameters', first['xiaonuan_soul_context'])
        self.assertEqual((first, bot.run('status', 'warm')['turns']), (bot.run('turn', 'warm', text), 1))
        for k in ('ALMA_THREAD_ID', 'ALMA_BOT_ID', 'ALMA_MESSAGE_ID'):
            with patch.dict(os.environ, {k: ''}), self.assertRaises(RuntimeError): bot.run('turn', 'warm', text)
        with self.assertRaises(ValueError): bot.run('turn', 'warm', dict(text, owner='other'))
        os.environ['ALMA_MESSAGE_ID'] = 'm2'
        second = bot.run('turn', 'warm', text)
        self.assertNotEqual(first['xiaonuan_soul_context']['agent_pad'], second['xiaonuan_soul_context']['agent_pad'])
        self.assertEqual(bot.run('status', 'warm')['turns'], 2)
        self.assertNotIn(text['text'], bot.state_file().read_text(encoding='utf-8'))
        bot.state_file().write_text('{}', encoding='utf-8')
        with self.assertRaises(ValueError): bot.run('turn', 'warm', text)
        self.assertEqual(bot.state_file().read_bytes(), b'{}')


if __name__ == '__main__':
    unittest.main()
