"""Exercise the administrator CLI against isolated private state and exports."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRATCH = ROOT / '.tmp/soul-regression'
SCRATCH.mkdir(parents=True, exist_ok=True)


class AdminChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='memory-admin-', dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.state = self.root / 'state'
        spec = importlib.util.spec_from_file_location('memory_admin_check_runtime', Path(__file__).with_name('__init__.py'))
        self.runtime = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.runtime)
        self.runtime.ROOT, self.runtime.STATE, self.runtime.NODE = ROOT, self.state, shutil.which('node')

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, str(Path(__file__).with_name('memory-admin.py')),
            '--state', str(self.state), *map(str, args)], capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def owner(self):
        identity = dict(session_id='admin-fixture', turn_id='one', platform='cli')
        self.runtime.pre_llm_call(user_message='请记住，我喜欢合成蓝色。', **identity)
        self.runtime.companion.perform(dict(action='remember', key='颜色', kind='preference',
            evidence='请记住，我喜欢合成蓝色。'), identity['session_id'])
        return self.runtime._identity(identity)

    def test_exclusive_configuration_and_honest_readiness(self):
        self.assertFalse(self.cli('init')['enabled'])
        before = (self.state / 'memory.json').read_bytes()
        self.cli('init', success=False)
        self.assertEqual(before, (self.state / 'memory.json').read_bytes())
        self.assertEqual(self.cli('check')['issues'], ['disabled'])
        self.assertEqual((self.state / 'memory.json').stat().st_mode & 0o777, 0o600)

    def test_recovery_requires_exact_call_id_and_clears_inflight(self):
        self.cli('init')
        runner = self.runtime.memory_archive
        with runner.progress() as value:
            value.update(inflight=dict(id='a' * 32, at=1), last_error='memory_upstream_error')
        self.cli('review-call', '--call-id', 'b' * 32, success=False)
        self.assertIsNotNone(self.cli('status')['inflight'])
        result = self.cli('review-call', '--call-id', 'a' * 32)
        self.assertTrue(result['reviewed'])
        status = self.cli('status')
        self.assertNotIn('spent_cny', status)
        self.assertIsNone(status['inflight'])
        self.assertIsNone(status['last_error'])

    def test_recovery_respects_live_runner_lock(self):
        self.cli('init')
        with self.runtime._portable.acquire_lock(self.state / 'memory-runner.lock'):
            self.cli('review-call', '--call-id', 'a' * 32, success=False)

    def test_legacy_ledger_recovery_preserves_historical_file_and_clears_progress(self):
        self.cli('init')
        legacy = self.state / 'memory-ledger.json'
        legacy.write_text(json.dumps(dict(
            version=1, day='2026-12-02', spent_cny=.3, jobs=5, last_success=10,
            last_error='memory_upstream_rate_limit',
            inflight=dict(id='c' * 32, at=1, reserve_cny=.2))))
        before = legacy.read_bytes()
        self.assertIn('result_unknown', self.cli('check')['issues'])
        status = self.cli('status')
        self.assertEqual(status['jobs'], 5)
        self.assertEqual(status['last_error'], 'memory_upstream_rate_limit')
        self.assertEqual(status['inflight'], dict(id='c' * 32, at=1))
        self.assertNotIn('spent_cny', status)
        self.cli('review-call', '--call-id', 'd' * 32, success=False)
        self.assertTrue(self.cli('review-call', '--call-id', 'c' * 32)['reviewed'])
        self.assertEqual(legacy.read_bytes(), before)
        after = self.cli('status')
        self.assertIsNone(after['inflight'])
        self.assertIsNone(after['last_error'])
        self.assertEqual(after['jobs'], 5)

    def test_export_is_private_immutable_and_hash_verifiable(self):
        owner = self.owner(); target = self.root / 'export'
        self.assertTrue(self.cli('export', '--owner', owner, target)['exported'])
        manifest = json.loads((target / 'manifest.json').read_text())
        for name, expected in manifest['files'].items():
            path = target / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        snapshot = json.loads((target / 'memory.json').read_text())
        self.assertIn('颜色', snapshot['memories'])
        self.assertNotIn('master', snapshot)
        self.assertEqual((target.stat().st_mode & 0o777), 0o700)
        self.cli('export', '--owner', owner, target, success=False)
        self.assertEqual(json.loads((target / 'manifest.json').read_text()), manifest)
        self.cli('export', '--owner', '../unsafe', self.root / 'bad-export', success=False)
        self.assertFalse((self.root / 'bad-export').exists())

    def test_retry_resets_only_selected_job_and_never_calls_a_model(self):
        owner = self.owner()
        with self.runtime._locked(owner) as path:
            state = self.runtime._read(path)
            state['companion']['archive']['failures'] = {
                'day:2026-12-02': dict(attempts=3, error='invalid_summary', at=1),
                'month:2026-12': dict(attempts=3, error='invalid_summary', at=1)}
            self.runtime._write(path, state)
        result = self.cli('retry', '--owner', owner, '--level', 'day', '--period', '2026-12-02')
        self.assertTrue(result['reset']); self.assertFalse(result['model_called'])
        with self.runtime._locked(owner) as path:
            failures = self.runtime._read(path)['companion']['archive']['failures']
        self.assertEqual(set(failures), {'month:2026-12'})

    def test_export_includes_authorized_documents_beyond_the_first_page(self):
        owner = self.owner()
        with self.runtime._locked(owner) as path:
            state = self.runtime._read(path); p = state['companion']
            for _ in range(105):
                self.runtime._companion.archive.append(p['archive'], '颜色', p['memories']['颜色'], 'correct')
            self.runtime._write(path, state)
        target = self.root / 'complete-export'
        self.cli('export', '--owner', owner, target)
        snapshot = json.loads((target / 'memory.json').read_text())
        documents = json.loads((target / 'current-documents.json').read_text())
        self.assertEqual(len(documents['documents']['Dialogue']), len(snapshot['archive']['records']))
        self.assertIsNone(documents['next_offset'])

    def test_corrupt_progress_or_legacy_ledger_does_not_reset_state(self):
        self.cli('init')
        for name in ('memory-ledger.json', 'memory-progress.json'):
            path = self.state / name
            path.write_text('{"version":1,"secret":"fixture-private"}')
            before = path.read_bytes()
            result = self.cli('status', success=False)
            self.assertNotIn('fixture-private', json.dumps(result))
            self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
