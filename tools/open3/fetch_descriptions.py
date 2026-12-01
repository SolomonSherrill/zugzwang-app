#!/usr/bin/env python3
"""OPEN-3 B: fetch each trainer family's English Wikipedia lead and bundle it, unapproved (DESIGN.md "OPEN-3").

    .venv/bin/python tools/open3/fetch_descriptions.py [--cache DIR] [--out PATH] [--report PATH]

For each of the trainer's opening families (the lobby's list, build_family_index) it finds the family's article
(candidate titles, redirects followed, disambiguation pages refused, the page checked to be about a chess opening), reads
the lead section of one revision (action=parse&oldid=), and keeps its first one or two sentences, trimmed: no
citations, pronunciations, or parentheticals that do not read as a description (the rules are trim()'s). Every entry is
written approved: false: nothing shows in the app until the owner approves it (tools/open3/apply_review.py).

The raw API answers are cached in --cache (default: $TMPDIR/open3-cache), so a second run reads no network; the bundle
records each entry's revision id, so the text can be checked against that revision whenever.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from zugzwang import config as C  # noqa: E402
from zugzwang.core.openings import build_family_index  # noqa: E402

API = "https://en.wikipedia.org/w/api.php"
# A generic client name (no personal details), as Wikimedia's User-Agent policy asks of tools.
UA = "ZugzwangOpeningDescriptions/1.0 (offline chess-opening descriptions; one fetch per release)"
LICENCE = "CC BY-SA 4.0"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
MAX_TWO = 300  # the second sentence is kept when the two together are at most this many characters

#: Titles tried first for a family, where its own name finds no article or the wrong one (each checked by hand,
#: 2026-12-01; the reason beside each).
OVERRIDES: dict[str, list[str]] = {
}

#: Families whose article is another name's, where no rule below finds it (checked by hand, 2026-12-01).
SAME: dict[str, str] = {
    "Nimzo-Larsen Attack": "the article on Nimzowitsch\u2013Larsen Attack, its full name",
}

#: Families decided to have no article of their own even though a title resolves (the reason is the report's).
NO_ARTICLE: dict[str, str] = {
}


def _get(params: dict, cache: Path) -> dict:
    params = {"format": "json", "formatversion": "2", **params}
    key = urllib.parse.urlencode(sorted(params.items()))
    path = cache / (hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")
    if path.exists():
        return json.loads(path.read_text())
    req = urllib.request.Request(API + "?" + key, headers={"User-Agent": UA})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            if attempt == 7 or e.code not in (429, 500, 502, 503, 504):
                raise
            # Wikimedia's rate limit: wait as long as it asks (at least 5 s, longer each time)
            time.sleep(max(float(e.headers.get("Retry-After") or 0), 5 * (attempt + 1)))
        except OSError:
            if attempt == 7:
                raise
            time.sleep(5 * (attempt + 1))
    path.write_text(json.dumps(data))
    time.sleep(1.0)  # polite: one request at a time, a second between
    return data


def candidates(family: str) -> list[str]:
    base = [family]
    if "Defense" in family:
        base.append(family.replace("Defense", "Defence"))
    if "-" in family:
        base += [b.replace("-", "–") for b in base]
    out: list[str] = list(OVERRIDES.get(family, []))
    for b in base:
        out += [f"{b} (chess)", f"{b} (chess opening)", b]
    seen: list[str] = []
    for t in out:
        if t not in seen:
            seen.append(t)
    return seen


def resolve(family: str, cache: Path) -> dict:
    """The first candidate title that resolves to a page that is not a disambiguation page."""
    tried = []
    for title in candidates(family):
        data = _get({"action": "query", "titles": title, "redirects": "1",
                     "prop": "revisions|pageprops", "rvprop": "ids|timestamp", "ppprop": "disambiguation"}, cache)
        q = data.get("query", {})
        pages = q.get("pages", [])
        if not pages or pages[0].get("missing") or pages[0].get("invalid"):
            tried.append(f"{title}: no page")
            continue
        page = pages[0]
        if "disambiguation" in page.get("pageprops", {}):
            tried.append(f"{title}: a disambiguation page")
            continue
        redirect = next(iter(q.get("redirects", [])), None)
        return {"title": page["title"], "revision": page["revisions"][0]["revid"],
                "revisionTime": page["revisions"][0]["timestamp"],
                "redirectedFrom": redirect["from"] if redirect else None,
                "fragment": redirect.get("tofragment") if redirect else None, "tried": tried}
    return {"title": None, "tried": tried}


# -- the lead's text, from one revision's HTML --

DROP_TAGS = {"sup", "style", "script", "table", "figure", "math", "img", "audio", "video"}
DROP_CLASSES = {"reference", "IPA", "rt-commentedText", "noprint", "mw-editsection", "hatnote", "shortdescription",
                "infobox", "navbox", "sidebar", "thumb", "mw-empty-elt", "metadata", "ambox", "chess-board",
                "mw-ref", "references", "reflist", "mw-references-wrap", "Z3988", "nomobile", "geo-inline", "error", "chessboard"}
VOID = {"br", "hr", "img", "input", "meta", "link", "wbr", "col", "area", "base", "source", "track"}


class Lead(HTMLParser):
    """Text of the top-level paragraphs and definition lists, in order, with the dropped parts left out."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []  # (tag, dropping)
        self.blocks: list[str] = []
        self.kinds: list[str] = []
        self.cur: list[str] | None = None
        self.depth_block = 0

    def _dropping(self) -> bool:
        return any(d for _, d in self.stack)

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        style = (a.get("style") or "").replace(" ", "")
        drop = tag in DROP_TAGS or bool(cls & DROP_CLASSES) or "display:none" in style
        self.stack.append((tag, drop))
        if tag in ("p", "dl") and self.cur is None and not self._dropping():
            self.cur = []
            self.depth_block = len(self.stack)
            self.kinds.append(tag)
        elif tag in ("dd", "li") and self.cur is not None:
            self.cur.append(" ")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack:
            t, _ = self.stack.pop()
            if self.cur is not None and len(self.stack) < self.depth_block:
                self.blocks.append("".join(self.cur))
                self.cur = None
            if t == tag:
                break

    def handle_data(self, data):
        if self.cur is not None and not self._dropping():
            self.cur.append(data)


