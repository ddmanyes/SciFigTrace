"""Install the local plugin through the host CLI. Never edit host settings directly."""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARKET = "lab-figure-tools"
ID = "figure-audit@" + MARKET
PLUGIN = ROOT / "plugins/figure-audit"
SCRIPTS = PLUGIN / "skills/screen-figures/scripts"


def package_version(apps):
    files = [
        PLUGIN / "skills" / name / "SKILL.md"
        for name in ("screen-figures", "compare-publications")
    ]
    files.extend(
        [
            SCRIPTS / "audit.py",
            SCRIPTS / "history.py",
            SCRIPTS / "catalog.py",
            SCRIPTS / "review.py",
        ]
    )
    versions = set()
    for app in apps:
        folder = ".agents/plugins" if app == "codex" else ".claude-plugin"
        files.append(ROOT / folder / "marketplace.json")
        files.append(PLUGIN / f".{app}-plugin" / "plugin.json")
    for path in files:
        try:
            if not path.is_file():
                raise ValueError("missing file")
            if path.suffix == ".json":
                info = json.loads(path.read_text(encoding="utf-8"))
                if path.name == "plugin.json":
                    versions.add(info["version"])
                    if info["name"] != "figure-audit":
                        raise ValueError("plugin name")
                elif info["name"] != MARKET:
                    raise ValueError("marketplace name")
        except (KeyError, TypeError, ValueError, OSError) as exc:
            sys.exit(
                f"Incomplete package / 套件不完整。Download the full ZIP including hidden folders. "
                f"請完整解壓含隱藏資料夾的 ZIP。\n{path.relative_to(ROOT).as_posix()} ({exc})"
            )
    if len(versions) != 1:
        sys.exit("Plugin version mismatch / 外掛版本不一致。")
    return versions.pop()


def check_runtime(version):
    probes = [
        (SCRIPTS / "audit.py", "--version"),
        (SCRIPTS / "history.py", "--help"),
        (SCRIPTS / "catalog.py", "--help"),
        (SCRIPTS / "review.py", "--help"),
    ]
    runners = []
    if sys.version_info >= (3, 11):  # noqa: UP036 - older launchers can use uv
        runners.append([sys.executable, "-B"])
    if shutil.which("uv"):
        runners.append([shutil.which("uv"), "run", "--no-project", "--script"])
    error = ""
    for runner in runners:
        if len(runner) > 2:
            print(
                "Checking uv. Initial setup may download dependencies. 首次準備可能下載套件。",
                flush=True,
            )
        for script, flag in probes:
            run = subprocess.run(
                [*runner, str(script), flag],
                check=False,
                capture_output=True,
                encoding="utf-8",
                errors="replace",
            )
            if run.returncode or (
                flag == "--version" and run.stdout.strip() != version
            ):
                error = run.stderr[-500:]
                break
        else:
            print("Runtime OK / 執行環境可用", runner[0], flush=True)
            return
    sys.exit(
        "Runtime unavailable / 無法啟動。Use Python 3.11+ with "
        "python -m pip install -r requirements.txt or check uv.\n" + error
    )


def host_list(app, *, markets=False):
    sub = ["marketplace"] if markets else []
    command = [shutil.which(app), "plugin", *sub, "list", "--json"]
    result = subprocess.run(
        command, check=False, capture_output=True, encoding="utf-8", errors="replace"
    )
    if not result.returncode:
        try:
            rows = json.loads(result.stdout)
            if app == "codex":
                rows = rows["marketplaces" if markets else "installed"]
            if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
                return rows
        except (ValueError, TypeError, KeyError):
            pass
    sys.exit(
        f"Cannot verify / 無法核對 {app} plugin {' '.join(sub)} list --json. "
        f"Check the CLI version / 請檢查 CLI 版本。\n{result.stderr[-400:]}"
    )


def registered(app):
    found = False
    for row in host_list(app, markets=True):
        if row.get("name") != MARKET:
            continue
        if app == "codex":
            # Codex 0.179 on Windows sometimes lists only name and root.
            # An explicit remote source must never be treated as a local one.
            source = row.get("marketplaceSource")
            if "marketplaceSource" not in row:
                local = row.get("root")
            elif isinstance(source, dict) and source.get("sourceType") == "local":
                local = source.get("source")
            else:
                local = None
        else:
            local = row.get("path") if row.get("source") == "directory" else None
        # Windows hosts may return the extended-length spelling of the
        # same directory. Compare actual directory identities, not strings.
        try:
            same = (
                isinstance(local, str)
                and Path(local).is_absolute()
                and ROOT.samefile(local)
            )
        except (OSError, ValueError):
            same = False
        if not same:
            sys.exit(
                f"{app}: {MARKET} source conflict / 同名市集來源不同。"
                f"Run {app} plugin marketplace list and use the original folder. 請沿用原資料夾。"
            )
        found = True
    return found


def verify(app, version):
    key = "pluginId" if app == "codex" else "id"
    for entry in host_list(app):
        if entry.get(key) != ID or entry.get("enabled") is not True:
            continue
        if app == "claude" and entry.get("scope") != "user":
            continue
        current = entry.get("folderVersion") or entry.get("version")
        if current == version:
            return
    sys.exit(
        f"Cannot verify enabled {ID} {version}. 無法確認外掛已啟用或版本正確。"
        f"Check / 請檢查 {app} plugin list --json"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=["codex", "claude", "both"])
    p.add_argument(
        "--check",
        action="store_true",
        help="Check prerequisites and marketplace sources without registering or installing plugins.",
    )
    args = p.parse_args()
    apps = ["codex", "claude"] if args.target == "both" else [args.target]
    missing = [a for a in apps if not shutil.which(a)]
    if missing:
        sys.exit(
            "CLI not found / 找不到指令 "
            + ", ".join(missing)
            + "。Install the CLI or choose one target / 可改用單一安裝目標。"
        )
    version = package_version(apps)
    check_runtime(version)
    existing = {app: registered(app) for app in apps}
    if args.check:
        print("Preflight passed / 安裝前檢查通過", version, ", ".join(apps))
        return
    done = []
    for a in apps:
        steps = [] if existing[a] else [["marketplace", "add", str(ROOT)]]
        # A repeat Claude install may exit zero without updating its version record.
        # Only refresh an existing user installation from the checked local source.
        action = "add" if a == "codex" else "install"
        if (
            a == "claude"
            and existing[a]
            and any(
                row.get("id") == ID
                and row.get("scope") == "user"
                and row.get("enabled") is True
                and row.get("version")
                and row["version"] != version
                for row in host_list(a)
            )
        ):
            action = "update"
        steps.append([action, ID])
        for tail in steps:
            cmd = [shutil.which(a), "plugin", *tail]
            r = subprocess.run(cmd, check=False)
            if r.returncode:
                sys.exit(
                    f"{a} failed / 操作未完成。Verified / 已核對 {done}。See README."
                )
        verify(a, version)
        done.append(a)
    print(
        "Verified / 已安裝並核對",
        version,
        ", ".join(done),
        "\nKeep this folder and restart the host. 請保留本資料夾並啟動新工作階段。",
    )


if __name__ == "__main__":
    main()
