"""REPORTS-1 (STATS.md "REPORTS-1", rulings R1-R3; owner 2026-12-10): what an error report holds, and the scrubbing.

An error report is a small JSON object the user sees, exactly, before it is sent (or, with Settings → About's "Send error
reports automatically" on, as it is sent). It holds (R1) the app's version, the platform and architecture, the operating
system's major version, where it happened (a screen, a sidecar method, or the app), the error's kind and its scrubbed message,
and the stack frames from the app's own code, their paths relative to the app. A flag sent to the developer (R2) holds what
was flagged, what was shown, the label, the note and the versions, and the game's link only when the user ticked it.

**Never:** games, positions, PGN, moves, usernames or handles (his or anyone's), game ids, account details, file contents, file
or folder names outside the app, the address, or any identifier of the install or the computer. The scrubbing (R3) is what
keeps them out of the message and the frames:

1. a path in the app's own code is made relative (zugzwang/…, sidecar/…, the webview's assets/…, src/… in a dev build), with
   / separators; the webview's origin is dropped;
2. any other path becomes <path>;
3. the user's home folder and user name become <path> (by way of ~) and <user>;
4. any other URL becomes <url>, an email address <email>, an @handle <name>;
5. quoted text in a message becomes '…', unless it is one identifier used in the app's own code (a name in its Python
   modules or the builtins: 'NoneType', 'ply') and not a known name or the user's;
6. a position (FEN) becomes <position>, a move <move>, PGN's tags <pgn>;
7. a number of 5 digits or more becomes <number>, a token of 8 or more letters and digits mixing both <id>;
8. known names (the usernames in Settings, the Friends handle, friends' handles, every player name in the games and the
   friends' games) become <name>, as whole words, ignoring case;
9. lengths: message 300 characters, a frame 200, 20 frames, the report 8 KB;
10. scrubbing twice changes nothing; check_text accepts only a text that parses as a report and that the scrubber leaves
    unchanged.

Pure functions, no I/O but send (the one request, to the Friends server's POST /v1/reports) and the platform probes. The
sidecar builds and sends (sidecar/features/reports.py); the webview only shows the text.
"""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import traceback
import urllib.request
from dataclasses import dataclass, field
from typing import Iterable

MAX_MESSAGE = 300
MAX_FRAME = 200
MAX_FRAMES = 20
MAX_SHOWN = 1000
MAX_NOTE = 300
MAX_BYTES = 8192

ERROR_KEYS = ("report", "app", "platform", "os", "where", "error", "message", "frames")
FLAG_KEYS = ("report", "app", "platform", "os", "flag", "shown", "label", "note", "versions", "link", "move")

PLACEHOLDERS = ("path", "user", "computer", "url", "email", "address", "position", "move", "pgn", "number", "id", "name")

# ── frames ───────────────────────────────────────────────────────────────────────────────────────────────────────────

#: the webview's own origins: the packaged app on macOS and Linux (tauri://localhost), on Windows (http(s)://tauri.localhost),
#: and the dev server (vite, localhost:1420); WEB-1 F: the website (zugzwangapp.com, www, the Pages project's previews)
_APP_ORIGIN = re.compile(r"^(?:tauri://localhost|https?://tauri\.localhost|https?://(?:localhost|127\.0\.0\.1)(?::\d+)?"
                         r"|https://(?:www\.)?zugzwangapp\.com|https://(?:[a-z0-9-]+\.)?zugzwang-site\.pages\.dev)(/[^?#\s]*)")
_JS_APP_PATH = re.compile(r"^/((?:assets|src)/[A-Za-z0-9_.\-/]+\.(?:js|mjs|ts|svelte))\Z")
#: a Python module of the app: the package's files, or the sidecar's (an entry point and its features)
_PY_APP_PATH = re.compile(r"zugzwang/(?:[a-z_][a-z0-9_]*/){0,4}[a-z_][a-z0-9_]*\.py|sidecar/(?:features/)?[a-z_][a-z0-9_]*\.py")
_THIRD_PARTY = re.compile(r"(?:^|/)(?:site-packages|dist-packages|lib/python\d[\d.]*|Lib|node_modules|\.vite)(?:/|$)")
_FUNC_OK = re.compile(r"^[\w$.<>\[\] -]{1,80}\Z")

_PY_TB_LINE = re.compile(r'^\s*File "(?P<path>[^"\n]+)", line (?P<line>\d+)(?:, in (?P<func>.+))?$')
#: WebKit (macOS, Linux): "f@url:1:2", "@url:1:2", "global code@url:1:2", "map@[native code]", "url:1:2"
_WEBKIT_LINE = re.compile(r"^\s*(?P<func>[^@]*)@(?P<url>.*?)(?::(?P<line>\d+):(?P<col>\d+))?\s*$")
#: an address with its line and column at the end of a V8 frame's location
_LOC = re.compile(r"(?P<url>\S.*?):(?P<line>\d+):(?P<col>\d+)$")
_BARE_LINE = re.compile(r"^\s*(?P<url>[a-z][a-z0-9+.-]*:\S+?):(?P<line>\d+):(?P<col>\d+)\s*$")


