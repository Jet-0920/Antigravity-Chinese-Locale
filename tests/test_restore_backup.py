"""CLI regression tests for --restore, without touching a real installation."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy_chinese.py"
UNPACKED_ICON = b"official icon"


def write_asar(path, unpacked):
    """Write a minimal ASAR (Pickle headers, JSON file table and a packed file)."""
    payload = b'{"name":"restore-fixture"}'
    files = {"package.json": {"size": len(payload), "offset": "0"}}
    if unpacked:
        files["assets"] = {"files": {
            "icon.ico": {"size": len(UNPACKED_ICON), "unpacked": True},
        }, "unpacked": True}
    encoded = json.dumps({"files": files}).encode("utf-8")
    padding = bytes(-len(encoded) % 4)
    header = struct.pack("<II", 4 + len(encoded) + len(padding), len(encoded))
    header += encoded + padding
    path.write_bytes(struct.pack("<II", 4, len(header)) + header + payload)


def snapshot(root):
    """Include empty directories and file bytes in the no-writes assertions."""
    return {
        path.relative_to(root).as_posix(): None if path.is_dir() else path.read_bytes()
        for path in root.rglob("*")
    }


class RestoreBackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.resources = self.root / "resources"
        self.resources.mkdir()
        self.home = self.root / "home"
        self.swarm = self.home / ".gemini/config/plugins/swarm/sidecars/swarm_board"
        self.swarm.mkdir(parents=True)
        (self.swarm / "app.js").write_bytes(b"localized swarm")
        (self.swarm / "app.js.bak").write_bytes(b"original swarm")
        self.live = self.resources / "app.asar"
        self.live.write_bytes(b"localized archive")
        self.backup = self.resources / "app.asar.bak"
        self.live_dir = self.resources / "app.asar.unpacked"
        self.live_dir.mkdir()
        (self.live_dir / "old.ico").write_bytes(b"localized icon")
        self.backup_dir = self.resources / "app.asar.bak.unpacked"
        self.hot_files = [self.resources / name for name in
                          ("i18n_live.json", "i18n_runner_live.js")]
        for path in self.hot_files:
            path.write_bytes(b"localized live source")

    def restore(self, dry_run=False):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                   PYTHONIOENCODING="utf-8")
        cmd = [sys.executable, str(SCRIPT), "--restore", "--offline",
               "--resources-dir", str(self.resources)]
        if dry_run:
            cmd.append("--dry-run")
        return subprocess.run(cmd, env=env, capture_output=True,
                              encoding="utf-8", timeout=15)

    def assert_rejected_without_writes(self, diagnostic):
        before = snapshot(self.root)
        for dry_run in (True, False):
            with self.subTest(dry_run=dry_run):
                result = self.restore(dry_run)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("已还原官方原版文件", result.stdout)
                self.assertEqual(snapshot(self.root), before)

    def test_missing_companion_directory(self):
        write_asar(self.backup, unpacked=True)
        self.assert_rejected_without_writes("assets/icon.ico")

    def test_incomplete_companion_directory(self):
        write_asar(self.backup, unpacked=True)
        self.backup_dir.mkdir()
        self.assert_rejected_without_writes("assets/icon.ico")

    def test_truncated_required_file(self):
        write_asar(self.backup, unpacked=True)
        asset = self.backup_dir / "assets" / "icon.ico"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(UNPACKED_ICON[:-1])
        self.assert_rejected_without_writes("size does not match")

    def test_complete_backup_restores_archive_and_companion(self):
        write_asar(self.backup, unpacked=True)
        asset = self.backup_dir / "assets" / "icon.ico"
        asset.parent.mkdir(parents=True)
        asset.write_bytes(UNPACKED_ICON)
        before = snapshot(self.root)
        dry = self.restore(dry_run=True)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertEqual(snapshot(self.root), before)

        result = self.restore()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("已还原官方原版文件", result.stdout)
        self.assertEqual(self.live.read_bytes(), self.backup.read_bytes())
        self.assertEqual(snapshot(self.live_dir), snapshot(self.backup_dir))
        self.assertEqual(asset.read_bytes(), UNPACKED_ICON)
        for path in self.hot_files:
            self.assertFalse(path.exists())
        self.assertEqual((self.swarm / "app.js").read_bytes(), b"original swarm")

    def test_fully_packed_backup_needs_no_companion(self):
        write_asar(self.backup, unpacked=False)
        before = snapshot(self.root)
        dry = self.restore(dry_run=True)
        self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
        self.assertEqual(snapshot(self.root), before)
        self.assertFalse(self.backup_dir.exists())
        result = self.restore()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.live.read_bytes(), self.backup.read_bytes())
        self.assertEqual((self.live_dir / "old.ico").read_bytes(), b"localized icon")


if __name__ == "__main__":
    unittest.main()
