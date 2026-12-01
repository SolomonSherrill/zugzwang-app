#!/usr/bin/env python3
"""OPEN-5 C: the lead paragraph for each described family, and texts for OPEN-3's 44 without one (DESIGN.md "OPEN-5").

    .venv/bin/python tools/open5/fetch_paragraphs.py [--cache DIR] [--bundle PATH] [--report PATH] [--date YYYY-MM-DD]

Reads the bundle (zugzwang/assets/openings/descriptions.json) and adds, every one `approved: false` (nothing new shows until
the owner reviews it; the approved short text keeps showing):

1. **The paragraph** of each entry OPEN-3 fetched: the first paragraph of the lead of **the same revision** its approved short
   text came from (so the two always match their link), trimmed by OPEN-3's rules (`tools/open3/fetch_descriptions.py`:
   `trim`, `paragraphs`), stored as `entry["paragraph"]`.
2. **The 44** (the bundle's `none`):
   - a family "<gambit> Accepted / Declined" takes its parent opening's paragraph (the parent's entry, its revision), labelled
     with the parent article's name ("From Wikipedia's article on the Danish Gambit"): `kind: "parent"`;
   - a family whose name leads to a broader article (a redirect to a section, or to a whole article) takes that article's
     section on the opening where one exists (the redirect's section, else a heading that is the family's name), its first
     paragraph, labelled with the article's name: `kind: "section"`;
   - the rest stay in `none` (no page, or no section on it), the reason extended.
   A borrowed entry's `text`/`original` is the paragraph itself (it has no short text).
The raw API answers are cached in --cache (default $TMPDIR/open5-cache); one request a second, a generic User-Agent.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "zugzwang/assets/openings/descriptions.json"

_spec = importlib.util.spec_from_file_location("open3_fetch", ROOT / "tools/open3/fetch_descriptions.py")
F = importlib.util.module_from_spec(_spec)
assert _spec.loader
_spec.loader.exec_module(F)


def lead_paragraph(revision: int, cache: Path) -> tuple[str, list[str]]:
    """The first paragraph of a revision's lead, trimmed; and the parentheticals dropped."""
    trimmed, dropped = F.trim(F.lead_text(revision, cache))
    paras = F.paragraphs(trimmed)
    return (paras[0] if paras else ""), dropped


def section_text(revision: int, index: str, cache: Path) -> str:
    data = F._get({"action": "parse", "oldid": str(revision), "prop": "text", "section": index,
                   "disablelimitreport": "1", "disableeditsection": "1"}, cache)
    p = F.Lead()
    p.feed(data["parse"]["text"])
    blocks = [("\x01" if k == "dl" else "") + re.sub(r"\s+", " ", b).strip() for b, k in zip(p.blocks, p.kinds)]
    return "\n".join(b for b in blocks if b.strip("\x01"))


def _heading_name(line: str) -> str:
    """A heading's name without the moves after a colon: "King's Gambit Accepted: 2...exf4" -> "King's Gambit Accepted"."""
    return line.split(":")[0].strip()


def find_section(revision: int, family: str, fragment: str | None, cache: Path) -> dict | None:
    """The article's section on the family: a heading whose name (the moves after a colon left out) is the redirect's
    section, else the family's name. A redirect's anchor that is not a heading (an anchor inside a paragraph) is no
    section."""
    data = F._get({"action": "parse", "oldid": str(revision), "prop": "sections"}, cache)
    secs = data.get("parse", {}).get("sections", [])
    want = F._norm(fragment) if fragment else None
    for s in secs:
        line = re.sub(r"<[^>]+>", "", s.get("line", ""))
        if not str(s.get("index", "")).isdigit():
            continue
        name = F._norm(_heading_name(line))
        if want and (name == want or F._norm(s.get("anchor", "").replace("_", " ")) == want):
            return {"index": str(s["index"]), "line": line, "anchor": s.get("anchor") or line.replace(" ", "_")}
        if name in {want, F._norm(family)} - {None}:
            return {"index": str(s["index"]), "line": line, "anchor": s.get("anchor") or line.replace(" ", "_")}
    return None


#: Possessives that are pieces, not people: "the King's Gambit", "the Bishop's Opening".
PIECES = {"King's", "Queen's", "Bishop's", "Knight's", "Rook's"}


def the(title: str) -> str:
    """"the Danish Gambit", "the King's Gambit"; a person's possessive as it is ("Alekhine's Defence")."""
    first = title.split(" ")[0]
    return title if first.endswith("'s") and first not in PIECES else f"the {title}"


def label(title: str) -> str:
    return f"From Wikipedia's article on {the(title)}"