def py_app_path(path: str) -> str | None:
    """The app-relative form of a Python file's path (zugzwang/core/db/games.py), or None outside the app's code."""
    p = path.replace("\\", "/")
    if _THIRD_PARTY.search(p):
        return None
    if p == "main.py":                       # PyInstaller names the entry script by its bare name
        return "sidecar/main.py"
    segs = p.split("/")
    for i in range(len(segs) - 1, -1, -1):      # the innermost zugzwang/ or sidecar/ (a checkout sits in ~/zugzwang)
        if segs[i] in ("zugzwang", "sidecar"):
            rel = "/".join(segs[i:])
            if _PY_APP_PATH.fullmatch(rel) and _is_module(rel):
                return rel
    return None


def _is_module(rel: str) -> bool:
    """rel names one of the app's own modules: zugzwang's (every module of the package, walked once), the sidecar's
    entry point or one of its features."""
    files = _package_files()
    if rel.startswith("zugzwang/"):
        if files:
            return rel in files
        parts = rel.split("/")                       # no walk (a frozen build that cannot list): the top level only
        return len(parts) > 1 and (parts[1] in _package_parts() or parts[1].removesuffix(".py") in _package_parts())
    if rel == "sidecar/main.py":
        return True
    m = re.fullmatch(r"sidecar/features/([a-z_][a-z0-9_]*)\.py", rel)
    if not m:
        return False
    feats = _feature_names()
    return m.group(1) in feats if feats else True


def _package_files() -> frozenset[str]:
    global _FILES
    if _FILES is None:
        import pkgutil
        import zugzwang
        out: set[str] = {"zugzwang/__init__.py"}
        try:
            for m in pkgutil.walk_packages(zugzwang.__path__, "zugzwang.", onerror=lambda _name: None):
                rel = m.name.replace(".", "/")
                out.add(rel + ("/__init__.py" if m.ispkg else ".py"))
        except Exception:
            out = set()
        _FILES = frozenset(out) if len(out) > 1 else frozenset()
    return _FILES


def _feature_names() -> frozenset[str]:
    """The sidecar's feature modules, when the sidecar's features package is importable here (the sidecar's own process)."""
    global _FEATURES
    if _FEATURES is None:
        try:
            import pkgutil
            import features  # type: ignore[import-not-found]
            _FEATURES = frozenset(m.name for m in pkgutil.iter_modules(features.__path__)) | {"__init__"}
        except Exception:
            _FEATURES = frozenset()
    return _FEATURES


_FILES: frozenset[str] | None = None
_FEATURES: frozenset[str] | None = None


def _package_parts() -> frozenset[str]:
    """The zugzwang package's own top-level modules and subpackages (core, config, build_info, …): a checkout's tools/ or
    tests/ beside it, or a user's folder named zugzwang, are not the app's code."""
    global _PARTS
    if _PARTS is None:
        import pkgutil
        import zugzwang
        _PARTS = frozenset(m.name for m in pkgutil.iter_modules(zugzwang.__path__)) | {"__init__"}
    return _PARTS


_PARTS: frozenset[str] | None = None


def js_app_path(url: str) -> str | None:
    """The app-relative form of a webview script's address (assets/index-B1x2.js), or None outside the app's code."""
    m = _APP_ORIGIN.match(url.strip())
    if not m:
        return None
    path = m.group(1)
    if _THIRD_PARTY.search(path):
        return None
    m2 = _JS_APP_PATH.match(path)
    return m2.group(1) if m2 else None


def _func(name: str | None) -> str:
    name = (name or "").strip()
    if not name:
        return "?"
    return name if _FUNC_OK.match(name) else "?"


def parse_python_traceback(text: str) -> list[tuple[str, int, int | None, str]]:
    """(path, line, column, function) per 'File "…", line N, in f' line of a printed traceback, outermost first."""
    out: list[tuple[str, int, int | None, str]] = []
    for raw in (text or "").splitlines():
        m = _PY_TB_LINE.match(raw)
        if m:
            out.append((m.group("path"), int(m.group("line")), None, m.group("func") or "?"))
    return out


def parse_js_stack(stack: str) -> list[tuple[str, int, int | None, str]]:
    """(address, line, column, function) per frame of a webview stack: V8's (WebView2, Chromium) 'at f (url:1:2)' and
    WebKit's (macOS, Linux) 'f@url:1:2', innermost first as the engines print them."""
    out: list[tuple[str, int, int | None, str]] = []
    lines = (stack or "").splitlines()
    if any(re.match(r"^\s*at\s", ln) for ln in lines):
        # V8: every "at …" line is a frame; the others are the message
        for ln in lines:
            m = re.match(r"^\s*at\s+(?:async\s+)?(.*?)\s*$", ln)
            if not m:
                continue
            body = m.group(1)
            func, loc = "?", body
            if body.endswith(")") and " (" in body:
                func, loc = body.split(" (", 1)
                loc = loc[:-1]
            if loc.startswith("eval at ") or "(" in loc and not _LOC.search(loc):
                out.append(("<eval>", 0, None, func))       # an eval's frame: not the app's file, counted
                continue
            lm = _LOC.search(loc)
            if lm:
                out.append((lm.group("url"), int(lm.group("line")), int(lm.group("col")), func))
            else:
                out.append((loc, 0, None, func))
        return out
    for ln in lines:
        m = _WEBKIT_LINE.match(ln) or _BARE_LINE.match(ln)
        if m:
            d = m.groupdict()
            out.append((d["url"], int(d["line"] or 0), int(d["col"]) if d["col"] else None, d.get("func") or "?"))
    return out


