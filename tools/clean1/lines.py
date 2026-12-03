"""CLEAN-1: lines by area, for the report's before and after (FIXPLAN CLEAN-1-RUN, part I).

  python3 tools/clean1/lines.py [<tree>]     (a git checkout; counts the files git tracks there)

Areas, by path (first match wins):
  tests  tests/, desktop/src/**/*.test.ts, desktop/src/**/*.browser.test.ts, desktop/src/test/, server/test/
  tools  tools/, scripts/, packaging/, release/, desktop/harness/, sidecar/smoke_test.py, sidecar/friends_*.py
  app    zugzwang/, sidecar/, desktop/src/, desktop/src-tauri/src/, server/src/
  other  anything else that is code (.py .ts .svelte .rs .sh .js .css)
Documentation and data (.md, .json, .pgn, images) are not counted. Lines are physical lines (wc -l).
"""
import subprocess
import sys
from pathlib import Path

CODE = (".py", ".ts", ".svelte", ".rs", ".sh", ".js", ".css")


def area(p: str) -> str:
    if (p.startswith("tests/") or p.startswith("desktop/src/test/") or p.startswith("server/test/")
            or p.endswith(".test.ts")):
        return "tests"
    if p.startswith(("tools/", "scripts/", "packaging/", "release/", "desktop/harness/")) or p in (
            "sidecar/smoke_test.py",) or p.startswith("sidecar/friends_"):
        return "tools"
    if p.startswith(("zugzwang/", "sidecar/", "desktop/src/", "desktop/src-tauri/src/", "server/src/")):
        return "app"
    return "other"


def main(tree: Path) -> None:
    files = subprocess.run(["git", "-C", str(tree), "ls-files", "-z"], capture_output=True, text=True,
                           check=True).stdout.split("\0")
    tot = {}
    for f in files:
        if not f.endswith(CODE) or f.startswith("review/"):
            continue
        a = area(f)
        n = (tree / f).read_bytes().count(b"\n")
        tot[a] = tot.get(a, 0) + n
    head = subprocess.run(["git", "-C", str(tree), "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True).stdout.strip()
    print(f"{head}: " + ", ".join(f"{k} {tot.get(k, 0)}" for k in ("app", "tests", "tools", "other")))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve())
