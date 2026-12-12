"""WEB-1 D (WEB.md Y8): the site installable: its web manifest (desktop/web/manifest.webmanifest) and icons, and its service worker
(desktop/web/sw.js) with the build's version and the files it caches written in.

    python tools/web1/site_sw.py            # after `npm run build:web` and tools/web0/build_web.py (which also calls build())

The cached files are the site's own, needed to open it and review with the lite engine: the app (the site's root since WEB-1 F), the core worker,
Pyodide, the core (py/app.zip), SQLite, the engine's loaders and the lite engine, the manifest and its icons. Not cached by
it: the full engine's parts (engine/engineStore.js keeps them in a cache of their own), the data files (the book's chunks, the
puzzles), the measurement pages. VERSION is the first 16 hex digits of a sha256 over the listed files' names and contents, so a
changed file makes a new version and the browser installs it."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "desktop" / "web"
PUBLIC = WEB / "public"

#: what is never cached by the service worker (paths relative to the site's root)
SKIP_DIRS = ("data/", "c/")
SKIP_FILES = {"sw.js", "_headers", "build.json", "dev.html", "dev.js", "phone.html", "phone.js"}


def listed(public: Path) -> list[str]:
    out = []
    for p in sorted(public.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(public).as_posix()
        if rel in SKIP_FILES or rel.startswith(SKIP_DIRS) or rel.startswith(".") or "/." in rel:
            continue
        if rel.startswith("engine/") and (".part-" in rel or rel.endswith(".parts.json")):
            continue                     # the full engine: its own store
        out.append(rel)
    return out


def build(public: Path = PUBLIC) -> dict:
    shutil.copy(WEB / "manifest.webmanifest", public / "manifest.webmanifest")
    (public / "icons").mkdir(exist_ok=True)
    for f in (WEB / "icons").glob("*.png"):
        shutil.copy(f, public / "icons" / f.name)
    files = listed(public)
    h = hashlib.sha256()
    for rel in files:
        h.update(rel.encode() + b"\0" + (public / rel).read_bytes() + b"\0")
    version = h.hexdigest()[:16]
    # WEB-1 F: each page by its address too (the app at the root, ./; the plain pages, download/ and faq/), as a visit asks for it
    pre = files + [("./" if rel == "index.html" else rel[: -len("index.html")]) for rel in files if rel == "index.html" or rel.endswith("/index.html")]
    text = (WEB / "sw.js").read_text().replace("'__VERSION__'", json.dumps(version)).replace("__PRECACHE__", json.dumps(pre))
    (public / "sw.js").write_text(text)
    out = {"version": version, "files": len(pre), "bytes": sum((public / r).stat().st_size for r in files)}
    return out


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1]) if len(sys.argv) > 1 else PUBLIC)))