def app_frames(raw: Iterable[tuple[str, int, int | None, str]], *, lang: str, innermost_first: bool,
               scrub: "Scrubber | None" = None) -> list[str]:
    """The frames from the app's own code, as 'path:line[:col] in function', innermost last; the others counted in one
    line, first."""
    rows = list(raw)
    if innermost_first:
        rows.reverse()
    kept: list[str] = []
    outside = 0
    for path, line, col, func in rows:
        rel = py_app_path(path) if lang == "python" else js_app_path(path)
        if rel is None:
            outside += 1
            continue
        loc = f"{rel}:{int(line)}" + (f":{int(col)}" if col is not None else "")
        name = _func(func)
        if scrub is not None and scrub._names(name) != name:
            name = "?"                       # a function named like a known name: not shown
        kept.append(f"{loc} in {name}"[:MAX_FRAME])
    if len(kept) > MAX_FRAMES:
        kept = kept[-MAX_FRAMES:]            # R1: at most 20 of the app's frames, the innermost
    if outside:
        kept.insert(0, f"… {outside} frame{'s' if outside != 1 else ''} outside the app")
    return kept


_FRAME_OK = re.compile(r"^(?P<path>zugzwang/[a-z0-9_/]+\.py|sidecar/[a-z0-9_/]+\.py|assets/[A-Za-z0-9_.-]+\.m?js"
                       r"|src/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:ts|svelte|js))"
                       r":\d+(?::\d+)? in (?P<func>[\w$.<>\[\] ?-]{1,80})\Z")
_OUTSIDE_OK = re.compile(r"^… (?:1 frame|(?:[2-9]|[1-9]\d+) frames) outside the app\Z")

# ── the message ──────────────────────────────────────────────────────────────────────────────────────────────────────

_FILE_URL = re.compile(r"\bfile:/*(?=[/~]|[A-Za-z]:)", re.IGNORECASE)
#: an address without its scheme: the two sites, and any name under a common top-level domain with a path
_BARE_URL = re.compile(r"(?<![\w./-])(?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|dev|app|co|uk|de|fr|ru)(?::\d+)?(?:/[^\s'\"<>()]*)?(?![\w.-])",
                       re.IGNORECASE)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
#: a network address: IPv4 (with its port) and IPv6
_IP = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?![\w.])|(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{1,4}(?![\w:])")
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s'\"<>()]+", re.IGNORECASE)
_HANDLE = re.compile(r"(?<![\w<])@[A-Za-z0-9_-]{2,}")
#: quoted text: an opening quote not after a letter (so "can't" is no quote), a closing one not before a letter
_QUOTES = (
    re.compile(r"(?<![A-Za-z])(?:[bBrRuUfF]{1,2})?'(?:[^'\n]|'(?=[A-Za-z]))*'(?![A-Za-z])"),
    re.compile(r'"[^"\n]*"'),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"‘[^’\n]*’"),
    re.compile(r"“[^”\n]*”"),
)
#: a path's folder (spaces inside, the user's placeholder allowed) and its last part: with spaces only when it ends in an
#: extension (my games.pgn), else up to a space
#: a user name with a space, marked before the paths (Scrubber._early): word characters, so a path rule takes it as a folder
_USER_MARK = "zzuserzz"
_SEG = r"(?:[^\\/\n\r'\"|*?:]+)"
_LAST = r"(?:[^\\/\s'\"|*?:]+(?: [^\\/\s'\"|*?:]+)*\.[A-Za-z][A-Za-z0-9]{0,7}(?![\w])|[^\\/\s'\"|*?:,;)]*)"
_WIN_PATH = re.compile(r"(?<![\w~])(?:\\\\[?.]\\)?(?:[A-Za-z]:|\\{2,4}[^\\/\s]+|%[A-Za-z_]+%|\$[A-Za-z_]+)(?:\\\\|[\\/])(?:"
                       + _SEG + r"(?:\\\\|[\\/]))*" + _LAST)
_WIN_ROOTED = re.compile(r"(?<![\w\\/<>~:])\\{1,2}(?:" + _SEG + r"\\{1,2})+" + _LAST
                         + r"|(?<![\w\\/<>~:])\\[^\\/\s'\"<>|*?:]+\.[A-Za-z][A-Za-z0-9]{0,7}(?![\w\\])")
_POSIX_PATH = re.compile(r"(?<![\w>.:/])(?:~[\w.-]*|\.{1,2})?/{1,2}(?:" + _SEG + r"/)+" + _LAST
                         + r"|(?<![\w>.:/~])/[^/\s'\"<>|*?:]+\.[A-Za-z][A-Za-z0-9]{0,7}(?![\w/])"
                         + r"|(?<![\w>.:/])~(?:[\w.-]+(?=[\\/]))?(?:[\\/]{1,2}(?:" + _SEG + r"[\\/]{1,2})*" + _LAST + r")?")
