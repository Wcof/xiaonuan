"""Isolated tests for xiaonuan_core.portable: mirror, history, rollback, guards, and export."""
import hashlib, json, os, stat, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from xiaonuan_core import archive, portable, profile, state

SCRATCH = ROOT / '.tmp/soul-regression'; SCRATCH.mkdir(parents=True, exist_ok=True)


class PortableTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='portable-', dir=SCRATCH); self.addCleanup(tmp.cleanup)
        self.work, self.home = Path(tmp.name), Path(tmp.name) / 'personal'
        self.home.mkdir(mode=0o700)
        with state.locked(self.home, profile.LOCAL_OWNER) as spath: state.write(spath, state.read(spath))
        profile.configure(self.home, 'adopt', 'alma-bot', owner=profile.LOCAL_OWNER, persona=ROOT / 'config/persona.example.json')

    def test_pull_history_rollback_and_empty_guard(self):
        r1 = portable.pull_write(self.home, source='alma-bot', soul='# Soul v1\n温柔坦诚。', memory='# Memory v1\n喜欢先说结论。',
                                 day_memory={'2026-12-30': '完成方案讨论', '2026-12-31': '开始实施中间层'}, now=1767168000.0)
        self.assertEqual((set(r1['updated']), r1['snapshots']), ({'soul', 'memory', 'day_memory:2026-12-30', 'day_memory:2026-12-31'}, []))
        r2 = portable.pull_write(self.home, source='alma-bot', soul='# Soul v1\n温柔坦诚。', now=1767168010.0)
        self.assertEqual((r2['unchanged'], r2['updated']), (['soul'], []))
        r_empty = portable.pull_write(self.home, source='alma-bot', soul='(empty)', memory='   ', now=1767168020.0)
        self.assertEqual(set(r_empty['skipped_empty']), {'soul', 'memory'})
        self.assertIn('Soul v1', portable.read_bundle(self.home)['soul'])

        r3 = portable.pull_write(self.home, source='alma-bot', soul='# Soul v2\n被宿主自动改坏', now=1767168030.0)
        snap_id = r3['snapshots'][0]['id']
        self.assertEqual([h['id'] for h in portable.list_history(self.home, 'soul')], [snap_id])
        rb = portable.rollback(self.home, 'soul', snap_id, now=1767168040.0)
        self.assertTrue(rb['rolled_back'] and rb['previous_archived_as'])
        self.assertIn('Soul v1', portable.read_bundle(self.home)['soul'])
        self.assertEqual(len(portable.list_history(self.home, 'soul')), 2)

        (self.home / 'portable/MEMORY.md').write_text('# Memory v2\n核心手动优化。', encoding='utf-8')
        bundle = portable.read_bundle(self.home, sync_manual=True, now=1767168050.0)
        self.assertEqual((bundle['manifest']['memory']['source'], bundle['manifest']['memory']['revision']), ('core-manual', 2))
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE((self.home / 'portable').stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((self.home / 'portable/SOUL.md').stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE((self.home / 'portable/manifest.json').stat().st_mode), 0o600)

    def test_day_memory_isolation_from_core_archive_and_export(self):
        with state.locked(self.home, profile.LOCAL_OWNER, existing=True) as spath:
            st = state.read(spath)
            st['companion'] = {'memories': {'项目': {'text': '小暖中间层', 'kind': 'experience', 'updated_at': 100}},
                               'need': 'auto', 'followups': {}, 'last_contact': None, 'archive': archive.empty()}
            archive.changed(st['companion'], 'remember', '项目', 100); state.write(spath, st)
            before_archive = st['companion']['archive']
        portable.pull_write(self.home, source='alma-bot', soul='# Soul', memory='# Memory', day_memory={'2026-12-31': '今天完成了每日笔记'}, now=1767168100.0)
        with state.locked(self.home, profile.LOCAL_OWNER, existing=True) as spath:
            self.assertEqual(state.read(spath)['companion']['archive'], before_archive)

        dest = self.work / 'backup-2026-12-31'
        res = portable.export_profile(self.home, dest)
        self.assertTrue(res['exported'] and '未脱敏' in res['note'])
        bmanifest = json.loads((dest / 'backup-manifest.json').read_text(encoding='utf-8'))
        for rel, sha in bmanifest['files'].items():
            self.assertEqual(hashlib.sha256((dest / rel).read_bytes()).hexdigest(), sha)
        self.assertTrue({'portable/SOUL.md', 'portable/MEMORY.md', 'portable/day_memory/2026-12-31.md'} <= set(bmanifest['files']))
        with self.assertRaises(FileExistsError): portable.export_profile(self.home, dest)
        with self.assertRaises(ValueError): portable.export_profile(self.home, self.home / 'nested-backup')
        if os.name != 'nt':
            alias = self.work / 'alias-home'; alias.symlink_to(self.home)
            with self.assertRaises(ValueError): portable.export_profile(self.home, alias / 'inside-via-symlink-parent')

    def test_corruption_symlink_and_limits_rejected(self):
        portable.pull_write(self.home, source='alma-bot', soul='# Valid', day_memory={'2026-12-31': 'ok'}, now=1767168000.0)
        for fn in (lambda: portable.pull_write(self.home, source='alma-bot', day_memory={'2026-02-30': 'bad'}),
                   lambda: portable.pull_write(self.home, source='alma-bot', soul='x' * (portable.MAX_DOC_BYTES + 1)),
                   lambda: portable.rollback(self.home, 'soul', '../evil')):
            with self.assertRaises(ValueError): fn()
        mpath = self.home / 'portable/manifest.json'
        bad_manifest = json.loads(mpath.read_text(encoding='utf-8'))
        bad_manifest['day_memory']['2026-12-31']['bytes'] = portable.MAX_DAY_BYTES + 1
        with self.assertRaises(ValueError): portable.validate_manifest(bad_manifest)
        mpath.write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError): profile.load(self.home)
        self.assertEqual(mpath.read_text(encoding='utf-8'), '{broken')


if __name__ == '__main__':
    unittest.main()
