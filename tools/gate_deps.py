#!/usr/bin/env python3
"""tools/gate_deps.py LOCKFILE NODE_MODULES — do the installed packages match the lockfile? (POLISH-1 B3)

The gate reuses one installed node_modules per lockfile instead of running npm ci in every worktree (tools/gate.sh,
"Packages"). Before it uses one, this checks every package the lockfile lists against what is installed: each entry
"node_modules/<name>" of package-lock.json's "packages" must have <NODE_MODULES>/<name>/package.json at the locked
version. An optional package that is absent is fine (npm skips the other platforms' binaries); one that is present must
match. Exit 0 when everything matches; exit 1 with the first mismatches on stdout.
"""
import json
import os
import sys


def mismatches(lock_path: str, nm: str) -> list[str]:
    lock = json.load(open(lock_path))
    out: list[str] = []
    for key, meta in lock.get("packages", {}).items():
        if not key.startswith("node_modules/") or meta.get("link"):
            continue
        rel = key[len("node_modules/"):]
        pj = os.path.join(nm, rel, "package.json")
        if not os.path.isfile(pj):
            if not meta.get("optional"):
                out.append(f"{rel}: not installed (locked {meta.get('version')})")
            continue
        try:
            have = json.load(open(pj)).get("version")
        except (OSError, ValueError):
            have = None
        if have != meta.get("version"):
            out.append(f"{rel}: installed {have}, locked {meta.get('version')}")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    bad = mismatches(sys.argv[1], sys.argv[2]) if os.path.isdir(sys.argv[2]) else [f"{sys.argv[2]}: no such folder"]
    for line in bad[:10]:
        print(line)
    if len(bad) > 10:
        print(f"... and {len(bad) - 10} more")
    sys.exit(1 if bad else 0)
