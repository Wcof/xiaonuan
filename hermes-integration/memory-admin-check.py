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

    def test_recovery_requires_exact_reservation_and_monotonic_accounting(self):
        self.cli('init')
        runner = self.runtime.memory_archive
        with runner.ledger() as value:
            value.update(day='2026-12-02', spent_cny=.3, inflight=dict(id='a' * 32, at=1, reserve_cny=.2))
        self.cli('reconcile-cost', '--call-id', 'b' * 32, '--spent-cny', '.5', '--reference', 'fixture-bill', success=False)
        self.cli('reconcile-cost', '--call-id', 'a' * 32, '--spent-cny', '.2', '--reference', 'fixture-bill', success=False)
        self.assertIsNotNone(self.cli('status')['inflight'])
        result = self.cli('reconcile-cost', '--call-id', 'a' * 32, '--spent-cny', '.5', '--reference', 'fixture-bill')
        self.assertTrue(result['reconciled'])
        self.assertEqual(self.cli('status')['spent_cny'], .5)
        self.assertIsNone(self.cli('status')['inflight'])
        audit = json.loads((self.state / ('memory-accounting-' + 'a' * 32 + '.json')).read_text())
        self.assertEqual(audit['reference'], 'fixture-bill')
        self.assertEqual(audit['reservation']['id'], 'a' * 32)

    def test_recovery_respects_live_runner_lock(self):
        self.cli('init')
        with self.runtime._portable.acquire_lock(self.state / 'memory-runner.lock'):
            self.cli('reconcile-cost', '--call-id', 'a' * 32, '--spent-cny', '1', '--reference', 'fixture', success=False)

    def test_recovery_resumes_after_audit_written_without_replaying_a_call(self):
        self.cli('init')
        reservation = dict(id='c' * 32, at=1, reserve_cny=.2)
        with self.runtime.memory_archive.ledger() as value:
            value.update(day='2026-12-02', spent_cny=.3, inflight=reservation)
        audit = self.state / ('memory-accounting-' + 'c' * 32 + '.json')
        previous = dict(call_id='c' * 32, reservation=reservation, spent_cny=.5,
            previous_spent_cny=.3, reference='fixture-bill', reviewed_at=1)
        audit.write_text(json.dumps(previous))
        before = audit.read_bytes()
        self.cli('reconcile-cost', '--call-id', 'c' * 32, '--spent-cny', '.6',
                 '--reference', 'fixture-bill', success=False)
        self.assertIsNotNone(self.cli('status')['inflight'])
        self.assertTrue(self.cli('reconcile-cost', '--call-id', 'c' * 32, '--spent-cny', '.5',
                                '--reference', 'fixture-bill')['reconciled'])
        self.assertEqual(audit.read_bytes(), before)
        self.assertEqual(self.cli('status')['spent_cny'], .5)
        self.assertIsNone(self.cli('status')['inflight'])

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

    def test_corrupt_ledger_does_not_reset_accounting(self):
        self.cli('init')
        path = self.state / 'memory-ledger.json'
        path.write_text('{"version":1,"secret":"fixture-private"}')
        before = path.read_bytes()
        result = self.cli('status', success=False)
        self.assertNotIn('fixture-private', json.dumps(result))
        self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
