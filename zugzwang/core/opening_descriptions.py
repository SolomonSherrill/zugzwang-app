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
