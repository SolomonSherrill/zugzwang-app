#!/usr/bin/env python3
"""WEB-1 F (WEB.md Y11, Y12): the site's files staged for Cloudflare Pages, counted against Pages' limits, and (only when asked) a
**preview** deployment of the project zugzwang-site.

    python tools/web1/deploy_site.py                              # stage and count only
    python tools/web1/deploy_site.py --preview web1-preview       # then a preview deployment on that branch

Stages desktop/web/public (built by npm run build:web and tools/web0/build_web.py) into .work/site-deploy, without the measurement
pages (dev.html, dev.js, phone.html, phone.js), and prints the file count against Pages' 20,000 and the largest file against its
25 MiB. A preview deploys with wrangler on a branch that is not the project's production branch (read from Cloudflare's API, and
never "main"); CLOUDFLARE_API_TOKEN comes from the environment and is never printed. The production deployment is the owner's
(the command is in review/reports/WEB-1.md), never this tool's.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "desktop" / "web" / "public"
STAGE = ROOT / ".work" / "site-deploy"
PROJECT = "zugzwang-site"
#: the measurement pages stay out of the site
LEFT_OUT = {"dev.html", "dev.js", "phone.html", "phone.js"}
MAX_FILES = 20_000
MAX_BYTES = 25 * 1024 * 1024


def stage(public: Path = PUBLIC, out: Path = STAGE) -> dict:
    # WEB-1c C5: the old stage goes first, so a refused stage leaves nothing a next `wrangler pages deploy` line could ship
    shutil.rmtree(out, ignore_errors=True)
    if not (public / "index.html").is_file() or not (public / "_headers").is_file():
        raise SystemExit("the site is not built: npm run build:web in desktop/, then tools/web0/build_web.py")
    # WEB-1c C5 (WEB.md V9): without a 404.html Pages answers every missing file with index.html (200), cached a year under /assets/
    if not (public / "404.html").is_file():
        raise SystemExit("the site has no 404.html (desktop/web/pages/404.html): run tools/web0/build_web.py again")
    files, biggest = 0, ("", 0)
    total = 0
    for p in sorted(public.rglob("*")):
        rel = p.relative_to(public).as_posix()
        if not p.is_file() or rel in LEFT_OUT:
            continue
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
        files += 1
        total += p.stat().st_size
        if p.stat().st_size > biggest[1]:
            biggest = (rel, p.stat().st_size)
    return {"files": files, "limit": MAX_FILES, "bytes": total, "largest": biggest[0], "largestBytes": biggest[1],
            "largestLimit": MAX_BYTES, "ok": files <= MAX_FILES and biggest[1] <= MAX_BYTES}


def production_branch(token: str) -> str:
    def get(url: str) -> dict:
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    accounts = get("https://api.cloudflare.com/client/v4/accounts")["result"]
    for a in accounts:
        try:
            return get(f"https://api.cloudflare.com/client/v4/accounts/{a['id']}/pages/projects/{PROJECT}")["result"]["production_branch"]
        except Exception:
            continue
    raise SystemExit(f"the project {PROJECT} was not found with this token")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", metavar="BRANCH", help="a preview deployment on this branch (never the production branch)")
    a = ap.parse_args()
    got = stage()
    print(json.dumps(got), flush=True)
    if not got["ok"]:
        raise SystemExit("over a Pages limit: not deployed")
    if not a.preview:
        return
    token = os.environ.get("CLOUDFLARE_API_TOKEN")
    if not token:
        raise SystemExit("CLOUDFLARE_API_TOKEN is not set")
    prod = production_branch(token)
    if a.preview in (prod, "main", "production"):
        raise SystemExit(f"{a.preview!r} is the production branch: this tool deploys previews only")
    r = subprocess.run(["npx", "wrangler", "pages", "deploy", str(STAGE), "--project-name", PROJECT, "--branch", a.preview,
                        "--commit-dirty=true"], cwd=ROOT / "server", capture_output=True, text=True)
    out = (r.stdout + r.stderr).replace(token, "***")
    urls = [w for w in out.split() if w.startswith("https://") and ".pages.dev" in w]
    print(json.dumps({"exit": r.returncode, "productionBranch": prod, "branch": a.preview, "urls": urls}))
    if r.returncode != 0:
        print(out[-2000:], file=sys.stderr)
        raise SystemExit(r.returncode)


if __name__ == "__main__":
    main()
