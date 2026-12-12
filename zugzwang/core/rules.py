"""UPDATE-1 C (UPDATES.md U1-U7, U13-U17; APPROVED 2026-12-10): the signed rules file for the app's web features.

**Declarative rules, never code.** The file says, per site (Chess.com, Lichess), whether Sync is on and the message shown when it is
off, where the games are fetched from (an address on the site's own host), and how each id SYNC-FIX stores is read (ordered recipes: a
JSON field or a PGN header, a pattern, a group); per channel (only "beta" today) the minimum version a build must have, the version the
update route offers and the versions it never offers; and an optional short banner. Nothing in it runs: the patterns are a checked subset
of Python's re that cannot backtrack (U5), and the texts are plain text with no address but our domain.

Trust (U2-U4, U13, U14): the file is an envelope {"rules": <base64 of the exact bytes signed>, "sig": <base64>, "key": <key id>} signed
with Ed25519 by a key of its own (not the updater's). The app holds two public keys, the current and the next. A file is accepted only
with a good signature by one of them, schema 1, every field in form and bounds, an expiry still ahead, and a serial not below the highest
one ever accepted (the same serial only with the same bytes): a replayed old file is refused. The file in force is the kept (last good
fetched) file when it is unexpired and its serial is at least the shipped copy's; otherwise the copy shipped in the build, which never
expires. So a network or server failure can never turn on a switch a good file turned off: it leaves the last good file in force.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

import zugzwang.config as C

logger = logging.getLogger(__name__)

SCHEMA = 1
#: the envelope's largest size, in bytes
MAX_FILE = 64 * 1024
#: a banner's or a message's longest text
MAX_TEXT = 200
#: a pattern's longest text, and the longest text a pattern reads (the rest is cut off first)
MAX_PATTERN = 160
MAX_INPUT = 512
#: at most this many alternations in one pattern
MAX_ALTERNATIONS = 4
#: a pattern slower than this on the worst-case texts is refused (U5)
PATTERN_BUDGET_S = 0.020
#: the recipes one id kind may list
MAX_RECIPES = 8
#: a file's expiry may be at most this long after it was issued
MAX_LIFETIME = timedelta(days=400)

SITES = ("chesscom", "lichess")
#: the id kinds SYNC-FIX stores, per site: Chess.com's number (games.external_id) and UUID (games.external_uuid); Lichess's 8 characters
ID_KINDS = {"chesscom": ("id", "uuid"), "lichess": ("id",)}
#: the fetch addresses a site's entry names, and the one host each may use
ENDPOINTS = {"chesscom": {"archives": "api.chess.com"}, "lichess": {"games": "lichess.org"}}
#: our domain: the only one a banner or a message may name an address on
OUR_DOMAIN = "zugzwangapp.com"
CHANNEL_RE = re.compile(r"^[a-z]{2,12}$")
VERSION_RE = re.compile(r"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:-beta\.(\d{1,4}))?$")
#: what a header or JSON field name may be
FIELD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,39}$")
#: text that reads as an address: "scheme://", a scheme that needs no slashes, "www.", a dotted host name (any script), an IP address.
#: A word.word with no space is read as a host: the owner's tool says so ("put a space after a full stop").
_SCHEME_SLASHES_RE = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*)://")
_BARE_SCHEMES = ("mailto", "javascript", "vbscript", "data", "file", "tel", "sms", "blob", "about", "intent", "market",
                 "magnet", "ms-settings", "ms-windows-store", "zugzwang", "tauri", "ipc", "x-apple", "itms", "skype", "callto",
                 "sip", "sips", "geo", "facetime", "maps", "webcal", "feed", "news", "irc", "ircs", "ssh", "telnet", "rtsp",
                 "mms", "git", "steam", "spotify", "slack", "discord", "zoommtg", "msteams", "tg", "whatsapp", "viber",
                 "bitcoin", "ethereum", "fb", "twitter", "line", "signal", "matrix", "xmpp", "facetime-audio")
#: the schemes that run code, whatever follows the colon ("javascript: …"); every other listed scheme only with text right after it
_CODE_SCHEMES = ("javascript", "vbscript")
_CODE_SCHEME_RE = re.compile(r"(?i)(?<![\w.+-])(" + "|".join(re.escape(s) for s in _CODE_SCHEMES) + r"):")
#: the rest only when text follows the colon at once ("News: …" is a sentence)
_BARE_SCHEME_RE = re.compile(r"(?i)(?<![\w.+-])(" + "|".join(re.escape(s) for s in _BARE_SCHEMES) + r"):(?=\S)")
#: a data address that can run: a browser strips the spaces before its media type, so "data: text/html,…" runs as one, whatever stands
#: between the type and its comma. A type that runs (html, xml, svg, script in it; the type read with a browser's token characters,
#: letters, digits and !#$%&'*+.^_`|~-, so "https:" is no type) is refused whatever follows; any other word/word
#: passes ("Data: games/puzzles, PGN files." is a sentence; a data address of another type runs nothing)
_DATA_RE = re.compile(r"(?i)(?<![\w.+-])data:\s*[\w!#$%&'*+.^`|~-]+/[\w!#$%&'*+.^`|~-]*?(?:html|xml|svg|script)")
#: an IPv4 address in hexadecimal parts (0x7f.0.0.1)
_HEX_IP_RE = re.compile(r"(?i)(?<![\w.])(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+)){3}(?![\w])")
#: an address on our own domain, its path included ("https://zugzwangapp.com/help.html"): the host scan does not read its path
_OURS_RE = re.compile(r"(?i)https://(?:[a-z0-9-]+\.)*zugzwangapp\.com(?=[/?#]|\s|$)\S*")
_HOST_RE = re.compile(r"(?i)(?<![\w-])((?:[\w-]+\.)+(?:xn--[a-z0-9-]+|[^\W\d_]{2,}))(?![\w-])")
_IP_RE = re.compile(r"(?i)(?<!\w)(?<!\d\.)(?<!version )(?<!v)(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}"
                    r"(?!\w)(?!\.\d)")
#: full stops other than "." that a browser reads as one
_DOTS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": ".", "\u2024": ".", "\ufe52": "."})
#: the sites' own names, written as their domains, may stand in text as names (never as links: no scheme, no path)
_SITE_NAMES = {"chess.com", "lichess.org"}
#: "Chess.com/Lichess": two site names side by side are names, not a path
_PAIR_RE = re.compile(r"(?i)\b(chess\.com|lichess\.org|lichess)/(?=(?:chess\.com|lichess\.org|lichess)\b)")
_BIDI = set("‪‫‬‭‮⁦⁧⁨⁩")


class RulesUnavailable(RuntimeError):
    """No rules at all (a damaged install): the readers fall back to the SYNC-FIX code the shipped recipes reproduce."""


class RulesError(ValueError):
    """A rules file that fails a check; check names which (the log says it)."""

    def __init__(self, check: str, message: str):
        super().__init__(f"{check}: {message}")
        self.check = check


# -- versions ---------------------------------------------------------------------------------------------------------

def version_key(v: str) -> tuple[int, int, int, int, int] | None:
    """A released version's order: 0.1.0-beta.9 < 0.1.0-beta.10 < 0.1.0; None for anything else ("dev")."""
    m = VERSION_RE.match(v or "")
    if not m:
        return None
    a, b, c, beta = m.groups()
    return (int(a), int(b), int(c), 0 if beta is not None else 1, int(beta or 0))


