"""Black-box installer failures. Real hosts run separately in tests/host_smoke.py."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Record calls independently of whether a CLI returned success or was usable.
STUB = """import json, sys
from pathlib import Path
base = Path(__file__).parent
name = Path(__file__).stem
cmd = ' '.join(sys.argv[1:])
with (base / (name + '.log')).open('a', encoding='utf-8') as log:
    print(cmd, file=log)
if name == 'uv':
    sys.exit(1)
responses = json.loads((base / (name + '.json')).read_text(encoding='utf-8'))
if cmd in responses:
    print(json.dumps(responses[cmd]))
"""


class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            CODEX_HOME=str(self.home / "codex-home"),
            CLAUDE_CONFIG_DIR=str(self.home / "claude-home"),
            PYTHONUTF8="1",
            UV_OFFLINE="1",
            UV_CACHE_DIR=str(self.home / "uv-cache"),
            UV_PYTHON_DOWNLOADS="never",
            PATH=str(self.home),
            TEST_PYTHON=sys.executable,
        )
        for name in ("codex", "claude", "uv"):
            (self.home / (name + ".py")).write_text(STUB, encoding="utf-8")
            if os.name == "nt":
                (self.home / (name + ".cmd")).write_text(
                    '@echo off\n"%TEST_PYTHON%" -B "%~dpn0.py" %*\n', encoding="ascii"
                )
            else:
                launcher = self.home / name
                launcher.write_text('#!/bin/sh\nexec "$TEST_PYTHON" -B "$0.py" "$@"\n')
                launcher.chmod(0o755)
            self.responses(name)

    def responses(self, name, *, markets=None, plugins=None):
        listing = markets or []
        installed = plugins or []
        data = {
            "plugin marketplace list --json": {"marketplaces": listing}
            if name == "codex"
            else listing,
            "plugin list --json": {"installed": installed}
            if name == "codex"
            else installed,
        }
        (self.home / (name + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def invoke(self, *args, root=ROOT, bare=False):
        python = sys.executable
        if bare:
            venv.create(self.home / "bare", with_pip=False)
            python = (
                self.home
                / "bare"
                / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            )
        return subprocess.run(
            [python, "-B", str(root / "install.py"), *args],
            env=self.env,
            cwd=self.home,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_broken_uv_with_missing_modules_stops_before_host_changes(self):
        run = self.invoke("both", bare=True)
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn("requirements.txt", run.stderr)
        self.assertTrue((self.home / "uv.log").is_file())
        for app in ("codex", "claude"):
            self.assertFalse((self.home / (app + ".log")).exists())

    def test_conflicting_second_host_source_leaves_both_unchanged(self):
        self.responses(
            "claude",
            markets=[
                {
                    "name": "lab-figure-tools",
                    "source": "directory",
                    "path": str(self.home),
                }
            ],
        )
        run = self.invoke("both")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("claude", run.stderr)
        self.assertIn("lab-figure-tools", run.stderr)
        for app in ("codex", "claude"):
            calls = (self.home / (app + ".log")).read_text(encoding="utf-8")
            self.assertEqual(calls.splitlines(), ["plugin marketplace list --json"])

    def test_missing_second_manifest_stops_both_before_any_host_change(self):
        partial = self.home / "partial"
        partial.mkdir()
        shutil.copy(ROOT / "install.py", partial)
        for name in ("plugins", ".agents"):
            shutil.copytree(ROOT / name, partial / name)
        run = self.invoke("both", root=partial)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(".claude-plugin/marketplace.json", run.stderr)
        self.assertFalse(list(self.home.glob("*.log")))

    def test_cli_success_with_disabled_plugin_is_not_a_verified_install(self):
        manifest = ROOT / "plugins/figure-audit/.codex-plugin/plugin.json"
        version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
        self.responses(
            "codex",
            plugins=[
                {
                    "pluginId": "figure-audit@lab-figure-tools",
                    "version": version,
                    "enabled": False,
                }
            ],
        )
        run = self.invoke("codex")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("codex plugin list", run.stderr)
        calls = (self.home / "codex.log").read_text(encoding="utf-8")
        self.assertIn("plugin add figure-audit@lab-figure-tools", calls)

    def test_codex_root_only_registration_is_reusable_only_for_the_same_folder(self):
        for folder, expected in [(ROOT, 0), (self.home, 1)]:
            with self.subTest(folder=folder):
                self.responses(
                    "codex", markets=[{"name": "lab-figure-tools", "root": str(folder)}]
                )
                result = self.invoke("codex", "--check")
                self.assertEqual(result.returncode, expected, result.stderr)
        self.responses(
            "codex",
            markets=[
                {
                    "name": "lab-figure-tools",
                    "root": str(ROOT),
                    "marketplaceSource": {
                        "sourceType": "git",
                        "source": "https://example.org/repo.git",
                    },
                }
            ],
        )
        result = self.invoke("codex", "--check")
        self.assertIn("source conflict", result.stderr)
        self.assertNotEqual(result.returncode, 0)

    def test_claude_upgrade_requires_updated_user_version(self):
        self.responses(
            "claude",
            markets=[dict(name="lab-figure-tools", source="directory", path=str(ROOT))],
            plugins=[
                dict(
                    id="figure-audit@lab-figure-tools",
                    scope="user",
                    version="1.0.0",
                    enabled=True,
                )
            ],
        )
        # The stub acknowledges an update but still reports the old version.
        run = self.invoke("claude")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("claude plugin list", run.stderr)
        calls = (self.home / "claude.log").read_text(encoding="utf8")
        self.assertIn("plugin update figure-audit@lab-figure-tools", calls)
        self.assertNotIn("plugin install ", calls)
