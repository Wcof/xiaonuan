#!/usr/bin/env python3
"""Isolated installer failure/data-preservation checks; never runs a real host."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("addons", ROOT / "hermes-integration/addons.py")
addons = importlib.util.module_from_spec(spec)
spec.loader.exec_module(addons)


class AddonsChecks(unittest.TestCase):
    def setUp(self):
        parent = ROOT / ".tmp" / "soul-regression"
        parent.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="addons-check-", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def archive(self, kind="file"):
        path = self.root / "release.tgz"
        with tarfile.open(path, "w:gz") as archive:
            member = tarfile.TarInfo("himalaya")
            if kind == "link":
                member.type = tarfile.SYMTYPE
                member.linkname = "../../outside"
                archive.addfile(member)
            else:
                member.size = 4
                archive.addfile(member, io.BytesIO(b"test"))
                extra = tarfile.TarInfo("../../outside")
                extra.size = 3
                archive.addfile(extra, io.BytesIO(b"bad"))
        return path

    def test_existing_data_is_not_overwritten(self):
        path = self.root / "private.txt"
        self.assertEqual(addons.atomic_new_or_equal(path, b"mine"), "installed")
        before = path.stat().st_mtime_ns
        self.assertEqual(addons.atomic_new_or_equal(path, b"mine"), "present")
        self.assertEqual(path.stat().st_mtime_ns, before)
        with self.assertRaises(ValueError):
            addons.atomic_new_or_equal(path, b"other")
        self.assertEqual(path.read_bytes(), b"mine")

    def test_symlink_parent_is_refused(self):
        original = self.root / "outside"
        original.mkdir()
        link = self.root / "link"
        link.symlink_to(original, target_is_directory=True)
        with self.assertRaises(ValueError):
            addons.atomic_new_or_equal(link / "secret", b"bad")
        self.assertEqual(list(original.iterdir()), [])

    def test_hash_and_archive_boundary(self):
        path = self.archive()
        with self.assertRaises(ValueError):
            addons.verified_binary(path, "0" * 64, "himalaya")
        self.assertEqual(addons.verified_binary(path, addons.digest(path.read_bytes()), "himalaya"), b"test")
        self.assertFalse((self.root.parent / "outside").exists())
        path = self.archive("link")
        with self.assertRaises(ValueError):
            addons.verified_binary(path, addons.digest(path.read_bytes()), "himalaya")

    def test_lock_released_on_failure_and_exclusive(self):
        with self.assertRaisesRegex(RuntimeError, "stop"):
            with addons.install_lock(self.root):
                with self.assertRaises(FileExistsError):
                    with addons.install_lock(self.root):
                        self.fail("second writer entered")
                raise RuntimeError("stop")
        self.assertFalse((self.root / ".xiaonuan-addons.lock").exists())

    def test_targets(self):
        self.assertEqual(addons.target_name("Windows", "AMD64"), "x86_64-windows")
        self.assertEqual(addons.target_name("Darwin", "arm64"), "aarch64-darwin")
        self.assertEqual(addons.target_name("Linux", "aarch64"), "aarch64-linux")
        with self.assertRaises(ValueError):
            addons.target_name("Windows", "arm64")

    def test_command_failure_is_not_success(self):
        with self.assertRaises(RuntimeError):
            addons.run([sys.executable, "-c", "raise SystemExit(7)"])

    def test_binary_repeat_install_and_version_mismatch(self):
        path = self.archive()
        store = self.root / "tools/xiaonuan-addons/himalaya-3.0.0"
        store.mkdir(parents=True)
        (store / "himalaya.x86_64-linux.tgz").write_bytes(path.read_bytes())
        spec = {"version": "3.0.0", "sha256": {"x86_64-linux": addons.digest(path.read_bytes())}}
        with patch.object(addons, "target_name", return_value="x86_64-linux"), patch.object(addons, "run", return_value="himalaya v3.0.0 +imap"):
            self.assertEqual(addons.install_binary(self.root, "himalaya", spec)["action"], "installed")
            self.assertEqual(addons.install_binary(self.root, "himalaya", spec)["action"], "present")
        with patch.object(addons, "target_name", return_value="x86_64-linux"), patch.object(addons, "run", return_value="himalaya v4.0.0"):
            with self.assertRaisesRegex(ValueError, "unexpected version"):
                addons.install_binary(self.root, "himalaya", spec)

    def prepare_host(self):
        home = self.root / "home"
        source = self.root / "source"
        home.mkdir()
        (home / "config.yaml").write_text("model: unchanged\n")
        (home / "state").mkdir()
        (home / "state" / "private.json").write_bytes(b'private-state')
        cli = self.root / "hermes"
        cli.write_bytes(b"not executed")
        manifest = json.loads(addons.MANIFEST.read_text())
        for identifier in manifest["base_skills"]:
            path = source / ("optional-skills" if identifier.startswith("official/") else "skills")
            path /= identifier.removeprefix("official/") if identifier.startswith("official/") else "category/" + identifier
            path.mkdir(parents=True)
            (path / "SKILL.md").write_text(identifier)
        return home, source, cli, manifest

    def test_plan_no_writes_revision_guard_and_partial_failure(self):
        home, source, cli, manifest = self.prepare_host()
        args = argparse.Namespace(home=str(home), source=str(source), hermes=str(cli), part="base", apply=False)
        def fake_run(argv, **kwargs):
            if argv[0] == "git":
                return manifest["hermes_commit"] if "rev-parse" in argv else ""
            raise RuntimeError("simulated install failure")
        with patch.object(addons, "run", side_effect=fake_run), contextlib.redirect_stdout(io.StringIO()):
            addons.install(args)
            self.assertEqual(sorted(p.name for p in home.iterdir()), ["config.yaml", "state"])
            args.apply = True
            with self.assertRaisesRegex(RuntimeError, "simulated install failure"):
                addons.install(args)
        receipts = list((home / "backups").glob("*/receipt.json"))
        self.assertEqual(len(receipts), 1)
        self.assertTrue(json.loads(receipts[0].read_text())["status"].startswith("failed"))
        self.assertEqual((home / "state" / "private.json").read_bytes(), b"private-state")
        self.assertEqual((home / "config.yaml").read_text(), "model: unchanged\n")
        self.assertFalse((home / ".xiaonuan-addons.lock").exists())
        with patch.object(addons, "run", return_value="wrong revision"):
            with self.assertRaisesRegex(ValueError, "revision differs"):
                addons.install(args)


if __name__ == "__main__":
    unittest.main()
