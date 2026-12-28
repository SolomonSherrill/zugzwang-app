"""WEB-0 B (WEB.md W1, W3): the website's static assets, self-hosted (no CDN at run time), into desktop/web/public/ (not committed).

    python tools/web0/build_web.py [--download-dir .work/web0-dl]

- pyodide/: Pyodide 314.0.8's runtime (pyodide.js, pyodide.asm.mjs, pyodide.asm.wasm, python_stdlib.zip, pyodide-lock.json) and
  the packages the core loads (numpy, cryptography and its cffi and pycparser, certifi, typing-extensions), from the release's full
  tarball, checked by sha256;
- engine/: Stockfish.js 18.0.8's lite single-threaded build (stockfish-18-lite-single.js and .wasm, Copying.txt), from the npm
  tarball, checked by sha256; the driver (desktop/web/engine/liteDrive.js) beside it; WEB-0b (WEB.md X1, X4): the two full builds
  (stockfish-18-single.js and stockfish-18.js, multi-threaded), their .wasm files split into parts under Pages' 25 MiB limit
  (<base>.part-N.wasm) with a manifest (<base>.parts.json: the whole file's size and sha256, each part's), the download store
  (engineStore.js) and the engine workers' host (engineHost.js); and _headers (Pages: cross-origin isolation, which the engine
  workers' shared memory needs);
- py/app.zip: the core (zugzwang/), the sidecar (sidecar/main.py, features/, web_entry.py) and the two pure-Python packages
  Pyodide does not ship (python-chess 1.11.2 and fsrs 6.3.3, from the venv), unpacked into /app by the worker;
- core.worker.js and the developer page are committed in desktop/web/ and copied in.
Downloads only from the two releases (GitHub, npm) when the tarball is not already in the download folder."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "desktop" / "web" / "public"
WEB = ROOT / "desktop" / "web"

PYODIDE_VERSION = "314.0.8"
PYODIDE_URL = f"https://github.com/pyodide/pyodide/releases/download/{PYODIDE_VERSION}/pyodide-{PYODIDE_VERSION}.tar.bz2"
PYODIDE_SHA = "ce4ac9b450c22b1cee278ddda7c12ee5b83acb1f967d0675fff189be6739e574"
STOCKFISH_URL = "https://registry.npmjs.org/stockfish/-/stockfish-18.0.8.tgz"
STOCKFISH_SHA = "bf7f06511204543b82bd77db2c6fa61c0de94678ee20c1a8d0962309095d2480"
ENGINE_SHA = {
    "stockfish-18-lite-single.js": "5243fd9b276cab7dfe3ad1d43ab9ead73568fac76468c614242977a210c4a391",
    "stockfish-18-lite-single.wasm": "a8fbc05ec6920b56d7485826dcb02c5ffd2826bcbf751cf973046f237a9096f1",
    # WEB-0b X1: the full builds (review/scratch/web0b/engine.md)
    "stockfish-18-single.js": "ce07b916870473a837b598b9b558c125e24568624e47dabc3381474558ee201d",
    "stockfish-18-single.wasm": "f611ac05ddb248fe975a4f180ac9fec7f7fb650f8f17f5fe4230fcc0fe6419c7",
    "stockfish-18.js": "10a0f96d5e2a1bc8646bf4a1a69353ede52499e7d94f6376f7b810404b010ced",
    "stockfish-18.wasm": "8bef136a3d7a428b5cbc624459a2091fd3e750c22a48dad9ad3b292ac80373cb",
}
#: WEB-0b X4: the .wasm files split for Pages (no file over 25 MiB), and the part size
SPLIT = ("stockfish-18-single.wasm", "stockfish-18.wasm")
PART_BYTES = 24 * 1024 * 1024
#: WEB-0b X13: Pages' headers file. Cross-origin isolation (SharedArrayBuffer, for the engine workers of layouts (b) and (c));
#: every file the site loads is its own, so require-corp blocks nothing.
#: WEB-1 F (WEB.md Y12): and caching. The app's assets/ carry a hash in their names (immutable for a year); the service worker and
#: the pages are revalidated every time (Pages' default, said here so a change of default cannot keep an old build); the rest keeps
#: Pages' default (revalidated with its ETag). nosniff and the referrer policy on every file.
#: WEB-1b C5: version.json (the deployed build, read by every open tab to update itself) is never stored.
HEADERS = """/*
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: require-corp
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
/assets/*
  Cache-Control: public, max-age=31536000, immutable
/sw.js
  Cache-Control: no-cache
/
  Cache-Control: no-cache
/index.html
  Cache-Control: no-cache
/version.json
  Cache-Control: no-store
"""


def split_parts(name: str, data: bytes, eng: Path) -> dict:
    """<base>.part-N.wasm files and <base>.parts.json (WEB.md X4); the parts are .wasm so Pages serves them as application/wasm."""
    base = name[: -len(".wasm")]
    parts = []
    for i in range(0, len(data), PART_BYTES):
        chunk = data[i:i + PART_BYTES]
        pname = f"{base}.part-{i // PART_BYTES}.wasm"
        (eng / pname).write_bytes(chunk)
        parts.append({"name": pname, "bytes": len(chunk), "sha256": sha(chunk)})
    manifest = {"file": name, "bytes": len(data), "sha256": sha(data), "parts": parts}
    (eng / f"{base}.parts.json").write_text(json.dumps(manifest, indent=1))
    return manifest
SQLITE_URL = "https://registry.npmjs.org/@sqlite.org/sqlite-wasm/-/sqlite-wasm-3.55.0-build1.tgz"
SQLITE_SHA = "cb8a26df81c9f9673922d58c09af23454ca6c38a4f0910db09ce38d5f3c1cacb"
SQLITE_FILES = ["index.mjs", "sqlite3-bundler-friendly-CKJF5XEn.mjs", "sqlite3-worker1-promiser.mjs", "sqlite3.wasm", "LICENSE.md"]
RUNTIME = ["pyodide.js", "pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json", "package.json"]
PACKAGES = {
    "numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl": "a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf",
    "cryptography-47.0.0-cp314-abi3-pyemscripten_2026_0_wasm32.whl": "0b41491ced2cf85046559cac2502e875492cbef6d332addafa680e41be27f0ad",
    "cffi-2.0.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl": "9ae1a61096321cef7248e02293f42d000fa87b73a3e795705a2444290590459d",
    "pycparser-3.0-py3-none-any.whl": "0b4cbc12c42e25df55343342fb0da45b189181e4f360602f9721db2016fc3a4b",
    "certifi-2026.4.22-py3-none-any.whl": "c2c0091986db798df5fd84582d289496f31244a898ec032b7015278c2d82c80c",
    "typing_extensions-4.15.0-py3-none-any.whl": "4fec68770a05408e668a4fa53d6bf4f0f684b9dacf820c7c5d6e97d3ad225e29",
    # cryptography's dependency (pyodide-lock.json); Firefox stops on its 404, Chromium and WebKit go on without it
    "six-1.17.0-py2.py3-none-any.whl": "228c50f73aa7addf2c2ccf2979c256802a59ab69cad8152b31b9443cc8140f42",
}
SKIP = {"__pycache__", ".pytest_cache"}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def fetch(url: str, dest: Path, want: str) -> bytes:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    data = dest.read_bytes()
    if sha(data) != want:
        raise SystemExit(f"{dest.name}: sha256 {sha(data)} is not the pinned {want}")
    return data


def _public(arc_path: str) -> bool:
    """The repository's files the website serves are only those the public export publishes (release/export_public.py's
    allowlist and exclusions: no plan documents, no third-party book)."""
    sys.path.insert(0, str(ROOT / "release"))
    from export_public import admitted
    return admitted(arc_path)


def add_tree(z: zipfile.ZipFile, src: Path, arc: str, repo: bool = True) -> None:
    for p in sorted(src.rglob("*")):
        if any(part in SKIP for part in p.parts) or p.suffix in (".pyc",) or not p.is_file():
            continue
        name = f"{arc}/{p.relative_to(src).as_posix()}"
        if repo and not _public(name):
            continue
        z.write(p, name)


def site_build_info() -> dict:
    """The site's build_info.json: no build time in it, so an unchanged tree builds the same zip (and the same service worker)."""
    import subprocess
    version = json.loads((ROOT / "desktop" / "src-tauri" / "tauri.beta.conf.json").read_text())["version"]
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    return {"version": version, "commit": commit, "beta": False, "target": "web"}


APP_BUILD = WEB / "app-build"
PAGES = WEB / "pages"


def install_site(public: Path = PUBLIC, app_build: Path = APP_BUILD, pages: Path = PAGES) -> dict:
    """The app's build at the root of *public* (its index.html and assets/, the old ones removed first) and the plain pages beside
    it; the WEB-0 layout's app/ folder removed. Raises when the app is not built."""
    if not (app_build / "index.html").is_file():
        raise SystemExit("the app is not built: run npm run build:web in desktop/ first")
    for old in ("app", "assets"):
        shutil.rmtree(public / old, ignore_errors=True)
    for p in sorted(app_build.rglob("*")):
        if p.is_file():
            dest = public / p.relative_to(app_build)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, dest)
    n = 0
    for p in sorted(pages.rglob("*")):
        if p.is_file() and not p.name.startswith("."):
            dest = public / p.relative_to(pages)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(p, dest)
            n += 1
    return {"app": sum(1 for p in app_build.rglob("*") if p.is_file()), "pages": n}


def main(dl: Path) -> None:
    PUBLIC.mkdir(parents=True, exist_ok=True)
    # Pyodide
    tb = fetch(PYODIDE_URL, dl / "pyodide314" / f"pyodide-{PYODIDE_VERSION}.tar.bz2", PYODIDE_SHA)
    out = PUBLIC / "pyodide"
    out.mkdir(exist_ok=True)
    want = set(RUNTIME) | set(PACKAGES)
    with tarfile.open(fileobj=io.BytesIO(tb), mode="r:bz2") as t:
        for m in t.getmembers():
            name = m.name.split("/", 1)[-1]
            if name in want and m.isfile():
                data = t.extractfile(m).read()
                if name in PACKAGES and sha(data) != PACKAGES[name]:
                    raise SystemExit(f"{name}: sha256 mismatch")
                (out / name).write_bytes(data)
    missing = want - {p.name for p in out.iterdir()}
    if missing:
        raise SystemExit(f"not in the Pyodide release: {sorted(missing)}")
    # the engine
    eng = PUBLIC / "engine"
    eng.mkdir(exist_ok=True)
    sb = fetch(STOCKFISH_URL, dl / "stockfish" / "stockfish-18.0.8.tgz", STOCKFISH_SHA)
    with tarfile.open(fileobj=io.BytesIO(sb), mode="r:gz") as t:
        for m in t.getmembers():
            base = m.name.rsplit("/", 1)[-1]
            if base in ENGINE_SHA or base == "Copying.txt":
                data = t.extractfile(m).read()
                if base in ENGINE_SHA and sha(data) != ENGINE_SHA[base]:
                    raise SystemExit(f"{base}: sha256 mismatch")
                if base in SPLIT:
                    split_parts(base, data, eng)
                    (eng / base).unlink(missing_ok=True)     # only the parts are served (Pages' limit)
                else:
                    (eng / base).write_bytes(data)
    for f in ("liteDrive.js", "engineStore.js", "engineHost.js"):
        shutil.copy(WEB / "engine" / f, eng / f)
    (PUBLIC / "_headers").write_text(HEADERS)
    # storage B: SQLite WASM (@sqlite.org/sqlite-wasm 3.55.0-build1, Apache-2.0) and the shim's JS side
    sq = PUBLIC / "sqlite"
    sq.mkdir(exist_ok=True)
    qb = fetch(SQLITE_URL, dl / "sqlite" / "sqlite.org-sqlite-wasm-3.55.0-build1.tgz", SQLITE_SHA)
    with tarfile.open(fileobj=io.BytesIO(qb), mode="r:gz") as t:
        for m in t.getmembers():
            base = m.name.rsplit("/", 1)[-1]
            if base in SQLITE_FILES and m.isfile() and "/dist/" in m.name or (base == "LICENSE.md" and m.name == "package/LICENSE.md"):
                (sq / base).write_bytes(t.extractfile(m).read())
    shutil.copy(WEB / "sql" / "sqlApi.js", sq / "sqlApi.js")
    # the core
    py = PUBLIC / "py"
    py.mkdir(exist_ok=True)
    import chess
    import fsrs
    with zipfile.ZipFile(py / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        add_tree(z, ROOT / "zugzwang", "zugzwang")
        for f in ["main.py", "web_entry.py", "web_runners.py"]:
            z.write(ROOT / "sidecar" / f, f"sidecar/{f}")
        add_tree(z, ROOT / "sidecar" / "features", "sidecar/features")
        add_tree(z, Path(chess.__file__).parent, "chess", repo=False)
        add_tree(z, Path(fsrs.__file__).parent, "fsrs", repo=False)
        # WEB-1 F (WEB.md Y13): what build the site is (zugzwang/build_info.py reads it): the version of the beta it was built
        # beside (tauri.beta.conf.json), this commit, target "web"; the visit count and the rules' minimum version read it
        z.writestr("zugzwang/build_info.json", json.dumps(site_build_info()))
    # the worker and the developer page
    for f in ["core.worker.js", "libraryWait.mjs", "dev.html", "dev.js", "phone.html", "phone.js"]:
        if (WEB / f).exists():
            shutil.copy(WEB / f, PUBLIC / f)
    # WEB-1b C5: the app starts the same worker as core-worker.js, a name the service worker of the builds before WEB-1b does not
    # list: that one answers a listed file from its own cache whatever its ?b=, so a page of a new build would start the old core
    # until the new service worker took over (the checker's round 2). core.worker.js stays for the measurement pages and old tabs.
    shutil.copy(WEB / "core.worker.js", PUBLIC / "core-worker.js")
    # REAL-FIX B1 (WEB.md RF1): the decimals test page at /realfix/ (tools/realfix/page): the site's SQLite, sqlApi.js, Pyodide and
    # Python as the core worker uses them, on a test database of its own; it sends nothing anywhere
    shutil.rmtree(PUBLIC / "realfix", ignore_errors=True)
    shutil.copytree(ROOT / "tools" / "realfix" / "page", PUBLIC / "realfix")
    # WEB-1 B3 (WEB.md Y4): the app's book in use as 64 KiB chunks with its index (tools/web1/book_data.py)
    sys.path.insert(0, str(ROOT / "tools" / "web1"))
    import book_data
    book_data.build(PUBLIC / "data", dl)
    # WEB-1 C (WEB.md Y7): the puzzles by rating band (tools/web1/puzzle_data.py), fetched by the site as it needs them
    import puzzle_data
    puzzle_data.build(PUBLIC / "data", dl)
    # WEB-1 F (WEB.md Y12): the app at the site's root (npm run build:web wrote desktop/web/app-build) and the plain pages beside it
    # (desktop/web/pages: download/, faq/, their style and pictures); the WEB-0 layout's app/ folder goes
    print(json.dumps({"site": install_site()}))
    # WEB-1 D (WEB.md Y8): installable: the manifest, its icons and the service worker with this build's files (tools/web1/site_sw.py;
    # build the app first, `npm run build:web` in desktop/, so its files are listed)
    import site_sw
    print(json.dumps({"serviceWorker": site_sw.build(PUBLIC)}))
    sizes = {str(p.relative_to(PUBLIC)): p.stat().st_size for p in sorted(PUBLIC.rglob("*")) if p.is_file()
             and "/c/" not in str(p.relative_to(PUBLIC)) and "data/puzzles/" not in str(p.relative_to(PUBLIC))}
    # (the book's chunks and the puzzles' files: counted in their manifests)
    (PUBLIC / "build.json").write_text(json.dumps({"pyodide": PYODIDE_VERSION, "stockfish": "18.0.8 lite single; full single and multi (parts)",
                                                    "sizes": sizes}, indent=1))
    print(json.dumps({"files": len(sizes), "bytes": sum(sizes.values())}))


if __name__ == "__main__":
    dl = Path(sys.argv[sys.argv.index("--download-dir") + 1]) if "--download-dir" in sys.argv else ROOT / ".work" / "web0-dl"
    main(dl)
