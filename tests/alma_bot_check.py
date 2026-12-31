"""Real core and filesystem, fake Alma CLI. Never contacts a user's Bot."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from alma_integration import bot, hooks

SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)
ANSWERS = dict(name='小暖', role='董事长秘书', personality=['温柔', '独立'], address='老板',
               guidance='先说结论，再给出判断依据。')


class BotTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / 'warm.json'
        self.bots = {}
        self.calls = 0
        self.lost = False
        for scope in (patch.object(bot, 'HOME', self.home), patch.object(hooks, 'CONFIG', self.home / 'hooks.json'), patch.object(bot, 'alma', self.cli),
                      patch.dict(os.environ, ALMA_BOT_ID='b1', ALMA_THREAD_ID='t1',
                                 ALMA_MESSAGE_ID='m1', ALMA_TURN_FILE='')):
            scope.start()
            self.addCleanup(scope.stop)

    def cli(self, action, *args):
        if action == 'list':
            self.assertEqual(args, ('--all', '--json'))
            return json.dumps({'bots': list(self.bots.values())})
        if action == 'propose':
            self.proposed = dict(name=args[0], slug=args[2], description=args[4], id='b1', dmThreadId='t1', enabled=True)
            return 'waiting'
        if action == 'create':
            self.calls += 1
            name, flag, slug, option, prompt = args
            self.assertEqual((flag, option), ('--slug', '--soul'))
            self.assertNotIn(slug, self.bots)
            self.bots[slug] = dict(slug=slug, name=name, id='b1', dmThreadId='t1', enabled=True, soul=prompt)
            if self.lost:
                raise subprocess.TimeoutExpired('alma', 30)
            return ''
        if action == 'show':
            return json.dumps(self.bots[args[0]])
        if action == 'soul':
            return self.bots[args[0]]['soul']
        self.fail(action)

    def create(self):
        with patch.dict(os.environ, ALMA_THREAD_ID='', ALMA_TURN_FILE=''):
            return bot.run('create', 'warm', ANSWERS)

    def test_onboarding(self):
        self.assertEqual(bot.run('status', 'warm')['status'], 'empty')
        self.assertEqual(self.create()['status'], 'ready')
        prompt = self.bots['warm']['soul']
        for value in ('老板', '董事长秘书', '独立', ANSWERS['guidance'], 'xiaonuan_soul_context'):
            self.assertIn(value, prompt)
        for value in ('master', '本机使用者', 'python3 -m'):
            self.assertNotIn(value, prompt)
        self.assertEqual(self.create()['status'], 'ready')
        self.bots['warm']['soul'] += '\n## 研究助手\n注明来源。'
        self.assertEqual(bot.run('status', 'warm')['status'], 'ready')
        self.bots['warm']['soul'] = 'edited' + self.bots['warm']['soul']
        with self.assertRaises(RuntimeError):
            self.create()
        self.assertEqual(self.calls, 1)

    def test_conflict_and_bad_input(self):
        for args in ({}, dict(ANSWERS, master='private'), dict(ANSWERS, personality=[]),
                     dict(ANSWERS, name='--slug')):
            with self.assertRaises((KeyError, ValueError)):
                bot.run('create', 'warm', args)
        with self.assertRaises(ValueError):
            bot.run('create', '../warm', ANSWERS)
        self.bots['warm'] = dict(slug='warm', id='other')
        with self.assertRaises(RuntimeError):
            self.create()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.calls, 0)

    def test_unknown_result(self):
        self.lost = True
        with self.assertRaises(subprocess.TimeoutExpired):
            self.create()
        with patch.dict(self.bots, clear=True), self.assertRaises(RuntimeError):
            self.create()
        self.assertEqual(bot.run('status', 'warm')['status'], 'ready')
        self.assertEqual(self.calls, 1)

    def test_proposal_and_hook(self):
        original = {'hooks': {hooks.EVENT: [{'id': 'other', 'hooks': []}]}, 'version': 1}
        hooks.CONFIG.write_text(json.dumps(original), encoding='utf-8')
        self.assertEqual(bot.run('create', 'warm', ANSWERS)['status'], 'awaiting_approval')
        self.assertEqual(bot.run('propose', 'warm', ANSWERS)['status'], 'approval_unconfirmed')
        self.assertEqual(self.calls, 0)
        self.bots['warm'] = dict(self.proposed, description='unknown')
        with self.assertRaises(RuntimeError):
            bot.run('connect', 'warm')
        self.bots['warm'] = self.proposed
        self.assertEqual(bot.run('status', 'warm')['status'], 'approved')
        with patch('shutil.which', return_value='/usr/bin/example'):
            for _ in range(2):
                self.assertTrue(bot.run('connect', 'warm')['hook_registered'])
        self.assertEqual(len(hooks.read_config()[2]), 2)
        event = dict(hook=hooks.EVENT, input=dict(threadId='t1', systemPrompt='host'))
        args = ('warm', 't1', 'alma', 'node')
        info = dict(id='t1', messagesTotal=1, metadata=dict(activePath=['m1'], botDm=dict(slug='warm', botId='b1')))
        row = dict(id='m1', threadId='t1', message=dict(role='user', parts=[dict(type='text', text='我今天好难过，心里非常伤心')]))
        page = dict(total=1, messages=[row])
        with patch.object(hooks, 'query', side_effect=[info, page, info, page]):
            result = hooks.transform(event, *args)
            self.assertEqual(hooks.transform(event, *args), result)
        prompt = result['updatedInput']['systemPrompt']
        self.assertTrue(prompt.startswith('host'))
        self.assertIn('老板', prompt)
        self.assertIn('supportive', prompt)
        self.assertNotIn('我今天好难过', self.path.read_text(encoding='utf-8'))
        self.assertEqual(bot.load(self.path)['turn_count'], 1)
        bot.run('disconnect', 'warm')
        self.assertEqual(json.loads(hooks.CONFIG.read_text()), original)

    def test_durable_cli(self):
        scratch = Path.home() / '.config/alma/scratch/cli-1/alma'
        with patch('shutil.which', side_effect=['/usr/local/bin/node', str(scratch), '/stable/alma']):
            hooks.install('warm', 't1')
        command = hooks.read_config()[2][0]['hooks'][0]['command']
        self.assertIn('/stable/alma', command)
        self.assertNotIn('scratch', command)

    def test_unrelated_hook(self):
        event = dict(hook=hooks.EVENT, input=dict(threadId='other', systemPrompt='private'))
        with patch.object(hooks, 'query') as query, patch.object(bot, 'load') as load:
            self.assertEqual(hooks.transform(event, 'warm', 't1', 'alma', 'node'), {})
            query.assert_not_called()
            load.assert_not_called()

    def test_private_turns(self):
        self.create()
        text = {'text': '我今天好难过，心里非常伤心'}
        first = bot.run('turn', 'warm', text)
        self.assertEqual(first['xiaonuan_soul_context']['tone'], 'supportive')
        self.assertEqual(first, bot.run('turn', 'warm', text))
        self.assertEqual(bot.run('status', 'warm')['turns'], 1)
        before = self.path.read_bytes()
        for key in ('ALMA_THREAD_ID', 'ALMA_BOT_ID', 'ALMA_MESSAGE_ID'):
            with patch.dict(os.environ, {key: ''}), self.assertRaises(RuntimeError):
                bot.run('turn', 'warm', text)
        with self.assertRaises(ValueError):
            bot.run('turn', 'warm', dict(text, owner='other'))
        self.assertEqual(before, self.path.read_bytes())
        os.environ['ALMA_MESSAGE_ID'] = 'm2'
        second = bot.run('turn', 'warm', text)
        self.assertNotEqual(first['xiaonuan_soul_context']['agent_pad'], second['xiaonuan_soul_context']['agent_pad'])
        self.assertEqual(bot.run('status', 'warm')['turns'], 2)
        self.assertNotIn(text['text'], self.path.read_text(encoding='utf-8'))
        self.path.write_text('{}', encoding='utf-8')
        with self.assertRaises(KeyError):
            bot.run('turn', 'warm', text)
        self.assertEqual(self.path.read_bytes(), b'{}')


if __name__ == '__main__':
    unittest.main()
