"""Exercise both real CLIs in temporary profiles. No chat requests or API keys needed."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = ("codex", "claude")


def smoke(folder):
    source = folder / "圖像 review"
    source.mkdir()
    for name in ("plugins", ".claude-plugin", ".agents"):
        shutil.copytree(
            ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__")
        )
    shutil.copyfile(ROOT / "install.py", source / "install.py")
    plugin = source / "plugins/figure-audit"
    version = json.loads(
        (plugin / ".codex-plugin/plugin.json").read_text(encoding="utf-8")
    )["version"]
    for path in ("home", *CLIENTS):
        (folder / path).mkdir()
    env = dict(
        os.environ,
        HOME=str(folder / "home"),
        PYTHONUTF8="1",
        CODEX_HOME=str(folder / "codex"),
        CLAUDE_CONFIG_DIR=str(folder / "claude"),
        CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
    )
    for key in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "CODEX_API_KEY",
    ):
        env.pop(key, None)

    def run(*args):
        subprocess.run(list(args), cwd=folder, env=env, check=True, timeout=150)

    python = [sys.executable, "-B"]
    installer = [*python, source / "install.py"]
    run(*installer, "both", "--check")
    for client in CLIENTS:
        cache = folder / client / "plugins/cache/lab-figure-tools/figure-audit"
        if cache.exists():
            raise RuntimeError("--check must not install a plugin")
        run(*installer, client)
        installed = cache / version
        for file in plugin.rglob("*"):
            if (
                file.is_file()
                and file.suffix != ".pyc"
                and (installed / file.relative_to(plugin)).read_bytes()
                != file.read_bytes()
            ):
                raise RuntimeError(f"Wrong cached plugin file: {file.name}")
        scripts = installed / "skills/screen-figures/scripts"
        extra = folder / (client + "-geometry")
        run(
            *python,
            scripts / "audit.py",
            ROOT / "samples/geometry",
            "--cross-geometry",
            "guarded",
            "--out",
            extra,
        )
        (candidate,) = json.loads((extra / "report.json").read_bytes())["findings"]
        if candidate.get("method") != "cross_geometry" or not candidate["mirror"]:
            raise RuntimeError(f"{client}: geometric overlap missing")
        run(*python, scripts / "review.py", "verify", extra)
        flow = folder / (client + "-flow")
        run(
            *python,
            scripts / "audit.py",
            ROOT / "samples/flow",
            "--cross-review",
            "facs",
            "--out",
            flow,
        )
        data = json.loads((flow / "report.json").read_bytes())
        (hit,) = data["findings"]
        if (hit.get("method"), hit["a"], hit["b"]) != (
            "flow_windows",
            "I001",
            "I002",
        ) or not hit["support"]:
            raise RuntimeError(f"{client}: unexpected flow cytometry evidence")
        run(*python, scripts / "review.py", "verify", flow)
        print(f"{client}: FACS A/B with support, independent C clear")
        for sample, method, mode, counter in [
            ("mirrored", "western_lane", "western", "review_western_hits"),
            ("scaled", "western_windows", "western", "review_western_hits"),
            ("edge", "western_lane", "western-deep", "review_lane_hits"),
            ("texture", "western_strip", "western-texture", "review_extra_hits"),
            ("reverse", "western_windows", "western-deep", "review_reverse_hits"),
        ]:
            dest = folder / f"{client}-western-{sample}"
            run(
                *python,
                scripts / "audit.py",
                ROOT / "samples/western-blot" / sample,
                "--cross-review",
                mode,
                "--out",
                dest,
            )
            data = json.loads((dest / "report.json").read_bytes())
            (hit,) = data["findings"]
            if (hit.get("method"), hit["a"], hit["b"]) != (
                method,
                "I001",
                "I002",
            ) or data["coverage"][counter] != 1:
                raise RuntimeError(f"{client}: missing {sample} Western blot evidence")
            run(*python, scripts / "review.py", "verify", dest)
            print(f"{client} {sample}: verified {method} on A/B, C clear")
        report = folder / f"{client} 報告"
        run(
            *python,
            scripts / "audit.py",
            ROOT / "samples/mice.pdf",
            "--mode",
            "detailed",
            "--mouse",
            "--out",
            report,
        )
        subprocess.run(
            [*python, scripts / "history.py", "--help"],
            cwd=folder,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=60,
        )
        run(
            *python,
            scripts / "review.py",
            "verify",
            report,
            "--sources",
            ROOT / "samples/mice.pdf",
        )
        run(
            *python,
            scripts / "review.py",
            "summarize",
            report,
            "--sheet",
            report / "review.csv",
            "--out",
            folder / (client + "-decisions.json"),
        )
        database = folder / (client + "-catalog.sqlite")
        run(*python, scripts / "catalog.py", "--db", database, "add", report)
        run(
            *python,
            scripts / "catalog.py",
            "--db",
            database,
            "find",
            report,
            "--out",
            folder / (client + "-query"),
        )
        data = json.loads((report / "report.json").read_text(encoding="utf-8"))
        if (
            not (report / "index.html").is_file()
            or not (report / "index.en.html").is_file()
            or data["version"] != version
            or data["coverage"]["assets"] != 3
            or not any(
                hit["a"] == "I001" and hit["b"] == "I002" and hit.get("mirror")
                for hit in data["findings"]
            )
        ):
            raise RuntimeError(f"{client}: missing mirrored A/B sample finding")
        print(
            f"{client} {version}: cached files, geometric overlap, history CLI, evidence, review CSV, HTML and A/B mirror verified",
            flush=True,
        )

    try:
        run(*installer, "both")
    except subprocess.CalledProcessError:
        # Record only the isolated, test-created marketplaces on a failed reinstall.
        for app in CLIENTS:
            run(shutil.which(app), "plugin", "marketplace", "list", "--json")
        raise
    other = folder / "other"
    shutil.copytree(source, other)
    blocked = subprocess.run(
        [*python, other / "install.py", "claude"],
        cwd=folder,
        env=env,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if not blocked.returncode or b"source conflict" not in blocked.stderr:
        raise RuntimeError("A second checkout must not replace the original source")
    run(*installer, "both", "--check")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="fa-") as tmp:
        smoke(Path(tmp).resolve())
