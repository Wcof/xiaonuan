#!/usr/bin/env python3
"""Isolated installer failure/data-preservation checks; never runs a real host."""
import argparse
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('addons', ROOT / 'hermes-integration/addons.py')
addons = importlib.util.module_from_spec(spec); spec.loader.exec_module(addons)


class AddonsChecks(unittest.TestCase):
    def setUp(self):
        parent = ROOT / '.tmp/soul-regression'; parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='addons-check-', dir=parent); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def archive(self, kind='file'):
        path = self.root / 'release.tgz'
        with tarfile.open(path, 'w:gz') as ar:
            m = tarfile.TarInfo('himalaya')
            if kind == 'link': m.type, m.linkname = tarfile.SYMTYPE, '../../outside'; ar.addfile(m)
            else:
                m.size = 4; ar.addfile(m, io.BytesIO(b'test'))
                ex = tarfile.TarInfo('../../outside'); ex.size = 3; ar.addfile(ex, io.BytesIO(b'bad'))
        return path

    def test_existing_data_and_symlinks(self):
        path = self.root / 'private.txt'
        self.assertEqual(addons.atomic_new_or_equal(path, b'mine'), 'installed')
        before = path.stat().st_mtime_ns
        self.assertEqual((addons.atomic_new_or_equal(path, b'mine'), path.stat().st_mtime_ns), ('present', before))
        with self.assertRaises(ValueError): addons.atomic_new_or_equal(path, b'other')
        self.assertEqual(path.read_bytes(), b'mine')
        orig, link = self.root / 'outside', self.root / 'link'; orig.mkdir(); link.symlink_to(orig, target_is_directory=True)
        with self.assertRaises(ValueError): addons.atomic_new_or_equal(link / 'secret', b'bad')
        self.assertEqual(list(orig.iterdir()), [])

    def test_hash_archive_lock_targets_and_command(self):
        path = self.archive()
        with self.assertRaises(ValueError): addons.verified_binary(path, '0' * 64, 'himalaya')
        self.assertEqual(addons.verified_binary(path, addons.digest(path.read_bytes()), 'himalaya'), b'test')
        self.assertFalse((self.root.parent / 'outside').exists())
        link_ar = self.archive('link')
        with self.assertRaises(ValueError): addons.verified_binary(link_ar, addons.digest(link_ar.read_bytes()), 'himalaya')
        with self.assertRaisesRegex(RuntimeError, 'stop'):
            with addons.install_lock(self.root):
                with self.assertRaises(FileExistsError):
                    with addons.install_lock(self.root): pass
                raise RuntimeError('stop')
        self.assertFalse((self.root / '.xiaonuan-addons.lock').exists())
        self.assertEqual((addons.target_name('Windows', 'AMD64'), addons.target_name('Darwin', 'arm64'), addons.target_name('Linux', 'aarch64')), ('x86_64-windows', 'aarch64-darwin', 'aarch64-linux'))
        with self.assertRaises(ValueError): addons.target_name('Windows', 'arm64')
        with self.assertRaises(RuntimeError): addons.run([sys.executable, '-c', 'raise SystemExit(7)'])

    def test_binary_repeat_install_and_version_mismatch(self):
        path, store = self.archive(), self.root / 'tools/xiaonuan-addons/himalaya-3.0.0'; store.mkdir(parents=True)
        (store / 'himalaya.x86_64-linux.tgz').write_bytes(path.read_bytes())
        sp = {'version': '3.0.0', 'sha256': {'x86_64-linux': addons.digest(path.read_bytes())}}
        with patch.object(addons, 'target_name', return_value='x86_64-linux'), patch.object(addons, 'run', return_value='himalaya v3.0.0 +imap'):
            self.assertEqual(addons.install_binary(self.root, 'himalaya', sp)['action'], 'installed')
            self.assertEqual(addons.install_binary(self.root, 'himalaya', sp)['action'], 'present')
        with patch.object(addons, 'target_name', return_value='x86_64-linux'), patch.object(addons, 'run', return_value='himalaya v4.0.0'):
            with self.assertRaisesRegex(ValueError, 'unexpected version'): addons.install_binary(self.root, 'himalaya', sp)

    def prepare_host(self):
        home, source, cli = self.root / 'home', self.root / 'source', self.root / 'hermes'
        home.mkdir(); (home / 'config.yaml').write_text('model: unchanged\n'); (home / 'state').mkdir()
        (home / 'state/private.json').write_bytes(b'private-state'); cli.write_bytes(b'not executed')
        manifest = json.loads(addons.MANIFEST.read_text())
        for ident in manifest['base_skills'] + manifest['account_skills']:
            p = source / (('optional-skills/' + ident.removeprefix('official/')) if ident.startswith('official/') else ('skills/category/' + ident))
            p.mkdir(parents=True); (p / 'SKILL.md').write_text(ident)
        return home, source, cli, manifest

    def test_all_installs_and_preflight_guard(self):
        home, source, cli, manifest = self.prepare_host()
        args, calls = argparse.Namespace(home=home, source=source, hermes=cli, part='all', apply=True), []
        def fake_run(argv, **kw):
            calls.append(argv)
            if argv[0] == 'git': return manifest['hermes_commit'] if 'rev-parse' in argv else ''
            if argv[1:3] == ['skills', 'install']:
                t = home / 'skills/category' / argv[3].rsplit('/', 1)[-1] / 'SKILL.md'; t.parent.mkdir(parents=True, exist_ok=True); t.write_text(argv[3])
            return sys.executable if argv[1:3] == ['pm', 'environment'] else ''
        with patch.object(addons, 'run', side_effect=fake_run), patch.object(addons, 'install_mail', return_value={'accounts': 'pending_user_authorization'}) as mail, contextlib.redirect_stdout(io.StringIO()):
            rec = addons.install(args)
            self.assertEqual((rec['status'], len(rec['results']), rec['documents_python']), ('complete', len(manifest['base_skills']) + len(manifest['account_skills']), sys.executable))
            mail.assert_called_once(); self.assertTrue(any(a[1:4] == ['pm', 'install', 'chromium'] for a in calls))
        self.assertEqual((home / 'state/private.json').read_bytes(), b'private-state')
        addons.source_skill(source, manifest['account_skills'][0]).unlink(); calls.clear()
        with patch.object(addons, 'run', side_effect=fake_run), self.assertRaisesRegex(ValueError, 'missing'): addons.install(args)
        self.assertFalse(any(a[1:3] == ['skills', 'install'] for a in calls))

    def test_main_and_root_forwarding_and_partial_failure(self):
        sys.path.insert(0, str(ROOT / 'hermes-integration')); self.addCleanup(lambda: sys.path.remove(str(ROOT / 'hermes-integration')))
        sp = importlib.util.spec_from_file_location('addons_entry_check', ROOT / 'hermes-integration/install.py')
        inst = importlib.util.module_from_spec(sp); sp.loader.exec_module(inst)
        events, fake = [], Mock(); fake.install.side_effect = lambda o: events.append(('addons', o.part, o.apply))
        with patch.dict(sys.modules, {'addons': fake}), patch.object(inst, 'install', side_effect=lambda *a: events.append(('soul',))), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual((inst.main(['--home', str(self.root), '--service-mode', 'portable']), list(events)), (0, [('addons', 'all', False), ('soul',), ('addons', 'all', True)]))
            events.clear(); self.assertEqual((inst.main(['--addons', 'none']), list(events)), (0, [('soul',)]))
            events.clear(); fake.install.side_effect = ValueError('incompatible'); self.assertEqual((inst.main([]), list(events)), (1, []))
            fake.install.side_effect = [None, RuntimeError('download failed')]; self.assertEqual((inst.main([]), list(events)), (1, [('soul',)]))
        cmd = [sys.executable, '-S', str(ROOT / 'install.py'), '--hermes']
        self.assertIn('--addons', subprocess.run([*cmd, '--help'], capture_output=True, text=True, check=True).stdout)
        missing = self.root / 'unconfigured-home'
        failed = subprocess.run([*cmd, '--home', str(missing)], capture_output=True, text=True)
        self.assertEqual(failed.returncode, 1); self.assertIn('existing configured Hermes', failed.stderr); self.assertFalse(missing.exists())
        home, source, cli, manifest = self.prepare_host()
        args = argparse.Namespace(home=str(home), source=str(source), hermes=str(cli), part='base', apply=False)
        def fail_run(argv, **kw):
            if argv[0] == 'git': return manifest['hermes_commit'] if 'rev-parse' in argv else ''
            raise RuntimeError('simulated install failure')
        with patch.object(addons, 'run', side_effect=fail_run), contextlib.redirect_stdout(io.StringIO()):
            addons.install(args); self.assertEqual(sorted(p.name for p in home.iterdir()), ['config.yaml', 'state'])
            args.apply = True
            with self.assertRaisesRegex(RuntimeError, 'simulated install failure'): addons.install(args)
        recs = list((home / 'backups').glob('*/receipt.json'))
        self.assertEqual(len(recs), 1); self.assertTrue(json.loads(recs[0].read_text())['status'].startswith('failed'))
        self.assertEqual((home / 'state/private.json').read_bytes(), b'private-state'); self.assertFalse((home / '.xiaonuan-addons.lock').exists())
        with patch.object(addons, 'run', return_value='wrong revision'), self.assertRaisesRegex(ValueError, 'revision differs'): addons.install(args)


if __name__ == '__main__': unittest.main()