def para_record(text: str, e: dict, date: str) -> dict:
    return {"text": text, "original": text, "revision": e["revision"], "revisionUrl": e["revisionUrl"],
            "revisionTime": e["revisionTime"], "taken": date, "trimmed": True, "adapted": False, "approved": False,
            "review": None}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.join(os.environ.get("TMPDIR", "/tmp"), "open5-cache"))
    ap.add_argument("--bundle", default=str(BUNDLE))
    ap.add_argument("--report", default=str(ROOT / "review/scratch/open5/fetch.out"))
    ap.add_argument("--date", default=dt.date.today().isoformat())
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    path = Path(a.bundle)
    b = json.loads(path.read_text(encoding="utf-8"))
    entries, none = b["entries"], b["none"]
    lines = [f"# OPEN-5 C, {a.date}: tools/open5/fetch_paragraphs.py over the bundle's {len(entries)} entries and {len(none)} "
             "families without one", "", "## The lead paragraphs (approved: false; the approved short text shows until reviewed)",
             "# family | article (revision) | paragraph vs short text | characters (short -> paragraph) | dropped"]
    counts = {"same": 0, "longer": 0}
    for fam in sorted(entries):
        e = entries[fam]
        para, dropped = lead_paragraph(e["revision"], cache)
        short = e["original"]
        if not para:
            raise SystemExit(f"{fam}: no lead paragraph in revision {e['revision']}")
        if para == short:
            rel = "the same text"
        elif para.startswith(short):
            rel = "the short text, then more"
        elif short.startswith(para):
            # the short text's two sentences span the first paragraph and the next: the paragraph keeps the short text whole
            ps = F.paragraphs(F.trim(F.lead_text(e["revision"], cache))[0])
            i, acc = 1, para
            while not acc.startswith(short) and i < len(ps):
                acc = acc + " " + ps[i]
                i += 1
            para, rel = acc, f"the first {i} paragraphs (the short text runs past the first)"
        else:
            rel = "DIFFERS from the short text"
        counts["same" if para == short else "longer"] += 1
        e["paragraph"] = para_record(para, e, a.date)
        lines.append(f"{fam} | {e['title']} ({e['revision']}) | {rel} | {len(short)} -> {len(para)} | {' '.join(dropped) or '-'}")
        lines.append(f"    {para}")
    lines += ["", f"# {len(entries)} paragraphs: {counts['longer']} longer than the short text, {counts['same']} the same text", "",
              "## The 44 (approved: false)", "# family | what it got | why"]
    got: dict[str, int] = {"parent": 0, "section": 0, "none": 0}
    for fam in sorted(list(none)):
        why = none[fam]
        parent = F.parent_of(fam)
        pe = entries.get(parent) if parent else None
        if parent and pe:
            ent = {k: pe[k] for k in ("title", "url", "revision", "revisionUrl", "revisionTime", "licence")}
            text = pe["paragraph"]["original"]
            ent.update(family=fam, kind="parent", parent=parent, label=label(pe["title"]), section=None, sectionAnchor=None,
                       redirectedFrom=None, why=f"its parent opening's article, {pe['title']} (the paragraph of {parent}'s "
                       "entry, the same revision)", taken=a.date, trimmed=True, sentences=None, original=text, text=text,
                       adapted=False, approved=False, review=None)
            entries[fam] = ent
            del none[fam]
            got["parent"] += 1
            lines.append(f"{fam} | parent: {pe['title']} ({pe['revision']}), \"{ent['label']}\" | {why}")
            lines.append(f"    {text}")
            continue
        if "leads to" in why:
            r = F.resolve(fam, cache)
            sec = find_section(r["revision"], fam, r.get("fragment"), cache) if r["title"] else None
            text = ""
            if sec:
                trimmed, _ = F.trim(section_text(r["revision"], sec["index"], cache))
                paras = F.paragraphs(trimmed)
                text = paras[0] if paras else ""
            if sec and text:
                title_url = urllib.parse.quote(r["title"].replace(" ", "_"), safe="_()'!,-.")
                entries[fam] = {
                    "family": fam, "kind": "section", "title": r["title"],
                    "url": f"https://en.wikipedia.org/wiki/{title_url}", "revision": r["revision"],
                    "revisionUrl": f"https://en.wikipedia.org/w/index.php?title={title_url}&oldid={r['revision']}",
                    "revisionTime": r["revisionTime"], "redirectedFrom": r.get("redirectedFrom"),
                    "section": sec["line"], "sectionAnchor": sec["anchor"], "parent": None, "label": label(r["title"]),
                    "why": f"the article on {r['title']}, its section \"{sec['line']}\" (the first paragraph)",
                    "taken": a.date, "licence": F.LICENCE, "trimmed": True, "sentences": None, "original": text,
                    "text": text, "adapted": False, "approved": False, "review": None}
                del none[fam]
                got["section"] += 1
                lines.append(f"{fam} | section \"{sec['line']}\" of {r['title']} ({r['revision']}), \"{label(r['title'])}\" | {why}")
                lines.append(f"    {text}")
                continue
            where = r["title"] or "no page"
            none[fam] = why + f"; {where} has no section on it (OPEN-5, {a.date})"
            got["none"] += 1
            lines.append(f"{fam} | NONE: no section on it in {where} | {why}")
            continue
        got["none"] += 1
        lines.append(f"{fam} | NONE | {why}")
    lines.append("")
    lines.append(f"# the 44: {got['parent']} their parent's paragraph, {got['section']} a section of a broader article, "
                 f"{got['none']} none")
    b["about"] = ("Opening descriptions from each family's English Wikipedia article, trimmed: the lead one or two sentences "
                  "(OPEN-3, ruling 22d) and the lead paragraph (OPEN-5, ruling 22d amended), or for a family without an article of "
                  "its own its parent's paragraph or its section of a broader article, labelled with that article's name. Text "
                  "from Wikipedia under CC BY-SA 4.0; each entry links to the revision it came from. A text shows in the app only "
                  "when approved; an edited one is credited 'Adapted from Wikipedia'.")
    b["version"] = 2
    b["paragraphsTaken"] = a.date
    path.write_text(json.dumps(b, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(lines[-1])
    print(f"# {len(entries)} entries, {len(none)} with none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
