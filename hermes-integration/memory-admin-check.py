"""Exercise the administrator CLI against isolated private state and exports."""
import hashlib, importlib.util, json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)


class AdminChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='memory-admin-', dir=SCRATCH); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.state = self.root / 'state'
        spec = importlib.util.spec_from_file_location('memory_admin_check_runtime', Path(__file__).with_name('__init__.py'))
        self.runtime = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.runtime)
        self.runtime.ROOT, self.runtime.STATE, self.runtime.NODE = ROOT, self.state, shutil.which('node')

    def cli(self, *args, success=True):
        res = subprocess.run([sys.executable, str(Path(__file__).with_name('memory-admin.py')), '--state', str(self.state), *map(str, args)], capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(res.returncode == 0, success, res.stdout + res.stderr)
        return json.loads(res.stdout)

    def owner(self):
        ident = dict(session_id='admin-fixture', turn_id='one', platform='cli')
        self.runtime.pre_llm_call(user_message='请记住，我喜欢合成蓝色。', **ident)
        self.runtime.companion.perform(dict(action='remember', key='颜色', kind='preference', evidence='请记住，我喜欢合成蓝色。'), ident['session_id'])
        return self.runtime._identity(ident)

    def test_exclusive_configuration_and_honest_readiness(self):
        self.assertFalse(self.cli('init')['enabled']); before = (self.state / 'memory.json').read_bytes()
        self.cli('init', success=False); self.assertEqual(before, (self.state / 'memory.json').read_bytes())
        self.assertEqual((self.cli('check')['issues'], (self.state / 'memory.json').stat().st_mode & 0o777), (['disabled'], 0o600))

    def test_recovery_and_live_runner_lock(self):
        self.cli('init')
        with self.runtime.memory_archive.progress() as val: val.update(inflight=dict(id='a' * 32, at=1), last_error='memory_upstream_error')
        with self.runtime._portable.acquire_lock(self.state / 'memory-runner.lock'): self.cli('review-call', '--call-id', 'a' * 32, success=False)
        self.cli('review-call', '--call-id', 'b' * 32, success=False); self.assertIsNotNone(self.cli('status')['inflight'])
        self.assertTrue(self.cli('review-call', '--call-id', 'a' * 32)['reviewed'])
        st = self.cli('status'); self.assertNotIn('spent_cny', st); self.assertIsNone(st['inflight']); self.assertIsNone(st['last_error'])

    def test_legacy_ledger_recovery_preserves_historical_file_and_clears_progress(self):
        self.cli('init'); legacy = self.state / 'memory-ledger.json'
        legacy.write_text(json.dumps(dict(version=1, day='2026-12-02', spent_cny=.3, jobs=5, last_success=10, last_error='memory_upstream_rate_limit', inflight=dict(id='c' * 32, at=1, reserve_cny=.2))))
        before = legacy.read_bytes(); self.assertIn('result_unknown', self.cli('check')['issues'])
        st = self.cli('status'); self.assertNotIn('spent_cny', st)
        self.assertEqual((st['jobs'], st['last_error'], st['inflight']), (5, 'memory_upstream_rate_limit', dict(id='c' * 32, at=1)))
        self.cli('review-call', '--call-id', 'd' * 32, success=False)
        self.assertTrue(self.cli('review-call', '--call-id', 'c' * 32)['reviewed']); self.assertEqual(legacy.read_bytes(), before)
        after = self.cli('status'); self.assertEqual((after['inflight'], after['last_error'], after['jobs']), (None, None, 5))

    def test_export_is_private_immutable_hash_verifiable_and_complete(self):
        owner, target = self.owner(), self.root / 'export'
        self.assertTrue(self.cli('export', '--owner', owner, target)['exported'])
        manifest = json.loads((target / 'manifest.json').read_text())
        for name, exp in manifest['files'].items():
            p = target / name; self.assertEqual((hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mode & 0o777), (exp, 0o600))
        snap = json.loads((target / 'memory.json').read_text())
        self.assertIn('颜色', snap['memories']); self.assertNotIn('master', snap); self.assertEqual(target.stat().st_mode & 0o777, 0o700)
        self.cli('export', '--owner', owner, target, success=False); self.assertEqual(json.loads((target / 'manifest.json').read_text()), manifest)
        self.cli('export', '--owner', '../unsafe', self.root / 'bad-export', success=False); self.assertFalse((self.root / 'bad-export').exists())
        with self.runtime._locked(owner) as path:
            st = self.runtime._read(path); p = st['companion']
            for _ in range(105): self.runtime._companion.archive.append(p['archive'], '颜色', p['memories']['颜色'], 'correct')
            self.runtime._write(path, st)
        full = self.root / 'complete-export'; self.cli('export', '--owner', owner, full)
        docs = json.loads((full / 'current-documents.json').read_text())
        self.assertEqual((len(docs['documents']['Dialogue']), docs['next_offset']), (len(json.loads((full / 'memory.json').read_text())['archive']['records']), None))

    def test_retry_and_corrupt_progress_protection(self):
        owner = self.owner()
        with self.runtime._locked(owner) as path:
            st = self.runtime._read(path)
            st['companion']['archive']['failures'] = {'day:2026-12-02': dict(attempts=3, error='invalid_summary', at=1), 'month:2026-12': dict(attempts=3, error='invalid_summary', at=1)}
            self.runtime._write(path, st)
        res = self.cli('retry', '--owner', owner, '--level', 'day', '--period', '2026-12-02')
        self.assertEqual((res['reset'], res['model_called']), (True, False))
        with self.runtime._locked(owner) as path: self.assertEqual(set(self.runtime._read(path)['companion']['archive']['failures']), {'month:2026-12'})
        self.cli('init')
        for name in ('memory-ledger.json', 'memory-progress.json'):
            p = self.state / name; p.write_text('{"version":1,"secret":"fixture-private"}'); before = p.read_bytes()
            self.assertNotIn('fixture-private', json.dumps(self.cli('status', success=False))); self.assertEqual(p.read_bytes(), before)


if __name__ == '__main__': unittest.main()