#: a relative path with a file at its end (games/x.pgn, games\x.pgn)
_REL_PATH = re.compile(r"(?<![\w<>./\\-])[\w.-]+(?:[\\/][\w.-]+)*[\\/][\w-][\w.-]*(?: [\w.-]+)*\.[A-Za-z][A-Za-z0-9]{0,7}(?![\w])")
_FEN = re.compile(r"(?<![\w/])[pnbrqkPNBRQK1-8]{1,8}(?:/[pnbrqkPNBRQK1-8]{1,8}){7}"
                  r"(?:\s+[wb](?:\s+(?:-|[KQkq]{1,4})(?:\s+(?:-|[a-h][36])(?:\s+\d+\s+\d+)?)?)?)?")
_PGN_TAG = re.compile(r"\[[A-Za-z]+ (?:'…'|\"[^\"\n]*\")\]")
_MOVE = re.compile(r"(?<![\w<-])(?:\d+\.(?:\.\.)?\s*)?"
                   r"(?:O-O(?:-O)?|0-0(?:-0)?|[KQRBN]?[a-h][1-8][-x][a-h][1-8](?:=?[QRBN])?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8](?:=?[QRBN])?|[a-h][1-8][a-h][1-8][qrbn]?"
                   r"|[a-h][1-8](?:=?[QRBN])?)[+#]?(?![\w>-])")
_MOVE_RUN = re.compile(r"<move>(?:[\s,]+<move>)+")
#: a UUID, and a token of 12 or more of base64url's characters with a digit and a letter (a game's id on the Friends
#: server, a token): game ids joined by - or _
_UUID = re.compile(r"(?<![\w-])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![\w-])")
_TOKEN = re.compile(r"(?<![\w<-])(?=[\w-]*\d)(?=[\w-]*[A-Za-z])(?=[\w-]*[A-Z])(?=[\w-]*[a-z])[A-Za-z0-9_-]{12,}(?![\w>-])")
#: a number of 3 digits or more (a database's ids too), not after a decimal point; an HTTP status is kept (below)
_NUMBER = re.compile(r"(?<![0-9.])\d{3,}(?![0-9])")
_STATUS = re.compile(r"(?:\bHTTP(?:/[\d.]+)?|\bstatus|\bcode)[\s:=]*\Z", re.IGNORECASE)
_MIXED = re.compile(r"(?<![A-Za-z0-9<-])(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{8,}(?![A-Za-z0-9>-])")
#: a Lichess game id of letters only: eight letters with a capital after the first (random case, not a word; camel case and
#: the app's own identifiers excepted)
_LETTER_ID = re.compile(r"(?<![A-Za-z0-9<-])[A-Za-z]{8,}(?![A-Za-z0-9>-])")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,59}")
#: a word in camel case (WinError, getState): code, not a random id
_CAMEL = re.compile(r"(?:[A-Z]?[a-z]{2,})(?:[A-Z][a-z]{2,})+|[a-z]{2,}(?:[A-Z][a-z]{2,})+")
_WORD = re.compile(r"(?<![\w<-])[\w-]+(?![\w>-])")