def below(version: str, minimum: str | None) -> bool:
    """Whether *version* is a released version below *minimum* (never for a dev build or no minimum)."""
    if not minimum:
        return False
    v, m = version_key(version), version_key(minimum)
    return v is not None and m is not None and v < m


# -- patterns (U5) ----------------------------------------------------------------------------------------------------

_ESC_CLASSES = set("dDwWsSbB")
_WORST_TEXTS = (
    "a" * MAX_INPUT, "0" * MAX_INPUT, "/" * MAX_INPUT, "-" * MAX_INPUT, ("ab/" * MAX_INPUT)[:MAX_INPUT],
    ("0/" * MAX_INPUT)[:MAX_INPUT], ("0123456789abcdef" * 64)[:MAX_INPUT], ("lichess.org/" * 64)[:MAX_INPUT],
    ("chess.com/game/live/" * 40)[:MAX_INPUT],
)


def check_pattern(p: object, *, timed: bool = True) -> re.Pattern:
    """A pattern from the file, compiled, if it is in the subset that cannot hang the app; else RulesError("pattern").

    The subset: at most MAX_PATTERN characters; every quantifier possessive (*+, ++, ?+, {m,n}+), so the engine never backtracks
    into what a quantifier took; a group may carry only ?+; no backreference, lookbehind, named group, conditional, comment or inline
    flag; at most MAX_ALTERNATIONS '|'. Then it is timed on worst-case texts of MAX_INPUT characters and refused over the budget."""
    if not isinstance(p, str) or not p:
        raise RulesError("pattern", "a pattern must be a non-empty string")
    if len(p) > MAX_PATTERN:
        raise RulesError("pattern", f"a pattern is at most {MAX_PATTERN} characters")
    if any(ord(ch) < 32 for ch in p):
        raise RulesError("pattern", "a pattern has no control characters")
    i, n = 0, len(p)
    alternations = 0
    prev = None          # the last item: "atom", "group" (a closed group), "quant", "anchor", or None (start, after "(" or "|")

    def quantifier_at(j: int) -> int | None:
        """The end of a quantifier starting at j (before its possessive '+'), or None."""
        if j >= n:
            return None
        if p[j] in "*+?":
            return j + 1
        if p[j] == "{":
            m = re.match(r"\{(\d{1,3})(,(\d{0,3}))?\}", p[j:])
            if not m:
                raise RulesError("pattern", "a brace is a quantifier {m}, {m,} or {m,n}, or written \\{")
            hi = m.group(3)
            if hi not in (None, "") and int(hi) < int(m.group(1)):
                raise RulesError("pattern", "a quantifier {m,n} needs m <= n")
            return j + m.end()
        return None

    while i < n:
        ch = p[i]
        end = quantifier_at(i) if prev in ("atom", "group") else None
        if end is not None:
            if end >= n or p[end] != "+":
                raise RulesError("pattern", f"every quantifier is possessive (add '+' after '{p[i:end]}')")
            if prev == "group" and p[i:end] != "?":
                raise RulesError("pattern", "a group may carry only '?+'")
            i, prev = end + 1, "quant"
            continue
        if ch in "*+?{":
            raise RulesError("pattern", f"a quantifier with nothing to repeat at {i}")
        if ch == "\\":
            if i + 1 >= n:
                raise RulesError("pattern", "a pattern does not end in '\\'")
            nxt = p[i + 1]
            if nxt.isalnum() and nxt not in _ESC_CLASSES:
                raise RulesError("pattern", f"the escape '\\{nxt}' is not allowed (only \\d \\D \\w \\W \\s \\S \\b \\B and escaped punctuation)")
            i, prev = i + 2, ("anchor" if nxt in "bB" else "atom")
            continue
        if ch == "[":
            j = i + 1
            if j < n and p[j] == "^":
                j += 1
            if j < n and p[j] == "]":
                j += 1
            while j < n and p[j] != "]":
                if p[j] == "\\":
                    if j + 1 >= n:
                        break
                    e = p[j + 1]
                    if e.isalnum() and e not in "dDwWsS":
                        raise RulesError("pattern", f"the escape '\\{e}' is not allowed in a class")
                    j += 2
                    continue
                if p[j] == "[":
                    raise RulesError("pattern", "a class does not hold '[' unescaped")
                j += 1
            if j >= n:
                raise RulesError("pattern", "a class is not closed")
            i, prev = j + 1, "atom"
            continue
        if ch == "(":
            if p.startswith(("(?:", "(?=", "(?!", "(?>"), i):
                i += 3
            elif p.startswith("(?", i):
                raise RulesError("pattern", "only (...), (?:...), (?=...), (?!...) and (?>...) groups are allowed")
            else:
                i += 1
            prev = None
            continue
        if ch == ")":
            i, prev = i + 1, "group"
            continue
        if ch == "|":
            alternations += 1
            if alternations > MAX_ALTERNATIONS:
                raise RulesError("pattern", f"at most {MAX_ALTERNATIONS} '|' in a pattern")
            i, prev = i + 1, None
            continue
        if ch in "^$":
            i, prev = i + 1, "anchor"
            continue
        i, prev = i + 1, "atom"
    try:
        rx = re.compile(p)
    except re.error as exc:
        raise RulesError("pattern", f"does not compile: {exc}") from None
    if not timed:              # the shipped copy and the kept file were timed when they were signed or fetched
        return rx
    # the best of three runs: a loaded machine must not refuse a pattern that is fast (a slow one is slow every time)
    best = float("inf")
    for _ in range(3):
        t0 = time.perf_counter()
        for text in _WORST_TEXTS:
            for _ in rx.finditer(text):
                pass
        best = min(best, time.perf_counter() - t0)
        if best <= PATTERN_BUDGET_S:
            break
    if best > PATTERN_BUDGET_S:
        raise RulesError("pattern", f"too slow on the worst-case texts (over {PATTERN_BUDGET_S * 1000:.0f} ms)")
    return rx


