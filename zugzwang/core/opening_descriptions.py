"""OPEN-3 and OPEN-5 (DESIGN.md ruling 22d, amended by "OPEN-5"): the opening descriptions, from the bundle
`assets/openings/descriptions.json`.

The bundle holds the lead one or two sentences of each trainer family's English Wikipedia article, trimmed, written by
`tools/open3/fetch_descriptions.py` with every entry `approved: false`. **Only approved entries leave this module**: the
owner reviews every one before it ships (`tools/open3/apply_review.py` applies his review). An entry whose text he
edited is `adapted` and credited "Adapted from Wikipedia"; the others "From Wikipedia". Each links to the revision its
text came from (CC BY-SA 4.0 asks for the credit, a link and a mark of changes).

OPEN-5: an entry may also hold its article's lead paragraph (`paragraph`, reviewed on its own); once that is approved it is
what shows (the app shows two lines and "more"), else the approved short text. A family without an article of its own may
borrow its parent's paragraph or a section of a broader article (`kind` "parent" / "section"); its credit names that article
("From Wikipedia's article on the Danish Gambit") and a section's link goes to the section.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import quote

from zugzwang import config as C

logger = logging.getLogger(__name__)

LICENCE = "CC BY-SA 4.0"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"

_cache: dict[str, tuple[tuple[int, int], dict[str, dict]]] = {}

#: characters kept as they are in a section's anchor (Wikipedia's own anchors keep these)
SAFE = "_()'!,-.:~"


def credit(entry: dict, adapted: bool | None = None) -> str:
    """The credit line's words: "Adapted from Wikipedia" for an edited text, else "From Wikipedia"; a borrowed entry's
    names the article ("From Wikipedia's article on the Danish Gambit", "Adapted from Wikipedia's article on ...")."""
    a = entry.get("adapted") if adapted is None else adapted
    label = entry.get("label") if entry.get("kind") in ("parent", "section") else None
    if label and label.startswith("From Wikipedia"):
        return ("Adapted from" + label[len("From"):]) if a else label
    return "Adapted from Wikipedia" if a else "From Wikipedia"


#: a SAN move as Wikipedia writes it in a lead ("e4", "Nf3", "exd5", "O-O", "Bb4+", "b5!?")
_SAN = re.compile(r"^(?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?)[+#]?[!?]*$")
_MOVE_NO = re.compile(r"^\d+\.(?:\.\.)?$|^\d+\.{1,3}$|^\d+…$")
_ABBREV = {"St.", "Dr.", "Mr.", "vs.", "e.g.", "i.e.", "c.", "ca.", "No.", "Jr.", "Sr."}


def first_sentence_end(text: str) -> int | None:
    """Where the text's first sentence ends (the index after its full stop), or None for one sentence. A full stop after a
    move number ("1." or "3...") or a common abbreviation does not end a sentence."""
    for m in re.finditer(r"[.!?][\"\u201d')]?(?=\s+[\"\u201c(]?[A-Z0-9])", text):
        tok = text[:m.start() + 1].split()[-1] if text[:m.start() + 1].split() else ""
        if _MOVE_NO.match(tok) or tok in _ABBREV or re.match(r"^\d+\.$", tok):
            continue
        return m.end()
    return None


#: the words a sentence that only names an opening and gives its moves is made of, besides the name and the moves ("The
#: Ruy Lopez, also called the Spanish Opening, is a chess opening beginning with the moves: ..."); any other word ("named
#: after Johannes Zukertort", "a variation of the Queen's Gambit Declined") says more, and the sentence stays
_FILLER = frozenset("""a an the is are was it its this or and also called known as so-called sometimes chess opening openings
defence defense game that which begins beginning begin starts start starting with move moves by characterised characterized
following sequence of in after arises arising from position can be reached defined usually commonly typically one
white black plays responds responding to reply replies played most initial any""".split())


def _words(s: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", s.lower().replace("\u2019", "'").replace("'s", "")) if w]


def restates_moves(sentence: str, names: tuple[str, ...] = ()) -> bool:
    """Whether a sentence only names the opening and gives its moves: it gives a numbered move list ("1. e4 Nf6"), and
    with the moves, the opening's own names (*names*: the family and its article's title, as words) and the plain words
    of such a sentence (`_FILLER`) taken out, nothing is left. The opening's other names count as its name: whatever is in
    brackets ("(or Center Counter Defense)", "(QGA)") and an "also called ..." or "also known as ..." up to its comma."""
    if not re.search(r"\b\d+\.(?:\.\.)?\s*\S", sentence):
        return False
    sentence = re.sub(r"\([^)]*\)", " ", sentence)
    # "also known as the Rat Opening, the Benko Opening, and the Hungarian Opening, is ...": up to the verb it names
    sentence = re.sub(r"\b(?:(?:also|sometimes|often)\s+)?(?:called|known\s+as)\b.*?(?=,?\s+(?:is|are|was)\b)", " ", sentence)
    own = {w for n in names for w in _words(n)}
    for tok in sentence.split():
        bare = re.sub(r"^\d+\.(?:\.\.)?|^\d+…", "", tok.strip(".,;:()\"'\u201c\u201d"))
        if not bare or _MOVE_NO.match(tok) or _SAN.match(bare) or re.fullmatch(r"\d+\.*", bare):
            continue
        if any(w not in own and w not in _FILLER for w in _words(bare)):
            return False
    return True


def card_text(text: str, names: tuple[str, ...] = ()) -> str:
    """OPEN-6 C (approved 2026-12-01): an Explore card's description skips a first sentence that only restates the name
    and the moves (`restates_moves`); the full text stays on the opening's page. A text with nothing after such a sentence
    keeps it (a card always shows its description's start)."""
    end = first_sentence_end(text)
    if end is None or not restates_moves(text[:end], names):
        return text
    return text[end:].strip() or text


def shown(entry: dict) -> dict | None:
    """What the app shows for one bundle entry, or None when it may not be shown (not approved, or no text)."""
    para = entry.get("paragraph") or {}
    if para.get("approved") is True and (para.get("text") or "").strip() and "oldid=" in (para.get("revisionUrl") or ""):
        # OPEN-5: the reviewed lead paragraph, in place of the short text
        text, adapted, url, what = para["text"].strip(), bool(para.get("adapted")), para["revisionUrl"], "paragraph"
    elif entry.get("approved") is True:
        text, adapted, url = (entry.get("text") or "").strip(), bool(entry.get("adapted")), entry.get("revisionUrl") or ""
        what = "short" if entry.get("sentences") else "paragraph"
    else:
        return None
    if not text or "oldid=" not in url:
        return None
    kind = entry.get("kind") if entry.get("kind") in ("parent", "section") else None
    if kind == "section" and entry.get("sectionAnchor"):
        url = f"{url}#{quote(str(entry['sectionAnchor']).replace(' ', '_'), safe=SAFE)}"
    return {
        "family": entry["family"],
        "text": text,
        "credit": credit(entry, adapted),
        "adapted": adapted,
        "url": url,
        "title": entry.get("title") or entry["family"],
        "licence": LICENCE,
        "licenceUrl": LICENCE_URL,
        "what": what,
        "borrowed": kind,
        "card": card_text(text, (entry["family"], entry.get("title") or "")),
    }


def approved(path: Path | None = None) -> dict[str, dict]:
    """family name -> what the app shows, for the approved entries only (read once per file change)."""
    p = Path(path) if path else C.OPENING_DESCRIPTIONS
    try:
        st = p.stat()
    except OSError:
        return {}
    # the file's change time to the nanosecond and its size: a coarse clock (Windows) could miss a rewrite by time alone
    mtime = (st.st_mtime_ns, st.st_size)
    key = str(p)
    hit = _cache.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        bundle = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("opening descriptions unreadable (%s): %s", p, exc)
        return {}
    out: dict[str, dict] = {}
    for fam, entry in (bundle.get("entries") or {}).items():
        s = shown({**entry, "family": entry.get("family") or fam})
        if s:
            out[fam] = s
    _cache[key] = (mtime, out)
    return out
