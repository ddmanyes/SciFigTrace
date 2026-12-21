"""Black-box checks for the installer. Real hosts run in tests/host_smoke.py."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix", "shell command stubs use /bin/sh")
class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            CODEX_HOME=str(self.home / "codex"),
            CLAUDE_CONFIG_DIR=str(self.home / "claude"),
            PYTHONUTF8="1",
            UV_OFFLINE="1",
            UV_CACHE_DIR=str(self.home / "uv"),
            UV_PYTHON_DOWNLOADS="never",
            PATH=str(self.home),
        )
        # A CLI stub with a side effect lets us detect even a partial installation.
        for name in ("codex", "claude", "uv"):
            stub = self.home / name
            stub.write_text(
                '#!/bin/sh\necho "$@" >> "$HOME/' + name + '.log"\nexit 0\n'
            )
            stub.chmod(0o755)

    def invoke(self, *args, root=ROOT, bare=False):
        python = sys.executable
        if bare:
            import venv

            venv.create(self.home / "bare", with_pip=False)
            python = self.home / "bare/bin/python"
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
        (self.home / "uv").write_text("#!/bin/sh\nexit 1\n")
        run = self.invoke("both", bare=True)
        self.assertNotEqual(run.returncode, 0, run.stdout)
        self.assertIn("requirements.txt", run.stderr)
        self.assertFalse(list(self.home.glob("*.log")))

    def test_conflicting_second_host_source_leaves_both_unchanged(self):
        for app, payload in [
            ("codex", '{"marketplaces":[]}'),
            (
                "claude",
                '[{"name":"lab-figure-tools","source":"directory","path":"/elsewhere"}]',
            ),
        ]:
            (self.home / app).write_text(
                '#!/bin/sh\nif [ "$*" = "plugin marketplace list --json" ]; then\n'
                f"echo '{payload}'\nelse\necho changed >> \"$HOME/changes\"\nfi\n"
            )
        run = self.invoke("both")
        self.assertFalse((self.home / "changes").exists())
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("claude", run.stderr)
        self.assertIn("lab-figure-tools", run.stderr)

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
        (self.home / "codex").write_text("""#!/bin/sh
case "$*" in
"plugin marketplace list --json") echo '{"marketplaces":[]}' ;;
"plugin list --json") echo '{"installed":[{"pluginId":"figure-audit@lab-figure-tools","version":"0.4.1","enabled":false}]}' ;;
esac
""")
        run = self.invoke("codex")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("codex plugin list", run.stderr)