@dataclass
class Scrubber:
    """The scrubbing rules, with what this computer adds to them: the home folder, the user name, the known names."""

    home: str | None = None
    user: str | None = None
    names: set[str] = field(default_factory=set)
    #: this computer's network name (socket.gethostname()), and its first label
    computer: str | None = None
    #: identifiers of the app's own code, kept when quoted in a message (code_vocabulary())
    vocabulary: frozenset[str] = frozenset()

    @classmethod
    def here(cls, names: Iterable[str | None] = ()) -> "Scrubber":
        """This computer's home folder and user name (HOME or USERPROFILE; USER or USERNAME), and the names given."""
        home = os.environ.get("USERPROFILE") if os.name == "nt" else os.environ.get("HOME")
        home = home or os.path.expanduser("~")
        user = (os.environ.get("USERNAME") or os.environ.get("USER")
                or (os.path.basename(home.rstrip("/\\")) if home else None))
        try:
            import socket
            computer = socket.gethostname() or None
        except OSError:
            computer = None
        return cls(home=home, user=user, names=normalise_names(names), vocabulary=code_vocabulary(), computer=computer)

    def _home_and_user(self, s: str) -> str:
        s = self._home(s).replace(_USER_MARK, "<user>")
        if self.computer:
            for c in sorted({self.computer, self.computer.split(".")[0]}, key=len, reverse=True):
                if len(c) >= 3:
                    s = re.sub(r"(?<![A-Za-z0-9<])" + re.escape(c) + r"(?![A-Za-z0-9>])", "<computer>", s, flags=re.IGNORECASE)
        if self.user and len(self.user) >= 2:
            # joined to a word by _ or - still counts (jane_backup, jane-macbook)
            s = re.sub(r"(?<![A-Za-z0-9<])" + re.escape(self.user) + r"(?![A-Za-z0-9>])", "<user>", s, flags=re.IGNORECASE)
        return s

    def _early(self, s: str) -> str:
        """Before the paths: the home folder becomes ~ (so a path under it is still one), and a user name with a space a mark
        the path rules read as a folder's name; _home_and_user, after them, turns what is left into <user>."""
        s = self._home(s)
        if self.user and " " in self.user.strip():
            s = re.sub(r"(?<![A-Za-z0-9<])" + re.escape(self.user) + r"(?![A-Za-z0-9>])", _USER_MARK, s, flags=re.IGNORECASE)
        return s

    def _home(self, s: str) -> str:
        if self.home and len(self.home.strip("/\\")) > 2:
            h = self.home.rstrip("/\\")
            forms = {h, h.replace("\\", "/"), h.replace("/", "\\"), h.replace("\\", "\\\\").replace("/", "\\\\")}
            for form in sorted(forms, key=len, reverse=True):
                s = re.sub(re.escape(form) + r"(?=[/\\]|\b|$)", "~", s, flags=re.IGNORECASE)
        return s

    def _names(self, s: str) -> str:
        if not self.names:
            return s
        return _WORD.sub(lambda m: "<name>" if m.group(0).lower() in self.names else m.group(0), s)

    def _quoted(self, m: re.Match) -> str:
        inner = m.group(0)[1:-1]
        keep = (_IDENT.fullmatch(inner) is not None and inner in self.vocabulary and inner.lower() not in self.names
                and (not self.user or inner.lower() != self.user.lower()) and not _MOVE.fullmatch(inner)
                and not _MIXED.fullmatch(inner))
        return "'" + inner + "'" if keep else "'…'"

    def _addresses(self, s: str) -> str:
        """Paths, URLs, email addresses and handles; a path or an address in the app's own code made relative (R3, 1)."""
        s = _FILE_URL.sub("", s)
        s = _EMAIL.sub("<email>", s)
        s = _URL.sub(lambda m: js_app_path(m.group(0)) or "<url>", s)
        s = _BARE_URL.sub("<url>", s)
        s = _HANDLE.sub("<name>", s)
        s = _IP.sub("<address>", s)
        return self._early(s)   # before the paths: the home, and a user name with a space, taken whole

    def _paths(self, s: str) -> str:
        s = _WIN_PATH.sub(lambda m: py_app_path(m.group(0)) or "<path>", s)
        s = _WIN_ROOTED.sub("<path>", s)
        s = _POSIX_PATH.sub(lambda m: py_app_path(m.group(0)) or "<path>", s)
        s = _REL_PATH.sub(lambda m: _app_relative(m.group(0)) or "<path>", s)
        return self._home_and_user(s)

    def _ids(self, s: str) -> str:
        s = _FEN.sub("<position>", s)
        s = _UUID.sub("<id>", s)
        s = _TOKEN.sub(lambda m: m.group(0) if m.group(0) in self.vocabulary else "<id>", s)
        s = _MIXED.sub("<id>", s)
        s = _NUMBER.sub(lambda m: m.group(0) if (len(m.group(0)) == 3 and _STATUS.search(m.string[:m.start()]))
                        else "<number>", s)
        def letters(m: re.Match) -> str:
            t = m.group(0)
            if t in self.vocabulary or _CAMEL.fullmatch(t):
                return t
            switches = sum(1 for a, b in zip(t, t[1:]) if a.isupper() != b.isupper())
            if (len(t) == 8 and any(ch.isupper() for ch in t[1:])) or (len(t) > 8 and switches >= 4):
                return "<id>"
            return t
        return _LETTER_ID.sub(letters, s)

    def _personal_once(self, s: str) -> str:
        s = self._paths(self._addresses(s))
        return self._names(self._ids(s))

    def personal(self, s: str, cap: int = MAX_SHOWN) -> str:
        """The rules for a flag's own words (what was shown, the note): paths, addresses, handles, the home folder, the user
        and computer names, positions, game ids and known names; the moves stay (they are what was shown)."""
        return _fixed(self._personal_once, str(s or ""), cap)

    def _message_once(self, s: str) -> str:
        s = " ".join(s.split())
        s = self._addresses(s)
        s = _PGN_TAG.sub("<pgn>", s)
        s = re.sub(r"<pgn>(?:\s*<pgn>)+", "<pgn>", s)
        for q in _QUOTES:
            s = q.sub(self._quoted, s)
        s = self._paths(s)
        s = _FEN.sub("<position>", s)
        s = _MOVE.sub("<move>", s)
        s = _MOVE_RUN.sub("<move>", s)
        s = self._ids(s)
        return self._names(s)

    def message(self, s: str) -> str:
        """Every rule, for an error's message: nothing of the user's survives in it."""
        return _fixed(self._message_once, str(s or ""), MAX_MESSAGE)