def lead_text(revision: int, cache: Path) -> str:
    data = _get({"action": "parse", "oldid": str(revision), "prop": "text", "section": "0",
                 "disablelimitreport": "1", "disableeditsection": "1"}, cache)
    p = Lead()
    p.feed(data["parse"]["text"])
    blocks = [("\x01" if k == "dl" else "") + re.sub(r"\s+", " ", b).strip() for b, k in zip(p.blocks, p.kinds)]
    # one block a line, a move list (a definition list) marked: see sentences()
    return "\n".join(b for b in blocks if b.strip("\x01"))


#: A parenthetical that does not read as a description: a pronunciation, a foreign-language name, an ECO code, or nothing.
PAREN_DROP = re.compile(r"pronounc|pronunc|\bIPA\b|\blisten\b|\bECO\b|\b(Italian|Spanish|French|German|Russian|Polish|"
                        r"Portuguese|Dutch|Hungarian|Czech|Latin|Danish|Swedish|Ukrainian):|\blit\.|^\s*$|^[A-E]\d\d\b", re.I)
#: A respelling for pronunciation, set in capitals with hyphens ("PEERTS", "NIM-zoh"): two or more capitals, case-sensitive,
#: never a known abbreviation (an abbreviation is the opening's own short name: "QGA", "KID").
RESPELLING = re.compile(r"^\s*(?=[A-Z-]*[A-Z]{2})[A-Z][A-Za-z]*(-[A-Za-z]+)+\s*$|^\s*[A-Z]{5,}\s*$")


def trim(text: str) -> tuple[str, list[str]]:
    """The rules: brackets left by citations removed; each parenthetical dropped when it holds a pronunciation, a
    foreign-language name, an ECO code, or nothing; spacing and punctuation tidied. Returns (text, what was dropped)."""
    dropped: list[str] = []
    text = re.sub(r"\[\s*(\d+|[a-z]|citation needed|note \d+|nb \d+)\s*\]", "", text)

    def paren(m: re.Match) -> str:
        inner = m.group(1)
        if PAREN_DROP.search(inner) or RESPELLING.match(inner):
            dropped.append(f"({inner})")
            return ""
        return m.group(0)

    for _ in range(3):  # innermost first
        text = re.sub(r"\(([^()]*)\)", paren, text)
    # a space before , ; : or a lone full stop goes (never before "...", the elided move number)
    text = re.sub(r"[ \t]+([,;:]|\.(?!\.))", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text).strip()
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r",\s*,", ",", text)
    return text, dropped


