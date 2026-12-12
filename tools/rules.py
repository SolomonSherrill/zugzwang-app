#!/usr/bin/env python3
"""UPDATE-1 C4 (UPDATES.md U2, U8, U13-U15): the owner's commands for the rules file. Run from the repository root.

    .venv/bin/python tools/rules.py keygen                       # once: the current and next signing keys (refuses to overwrite)
    .venv/bin/python tools/rules.py status                       # what the server serves: serial, expiry, switches, minimum
    # change the rules: edit release/rules/rules.json, then
    .venv/bin/python tools/rules.py sign                         # -> release/rules/rules.signed.json (serial +1, expires in 90 days)
    .venv/bin/python tools/rules.py publish                      # uploads it (refuses a serial not above the one served)
    # the emergency switch (signs and publishes in one step; the message is what the app shows):
    .venv/bin/python tools/rules.py off chesscom "Chess.com sync is paused while we fix a problem. Your games are safe."
    .venv/bin/python tools/rules.py on chesscom
    .venv/bin/python tools/rules.py minimum 0.1.0-beta.38       # builds below it update before they open
    .venv/bin/python tools/rules.py minimum 0.1.0-beta.38 --channel web   # WEB-1 F: website pages below it say to reload
    .venv/bin/python tools/rules.py withdraw 0.1.0-beta.38 --offer 0.1.0-beta.37   # the update route stops offering it
    .venv/bin/python tools/rules.py banner "A short note shown in the app."   # or: banner --clear
    .venv/bin/python tools/rules.py ship                         # the signed file into zugzwang/data/ (the copy a build ships)

The private keys live only at ~/.config/zugzwang/rules-signing-key.pem and rules-signing-key-next.pem (mode 600): never printed,
committed or copied. Publishing needs ~/.config/zugzwang/cloudflare-token (read here, passed to wrangler in its environment, never
printed). Every command that changes the served file re-signs it with a serial one above the highest of the served, the shipped and
the source file's, and an expiry 90 days ahead (--days to change it): re-sign before it expires, or the apps fall back to the copy
their build shipped (UPDATES.md U13).
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from zugzwang.core import rules as R  # noqa: E402
import zugzwang.config as C  # noqa: E402

KEY_DIR = Path(os.environ.get("ZUGZWANG_RULES_KEY_DIR", Path.home() / ".config" / "zugzwang"))
KEYS = {"current": KEY_DIR / "rules-signing-key.pem", "next": KEY_DIR / "rules-signing-key-next.pem"}
SOURCE = ROOT / "release" / "rules" / "rules.json"
SIGNED = ROOT / "release" / "rules" / "rules.signed.json"
TOKEN = Path.home() / ".config" / "zugzwang" / "cloudflare-token"
#: where the served file is read from (ZUGZWANG_RULES_TOOL_URL: a local Worker, for the end-to-end runs)
SERVED_URL = os.environ.get("ZUGZWANG_RULES_TOOL_URL") or C.RULES_URL


def _say(*a) -> None:
    print(*a, flush=True)


def keygen() -> int:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    KEY_DIR.mkdir(parents=True, exist_ok=True)
    made = []
    for name, path in KEYS.items():
        if path.exists():
            _say(f"{name}: {path} exists; not overwritten")
        else:
            key = Ed25519PrivateKey.generate()
            pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(pem)
            made.append(name)
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    _say("public halves (these go in zugzwang/config.py RULES_PUBLIC_KEYS; the private halves stay where they are):")
    for name, path in KEYS.items():
        _say(f'  "{name}": "{_public(path)}",   # key id {R.key_id(_public(path))}')
    _say(f"made: {', '.join(made) or 'none'}")
    return 0


def _public(path: Path) -> str:
    import base64
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def _served() -> tuple[R.Rules | None, str]:
    """The file the server serves, checked as the app checks it (None and why when there is none)."""
    req = urllib.request.Request(SERVED_URL + ("&" if "?" in SERVED_URL else "?") + f"t={int(time.time())}",
                                 headers={"Accept": "application/json", "User-Agent": "Zugzwang rules tool"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read(R.MAX_FILE + 1)
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}"
    except Exception as exc:                   # offline, a timeout, a bad address
        return None, f"not reached: {exc}"
    try:
        return R.open_envelope(raw), "ok"
    except R.RulesError as exc:
        return None, f"refused by the app's checks: {exc}"


def _served_serial() -> tuple[int | None, str]:
    """The serial the server serves, read from the envelope even when the file fails the app's checks (expired, say): 0 when the
    server has no file (404), None when the server cannot be asked (publish then refuses: it could overwrite a newer file)."""
    import base64
    req = urllib.request.Request(SERVED_URL + ("&" if "?" in SERVED_URL else "?") + f"t={int(time.time())}",
                                 headers={"Accept": "application/json", "User-Agent": "Zugzwang rules tool"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            env = json.loads(resp.read(R.MAX_FILE + 1))
        return int(json.loads(base64.b64decode(env["rules"]))["serial"]), "ok"
    except urllib.error.HTTPError as exc:
        return (0, "no file yet") if exc.code == 404 else (None, f"HTTP {exc.code}")
    except Exception as exc:                   # offline, a bad answer: unknown
        return None, f"could not be read: {exc}"


def _doc_of(rules: R.Rules) -> dict:
    import base64
    env = json.loads(rules.raw)
    return json.loads(base64.b64decode(env["rules"]))


def _shipped_serial() -> int:
    try:
        return R.open_envelope(R.SHIPPED_PATH.read_bytes()).serial
    except (OSError, R.RulesError):
        return 0


def _sign(doc: dict, *, days: int, key: str, served: R.Rules | None) -> bytes:
    doc = copy.deepcopy(doc)
    signed_serial = 0
    if SIGNED.exists():
        try:
            signed_serial = R.open_envelope(SIGNED.read_bytes()).serial
        except R.RulesError:
            pass
    doc["serial"] = max(int(doc.get("serial") or 0), served.serial if served else 0, _served_serial()[0] or 0, _shipped_serial(),
                        signed_serial) + 1
    now = datetime.now(timezone.utc).replace(microsecond=0)
    doc["issued"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    doc["expires"] = (now + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = KEYS[key]
    if not path.exists():
        raise SystemExit(f"no signing key at {path}: run tools/rules.py keygen (or restore it from the owner's backup)")
    raw = R.sign(doc, path.read_bytes())
    checked = R.open_envelope(raw)              # as the app will read it, with the app's own keys
    SIGNED.parent.mkdir(parents=True, exist_ok=True)
    SIGNED.write_bytes(raw)
    SOURCE.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    _say(f"signed serial {checked.serial} with the {checked.key} key, expires {doc['expires']} -> {SIGNED.relative_to(ROOT)}")
    return raw


def _publish(raw: bytes, force: bool = False) -> int:
    new = R.open_envelope(raw)
    served_serial, why = _served_serial()
    if served_serial is None and not force:
        raise SystemExit(f"refused: the served file's serial is unknown ({why}); --force publishes anyway")
    if served_serial is not None and new.serial <= served_serial:
        raise SystemExit(f"refused: serial {new.serial} is not above the served {served_serial}")
    if not TOKEN.exists():
        raise SystemExit(f"no Cloudflare token at {TOKEN}")
    body = raw.decode("utf-8")
    if "'" in body:
        raise SystemExit("refused: the envelope holds a quote")
    sql = (f"INSERT INTO rules_file (id, serial, body, published) VALUES (1, {new.serial}, '{body}', {int(time.time())}) "
           f"ON CONFLICT (id) DO UPDATE SET serial = excluded.serial, body = excluded.body, published = excluded.published")
    env = {**os.environ, "CLOUDFLARE_API_TOKEN": TOKEN.read_text().strip()}
    r = subprocess.run(["npx", "wrangler", "d1", "execute", "zugzwang-friends", "--remote", "--command", sql],
                       cwd=ROOT / "server", env=env, capture_output=True, text=True)
    if r.returncode != 0:
        _say(r.stdout[-2000:], r.stderr[-2000:])
        raise SystemExit(f"wrangler failed (exit {r.returncode}); nothing changed if the statement did not run")
    _say(f"published serial {new.serial} (the server served: {served_serial if served_serial is not None else why}); checking it is served…")
    for _ in range(20):
        got, why2 = _served()
        if got is not None and got.serial == new.serial:
            _say(f"served: serial {got.serial}, expires {got.expires:%Y-%m-%dT%H:%M:%SZ}")
            return 0
        time.sleep(6)
    _say(f"not yet served after two minutes (last: {got.serial if got else why2}); the Worker caches it 60 s per instance")
    return 1


def _base_doc() -> tuple[dict, R.Rules | None]:
    served, why = _served()
    if served is not None:
        return _doc_of(served), served
    _say(f"the server serves no file the app would accept ({why}); starting from {SOURCE.relative_to(ROOT)}")
    return json.loads(SOURCE.read_text(encoding="utf-8")), None


def status() -> int:
    served, why = _served()
    _say(f"shipped in this checkout: serial {_shipped_serial() or 'none'} ({R.SHIPPED_PATH.relative_to(ROOT)})")
    if served is None:
        _say(f"served at {SERVED_URL}: none ({why})")
        return 1
    left = served.expires - datetime.now(timezone.utc)
    _say(f"served at {SERVED_URL}: serial {served.serial}, signed with the {served.key} key, issued {served.issued:%Y-%m-%d %H:%M}Z, "
         f"expires {served.expires:%Y-%m-%d %H:%M}Z ({left.days} days left{'; RE-SIGN SOON' if left.days < 14 else ''})")
    for name, ch in served.channels.items():
        _say(f"  channel {name}: minimum {ch.min_version or 'none'}, offer {ch.offer or 'GitHub latest'}, withdrawn {list(ch.withdrawn) or 'none'}")
    for name, s in served.sites.items():
        _say(f"  {name}: Sync {'on' if s.sync else 'OFF'}{(' — ' + s.message) if s.message else ''}")
    _say(f"  banner: {served.banner or 'none'}")
    return 0


def _change(args, change) -> int:
    doc, served = _base_doc()
    change(doc)
    raw = _sign(doc, days=args.days, key=args.key, served=served)
    return 0 if args.no_publish else _publish(raw, args.force)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen")
    sub.add_parser("status")
    sub.add_parser("ship")

    def common(sp):
        sp.add_argument("--days", type=int, default=90, help="the file expires this many days after signing (default 90)")
        sp.add_argument("--key", choices=("current", "next"), default="current")
        sp.add_argument("--no-publish", action="store_true", help="sign only")
        sp.add_argument("--force", action="store_true", help="publish even when the served serial cannot be read")
        return sp

    common(sub.add_parser("sign"))
    pub = sub.add_parser("publish")
    pub.add_argument("file", nargs="?", default=str(SIGNED))
    pub.add_argument("--force", action="store_true", help="publish even when the served serial cannot be read")
    off = common(sub.add_parser("off"))
    off.add_argument("site", choices=R.SITES)
    off.add_argument("message")
    on = common(sub.add_parser("on"))
    on.add_argument("site", choices=R.SITES)
    mn = common(sub.add_parser("minimum"))
    mn.add_argument("version")
    mn.add_argument("--channel", default="beta", choices=("beta", "web"),
                    help="beta: the app (default); web: the website (WEB-1 F), whose pages below it say to reload")
    wd = common(sub.add_parser("withdraw"))
    wd.add_argument("version")
    wd.add_argument("--offer", help="the version offered instead (default: none, so no update is offered)")
    bn = common(sub.add_parser("banner"))
    bn.add_argument("text", nargs="?")
    bn.add_argument("--clear", action="store_true")
    a = p.parse_args(argv)

    if a.cmd == "keygen":
        return keygen()
    if a.cmd == "status":
        return status()
    if a.cmd == "ship":
        rules = R.open_envelope(SIGNED.read_bytes())
        R.SHIPPED_PATH.parent.mkdir(parents=True, exist_ok=True)
        R.SHIPPED_PATH.write_bytes(SIGNED.read_bytes())
        _say(f"shipped serial {rules.serial} -> {R.SHIPPED_PATH.relative_to(ROOT)} (commit it with the release)")
        return 0
    if a.cmd == "sign":
        doc = json.loads(SOURCE.read_text(encoding="utf-8"))
        served, _ = _served()
        _sign(doc, days=a.days, key=a.key, served=served)
        return 0
    if a.cmd == "publish":
        return _publish(Path(a.file).read_bytes(), a.force)
    if a.cmd == "off":
        R.check_text(a.message, "the message")
        return _change(a, lambda d: d["sites"][a.site].update(sync=False, message=a.message))
    if a.cmd == "on":
        return _change(a, lambda d: d["sites"][a.site].update(sync=True, message=""))
    if a.cmd == "minimum":
        return _change(a, lambda d: d["channels"].setdefault(a.channel, {"min_version": None, "offer": None, "withdrawn": []})
                       .update(min_version=a.version))
    if a.cmd == "withdraw":
        def w(d):
            ch = d["channels"]["beta"]
            ch["withdrawn"] = sorted(set(ch["withdrawn"]) | {a.version}, key=lambda v: R.version_key(v) or ())
            ch["offer"] = a.offer
        return _change(a, w)
    if a.cmd == "banner":
        text = None if a.clear else a.text
        if text is not None:
            R.check_text(text, "the banner")
        return _change(a, lambda d: d.update(banner=text))
    return 2


if __name__ == "__main__":
    sys.exit(main())