def code_vocabulary() -> frozenset[str]:
    """The identifiers of the app's own Python code (every name its loaded modules' code objects use) and the builtins':
    a quoted one of these in a message is code ('NoneType', 'ply'), not something of the user's."""
    import builtins
    import types
    out: set[str] = set(dir(builtins)) | {"NoneType"}

    def walk(code: types.CodeType) -> None:
        out.update(code.co_names, code.co_varnames, code.co_freevars, code.co_cellvars)
        for c in code.co_consts:
            if isinstance(c, types.CodeType):
                walk(c)
            elif isinstance(c, str) and _IDENT.fullmatch(c):
                out.add(c)

    for name, mod in list(sys.modules.items()):
        if not (name == "zugzwang" or name.startswith(("zugzwang.", "features", "sidecar")) or name == "__main__"):
            continue
        for v in list(vars(mod).values()):
            fn = getattr(v, "__func__", v)
            if isinstance(fn, types.FunctionType):
                walk(fn.__code__)
            elif isinstance(v, type) and getattr(v, "__module__", "") == name:
                out.add(v.__name__)
                for a in list(vars(v).values()):
                    f2 = getattr(a, "__func__", getattr(a, "fget", a))
                    if isinstance(f2, types.FunctionType):
                        walk(f2.__code__)
        out.update(k for k in vars(mod) if _IDENT.fullmatch(k))
    return frozenset(x for x in out if _IDENT.fullmatch(x))


def _app_relative(p: str) -> str | None:
    """A relative path that is the app's own code, kept (zugzwang/core/x.py, sidecar/main.py, assets/index-B.js)."""
    q = p.replace("\\", "/")
    if q.endswith(".py"):
        return py_app_path(q) if py_app_path(q) == q else None
    return q if re.fullmatch(r"assets/[A-Za-z0-9_.-]+\.m?js", q) else None