ABBREV = ("St.", "e.g.", "i.e.", "etc.", "vs.", "Dr.", "Mr.", "No.", "c.", "ca.")


def _blocks(text: str) -> list[str]:
    """The text's paragraphs as sentences() joins them: a paragraph not ending in . ! ? runs on into the move list it
    introduces, and a move list runs on into a next paragraph that starts in lower case."""
    blocks = [b.strip() for b in text.split("\n") if b.strip(" \x01")]
    joined: list[str] = []
    for b in blocks:
        is_list = b.startswith("\x01")
        b = b.lstrip("\x01").strip()
        # a paragraph with no full stop runs on into the move list it introduces; a move list ends its sentence
        # unless the next paragraph starts in lower case (it goes on: "3. g3 although ...")
        if joined and joined[-1][-1] not in ".!?" and (is_list or b[0].islower()) and not joined[-1].endswith("\x02"):
            joined[-1] += " " + b
        elif joined and joined[-1].endswith("\x02") and b[0].islower():
            joined[-1] = joined[-1][:-1] + " " + b
        else:
            joined.append(b)
        if is_list:
            joined[-1] += "\x02"
    return [j.rstrip("\x02") for j in joined]


def _finish(s: str) -> str:
    return s if s[-1] in ".!?\"\u201d)" else s + "."


def sentences(text: str) -> list[str]:
    """Split at . ! ? followed by a space and a capital, never after a move number ("2. Nf3") or an abbreviation; and
    at the end of a block, where a block not ending in . ! ? runs on into the next (the move list it introduces), and a
    sentence ending in a move list gets its full stop."""
    return [_finish(s) for b in _blocks(text) for s in _split(b)]


def paragraphs(text: str) -> list[str]:
    """OPEN-5 C: the text's paragraphs (joined as sentences() joins them), each sentence finished as sentences() finishes
    it. The first is the lead paragraph."""
    return [" ".join(_finish(s) for s in _split(b)) for b in _blocks(text)]


def _split(text: str) -> list[str]:
    out, start = [], 0
    for m in re.finditer(r"[.!?](?=\s+[\"“A-Z])", text):
        i = m.start()
        before = text[start:i + 1]
        # a move number ("2. Nf3", "12. O-O"): a bare number before the stop, a move after it
        if re.search(r"(^|\s)\d+$", before[:-1]) and re.match(r"\s+([KQRBN][a-h1-8x]|[a-h][1-8x]|O-O)", text[i + 1:]):
            continue
        if any(before.endswith(a) for a in ABBREV) or re.search(r"\b[A-Z]\.$", before):
            continue
        out.append(text[start:i + 1].strip())
        start = i + 1
    rest = text[start:].strip()
    if rest:
        out.append(rest)
    return out


def take(text: str) -> tuple[str, int]:
    s = sentences(text)
    if not s:
        return "", 0
    if len(s) > 1 and len(s[0]) + 1 + len(s[1]) <= MAX_TWO:
        return f"{s[0]} {s[1]}", 2
    return s[0], 1


def _norm(s: str) -> str:
    s = s.lower().replace("defence", "defense").replace("\u2013", "-").replace("\u2019", "'")
    return re.sub(r"[^a-z0-9]", "", s)


def parent_of(family: str) -> str | None:
    """The gambit a family accepts or declines: "Benko Gambit Accepted" -> "Benko Gambit"."""
    m = re.fullmatch(r"(.+?) (Accepted|Declined)", family)
    return m.group(1) if m else None


def same_subject(family: str, r: dict, lead: str) -> str | None:
    """Why the article found describes the family, or None. The rules (DESIGN.md "OPEN-3 as built"): SAME's, by hand;
    the article's own
    title is the family's name; or (a redirect to a whole article, not a section) its lead names the family (an alternative name, as "Sodium Attack" in
    the Durkin Opening's); or the family accepts or declines a gambit and the article is that gambit's; or the family's
    first word is the title's (a renamed article: "Three Knights Opening" is the Three Knights Game)."""
    fam, title = _norm(family), _norm(r["title"])
    if family in SAME:
        return SAME[family]
    if fam == title or fam == _norm(r["title"].replace("'s ", " ")):
        return "its own article"
    if not r.get("fragment") and fam in _norm(lead):
        return f"the article on {r['title']}, whose lead names it"
    if not r.get("fragment") and family.split()[0].lower() == r["title"].split()[0].lower():
        return f"the article on {r['title']}, under another name"
    return None


