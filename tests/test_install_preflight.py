"""Exercise the installer CLI using synthetic files, never a real client."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "deploy_chinese.py"
GLOBAL_MAIN = (
    "const electron_1 = require('electron');\n"
    "const utils_1 = require('./utils');\n"
    "electron_1.app.whenReady().then(async () => {});\n"
)
NO_GLOBAL_MAIN = "require('./utils');\n"
PLAIN_UTILS = "exports.ready = function () {};\n"
LEGACY_UTILS = "function setup(win) {\n    win.webContents.setWindowOpenHandler(() => ({}));\n}\n"


def fixture_archive(path, main_js, utils_js):
    contents = []
    tree = {}
    def add(dest, name, raw):
        data = raw.encode()
        dest[name] = {"size": len(data), "offset": str(sum(map(len, contents)))}
        contents.append(data)
    add(tree, "package.json", json.dumps({"name": "preflight-fixture", "description": "x" * 1150}))
    dist = {}
    tree["dist"] = {"files": dist}
    add(dist, "main.js", main_js)
    add(dist, "utils.js", utils_js)
    raw = json.dumps({"files": tree}).encode()
    padded = raw + bytes(-len(raw) % 4)
    header = struct.pack("<II", 4 + len(padded), len(raw)) + padded
    path.write_bytes(struct.pack("<II", 4, len(header)) + header + b"".join(contents))


def snapshot(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() if f.is_file() else None
            for f in root.rglob("*")}


class InstallPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.dist = self.root / "fixture"
        self.dist.mkdir()
        self.resources = self.root / "resources"
        self.resources.mkdir()

    def cli(self, *args):
        env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), PYTHONIOENCODING="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), "--offline", *args],
                              env=env, capture_output=True, encoding="utf-8", timeout=30)

    def dry_run(self):
        return self.cli("--dry-run", "--dist-dir", str(self.dist))

    def assert_rejected(self, result, detail):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(detail, result.stderr)
        self.assertNotIn("关键注入与语法检查通过", result.stdout)
        self.assertNotIn("汉化部署成功", result.stdout)

    def test_empty_dist_is_rejected(self):
        self.assert_rejected(self.dry_run(), "dist/main.js")

    def test_missing_utils_is_rejected(self):
        (self.dist / "main.js").write_text(GLOBAL_MAIN, encoding="utf-8")
        self.assert_rejected(self.dry_run(), "dist/utils.js")

    def test_unrecognized_injection_is_rejected(self):
        (self.dist / "main.js").write_text(NO_GLOBAL_MAIN, encoding="utf-8")
        (self.dist / "utils.js").write_text(PLAIN_UTILS, encoding="utf-8")
        self.assert_rejected(self.dry_run(), "未找到支持的全局或窗口汉化注入入口")

    def test_global_entry_works_without_optional_files(self):
        (self.dist / "main.js").write_text(GLOBAL_MAIN, encoding="utf-8")
        (self.dist / "utils.js").write_text(PLAIN_UTILS, encoding="utf-8")
        before = snapshot(self.root)
        result = self.dry_run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("可选补丁", result.stdout)
        self.assertIn("关键注入与语法检查通过", result.stdout)
        self.assertEqual(snapshot(self.root), before)

    def test_legacy_window_entry_is_preserved(self):
        (self.dist / "main.js").write_text(NO_GLOBAL_MAIN, encoding="utf-8")
        (self.dist / "utils.js").write_text(LEGACY_UTILS, encoding="utf-8")
        result = self.dry_run()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("保留已有窗口注入", result.stdout)

    def test_rejected_install_leaves_resources_and_plugin_unchanged(self):
        fixture_archive(self.resources / "app.asar", NO_GLOBAL_MAIN, PLAIN_UTILS)
        swarm = self.home / ".gemini/config/plugins/swarm/sidecars/swarm_board"
        swarm.mkdir(parents=True)
        (swarm / "app.js").write_bytes(b"existing plugin file")
        (self.resources / "i18n_live.json").write_bytes(b'{"existing": true}')
        for already_backed_up in (False, True):
            with self.subTest(already_backed_up=already_backed_up):
                if already_backed_up:
                    fixture_archive(self.resources / "app.asar.bak", GLOBAL_MAIN, PLAIN_UTILS)
                before = snapshot(self.root)
                for flags in ((), ("--dry-run",)):
                    result = self.cli("--resources-dir", str(self.resources), *flags)
                    self.assert_rejected(result, "未找到支持的全局或窗口汉化注入入口")
                    self.assertEqual(snapshot(self.root), before)


if __name__ == "__main__":
    unittest.main()
