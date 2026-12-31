"""Real hooks, files, subprocess protocol and locks. No real provider, host or user home."""
from datetime import datetime
from email.message import Message
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from drivers import https_reader
from xiaonuan_adapters import catalog, chat
from xiaonuan_core import companion, growth, life, profile, state
from xiaonuan_core.runtime import LocalSession
from xiaonuan_core.worker import Worker

SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)
NOW = datetime(2026, 11, 9, 10, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp()


class Host:
    def __init__(self): self.close = []
    def register_system_prompt_section(self, *a, **k): pass
    def register_hook(self, *a, **k): pass
    def register_tool(self, **k): pass
    def on_unload(self, cb): self.close.append(cb)


class Continuity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH); self.addCleanup(tmp.cleanup); self.root = Path(tmp.name)
        p = patch.object(tempfile, 'tempdir', str(self.root)); p.start(); self.addCleanup(p.stop)
        self.owner, self.home = profile.LOCAL_OWNER, self.root / 'personal'; self.home.mkdir()
        self.path, self.snapshot = self.home / 'soul_variable' / f'{self.owner}.json', self.root / 'persona.json'
        src = json.loads((ROOT / 'config/persona.example.json').read_text(encoding='utf-8'))
        src['ai']['name'], src['master']['name'] = '合成小暖', 'PRIVATE_MARKER'
        state.write(self.snapshot, src)
        with state.locked(self.home, self.owner) as path: state.write(path, state.read(path))
        (self.home / 'soul_configuration').mkdir()
        state.write(self.home / 'soul_configuration/traits_ocean.json', dict(src['ai']['traits'], agreeableness=.93))

    def adopt(self, adapter='hermes'):
        profile.configure(self.home, 'adopt', adapter, owner=self.owner, persona=self.snapshot)

    def hermes(self):
        spec = importlib.util.spec_from_file_location('test_hooks', ROOT / 'hermes-integration/__init__.py')
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        mod.ROOT, mod.STATE, host = ROOT, self.root / 'never-used', Host()
        with patch.dict(os.environ, XIAONUAN_HOME=str(self.home)): mod.register(host)
        self.addCleanup(lambda: [fn() for fn in host.close])
        return mod, host

    def test_switch(self):
        self.adopt(); self.assertNotIn('PRIVATE_MARKER', (self.home / profile.FILE).read_text(encoding='utf-8'))
        mod, host = self.hermes()
        with self.assertRaises(RuntimeError): profile.configure(self.home, 'switch', 'alma')
        msg, args = '请记住，面试在周二', dict(session_id='s', turn_id='t', user_message='请记住，面试在周二', platform='cli')
        mod.pre_llm_call(**args); mod.companion.perform(dict(action='remember', key='面试', evidence=msg), 's'); mod.post_llm_call(**args)
        before = self.path.read_bytes()
        for fn in host.close: fn()
        profile.configure(self.home, 'switch', 'alma'); self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(PermissionError): self.hermes()
        with LocalSession(self.home, 'alma') as sess:
            with self.assertRaises(RuntimeError):
                with LocalSession(self.home, 'alma'): pass
            plan = sess.prepare('面试在什么时候？')
            self.assertIn(msg, str(plan)); self.assertEqual(plan['xiaonuan_soul_context']['companion']['prior_completed_turns'], 1)
            self.assertEqual(sess.runtime.ai['traits']['agreeableness'], .93)
            with self.assertRaises(companion.RequestError): sess.memory(dict(action='list', owner=self.owner))
            with self.assertRaises(companion.RequestError): sess.memory(dict(action='correct', key='面试', evidence='更正为明天'))
            sess.cancel()
            with self.assertRaises(PermissionError): sess.memory(dict(action='list'))
            chat.run_turn(sess, catalog.load('alma'), '/更正 面试 改到周三', [])
            chat.run_turn(sess, catalog.load('alma'), '/偏好 listen 以后先倾听', [])
            real = subprocess.run
            def fake_cli(a, **opts):
                if a[0] != 'alma': return real(a, **opts)
                self.assertEqual(a, ['alma', 'run', '--no-stream', '--tools', 'none'])
                self.assertNotIn('XIAONUAN_INTERNAL', opts['env']); self.assertNotIn('XIAONUAN_HOME', opts['env'])
                self.assertIn('合成小暖', opts['input']); self.assertIn('改到周三', opts['input']); self.assertNotIn('PRIVATE_MARKER', opts['input'])
                return SimpleNamespace(stdout='周三。')
            with patch.dict(os.environ, XIAONUAN_INTERNAL='fixture', XIAONUAN_HOME=str(self.home)), patch('subprocess.run', side_effect=fake_cli):
                self.assertEqual(chat.run_turn(sess, catalog.load('alma'), '面试在什么时候？', []), '周三。')
            with patch('xiaonuan_adapters.transport.answer', side_effect=TimeoutError()), self.assertRaises(TimeoutError):
                chat.run_turn(sess, catalog.load('alma'), '你好', [])
            self.assertEqual(state.read(self.path)['turn_count'], 2)
        profile.configure(self.home, 'switch', 'hermes'); other, _ = self.hermes()
        self.assertNotIn('周三', str(other.pre_llm_call(**dict(args, sender_id='other')))); self.assertFalse(other._pending)
        other.pre_llm_call(**dict(args, turn_id='second'))
        res = other.companion.perform({'action': 'list'}, 's')
        self.assertIn('周三', res['memories']['面试']['text']); self.assertEqual(res['need'], 'listen')
        self.assertEqual(other.companion.perform({'action': 'history', 'key': '面试'}, 's')['versions'][0]['text'], msg)
        self.assertFalse((self.root / 'never-used').exists())

    def test_worker(self):
        self.adopt()
        state.write(self.home / 'life.json', dict(life.DEFAULTS, enabled=True, expires_at=NOW + 86400, provider='legacy', model='legacy', prices={'legacy/legacy': dict(input_cny_per_million=5, output_cny_per_million=5)}, daily_budget_cny=10, tools=['web_search'], tool_costs={'web_search': .01}, max_steps=1))
        calls, fail_next = [], False
        def generate(messages, **opts):
            calls.append(opts); self.assertNotIn('provider', opts); self.assertNotIn('model', opts)
            if fail_next: raise TimeoutError('tool outcome unknown')
            pl = json.loads(messages[-1]['content'].split('资料：')[1])
            return json.dumps(dict(action='read', tool='web_search', input='星空', plan='阅读', wake_in=600) if 'tools' in pl else dict(text='读了一则摘要', self_summary='最近在了解星空', refs=[pl['observations'][0]['ref']]))
        read = lambda *_: dict(success=True, data={'web': [dict(url='https://example.org', title='星空')]})
        with Worker(self.home, generate=generate, read=read) as w:
            w.runtime.life.clock = lambda: NOW
            with self.assertRaises(RuntimeError):
                with Worker(self.home): pass
            self.assertEqual(w.step()['life'], 'checked'); saved = w.runtime.life.store.read()
            self.assertNotIn('spent_cny', saved); self.assertNotIn('unknown_cost', saved); self.assertEqual(len(saved['self_versions']), 1)
            profile.configure(self.home, 'switch', 'alma'); self.assertEqual(w.step()['life'], 'checked'); self.assertEqual(len(calls), 2)
            w.runtime.life.clock = lambda: NOW + 13 * 3600; self.assertEqual(w.step()['life'], 'checked')
            self.assertEqual(len(w.runtime.life.store.read()['diaries']), 1); self.assertIsNone(w.runtime.life.outbox.sender)
            with LocalSession(self.home, 'alma') as sess:
                self.assertIn('最近在了解星空', str(sess.prepare('陪我坐一会儿')))
                self.assertNotIn('persona_state', str(sess.prepare('请分析这个错误'))); self.assertNotIn('persona_state', str(sess.prepare('我不想活了')))
            fail_next = True; w.runtime.life.clock = lambda: NOW + 23 * 3600
            self.assertEqual(w.step()['life'], 'tool_result_unknown'); self.assertTrue(w.runtime.life.store.read()['paused']); self.assertEqual(len(calls), 4)
            profile.configure(self.home, 'switch', 'hermes'); mod, host = self.hermes()
            self.assertIn('最近在了解星空', mod.pre_llm_call(session_id='chat', turn_id='3', user_message='陪我坐一会儿', platform='cli')['context'])
            for fn in host.close: fn()
        with Worker(self.home, generate=generate, read=read) as r:
            r.runtime.life.clock = lambda: NOW + 24 * 3600
            self.assertEqual((r.step()['life'], len(calls), len(r.runtime.life.store.read()['diaries'])), ('paused', 4, 1))
            self.assertFalse(growth.context(self.home, 'b' * 24, dict(intent_type='emotion', risk_level='low', intervention='none')))
            self.assertEqual(r.step()['reflection'], 'already_reviewed')

    def test_no_implicit_reset_or_delivery(self):
        self.adopt('alma')
        with LocalSession(self.home, 'alma') as sess:
            sess.prepare('你好')
            with sess.runtime.life.store.edit() as w: w['owner'] = 'b' * 24; w['diaries'].append(dict(text='not my diary'))
            with self.assertRaisesRegex(PermissionError, 'life_owner_mismatch'): chat.local_command(sess, '/近况')
            self.path.unlink()
            with self.assertRaises(ValueError): sess.finish('在的')
            self.assertFalse(self.path.exists())
            with self.assertRaises(PermissionError): sess.runtime.life.outbox.enqueue('key', 'alias', 'text', [])

    def test_driver(self):
        self.assertFalse(hasattr(https_reader, 'complete') or hasattr(https_reader, 'generate'))
        self.adopt('alma')
        self.assertNotEqual(subprocess.run([sys.executable, '-m', 'xiaonuan_core.worker', str(self.home), '--driver', str(ROOT / 'drivers/https_reader.py'), '--life'], cwd=ROOT, capture_output=True, text=True, timeout=10).returncode, 0)
        url = 'https://example.org/feed.txt'
        with patch.dict(os.environ, XIAONUAN_TEXT_URLS=json.dumps([url])), patch.object(https_reader.http.client, 'HTTPSConnection') as tls:
            call, reply = tls.return_value.request, tls.return_value.getresponse.return_value
            reply.status, reply.headers = 200, Message(); reply.headers['Content-Type'] = 'text/plain'; reply.read.return_value = b'an observation'
            with self.assertRaises(PermissionError): https_reader.read('web_extract', dict(urls=[url + '?extra'], char_limit=100))
            self.assertEqual(call.call_count, 0)
            args = dict(urls=[url], char_limit=100)
            self.assertEqual(https_reader.read('web_extract', args)['results'][0]['content'], 'an observation')
            self.assertNotIn('Authorization', call.call_args.kwargs['headers'])
            reply.status = 302
            with self.assertRaises(ValueError): https_reader.read('web_extract', args)
            self.assertEqual(call.call_count, 2)

    def test_refuse_damage_and_mixed_owners(self):
        with self.assertRaises(ValueError): profile.configure(self.home, 'adopt', 'alma', owner='b' * 24, persona=self.snapshot)
        another = self.path.with_name('second.json'); state.write(another, state.read(self.path))
        with self.assertRaises(ValueError): self.adopt()
        another.unlink(); self.adopt('alma')
        with self.assertRaises(FileExistsError): self.adopt()
        self.path.write_text('{bad', encoding='utf-8')
        with self.assertRaises(ValueError):
            with LocalSession(self.home, 'alma'): pass
        self.assertEqual(self.path.read_text(), '{bad')


if __name__ == '__main__': unittest.main()