def _cut(s: str, cap: int) -> str:
    """At most cap characters: cut at the last space, so no word is left half (a half word can read as something else)."""
    if len(s) <= cap:
        return s
    head = s[: cap - 2]
    sp = head.rfind(" ")
    return (head[:sp] if sp > cap // 2 else head[: cap - 2]).rstrip() + " …"


def _fixed(rules, s: str, cap: int) -> str:
    """The rules, then the cut, until nothing changes: so scrubbing twice changes nothing (R3, 10)."""
    for _ in range(8):
        nxt = _cut(rules(s), cap)
        if nxt == s:
            return s
        s = nxt
    return s


#: words that stand for no one: a local game's "players" and PGN's placeholders
_NOT_NAMES = frozenset({"white", "black", "stockfish", "level", "player", "guest", "anonymous", "computer", "engine",
                        "maia", "zugzwang", "you", "me", "unknown", "the", "and", "von", "van", "der", "de", "da"})


def normalise_names(names: Iterable[str | None]) -> set[str]:
    """Known names, lower-cased, as the scrubber matches them (whole words of letters, digits, _ and -); a name under two
    characters is left out (it would hide ordinary words and identifies no one). A name with spaces, commas or dots (PGN's
    "Carlsen, Magnus") gives each of its words of three characters or more; words that stand for no one ("White",
    "Stockfish", "Level") are not names."""
    out: set[str] = set()
    for n in names:
        whole = str(n or "").strip().lower()
        parts = [whole] if re.fullmatch(r"[\w-]*[^\W_][\w-]*", whole) else [
            p for p in re.split(r"[\s,.;:()\[\]'\"/]+", whole) if len(p) >= 3]       # "Carlsen, Magnus" → carlsen, magnus
        for v in parts:
            if len(v) >= 2 and re.fullmatch(r"[\w-]*[^\W_][\w-]*", v) and v not in PLACEHOLDERS and v not in _NOT_NAMES:
                out.add(v)
    return out


# ── where this runs ──────────────────────────────────────────────────────────────────────────────────────────────────

_ARCH = {"arm64": "aarch64", "aarch64": "aarch64", "amd64": "x86_64", "x86_64": "x86_64", "x64": "x86_64",
         "i386": "i686", "i686": "i686", "x86": "i686"}


def platform_tag(target: str | None = None) -> str:
    """The updater's target and architecture, as the install count names them: darwin-aarch64, windows-x86_64. From the
    build's Rust target triple when there is one (aarch64-apple-darwin), else this Python's."""
    if target == "web" or sys.platform == "emscripten":
        return "web"                       # WEB-1 F: the website (its build's target), as the visit count names it
    if target:
        t = target.lower()
        arch = t.split("-", 1)[0]
        osname = "darwin" if "darwin" in t else "windows" if "windows" in t else "linux" if "linux" in t else "unknown"
        return f"{osname}-{_ARCH.get(arch, arch)}"
    osname = "darwin" if sys.platform == "darwin" else "windows" if sys.platform.startswith("win") else "linux"
    arch = platform.machine().lower()
    return f"{osname}-{_ARCH.get(arch, arch or 'unknown')}"


def os_tag() -> str:
    """The operating system's name and major version only: macOS 26, Windows 11, Linux 6."""
    try:
        if sys.platform == "emscripten":
            return "browser"               # WEB-1 F: the website; the core cannot see the device's system, and does not ask
        if sys.platform == "darwin":
            major = (platform.mac_ver()[0] or "").split(".")[0]
            return f"macOS {major}".strip()
        if sys.platform.startswith("win"):
            v = sys.getwindowsversion()  # type: ignore[attr-defined]
            return "Windows 11" if v.major == 10 and v.build >= 22000 else f"Windows {v.major}"
        return f"Linux {platform.release().split('.')[0]}".strip()
    except Exception:
        return "unknown"


# ── the reports ──────────────────────────────────────────────────────────────────────────────────────────────────────

_KIND = re.compile(r"^[A-Za-z_][\w.]{0,59}\Z")
_WHERE = re.compile(r"^(?:screen [a-z][a-z0-9-]{0,39}|sidecar [a-z][a-z0-9_]{0,59}|app)\Z")


def error_kind(name: str | None) -> str:
    v = str(name or "").strip()
    return v if _KIND.match(v) else "Error"


def where_of(kind: str, name: str = "") -> str:
    """screen review, sidecar games_list or app: anything else reads as app."""
    w = f"{kind} {name}".strip() if kind in ("screen", "sidecar") else "app"
    return w if _WHERE.match(w) else "app"


def error_report(*, app: str, platform_: str, os_: str, where: str, kind: str, message: str,
                 frames: list[str], scrub: Scrubber) -> dict:
    """R1's object, in R1's order, the message scrubbed; within 8 KB (the outermost frames dropped first, and counted)."""
    def short(v: str) -> str:
        return " ".join(str(v).split())[:80]
    r = {"report": "error", "app": short(app), "platform": short(platform_), "os": short(os_),
         "where": where if _WHERE.match(where) else "app", "error": error_kind(kind),
         "message": scrub.message(message), "frames": list(frames)}
    while len(report_text(r).encode("utf-8")) > MAX_BYTES and r["frames"]:
        fr = r["frames"]
        outside = int(fr[0].split()[1]) if fr and _OUTSIDE_OK.match(fr[0]) else 0
        app_part = fr[1:] if outside else fr
        if not app_part:
            break
        app_part = app_part[1:]
        n = outside + 1
        r["frames"] = [f"… {n} frame{'s' if n != 1 else ''} outside the app"] + app_part
    return r


def exception_kind(exc: BaseException) -> str:
    """The class's name; outside the builtins, with its module's last part (sqlite3.OperationalError, chess.IllegalMoveError)."""
    cls = type(exc)
    if cls.__module__ in ("builtins", "__main__"):
        return cls.__name__
    return f"{cls.__module__.rsplit('.', 1)[-1]}.{cls.__name__}"


def from_exception(exc: BaseException, *, where: str, app: str, platform_: str, os_: str, scrub: Scrubber) -> dict:
    """A report for an exception this process caught: its kind, its message, its traceback's frames in the app."""
    raw = [(f.filename, f.lineno or 0, None, f.name) for f in traceback.extract_tb(exc.__traceback__)]
    return error_report(app=app, platform_=platform_, os_=os_, where=where, kind=exception_kind(exc), message=str(exc),
                        frames=app_frames(raw, lang="python", innermost_first=False, scrub=scrub), scrub=scrub)


def from_webview(*, where: str, kind: str, message: str, stack: str, app: str, platform_: str, os_: str,
                 scrub: Scrubber) -> dict:
    """A report for an error the webview caught: the message and the stack as the engine printed them."""
    return error_report(app=app, platform_=platform_, os_=os_, where=where, kind=kind, message=message,
                        frames=app_frames(parse_js_stack(stack), lang="js", innermost_first=True, scrub=scrub), scrub=scrub)


def flag_report(*, app: str, platform_: str, os_: str, flag: str, shown: str, label: str | None, note: str,
                versions: str, link: str | None, move: str | None, scrub: Scrubber) -> dict:
    """R2's object; the link and the move only when given (the user ticked "Include the game's link")."""
    def short(v: str, n: int = 80) -> str:
        return " ".join(str(v or "").split())[:n]
    out: dict = {"report": "flag", "app": short(app), "platform": short(platform_), "os": short(os_),
                 "flag": short(flag, 40) if _FLAG_KIND.fullmatch(short(flag, 40)) else "other",
                 "shown": scrub.personal(str(shown or "").strip(), MAX_SHOWN)}
    if label and _LABEL.fullmatch(short(label, 40)):
        out["label"] = short(label, 40)
    out["note"] = scrub.personal(" ".join(str(note or "").split()), MAX_NOTE)
    out["versions"] = short(versions) if _VERSIONS.fullmatch(short(versions)) else ""
    if link and _GAME_LINK.match(link):
        out["link"] = link
        if move and _MOVE_NO.match(move):
            out["move"] = move
    return out


def report_text(report: dict) -> str:
    """The exact text shown and sent: the object as JSON, two-space indented, keys in R1's or R2's order."""
    return json.dumps(report, indent=2, ensure_ascii=False)


#: a game's page on the two sites: the only links a flag may carry
_GAME_LINK = re.compile(r"^https://(?:www\.chess\.com/game/(?:live|daily)/\d{1,15}|lichess\.org/[A-Za-z0-9]{8})\Z")
_MOVE_NO = re.compile(r"^\d{1,3}\.(?:\.\.)?\Z")
#: what a flag may say it is (FlagThis's kinds: a label, a claim, a description, a report line or moment, …), a label's
#: words, and the versions' form
_FLAG_KIND = re.compile(r"[a-z][a-z -]{0,39}")
_LABEL = re.compile(r"[A-Za-z][A-Za-z !?-]{0,39}")
_VERSIONS = re.compile(r"[a-z0-9 (),.-]{0,80}")
_SHORT = re.compile(r"^[^\n]{0,80}\Z")


def game_link(source: str | None, platform_game_id: str | None) -> str | None:
    """A game's page on Chess.com or Lichess, or None (a game played here, against a friend, or imported without one)."""
    gid = str(platform_game_id or "")
    if source == "chesscom" and re.fullmatch(r"\d{1,15}", gid):
        return f"https://www.chess.com/game/live/{gid}"
    if source == "lichess" and re.fullmatch(r"[A-Za-z0-9]{8}", gid):
        return f"https://lichess.org/{gid}"
    return None


def _frame_ok(f: str, scrub: Scrubber) -> bool:
    """A frame the builder makes: an app module's path (the package's own, the sidecar's, the webview's bundle), a function
    named as code, and nothing of the user's (the user and computer names, a known name as the function)."""
    m = _FRAME_OK.match(f)
    if not m:
        return False
    path, func = m.group("path"), m.group("func")
    if path.endswith(".py") and py_app_path(path) != path:
        return False
    # the path is one of the app's modules and the function a name in its code: the user and computer names are not looked
    # for there (a user named "user" would refuse rpc_user_move); a known name as the function is shown as ? by the builder
    return scrub._names(func) == func and (func == "?" or _FUNC_OK.match(func) is not None)


class NotAReport(ValueError):
    """A text that is not a report this module would build: never sent."""


def check_text(text: str, scrub: Scrubber) -> dict:
    """The report in the text, if it is one this module builds and the scrubber leaves unchanged; else NotAReport. The
    sidecar sends a text only after this check (R3, 10)."""
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_BYTES:
        raise NotAReport("too long")
    try:
        r = json.loads(text)
    except ValueError:
        raise NotAReport("not JSON") from None
    if not isinstance(r, dict):
        raise NotAReport("not an object")
    if text != report_text(r):
        raise NotAReport("not in the report's form")
    for k in ("app", "platform", "os"):
        if not isinstance(r.get(k), str) or not _SHORT.match(r[k]):
            raise NotAReport(f"bad {k}")
    if r.get("report") == "error":
        if tuple(r) != ERROR_KEYS:
            raise NotAReport("not an error report's fields")
        if not _WHERE.match(str(r["where"])) or not _KIND.match(str(r["error"])):
            raise NotAReport("bad where or error")
        if not isinstance(r["message"], str) or scrub.message(r["message"]) != r["message"]:
            raise NotAReport("the message is not scrubbed")
        frames = r["frames"]
        if not isinstance(frames, list) or not all(isinstance(f, str) and len(f) <= MAX_FRAME for f in frames):
            raise NotAReport("a frame outside the app's form")
        body = frames[1:] if frames and _OUTSIDE_OK.match(frames[0]) else frames
        if len(body) > MAX_FRAMES or not all(_frame_ok(f, scrub) for f in body):
            raise NotAReport("a frame outside the app's form")
        return r
    if r.get("report") == "flag":
        keys = tuple(r)
        if keys != tuple(k for k in FLAG_KEYS if k in r) or not {
                "report", "app", "platform", "os", "flag", "shown", "note", "versions"} <= set(keys):
            raise NotAReport("not a flag's fields")
        for k, form in (("flag", _FLAG_KIND), ("label", _LABEL), ("versions", _VERSIONS)):
            if k in r and (not isinstance(r[k], str) or not form.fullmatch(r[k])):
                raise NotAReport(f"bad {k}")
        for k, cap in (("shown", MAX_SHOWN), ("note", MAX_NOTE)):
            v = r[k]
            if not isinstance(v, str) or len(v) > cap or scrub.personal(v, cap) != v:
                raise NotAReport(f"the {k} is not scrubbed")
            if v != (" ".join(v.split()) if k == "note" else v.strip()):
                raise NotAReport(f"the {k} is not as the builder writes it")
        if "move" in r and "link" not in r:
            raise NotAReport("a move without the link")
        if "link" in r and not (isinstance(r["link"], str) and _GAME_LINK.match(r["link"])):
            raise NotAReport("not a game's link")
        if "move" in r and not (isinstance(r["move"], str) and _MOVE_NO.match(r["move"])):
            raise NotAReport("bad move")
        return r
    raise NotAReport("not a report")


def send(text: str, base_url: str, *, timeout: float = 15.0) -> None:
    """POST the text, as it is, to <base>/v1/reports; raises (urllib's HTTPError, URLError, OSError) when it is not taken."""
    from zugzwang.core.platform_sync import _tls_context
    req = urllib.request.Request(base_url.rstrip("/") + "/v1/reports", data=text.encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "Zugzwang"})
    ctx = _tls_context() if base_url.startswith("https:") else None
    extra = {"context": ctx} if ctx is not None else {}
    with urllib.request.urlopen(req, timeout=timeout, **extra) as resp:
        resp.read()