def is_opening(text: str) -> bool:
    return bool(re.search(r"\bchess\b", text, re.I)) and bool(re.search(r"opening|gambit|defen[cs]e|attack|system|game",
                                                                        text, re.I))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.join(os.environ.get("TMPDIR", "/tmp"), "open3-cache"))
    ap.add_argument("--out", default=str(ROOT / "zugzwang/assets/openings/descriptions.json"))
    ap.add_argument("--report", default=str(ROOT / "review/scratch/open3/fetch.out"))
    ap.add_argument("--date", default=dt.date.today().isoformat())
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    fams = [f.name for f in build_family_index(None, C.OPENINGS_ECO_DIR)]
    entries: dict[str, dict] = {}
    none: dict[str, str] = {}
    lines = [f"# OPEN-3 B, {a.date}: tools/open3/fetch_descriptions.py over the trainer's {len(fams)} families",
             "# family | article (revision) | via | sentences kept | parentheticals dropped"]
    for fam in sorted(fams):
        if fam in NO_ARTICLE:
            none[fam] = NO_ARTICLE[fam]
            lines.append(f"{fam} | NONE | {NO_ARTICLE[fam]}")
            continue
        r = resolve(fam, cache)
        if not r["title"]:
            none[fam] = "no English Wikipedia article (tried: " + "; ".join(r["tried"]) + ")"
            p = parent_of(fam)
            if p:
                pr = resolve(p, cache)
                if pr["title"]:
                    none[fam] += f"; the article on {pr['title']} describes {p}, not this family"
            lines.append(f"{fam} | NONE | {none[fam]}")
            continue
        raw = lead_text(r["revision"], cache)
        if not is_opening(raw):
            none[fam] = f"the title found, {r['title']!r}, is not about a chess opening"
            lines.append(f"{fam} | NONE | {none[fam]}")
            continue
        why = same_subject(fam, r, raw)
        if not why:
            where = r["title"] + (f" (its section {r['fragment']!r})" if r.get("fragment") else "")
            none[fam] = (f"no article of its own: {r.get('redirectedFrom') or fam!r} leads to {where}, a broader "
                         "article whose lead does not describe it")
            lines.append(f"{fam} | NONE | {none[fam]}")
            continue
        trimmed, dropped = trim(raw)
        text, n = take(trimmed)
        title_url = urllib.parse.quote(r["title"].replace(" ", "_"), safe="_()'!,-.")
        entries[fam] = {
            "family": fam,
            "title": r["title"],
            "url": f"https://en.wikipedia.org/wiki/{title_url}",
            "revision": r["revision"],
            "revisionUrl": f"https://en.wikipedia.org/w/index.php?title={title_url}&oldid={r['revision']}",
            "revisionTime": r["revisionTime"],
            "redirectedFrom": r["redirectedFrom"],
            "section": r["fragment"],
            "why": why,
            "taken": a.date,
            "licence": LICENCE,
            "trimmed": True,
            "sentences": n,
            "original": text,
            "text": text,
            "adapted": False,
            "approved": False,
            "review": None,
        }
        via = (f"redirect from {r['redirectedFrom']!r}" + (f" to its section {r['fragment']!r}" if r["fragment"] else "")
               if r["redirectedFrom"] else "direct")
        lines.append(f"{fam} | {r['title']} ({r['revision']}) | {via}; {why} | {n} | {' '.join(dropped) or '-'}")
        lines.append(f"    {text}")
    bundle = {
        "version": 1,
        "about": "Opening descriptions: the lead one or two sentences of each family's English Wikipedia article, trimmed "
                 "(DESIGN.md ruling 22d). Text from Wikipedia under CC BY-SA 4.0; each entry links to the revision it came "
                 "from. An entry shows in the app only when approved; an edited entry is credited 'Adapted from Wikipedia'.",
        "source": "English Wikipedia",
        "licence": LICENCE,
        "licenceUrl": LICENCE_URL,
        "taken": a.date,
        "families": len(fams),
        "entries": entries,
        "none": none,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(bundle, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    lines.append(f"# {len(entries)} of {len(fams)} families have a description; {len(none)} have none")
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text("\n".join(lines) + "\n")
    print(lines[-1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
