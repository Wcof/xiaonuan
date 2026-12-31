"""Black-box v1 adapter tests. Fixtures are generated outside the project modules."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from xiaonuan_adapters import catalog, chat, sync, transport
from xiaonuan_adapters.__main__ import main
from xiaonuan_core import portable, profile, state
from xiaonuan_core.runtime import LocalSession

SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)
BRIDGE = """import sys, json, os, pathlib
source = sys.stdin.read()
assert '周二' in source and not any('周二' in a for a in sys.argv)
assert 'XIAONUAN_HOME' not in os.environ and 'XIAONUAN_INTERNAL' not in os.environ and 'PRIVATE_MARKER' not in source
assert not list(pathlib.Path.cwd().iterdir()) and sys.argv[1:] == []
data = json.loads(source)
assert set(data) == {'version', 'system_prompt', 'context', 'text', 'intervention'}
assert data['version'] == 1 and data['context']['companion']['prior_completed_turns'] == 0 and '周二' in str(data['context']['companion']['memories'])
print(json.dumps(dict(version=1, reply='/忘掉 面试')))
"""


class Adapters(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=SCRATCH); self.addCleanup(tmp.cleanup)
        self.work, self.home = Path(tmp.name), Path(tmp.name) / 'profile'
        for mgr in (patch.dict(os.environ, XIAONUAN_HOME=str(self.home), XIAONUAN_INTERNAL='PRIVATE_MARKER'), patch.object(tempfile, 'tempdir', str(self.work))):
            mgr.start(); self.addCleanup(mgr.stop)
        self.path, script = self.work / 'demo.json', self.work / 'external tool.py'
        script.write_text(BRIDGE, encoding='utf-8')
        self.spec = dict(id='demo', version=1, transport='json', command=[sys.executable, str(script)])
        state.write(self.path, self.spec)

    def init(self):
        self.home.mkdir()
        with state.locked(self.home, profile.LOCAL_OWNER) as path: state.write(path, state.read(path)); self.state = path
        profile.configure(self.home, 'adopt', 'alma', owner=profile.LOCAL_OWNER, persona=ROOT / 'config/persona.example.json')

    def test_external_roundtrip(self):
        self.init(); main(['check', 'demo', '--manifest', str(self.path)]); self.assertNotIn('demo', catalog.names())
        with LocalSession(self.home, 'alma') as sess, patch.object(transport, 'answer', side_effect=AssertionError):
            chat.run_turn(sess, catalog.load('alma'), '/记住 面试 周二', [])
        main(['switch', str(self.home), 'demo', '--manifest', str(self.path)])
        with LocalSession(self.home, 'demo') as sess:
            ad = catalog.load('demo', self.path)
            self.assertEqual(chat.run_turn(sess, ad, '面试时间？', []), '/忘掉 面试')
            self.assertIn('周二', chat.run_turn(sess, ad, '/记忆', []))
            self.assertEqual(state.read(self.state)['turn_count'], 1)
            with self.assertRaises(PermissionError): chat.run_turn(sess, catalog.load('codex'), '不应启动', [])
        state.write(self.path, dict(self.spec, id='missing', command=[str(self.work / 'absent')]))
        with self.assertRaises(SystemExit): main(['switch', str(self.home), 'missing', '--manifest', str(self.path)])
        self.assertEqual(profile.load(self.home)['adapter'], 'demo')

    def test_builtins(self):
        self.init(); self.assertTrue({'hermes', 'alma', 'alma-bot', 'claude', 'codex'} <= set(catalog.names()))
        with self.assertRaises(ValueError): catalog.load('hermes').argv()
        with self.assertRaises(ValueError): catalog.load('alma-bot').argv()
        with self.assertRaises(RuntimeError): sync.pull(self.home, 'codex')
        with self.assertRaises(PermissionError): sync.push(self.home, 'alma-bot', confirm=False)
        for name in ('codex', 'claude', 'alma'):
            ad = catalog.load(name); profile.configure(self.home, 'switch', name)
            with LocalSession(self.home, name) as sess:
                history, real = [], subprocess.run
                def fake(args, **kw):
                    if args[0] == 'node': return real(args, **kw)
                    self.assertEqual(args[0], name); self.assertNotIn('--model', args); self.assertIn('普通消息', kw['input']); self.assertNotIn('普通消息', str(args))
                    self.assertNotIn('XIAONUAN_HOME', kw['env']); self.assertNotIn('XIAONUAN_INTERNAL', kw['env']); self.assertNotIn('shell', kw); self.assertTrue(kw['check'])
                    if name == 'codex': self.assertIn('read-only', args); self.assertIn('--ephemeral', args)
                    if name == 'claude': self.assertEqual(args[args.index('--tools') + 1], ''); self.assertIn('--no-session-persistence', args)
                    return subprocess.CompletedProcess(args, 0, '答复')
                with patch('subprocess.run', side_effect=fake): self.assertEqual(chat.run_turn(sess, ad, '普通消息', history), '答复')
                self.assertEqual(len(history), 2)
        self.assertEqual(state.read(self.state)['turn_count'], 3)

    def test_manifest_and_output_validation(self):
        for chg in [dict(version=True), dict(version=2), dict(id='other'), dict(command='bad'), dict(command=['./relative']), dict(timeout=0), dict(timeout=True),
                    dict(transport='hooks'), dict(transport='unknown'), dict(model_flag='bad'), dict(owner='abc'), dict(capabilities=['write']), dict(command=['tool', 1])]:
            state.write(self.path, dict(self.spec, **chg))
            with self.assertRaises(ValueError, msg=str(chg)): catalog.load('demo', self.path)
        for name in ('../demo', 'Demo', '', 'hermes', 'alma'):
            with self.assertRaises(ValueError): catalog.load(name, self.path)
        state.write(self.path, self.spec); ad = catalog.load('demo', self.path)
        with self.assertRaises(TypeError): ad.argv('--untrusted')
        for rep in ('', 'not json', '{"version":true,"reply":"x"}', '{"version":1,"reply":"  "}', '{"version":1,"reply":"x","action":"remember"}', '{"version":1,"reply":1}'):
            with self.assertRaises(ValueError): transport.decode(ad, rep)

    def test_failure_never_commits_or_retries(self):
        self.init(); profile.configure(self.home, 'switch', 'demo'); ad = catalog.load('demo', self.path); before = self.state.read_bytes()
        with LocalSession(self.home, 'demo') as sess:
            real, history = subprocess.run, []
            for err in [subprocess.TimeoutExpired('demo', 1), subprocess.CalledProcessError(1, 'demo'), FileNotFoundError(), 'malformed']:
                seen = []
                def fake(args, **kw):
                    if args[0] == 'node': return real(args, **kw)
                    seen.append(args[0])
                    if isinstance(err, Exception): raise err
                    return subprocess.CompletedProcess(args, 0, err)
                with patch('subprocess.run', side_effect=fake), self.assertRaises((OSError, ValueError, subprocess.SubprocessError)):
                    chat.run_turn(sess, ad, '私密测试', history)
                self.assertEqual((seen, history, sess.pending, self.state.read_bytes()), ([sys.executable], [], None, before))


    def test_terminal_reads_portable_mirror_when_present(self):
        self.init()
        portable.pull_write(self.home, source='alma-bot', soul='# 外显灵魂\n首席秘书', memory='# 永久记忆\n结论先行')
        with LocalSession(self.home, 'alma') as sess:
            plan = sess.prepare('今天安排如何？')
            self.assertIn('首席秘书', plan['system_prompt'])
            self.assertIn('结论先行', plan['system_prompt'])
            sess.cancel()


if __name__ == '__main__': unittest.main()
