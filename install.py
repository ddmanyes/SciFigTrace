"""Install the local plugin through the host CLI. Never edit host settings directly."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ID = "figure-audit@lab-figure-tools"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=["codex", "claude", "both"])
    args = p.parse_args()
    apps = ["codex", "claude"] if args.target == "both" else [args.target]
    missing = [a for a in apps if not shutil.which(a)]
    if missing:
        sys.exit("找不到指令 " + ", ".join(missing) + "。可改用單一安裝目標。")
    script = ROOT / "plugins/figure-audit/skills/screen-figures/scripts/audit.py"
    probe = subprocess.run(
        [sys.executable, "-B", str(script), "--version"],
        check=False,
        capture_output=True,
        text=True,
    )
    if probe.returncode:
        if not shutil.which("uv"):
            sys.exit("請先安裝 uv 或依 README 安裝 Python 依賴。" + probe.stderr[-350:])
        print(
            "目前 Python 缺少依賴。請用 uv run --no-project --script 執行。初次準備需要網路。"
        )
    done = []
    for a in apps:
        for tail in [
            ["marketplace", "add", str(ROOT)],
            ["add" if a == "codex" else "install", ID],
        ]:
            cmd = [shutil.which(a), "plugin", *tail]
            r = subprocess.run(cmd, check=False)
            if r.returncode:
                sys.exit(
                    f"{a} 操作未完成。已安裝 {done}。請確認是否已存在同名來源，詳見 README。"
                )
        done.append(a)
    print("已安裝 " + ", ".join(done) + "。請保留本資料夾並啟動新工作階段。")


if __name__ == "__main__":
    main()
