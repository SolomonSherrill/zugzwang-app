"""WEB-1c C5 (WEB.md V9): a missing file answers 404, not the app's index.html. The site stages a 404.html (Cloudflare Pages answers
a missing file with the nearest one and the status 404; with none it answered index.html with 200, which an /assets/ address then
cached for a year as a script); the deploy refuses a site without it; desktop/web/serve.mjs answers as Pages does, so the local checks
match. The proof on a preview deployment, by curl, is review/scratch/web1c/c5/."""
from __future__ import annotations

import importlib.util
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "desktop" / "web" / "pages"


def _module(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_site_has_a_not_found_page_that_works_at_any_address():
    text = (PAGES / "404.html").read_text()
    assert '<meta name="robots" content="noindex">' in text
    # served at any depth (/assets/x.js, /a/b/c), so every link and file starts at the root
    assert "../" not in text.replace("<!--", "").split("-->", 1)[-1]
    for link in ('href="/"', 'href="/download/"', 'href="/faq/"', 'href="/site.css"', 'href="/favicon.png"', 'src="/img/icon.png"'):
        assert link in text, link
    for f in ("site.css", "favicon.png", "img/icon.png"):
        assert (PAGES / f).is_file(), f


def test_the_build_puts_it_at_the_root_and_the_service_worker_leaves_it_out(tmp_path):
    bw = _module("build_web", "tools/web0/build_web.py")
    pub, app, pages = tmp_path / "public", tmp_path / "app-build", tmp_path / "pages"
    for root, rel in ((app, "index.html"), (pages, "404.html"), (pages, "faq/index.html")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel)
    bw.install_site(pub, app, pages)
    assert (pub / "404.html").read_text() == "404.html"
    sw = _module("site_sw", "tools/web1/site_sw.py")
    assert "404.html" in sw.SKIP_FILES


def test_the_deploy_stages_it_and_refuses_a_site_without_it(tmp_path):
    ds = _module("deploy_site", "tools/web1/deploy_site.py")
    pub, out = tmp_path / "public", tmp_path / "stage"
    pub.mkdir()
    (pub / "index.html").write_text("app")
    (pub / "_headers").write_text("/*\n")
    (out / "index.html").parent.mkdir(parents=True)
    (out / "index.html").write_text("an older stage")
    with pytest.raises(SystemExit, match="404.html"):
        ds.stage(pub, out)
    assert not out.exists()  # nothing left for the owner's next line (wrangler pages deploy .work/site-deploy) to ship
    (pub / "404.html").write_text("not found")
    got = ds.stage(pub, out)
    assert got["files"] == 3 and (out / "404.html").read_text() == "not found"


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _get(port: int, path: str):
    try:
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}"), timeout=5) as r:
            return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), dict(e.headers)


def _get_raw(port: int, path: str):
    """The status and Location without following a redirect."""
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request("GET", path)
    r = c.getresponse()
    out = (r.status, r.getheader("Location"))
    c.close()
    return out


def _serve(root: Path, *flags: str):
    """The server, once it answers: a Windows runner once took longer than fifty tries to start node (SHIP-3 G)."""
    for _ in range(3):
        port = _free_port()
        p = subprocess.Popen(["node", str(ROOT / "desktop" / "web" / "serve.mjs"), str(root), "--port", str(port), *flags],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 60
        while p.poll() is None and time.monotonic() < end:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return p, port
            except OSError:
                time.sleep(0.1)
        p.kill()
        p.wait()
    raise AssertionError("serve.mjs did not answer in three tries")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_local_server_answers_a_missing_file_as_pages_does(tmp_path):
    site = tmp_path / "site"
    for rel, text in (("index.html", "app"), ("404.html", "not found"), ("download/index.html", "download"), ("assets/a-1.js", "js"),
                      ("_headers", "/*\n")):
        (site / rel).parent.mkdir(parents=True, exist_ok=True)
        (site / rel).write_text(text)
    for flags in ((), ("--pages",), ("--isolate",)):
        p, port = _serve(site, *flags)
        try:
            assert _get(port, "/")[:2] == (200, "app")
            assert _get(port, "/download/")[:2] == (200, "download")
            assert _get(port, "/assets/a-1.js")[:2] == (200, "js")
            assert _get(port, "/?from=a-link")[:2] == (200, "app")
            for missing in ("/assets/nope.js", "/nope", "/download/nope", "/a/b/c.wasm"):
                status, body, headers = _get(port, missing)
                assert (status, body) == (404, "not found"), (flags, missing)
                assert headers["Content-Type"].startswith("text/html")
                assert headers["Cache-Control"] == "no-store"  # as Pages sends it (measured on the preview), never /assets/' year
            if "--pages" in flags:
                # Pages' own address rules, as the preview answered them (review/scratch/web1c/c5/curl.json)
                assert _get_raw(port, "/index.html")[:2] == (308, "/")
                assert _get_raw(port, "/404.html")[:2] == (308, "/404")
                assert _get(port, "/404")[:2] == (200, "not found")
                assert _get(port, "/assets")[:2] == (404, "not found")
                assert _get_raw(port, "/nope.html")[0] == 404  # a missing .html is not redirected
                assert _get(port, "/_headers")[:2] == (404, "not found")  # Pages reads it, never serves it
                assert _get_raw(port, "/index")[:2] == (308, "/")
                assert _get_raw(port, "/download/index")[:2] == (308, "/download/")
                assert _get_raw(port, "/404/")[:2] == (308, "/404")
                for asked, to in (("/a/b/index", "/a/b/"), ("/nope/index/", "/nope/"), ("/index/", "/"), ("/download/index/?x=1", "/download/?x=1")):
                    assert _get_raw(port, asked)[:2] == (308, to), asked  # Pages: always, in one step
            else:
                assert _get(port, "/index.html")[:2] == (200, "app")
            if "--isolate" in flags:
                assert _get(port, "/nope")[2]["Cross-Origin-Embedder-Policy"] == "require-corp"
        finally:
            p.kill()
            p.wait()
    # the site before C5 (no 404.html): --pages answers index.html with 200, as Pages did; plain, an empty 404
    (site / "404.html").unlink()
    for flags, want in (((("--pages",)), (200, "app")), ((), (404, ""))):
        p, port = _serve(site, *flags)
        try:
            assert _get(port, "/assets/nope.js")[:2] == want, flags
        finally:
            p.kill()
            p.wait()
