"""Black-box v1 adapter tests. Fixtures are generated outside the project modules."""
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
from xiaonuan_adapters import catalog, chat, transport
from xiaonuan_adapters.__main__ import main
from xiaonuan_core import profile, state
from xiaonuan_core.runtime import LocalSession

SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)
BRIDGE = """
import sys, json, os, pathlib
source = sys.stdin.read()
assert '周二' in source
assert not any('周二' in arg for arg in sys.argv)
assert 'XIAONUAN_HOME' not in os.environ and 'XIAONUAN_INTERNAL' not in os.environ
assert 'PRIVATE_MARKER' not in source
assert not list(pathlib.Path.cwd().iterdir())
assert sys.argv[1:] == []
data = json.loads(source)
assert set(data) == {'version', 'system_prompt', 'context', 'text', 'intervention'}
assert data['version'] == 1 and data['context']['companion']['prior_completed_turns'] == 0
assert '周二' in str(data['context']['companion']['memories'])
print(json.dumps(dict(version=1, reply='/忘掉 面试')))
"""


class Adapters(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.home = self.work / 'profile'
        env = patch.dict(os.environ, XIAONUAN_HOME=str(self.home), XIAONUAN_INTERNAL='PRIVATE_MARKER')
        cwd = patch.object(tempfile, 'tempdir', str(self.work))
        for manager in (env, cwd):
            manager.start()
            self.addCleanup(manager.stop)
        self.path = self.work / 'demo.json'
        script = self.work / 'external tool.py'
        script.write_text(BRIDGE, encoding='utf-8')
        self.spec = dict(id='demo', version=1, transport='json', command=[sys.executable, str(script)])
        state.write(self.path, self.spec)

    def init(self):
        self.home.mkdir()
        with state.locked(self.home, profile.LOCAL_OWNER) as path:
            state.write(path, state.read(path))
            self.state = path
        profile.configure(self.home, 'adopt', 'alma', owner=profile.LOCAL_OWNER,
                          persona=ROOT / 'config/persona.example.json')

    def test_external_roundtrip(self):
        self.init()
        main(['check', 'demo', '--manifest', str(self.path)])
        self.assertNotIn('demo', catalog.names())
        with LocalSession(self.home, 'alma') as session:
            with patch.object(transport, 'answer', side_effect=AssertionError):
                chat.run_turn(session, catalog.load('alma'), '/记住 面试 周二', [])
        main(['switch', str(self.home), 'demo', '--manifest', str(self.path)])
        with LocalSession(self.home, 'demo') as session:
            adapter = catalog.load('demo', self.path)
            self.assertEqual(chat.run_turn(session, adapter, '面试时间？', []), '/忘掉 面试')
            self.assertIn('周二', chat.run_turn(session, adapter, '/记忆', []))
            self.assertEqual(state.read(self.state)['turn_count'], 1)
            with self.assertRaises(PermissionError):
                chat.run_turn(session, catalog.load('codex'), '不应启动', [])
        # A failed preflight must not change the current foreground selection.
        state.write(self.path, dict(self.spec, id='missing', command=[str(self.work / 'absent')]))
        with self.assertRaises(SystemExit):
            main(['switch', str(self.home), 'missing', '--manifest', str(self.path)])
        self.assertEqual(profile.load(self.home)['adapter'], 'demo')

    def test_builtins(self):
        self.init()
        self.assertTrue({'hermes', 'alma', 'claude', 'codex'} <= set(catalog.names()))
        with self.assertRaises(ValueError):
            catalog.load('hermes').argv()
        for name in ('codex', 'claude', 'alma'):
            adapter = catalog.load(name)
            profile.configure(self.home, 'switch', name)
            with LocalSession(self.home, name) as session:
                history = []
                real = subprocess.run
                def fake(args, **kw):
                    if args[0] == 'node':
                        return real(args, **kw)
                    self.assertEqual(args[0], name)
                    self.assertNotIn('--model', args)
                    self.assertIn('普通消息', kw['input'])
                    self.assertNotIn('普通消息', str(args))
                    self.assertNotIn('XIAONUAN_HOME', kw['env'])
                    self.assertNotIn('XIAONUAN_INTERNAL', kw['env'])
                    self.assertNotIn('shell', kw)
                    self.assertTrue(kw['check'])
                    if name == 'codex':
                        self.assertIn('read-only', args)
                        self.assertIn('--ephemeral', args)
                    if name == 'claude':
                        self.assertEqual(args[args.index('--tools') + 1], '')
                        self.assertIn('--no-session-persistence', args)
                    return subprocess.CompletedProcess(args, 0, '答复')
                with patch('subprocess.run', side_effect=fake):
                    self.assertEqual(chat.run_turn(session, adapter, '普通消息', history), '答复')
                self.assertEqual(len(history), 2)
        self.assertEqual(state.read(self.state)['turn_count'], 3)

    def test_manifest_and_output_validation(self):
        for change in [dict(version=True), dict(version=2), dict(id='other'), dict(command='bad'),
                       dict(command=['./relative']), dict(timeout=0), dict(timeout=True),
                       dict(transport='hooks'), dict(transport='unknown'), dict(model_flag='bad'),
                       dict(owner='abc'), dict(capabilities=['write']), dict(command=['tool', 1])]:
            state.write(self.path, dict(self.spec, **change))
            with self.assertRaises(ValueError, msg=str(change)):
                catalog.load('demo', self.path)
        for name in ('../demo', 'Demo', '', 'hermes', 'alma'):
            with self.assertRaises(ValueError):
                catalog.load(name, self.path)
        state.write(self.path, self.spec)
        adapter = catalog.load('demo', self.path)
        with self.assertRaises(TypeError): adapter.argv('--untrusted')
        for reply in ('', 'not json', '{"version":true,"reply":"x"}', '{"version":1,"reply":"  "}',
                      '{"version":1,"reply":"x","action":"remember"}', '{"version":1,"reply":1}'):
            with self.assertRaises(ValueError):
                transport.decode(adapter, reply)

    def test_failure_never_commits_or_retries(self):
        self.init()
        profile.configure(self.home, 'switch', 'demo')
        adapter = catalog.load('demo', self.path)
        before = self.state.read_bytes()
        with LocalSession(self.home, 'demo') as session:
            real = subprocess.run
            history = []
            for failure in [subprocess.TimeoutExpired('demo', 1), subprocess.CalledProcessError(1, 'demo'),
                            FileNotFoundError(), 'malformed']:
                seen = []
                def fake(args, **kw):
                    if args[0] == 'node':
                        return real(args, **kw)
                    seen.append(args[0])
                    if isinstance(failure, Exception): raise failure
                    return subprocess.CompletedProcess(args, 0, failure)
                with patch('subprocess.run', side_effect=fake), self.assertRaises((OSError, ValueError, subprocess.SubprocessError)):
                    chat.run_turn(session, adapter, '私密测试', history)
                self.assertEqual(seen, [sys.executable])
                self.assertEqual(history, [])
                self.assertIsNone(session.pending)
                self.assertEqual(self.state.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