# -- the file's parts -------------------------------------------------------------------------------------------------

def _keys(obj: object, where: str, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(obj, dict):
        raise RulesError("schema", f"{where} is an object")
    unknown = set(obj) - set(required) - set(optional)
    if unknown:
        raise RulesError("schema", f"{where} has unknown keys: {', '.join(sorted(unknown))}")
    missing = set(required) - set(obj)
    if missing:
        raise RulesError("schema", f"{where} lacks {', '.join(sorted(missing))}")
    return obj


def check_text(s: object, where: str, *, allow_none: bool = False) -> str | None:
    """Plain text of at most MAX_TEXT characters, no control character, no address but our domain."""
    if s is None and allow_none:
        return None
    if not isinstance(s, str):
        raise RulesError("text", f"{where} is a string")
    if len(s) > MAX_TEXT:
        raise RulesError("text", f"{where} is at most {MAX_TEXT} characters")
    if any(ord(ch) < 32 or 0x7F <= ord(ch) < 0xA0 or ch in _BIDI for ch in s):
        raise RulesError("text", f"{where} has a control character")
    import unicodedata
    t = _PAIR_RE.sub(lambda m: m.group(1) + " / ", unicodedata.normalize("NFKC", s).translate(_DOTS))
    for m in _SCHEME_SLASHES_RE.finditer(t):
        if m.group(1).lower() != "https" or not re.match(r"(?i)https://(?:[a-z0-9-]+\.)*zugzwangapp\.com(?:[/?#]|$|[\s.,;:)!])",
                                                         t[m.start():]):
            raise RulesError("text", f"{where} names an address outside {OUR_DOMAIN}: {t[m.start():m.start() + 40]!r}")
    m = _CODE_SCHEME_RE.search(t) or _DATA_RE.search(t) or _BARE_SCHEME_RE.search(t)
    if m:
        raise RulesError("text", f"{where} names an address outside {OUR_DOMAIN}: {m.group(0)!r}")
    if _IP_RE.search(t) or any("0x" in m.group(0).lower() for m in _HEX_IP_RE.finditer(t)):
        raise RulesError("text", f"{where} names an IP address")
    t = _OURS_RE.sub(" ", t)
    for m in _HOST_RE.finditer(t):
        host = m.group(1).lower()
        if host == OUR_DOMAIN or host.endswith("." + OUR_DOMAIN) and host.isascii():
            continue
        after = t[m.end():m.end() + 1]
        before = t[max(0, m.start() - 1):m.start()]
        port = after == ":" and t[m.end() + 1:m.end() + 2].isdigit()
        if host in _SITE_NAMES and after not in ("/", "?", "#") and not port and before not in ("/", "@"):
            continue
        raise RulesError("text", f"{where} names an address outside {OUR_DOMAIN}: {host!r} (a word.word with no space reads as "
                                 f"an address: put a space after a full stop)")
    return s


def _check_endpoint(url: object, host: str, where: str) -> str:
    if not isinstance(url, str) or len(url) > 200:
        raise RulesError("endpoint", f"{where} is a string of at most 200 characters")
    m = re.match(r"^https://([^/?#@:\\]+)(/[^?#\s\\]*)$", url)
    if not m or m.group(1) != host:
        raise RulesError("endpoint", f"{where} is an https address on {host}, with no query")
    rest = url.replace("{username}", "")
    if url.count("{username}") != 1 or "{" in rest or "}" in rest:
        raise RulesError("endpoint", f"{where} holds {{username}} once and no other brace")
    return url


@dataclass(frozen=True)
class Recipe:
    """One way to read one id: the text of a JSON field (from "json") or a PGN header (from "pgn"), required to contain contains,
    cut at the first of cut's characters, then (when after is set) only the part after after's first occurrence; the pattern's
    group of its take (first or last) match; lower-cased when lower."""
    source: str
    field: str
    pattern: re.Pattern
    group: int = 0
    take: str = "first"
    lower: bool = False
    contains: str = ""
    cut: str = ""
    after: str = ""

    def read(self, json_obj: Mapping | None, headers: Mapping | None) -> str | None:
        src = json_obj if self.source == "json" else headers
        if src is None:
            return None
        try:
            raw = src.get(self.field)
        except Exception:
            return None
        if raw is None or isinstance(raw, (dict, list, bool)):
            return None
        text = str(raw).strip()
        if self.contains and self.contains not in text[:MAX_INPUT]:
            return None
        for ch in self.cut:
            text = text.split(ch, 1)[0]
        text = text[:MAX_INPUT]
        if self.after:
            if self.after not in text:
                return None
            text = text.split(self.after, 1)[1]
        found = None
        for m in self.pattern.finditer(text):
            found = m
            if self.take == "first":
                break
        if found is None:
            return None
        value = found.group(self.group)
        if not value:
            return None
        return value.lower() if self.lower else value


def _recipe(obj: object, where: str, timed: bool = True) -> Recipe:
    o = _keys(obj, where, {"from", "field", "pattern"}, {"group", "take", "lower", "contains", "cut", "after"})
    if o["from"] not in ("json", "pgn"):
        raise RulesError("recipe", f"{where}.from is json or pgn")
    if not isinstance(o["field"], str) or not FIELD_RE.match(o["field"]):
        raise RulesError("recipe", f"{where}.field is a JSON key or header name")
    rx = check_pattern(o["pattern"], timed=timed)
    group = o.get("group", 0)
    if not isinstance(group, int) or isinstance(group, bool) or not 0 <= group <= rx.groups:
        raise RulesError("recipe", f"{where}.group is a group of its pattern (0 to {rx.groups})")
    take = o.get("take", "first")
    if take not in ("first", "last"):
        raise RulesError("recipe", f"{where}.take is first or last")
    lower = o.get("lower", False)
    if not isinstance(lower, bool):
        raise RulesError("recipe", f"{where}.lower is true or false")
    contains = o.get("contains", "")
    if not isinstance(contains, str) or len(contains) > 40:
        raise RulesError("recipe", f"{where}.contains is a string of at most 40 characters")
    cut = o.get("cut", "")
    if not isinstance(cut, str) or len(cut) > 4:
        raise RulesError("recipe", f"{where}.cut is at most 4 characters")
    after = o.get("after", "")
    if not isinstance(after, str) or len(after) > 40:
        raise RulesError("recipe", f"{where}.after is a string of at most 40 characters")
    return Recipe(o["from"], o["field"], rx, group, take, lower, contains, cut, after)


@dataclass(frozen=True)
class Site:
    sync: bool
    message: str
    endpoints: dict
    ids: dict      # kind -> tuple[Recipe, ...]

    def claims(self, kind: str, headers: Mapping) -> bool:
        """Whether a PGN header given holds the text one of *kind*'s recipes requires (its contains): the header names this site."""
        for r in self.ids.get(kind, ()):
            v = headers.get(r.field) if r.source == "pgn" else None
            if v is not None and r.contains and r.contains in str(v):
                return True
        return False

    def read(self, kind: str, json_obj: Mapping | None = None, headers: Mapping | None = None) -> str | None:
        """The first recipe of *kind* that reads a value from the JSON object or the headers given."""
        for r in self.ids.get(kind, ()):
            v = r.read(json_obj, headers)
            if v:
                return v
        return None


@dataclass(frozen=True)
class Channel:
    min_version: str | None
    offer: str | None
    withdrawn: tuple


@dataclass(frozen=True)
class Rules:
    serial: int
    issued: datetime
    expires: datetime
    banner: str | None
    sites: dict
    channels: dict
    sha256: str            # of the signed bytes
    key: str = ""          # "current" or "next"
    raw: bytes = b""       # the envelope as received

    def site(self, name: str) -> Site:
        return self.sites[name]

    def channel(self, name: str = "beta") -> Channel:
        return self.channels.get(name) or self.channels["beta"]

    def expired(self, now: datetime) -> bool:
        return now >= self.expires


def _time(v: object, where: str) -> datetime:
    if not isinstance(v, str) or not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$", v):
        raise RulesError("schema", f"{where} is a UTC time like 2026-12-10T00:00:00Z")
    try:
        return datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise RulesError("schema", f"{where} is not a real time") from None


def _version(v: object, where: str, *, allow_none: bool = True) -> str | None:
    if v is None and allow_none:
        return None
    if not isinstance(v, str) or not VERSION_RE.match(v):
        raise RulesError("schema", f"{where} is a released version like 0.1.0-beta.37")
    return v


def parse_rules(payload: bytes, *, timed: bool = True) -> Rules:
    """The signed bytes, read and checked field by field (U1, U3, U5, U13, U15, U17). RulesError names the first check that fails."""
    try:
        doc = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise RulesError("schema", "the rules are not JSON") from None
    if not isinstance(doc, dict):
        raise RulesError("schema", "the rules are an object")
    if doc.get("schema") != SCHEMA:
        raise RulesError("schema-version", f"schema {doc.get('schema')!r} is not {SCHEMA}")
    _keys(doc, "the rules", {"schema", "serial", "issued", "expires", "banner", "channels", "sites"})
    serial = doc["serial"]
    if not isinstance(serial, int) or isinstance(serial, bool) or not 1 <= serial <= 2 ** 53:
        raise RulesError("schema", "serial is a whole number from 1")
    issued, expires = _time(doc["issued"], "issued"), _time(doc["expires"], "expires")
    if not issued < expires <= issued + MAX_LIFETIME:
        raise RulesError("schema", f"expires is after issued and at most {MAX_LIFETIME.days} days after it")
    banner = check_text(doc["banner"], "banner", allow_none=True) or None
    chans = doc["channels"]
    if not isinstance(chans, dict) or "beta" not in chans or len(chans) > 4:
        raise RulesError("schema", "channels holds beta, and at most 4 channels")
    channels = {}
    for name, c in chans.items():
        if not CHANNEL_RE.match(name):
            raise RulesError("schema", f"channel {name!r} is 2 to 12 lower-case letters")
        _keys(c, f"channels.{name}", {"min_version", "offer", "withdrawn"})
        w = c["withdrawn"]
        if not isinstance(w, list) or len(w) > 50:
            raise RulesError("schema", f"channels.{name}.withdrawn is a list of at most 50 versions")
        withdrawn = tuple(_version(v, f"channels.{name}.withdrawn", allow_none=False) for v in w)
        offer = _version(c["offer"], f"channels.{name}.offer")
        if offer in withdrawn:
            raise RulesError("schema", f"channels.{name}.offer is withdrawn")
        channels[name] = Channel(_version(c["min_version"], f"channels.{name}.min_version"), offer, withdrawn)
    sites_in = _keys(doc["sites"], "sites", set(SITES))
    sites = {}
    for name in SITES:
        s = _keys(sites_in[name], f"sites.{name}", {"sync", "message", "endpoints", "ids"})
        if not isinstance(s["sync"], bool):
            raise RulesError("schema", f"sites.{name}.sync is true or false")
        message = check_text(s["message"], f"sites.{name}.message")
        eps = _keys(s["endpoints"], f"sites.{name}.endpoints", set(ENDPOINTS[name]))
        endpoints = {k: _check_endpoint(v, ENDPOINTS[name][k], f"sites.{name}.endpoints.{k}") for k, v in eps.items()}
        ids_in = _keys(s["ids"], f"sites.{name}.ids", set(ID_KINDS[name]))
        ids = {}
        for kind, lst in ids_in.items():
            if not isinstance(lst, list) or not 1 <= len(lst) <= MAX_RECIPES:
                raise RulesError("recipe", f"sites.{name}.ids.{kind} lists 1 to {MAX_RECIPES} recipes")
            ids[kind] = tuple(_recipe(r, f"sites.{name}.ids.{kind}[{i}]", timed) for i, r in enumerate(lst))
        sites[name] = Site(s["sync"], message, endpoints, ids)
    return Rules(serial, issued, expires, banner, sites, channels, hashlib.sha256(payload).hexdigest())


# -- the envelope (U2, U14) -------------------------------------------------------------------------------------------

def key_id(public_b64: str) -> str:
    """A public key's id: the first 16 hex characters of the SHA-256 of its 32 bytes."""
    return hashlib.sha256(base64.b64decode(public_b64)).hexdigest()[:16]


def _b64(s: object, where: str) -> bytes:
    if not isinstance(s, str):
        raise RulesError("envelope", f"{where} is base64 text")
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise RulesError("envelope", f"{where} is not base64") from None


def open_envelope(raw: bytes, keys: Mapping[str, str] | None = None, *, timed: bool = True) -> Rules:
    """A served or kept file: the envelope's signature checked with the app's keys (current, next), then the rules read."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    keys = dict(C.RULES_PUBLIC_KEYS if keys is None else keys)
    if len(raw) > MAX_FILE:
        raise RulesError("envelope", f"the file is over {MAX_FILE} bytes")
    try:
        env = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise RulesError("envelope", "the file is not JSON") from None
    _keys(env, "the envelope", {"rules", "sig", "key"})
    payload, sig = _b64(env["rules"], "rules"), _b64(env["sig"], "sig")
    which = next((name for name, pub in keys.items() if pub and key_id(pub) == env["key"]), None)
    if which is None:
        raise RulesError("signature", f"signed by a key the app does not hold ({str(env['key'])[:20]!r})")
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(keys[which])).verify(sig, payload)
    except (InvalidSignature, ValueError):
        raise RulesError("signature", "the signature does not match the rules") from None
    rules = parse_rules(payload, timed=timed)
    return Rules(**{**rules.__dict__, "key": which, "raw": raw})


def sign(rules_doc: dict, private_pem: bytes) -> bytes:
    """The envelope for *rules_doc*, signed with the private key in *private_pem* (tools/rules.py; never the app)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise RulesError("signature", "the signing key is not an Ed25519 key")
    payload = json.dumps(rules_doc, indent=1, ensure_ascii=False).encode("utf-8")
    parse_rules(payload)                       # never sign a file the app would refuse
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    env = {"rules": base64.b64encode(payload).decode(), "sig": base64.b64encode(key.sign(payload)).decode(),
           "key": key_id(base64.b64encode(pub).decode())}
    return (json.dumps(env, indent=1) + "\n").encode("utf-8")


# -- the store (U4, U6) -----------------------------------------------------------------------------------------------

#: the copy every build ships (signed; tools/rules.py ship writes it)
SHIPPED_PATH = Path(__file__).resolve().parent.parent / "data" / "rules.signed.json"


def rules_url() -> str | None:
    """Where the file is fetched from: ZUGZWANG_RULES_URL (tests, the end-to-end runs; "off" fetches nothing), else our server."""
    url = os.environ.get("ZUGZWANG_RULES_URL")
    if url is not None:
        return None if url.strip().lower() in ("", "off") else url.strip()
    return C.RULES_URL


def _now() -> datetime:
    return datetime.now(timezone.utc)


class RulesStore:
    """The shipped copy, the last good fetched file and the serial floor, kept in *folder* (rules/ beside the database)."""

    def __init__(self, folder: Path | None, *, keys: Mapping[str, str] | None = None, shipped: Path | None = None,
                 clock=_now):
        self.folder = Path(folder) if folder is not None else None
        self.keys = keys
        self.clock = clock
        self.lock = threading.RLock()
        self.kept: Rules | None = None
        try:
            self.shipped: Rules | None = open_envelope((shipped or SHIPPED_PATH).read_bytes(), keys, timed=False)
        except (OSError, RulesError) as exc:     # a damaged install: the kept file, else the code's own readers (ids_from_headers)
            logger.error("rules: the shipped copy is ignored: %s", exc)
            self.shipped = None
        self.floor = self.shipped.serial if self.shipped else 0
        self.floor_sha = self.shipped.sha256 if self.shipped else ""
        self.last_fetch: float | None = None          # time.monotonic() of the last fetch tried
        self.last_result: str = "not fetched"         # what the last fetch did, in words (the status and the log)
        self._load()

    def _load(self) -> None:
        if self.folder is None:
            return
        state_p, kept_p = self.folder / "state.json", self.folder / "last_good.json"
        try:
            if state_p.exists():
                st = json.loads(state_p.read_text(encoding="utf-8"))
                if isinstance(st.get("serial"), int) and st["serial"] > self.floor:
                    self.floor, self.floor_sha = st["serial"], str(st.get("sha256") or "")
        except (OSError, ValueError, AttributeError) as exc:
            logger.warning("rules: the kept serial could not be read (%s); the shipped copy's stands", exc)
        try:
            if kept_p.exists():
                kept = open_envelope(kept_p.read_bytes(), self.keys, timed=False)
                if kept.serial > self.floor or (kept.serial == self.floor and kept.sha256 == self.floor_sha):
                    self.kept, self.floor, self.floor_sha = kept, kept.serial, kept.sha256
                elif self.shipped is not None and kept.serial == self.floor == self.shipped.serial:
                    self.kept = kept if kept.sha256 == self.shipped.sha256 else None
                else:
                    logger.warning("rules: the kept file's serial %d is below %d; it is ignored", kept.serial, self.floor)
        except (OSError, RulesError) as exc:
            logger.warning("rules: the kept file is ignored: %s", exc)

    def _write(self, rules: Rules) -> None:
        if self.folder is None:
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        for name, data in (("last_good.json", rules.raw),
                           ("state.json", json.dumps({"serial": rules.serial, "sha256": rules.sha256}).encode())):
            tmp = self.folder / (name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, self.folder / name)

    def in_force(self) -> tuple[Rules, str]:
        """(the rules in force, "shipped" | "kept"): the kept file when it is unexpired and its serial is at least the shipped
        copy's; otherwise the shipped copy (U4, U13)."""
        with self.lock:
            k = self.kept
            if k is not None and not k.expired(self.clock()) and (self.shipped is None or k.serial >= self.shipped.serial):
                return k, "kept"
            if self.shipped is None:
                raise RulesUnavailable("neither the shipped copy nor a kept file can be read")
            return self.shipped, "shipped"

    def current(self) -> Rules:
        return self.in_force()[0]

    def accept(self, raw: bytes) -> Rules:
        """A fetched file, checked (U3) and kept if it passes; RulesError otherwise (the caller logs it)."""
        rules = open_envelope(raw, self.keys)
        with self.lock:
            if rules.serial < self.floor:
                raise RulesError("serial", f"serial {rules.serial} is below {self.floor}, the highest accepted: an old file replayed")
            if rules.serial == self.floor and rules.sha256 != self.floor_sha:
                raise RulesError("serial", f"serial {rules.serial} was accepted before with other contents")
            if rules.expired(self.clock()):
                raise RulesError("expired", f"the file expired at {rules.expires:%Y-%m-%dT%H:%M:%SZ}")
            if self.kept is None or self.kept.sha256 != rules.sha256:
                self._write(rules)
            self.kept, self.floor, self.floor_sha = rules, rules.serial, rules.sha256
            return rules

    def fetch(self, timeout: float | None = None) -> str:
        """One fetch from rules_url(), kept if it passes. Returns what happened, in words; never raises."""
        url = rules_url()
        self.last_fetch = time.monotonic()
        if url is None:
            self.last_result = "not fetched (off)"
            return self.last_result
        limit = timeout or C.RULES_FETCH_TIMEOUT_S
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Zugzwang"}, method="GET")
        got: dict = {}

        def get() -> None:
            try:
                from zugzwang.core.platform_sync import _tls_context
                ctx = _tls_context()
                extra = {"context": ctx} if ctx is not None else {}
                with urllib.request.urlopen(req, timeout=limit, **extra) as resp:
                    got["raw"] = resp.read(MAX_FILE + 1)
            except Exception as exc:
                got["exc"] = exc

        # the whole fetch (name lookup, connection, answer) within the limit: a thread that runs over it is left to end alone
        t = threading.Thread(target=get, name="rules-fetch", daemon=True)
        t.start()
        t.join(limit)
        try:
            if t.is_alive():
                raise TimeoutError(f"no answer within {limit:g} s")
            if "exc" in got:
                raise got["exc"]
            raw = got["raw"]
        except urllib.error.HTTPError as exc:
            self.last_result = f"the server answered HTTP {exc.code}; the rules in force stay"
            logger.info("rules: fetch: %s", self.last_result)
            return self.last_result
        except Exception as exc:                       # offline, a timeout, a bad certificate: the rules in force stay
            self.last_result = f"not reached ({type(exc).__name__}: {exc}); the rules in force stay"
            logger.info("rules: fetch: %s", self.last_result)
            return self.last_result
        return self.take(raw)

    def take(self, raw: bytes) -> str:
        """A file fetched by someone else (WEB-1 F: the website's page, which can fetch where the core cannot), checked and kept as
        a fetched one is; what happened, in words; never raises."""
        self.last_fetch = time.monotonic()
        try:
            rules = self.accept(raw)
        except RulesError as exc:
            self.last_result = f"refused ({exc}); the rules in force stay"
            logger.warning("rules: a fetched file was refused: %s", exc)
            return self.last_result
        self.last_result = f"fetched serial {rules.serial}"
        logger.info("rules: %s (expires %s)", self.last_result, f"{rules.expires:%Y-%m-%dT%H:%M:%SZ}")
        return self.last_result

    def refresh_if_stale(self, max_age_s: float | None = None) -> str | None:
        """Fetch again when the last fetch is older than *max_age_s* (a sync's own check, U6); None when it is fresh."""
        age = C.RULES_REFRESH_S if max_age_s is None else max_age_s
        if self.last_fetch is not None and time.monotonic() - self.last_fetch < age:
            return None
        return self.fetch()


# -- the process's store ----------------------------------------------------------------------------------------------

_store: RulesStore | None = None
_store_lock = threading.Lock()


def default_folder() -> Path:
    """rules/ beside the database in use (a test's temp database keeps its own)."""
    return Path(os.environ.get("ZUGZWANG_DB", C.DB_PATH)).parent / "rules"


def store() -> RulesStore:
    """The process's store, made on first use over default_folder()."""
    global _store
    with _store_lock:
        if _store is None:
            _store = RulesStore(default_folder())
        return _store


def reset(new: RulesStore | None = None) -> None:
    """Replace the process's store (tests; None makes it again on next use)."""
    global _store
    with _store_lock:
        _store = new


def current() -> Rules:
    """The rules in force."""
    return store().current()


# -- reading ids and switches (U7) ------------------------------------------------------------------------------------

def _rules_or_none(rules: Rules | None) -> Rules | None:
    if rules is not None:
        return rules
    try:
        return current()
    except RulesUnavailable as exc:
        logger.error("rules: %s; the code's own readers stand in", exc)
        return None


def chesscom_ids_from_json(game: Mapping, rules: Rules | None = None) -> tuple[str | None, str | None]:
    """(number, UUID) of one game of a Chess.com monthly archive, by the recipes."""
    r = _rules_or_none(rules)
    if r is None:
        from zugzwang.core import game_identity as gi
        return gi.chesscom_number(str(game.get("url") or "")), gi.chesscom_uuid(str(game.get("uuid") or ""))
    s = r.site("chesscom")
    return s.read("id", json_obj=game), s.read("uuid", json_obj=game)


def ids_from_headers(headers: Mapping, rules: Rules | None = None) -> tuple[str | None, str | None]:
    """(platform id, Chess.com UUID) from a PGN's headers, by the recipes: Chess.com's number, else Lichess's id; the UUID."""
    r = _rules_or_none(rules)
    if r is None:
        from zugzwang.core import import_pgn as ip
        return ip._external_id_legacy(headers), ip._external_uuid_legacy(headers)
    cc, li = r.site("chesscom"), r.site("lichess")
    ext = None
    # header by header, as the code read them: a Site naming Lichess is read before a Link naming Chess.com
    for field in _HEADER_ORDER:
        one = {field: headers.get(field)} if headers.get(field) is not None else {}
        ext = cc.read("id", headers=one)
        if not ext and not cc.claims("id", one):    # a header naming Chess.com is read as Chess.com's only, as the code did
            ext = li.read("id", headers=one)
        if ext:
            break
    if not ext:                      # a recipe reading another header (a new format) stands after them
        rest = {k: headers[k] for k in headers if k not in _HEADER_ORDER}
        ext = cc.read("id", headers=rest) or li.read("id", headers=rest)
    return ext, cc.read("uuid", headers=headers)


_HEADER_ORDER = ("Site", "Link")


def endpoint(site: str, name: str, username: str, rules: Rules | None = None) -> str:
    """A fetch address from the rules, the username quoted into it."""
    import urllib.parse
    r = _rules_or_none(rules)
    base = r.site(site).endpoints[name] if r is not None else _FALLBACK_ENDPOINTS[site][name]
    return base.replace("{username}", urllib.parse.quote(username, safe=""))


#: the addresses the shipped copy names, for a damaged install only
_FALLBACK_ENDPOINTS = {"chesscom": {"archives": "https://api.chess.com/pub/player/{username}/games/archives"},
                       "lichess": {"games": "https://lichess.org/api/games/user/{username}"}}


SITE_NAMES = {"chesscom": "Chess.com", "lichess": "Lichess"}


def off_message(source: str, rules: Rules | None = None) -> str:
    """What a sync of a site whose switch is off says: the file's message, or a plain default."""
    r = rules or current()
    msg = r.site(source).message if source in r.sites else ""
    return msg or (f"Sync with {SITE_NAMES.get(source, source)} is turned off for now. Your games are safe; "
                   f"Zugzwang will sync again once it is turned back on.")


def minimum_message(minimum: str, web: bool = False) -> str:
    """What every sync says in a build below the minimum version (U9: the app opens with Sync off and says why); on the website
    (WEB-1 F) a page older than the web's minimum, which a reload replaces."""
    if web:
        return (f"Sync is off: this page is older than {minimum}, the oldest version that can sync safely. "
                f"Reload the page and Sync comes back on.")
    return (f"Sync is off: this version of Zugzwang is older than {minimum}, the oldest version that can sync safely. "
            f"Update Zugzwang (Settings, About, Updates: Check now) and Sync comes back on.")


def is_web(build: Mapping) -> bool:
    """WEB-1 F (WEB.md Y13): the website's build (tools/web0/build_web.py writes target "web" into its build_info.json)."""
    return build.get("target") == "web"


def below_minimum(rules: Rules | None = None, build: Mapping | None = None) -> str | None:
    """The minimum version this build is below, or None: only a beta build (a dev build has no updater and no minimum), and (WEB-1
    F) the website's, against the channel "web" (the beta's where the file has none)."""
    from zugzwang.build_info import info
    b = build if build is not None else info()
    m = (rules or current()).channel("web" if is_web(b) else "beta").min_version
    return m if (b.get("beta") or is_web(b)) and below(str(b.get("version") or ""), m) else None


def sync_refusal(source: str, rules: Rules | None = None, build: Mapping | None = None) -> str | None:
    """Why a sync of *source* must not run, or None: the build is below the minimum, or the site's switch is off (U7, U9)."""
    r = _rules_or_none(rules)
    if r is None:                  # a damaged install with no rules at all: Sync runs as SYNC-FIX left it
        return None
    m = below_minimum(r, build)
    if m:
        from zugzwang.build_info import info
        return minimum_message(m, is_web(build if build is not None else info()))
    if source in r.sites and not r.site(source).sync:
        return off_message(source, r)
    return None


def status(build: Mapping | None = None) -> dict:
    """The rules in force, as the frontend reads them (rules_status)."""
    from zugzwang.build_info import info
    s = store()
    r, source = s.in_force()
    b = build if build is not None else info()
    ch = r.channel("web" if is_web(b) else "beta")
    return {
        "serial": r.serial, "source": source, "key": r.key,
        "issued": f"{r.issued:%Y-%m-%dT%H:%M:%SZ}", "expires": f"{r.expires:%Y-%m-%dT%H:%M:%SZ}",
        "fetch": s.last_result, "banner": r.banner,
        "minVersion": ch.min_version, "offer": ch.offer, "withdrawn": list(ch.withdrawn),
        "version": b.get("version"), "beta": bool(b.get("beta")), "web": is_web(b), "belowMinimum": below_minimum(r, b) is not None,
        "sites": {name: {"sync": site.sync, "message": off_message(name, r) if not site.sync else ""}
                  for name, site in r.sites.items()},
    }
