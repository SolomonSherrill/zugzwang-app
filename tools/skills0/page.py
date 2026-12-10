"""SKILLS-0 F (COACH.md "SKILLS-0", S10, S5′): his skills page, static HTML in the app's look (CH1Skills's layout), from the measured
figures only: D's kept table (d_kept.json), B's summary and rates (b_summary.json), C's ratings (c_rating.json). No engine.

    python tools/skills0/page.py      # .work/design/reads/SKILLS-0-page.html; review/scratch/skills0/e_words.out (every phrase, its number, the check)
"""
from __future__ import annotations

import html
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.skills0 import common as C  # noqa: E402
from tools.skills0 import labels as LB  # noqa: E402
from tools.skills0 import words as WD  # noqa: E402

TX, MU, MU2, B1, B2, PANEL, BG = "#EDEDEF", "#85858F", "#A1A1AA", "#222327", "#2A2B30", "#16171A", "#101113"
GREEN, RED, YOU = "#4ADE80", "#F87171", "#8B8FF8"
LO, HI = 400, 1600              # the rating bars' scale, Chess.com blitz
OUT = C.MAIN / ".work" / "design" / "reads" / "SKILLS-0-page.html"
#: S5′: C's positions named by what they measure (S7.5), never as the area's label
POSITIONS = {"time": "with your clock low", "tactics": "where you had a winning shot", "defending": "where they threaten something",
             "openings": "in the opening, out of the book", "endgames": "in the endgame", "converting": "when you were winning",
             "worse": "when you were worse", "attacking": "where their king is the target",
             "positional": "quiet, level middlegames"}
#: the rates of S6 for a kept subgroup (the coach's stored moments)
RATE_KEY = {("defending", "threat theme", "mates in one against you"): "threat:mates in one against you",
            ("defending", "threat theme", "forks against you"): "threat:forks against you",
            ("defending", "threat theme", "mates in two against you"): "threat:mates in two against you",
            ("defending", "threat theme", "hanging pieces against you"): "threat:hanging pieces against you",
            ("tactics", "theme", "forks"): "chance:forks", ("tactics", "theme", "loose pieces"): "chance:loose pieces"}
SUB_NAMES = {"mates in one against you": "Mates in one against you", "forks against you": "Forks against you",
             "took away its guard": "Moving a piece's guard away", "mates in one": "Mates in one you missed",
             "Ruy Lopez": "In the Ruy Lopez", "Sicilian Defense": "In the Sicilian", "rooks and minor pieces": "Rook and minor-piece endgames",
             "rooks": "Rook endgames", "minor pieces": "Minor-piece endgames", "a piece or more up": "A piece or more up"}
#: the kept subgroups' short names for an area's row (the detail and the read use SUB_NAMES)
SHORT = {"mates in one against you": "mates in one", "forks against you": "forks", "took away its guard": "guard moved away",
         "mates in one": "mates in one", "rooks and minor pieces": "rook + minor", "rooks": "rook", "minor pieces": "minor pieces",
         "winning without extra material": "no extra material", "a piece or more up": "a piece up or more"}
WORDS_LOG: list[str] = []


def said(kind: str, phrase: str, number: float, ok: bool) -> str:
    WORDS_LOG.append(f"{kind:10s} {phrase!r:52s} {number:.4f}  {'ok' if ok else 'FAILS'}")
    return phrase


def share_words(x: float) -> str:
    p = WD.share(x)
    return said("share", p, x, WD.check_share(p, x))


def rate_words(x: float) -> str:
    p = WD.share(x)
    said("rate", p, x, WD.check_share(p, x))
    return "you miss " + p


def esc(s: str) -> str:
    return html.escape(s)


def btn(label: str, primary: bool = False) -> str:
    if primary:
        return (f'<button type="button" style="display: flex; align-items: center; gap: 6px; background: {TX}; color: {BG}; border: 1px solid '
                f'{TX}; border-radius: 6px; padding: 5px 10px; white-space: nowrap;">{esc(label)}</button>')
    return (f'<button type="button" style="display: flex; align-items: center; gap: 6px; background: transparent; border: 1px solid {B2}; '
            f'color: {MU2}; border-radius: 6px; padding: 5px 10px; white-space: nowrap;">{esc(label)}</button>')


def trend(t: str) -> str:
    if t == "growing":
        return f'<span style="color: {RED}; font-size: 12px;">▲ growing</span>'
    if t == "shrinking":
        return f'<span style="color: {GREEN}; font-size: 12px;">▼ shrinking</span>'
    return f'<span style="color: {MU}; font-size: 12px;">steady</span>'


def area_trend(t: str, a: dict | None = None) -> str:
    """S9's trend word for an area's row: coloured as the mockup's when it moves, muted when steady; logged with the area's slope (a
    share a year) and checked as B's verdict word."""
    said("trend", t, (a or {}).get("slope", 0.0), t in ("growing", "shrinking", "steady") and (a is None or t == a.get("trend")))
    if t == "growing":
        return f'<span style="color: {RED};">· ▲ growing</span>'
    if t == "shrinking":
        return f'<span style="color: {GREEN};">· ▼ shrinking</span>'
    return f'<span style="color: {MU};">· steady</span>'


def bar(lo: float, hi: float, you: float, w: int = 180) -> str:
    def x(r):
        return max(0.0, min(100.0, (r - LO) / (HI - LO) * 100))
    return (f'<div class="rbar" style="position: relative; width: {w}px; height: 14px;"><div style="position: absolute; top: 6px; left: 0; '
            f'right: 0; height: 2px; background: {B2}; border-radius: 1px;"></div><div style="position: absolute; top: 3px; height: 8px; '
            f'left: {x(lo):.1f}%; width: {max(1.0, x(hi) - x(lo)):.1f}%; background: {TX}; border-radius: 4px; opacity: .9;"></div>'
            f'<div title="you" style="position: absolute; top: 0; height: 14px; width: 2px; left: {x(you):.1f}%; background: {YOU};"></div></div>')


def load():
    kept = json.loads((C.DATA / "d_kept.json").read_text())
    summ = json.loads((C.DATA / "b_summary.json").read_text())
    p = C.DATA / "c_rating.json"
    rating = json.loads(p.read_text()) if p.exists() else None
    return kept, summ, rating


def rating_cell(a: str, rating: dict | None, you: float) -> tuple[str, str]:
    """(the bar's HTML, the words under it) for C's positions of area *a*."""
    if rating is None:
        return "", "not measured"
    r = rating["areas"].get(a)
    if r is None or not r.get("shown"):
        return "", "not enough of your games yet"
    if rating["check_ok"]:
        words = WD.rating(r["figure"])
        said("rating", words, r["figure"], WD.check_rating(words, r["figure"]))
        rr = WD.rating_range(r["lo"], r["hi"])
        said("range", rr, r["hi"] - r["lo"], True)
        return bar(r["lo"], r["hi"], you), f"{words} ({rr})"
    off = r.get("offset")
    if off is None:
        return "", "not enough of your games yet"
    p = f"{abs(WD.rounded(off))} {'above' if off >= 0 else 'below'} your overall level"
    said("offset", p, off, int(p.split()[0]) == abs(WD.rounded(off)) and (("above" in p) == (off >= 0)))
    rg = f"between {WD.rounded(r['off_lo']):+d} and {WD.rounded(r['off_hi']):+d}"
    lo_s, hi_s = rg.replace("between ", "").split(" and ")
    said("range lo", rg, r["off_lo"], int(lo_s) == WD.rounded(r["off_lo"]))
    said("range hi", rg, r["off_hi"], int(hi_s) == WD.rounded(r["off_hi"]) and r["off_hi"] - r["off_lo"] <= 300)
    return "", f"{p} ({rg})"


def build() -> str:
    kept, summ, rating = load()
    final = {f["cat"]: f for f in kept["final"]}
    you = rating["areas"]["all"]["real"] if rating else 1000.0
    subs_by_area: dict[str, list] = {}
    for k in kept["kept_subgroups"]:
        s = summ["subgroups"][k]
        subs_by_area.setdefault(s["area"], []).append((k, s))
    # the areas, by B's share (S3's areas; none passed D: shown with the markers' rate, never their share as a claim)
    areas = sorted(LB.AREAS, key=lambda a: -summ["areas"][a]["share"])
    na, ns = len(kept["kept_areas"]), len(kept["kept_subgroups"])
    held = (f"{'One area' if na == 1 else f'{na} areas' if na else 'No area'} and {ns} subgroups held when checked")
    said("count", held, na + ns, na == sum(1 for a in LB.AREAS if kept["tally"][f"area:{a}"]["pass"]) and ns == len(kept["kept_subgroups"]))
    said("count", "the bar: 17 of 20", 17, round(0.85 * 20) == 17)
    rows = ""
    nowrap = "overflow: hidden; text-overflow: ellipsis; white-space: nowrap;"
    for i, a in enumerate(areas):
        t = kept["tally"][f"area:{a}"]
        cell, words = rating_cell(a, rating, you)
        subs = subs_by_area.get(a, [])
        sub_line = (", ".join(SUB_NAMES.get(s["name"], s["name"]) for _, s in subs)) if subs else (
            "the area as a whole" if a in kept["kept_areas"] else "no subgroup yet")
        short_line = (", ".join(SHORT.get(s["name"], s["name"]) for _, s in subs)) if subs else (
            "the whole area" if a in kept["kept_areas"] else "nothing yet")
        sel = f" background: #1C1D21; box-shadow: inset 2px 0 0 {TX};" if a == "defending" else ""
        top_b = "0" if i == 0 else f"1px solid {B1}"
        pill = (f'<span style="font-size: 11px; padding: 1px 7px; border-radius: 9px; background: #1E2A20; color: {GREEN}; margin-left: 8px;">'
                f'kept</span>' if a in kept["kept_areas"] else
                f'<span style="font-size: 12px; font-weight: 400; color: {MU}; margin-left: 8px;">not yet a reliable label</span>')
        said("count", f"held {t['yes']} of {t['n']}", t["yes"], t["yes"] == sum(v == "yes" for v in t["verdicts"]))
        rule = "" if a in kept["kept_areas"] else "by its rule: "
        rows += (f'<div class="skill" style="display: grid; grid-template-columns: minmax(0, 1fr) 236px; align-items: center; gap: 12px; '
                 f'padding: 6px 16px; line-height: 1.4; border-top: {top_b};{sel}">'
                 f'<div style="min-width: 0;"><div style="font-weight: 500; {nowrap}">{esc(LB.AREA_NAMES[a])}{pill}</div>'
                 f'<div style="color: {MU2}; font-size: 12px; {nowrap}">{rule}{esc(share_words(summ["areas"][a]["share"]))} of what you lose '
                 f'{area_trend(summ["areas"][a]["trend"], summ["areas"][a])}</div>'
                 f'<div title="{esc(sub_line)}" style="color: {MU}; font-size: 12px; {nowrap}">held {t["yes"]} of {t["n"]} · kept: {esc(short_line)}</div></div>'
                 f'<div style="text-align: right; min-width: 0;">{cell}<div style="color: {MU2}; font-size: 12px; {nowrap}">{esc(words.split(" (")[0])}</div>'
                 f'<div title="positions {esc(POSITIONS[a])}" style="color: {MU}; font-size: 12px; {nowrap}">positions {esc(POSITIONS[a])}</div></div></div>')
    if rating is not None and not rating["check_ok"]:
        al = rating["areas"]["all"]
        real_l = al["lichess"] - al["delta"]          # his own converted Lichess rating (the ladder's 0)
        rf = f"≈{WD.rounded(al['figure'])} (Lichess ≈{WD.rounded(al['lichess'])})"
        rr = f"≈{WD.rounded(al['real'])} (Lichess ≈{WD.rounded(real_l)})"
        said("rating", rf, al["figure"], WD.check_rating(WD.rating(al["figure"]), al["figure"]))
        said("rating", f"Lichess ≈{WD.rounded(al['lichess'])}", al["lichess"], WD.check_rating(WD.rating(al["lichess"]), al["lichess"]))
        said("rating", rr, al["real"], WD.check_rating(WD.rating(al["real"]), al["real"]))
        said("rating", f"Lichess ≈{WD.rounded(real_l)}", real_l, WD.check_rating(WD.rating(real_l), real_l))
        foot = (f'<div class="foot" style="padding: 8px 16px 12px; color: {MU}; font-size: 12px; border-top: 1px solid {B1};">The level check '
                f'failed: over all your positions the method read you as {esc(rf)} against your real '
                f'{esc(rr)} (Chess.com blitz, these games), so an area shows only how it compares with your own overall '
                f'level, never as a rating.</div>')
    else:
        foot = (f'<div style="padding: 8px 16px 12px; color: {MU}; font-size: 12px; border-top: 1px solid {B1}; display: flex; gap: 14px; '
                f'align-items: center; flex-wrap: wrap;"><span style="display: flex; align-items: center; gap: 6px;"><span style="width: 2px; '
                f'height: 12px; background: {YOU};"></span>you (≈{WD.rounded(you)}, Chess.com blitz, these games)</span><span style="display: flex; '
                f'align-items: center; gap: 6px;"><span style="width: 16px; height: 6px; border-radius: 3px; background: {TX};"></span>the level '
                f'whose moves lose what yours lose in those positions</span></div>')
    skills = (f'<section style="border: 1px solid {B1}; border-radius: 10px; background: {PANEL}; overflow: hidden;">'
              f'<div style="padding: 12px 16px; border-bottom: 1px solid {B1}; display: flex; justify-content: space-between;"><span '
              f'style="font-weight: 600;">Your skills</span><span style="color: {MU};">{esc(held)} (the bar: 17 of 20)</span></div>'
              f'{rows}{foot}</section>')
    # the detail: Defending opened, its kept subgroups
    def sub_rows(area):
        out = ""
        for _k, s in subs_by_area.get(area, []):
            f = final[f"{LB.AREA_NAMES[s['area']]}: {s['name']}"]
            rk = RATE_KEY.get((s["area"], s["split"], s["name"]))
            rate = summ["rates"].get(rk) if rk else None
            line = share_words(f["share"]) + " of what you lose"
            if rate and rate["rate"] is not None:
                line += " · " + rate_words(rate["rate"])
            tr = trend(f["trend"]) if f["trend"] != "steady" else ""
            out += (f'<div class="sub" style="display: flex; align-items: center; gap: 12px; padding: 9px 0; border-top: 1px solid {B1};">'
                    f'<div style="flex: 1; min-width: 0;"><div style="font-weight: 500;">{esc(SUB_NAMES.get(s["name"], s["name"]))}'
                    f'<span style="font-size: 11px; padding: 1px 7px; border-radius: 9px; background: #1E2A20; color: {GREEN}; margin-left: 8px;">'
                    f'kept</span> {tr}</div><div style="color: {MU}; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">'
                    f'{esc(line)}</div></div>{btn("Practise")}</div>')
        return out
    cell, words = rating_cell("defending", rating, you)
    t = kept["tally"]["area:defending"]
    # the detail's one-line label: the same offset and range, said shorter
    rd = rating["areas"]["defending"] if rating else {}
    if rd.get("offset") is not None:
        short_words = (f"Where they threaten something: {abs(WD.rounded(rd['offset']))} {'above' if rd['offset'] >= 0 else 'below'} "
                       f"your level ({WD.rounded(rd['off_lo']):+d} to {WD.rounded(rd['off_hi']):+d})")
        said("offset", short_words, rd["offset"], f"{abs(WD.rounded(rd['offset']))} " in short_words
             and f"({WD.rounded(rd['off_lo']):+d} to {WD.rounded(rd['off_hi']):+d})" in short_words)
    else:
        short_words = f"Where they threaten something: {words}"
    n_def = len(subs_by_area.get("defending", []))
    n_def_w = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(n_def, str(n_def))
    said("count", f"{n_def_w} of its subgroups held", n_def, n_def == sum(1 for k in kept["kept_subgroups"] if summ["subgroups"][k]["area"] == "defending"))
    said("count", f"held on {t['yes']} of {t['n']}", t["yes"], t["yes"] == sum(v == "yes" for v in t["verdicts"]) and not t["pass"])
    detail = (f'<section style="border: 1px solid {B1}; border-radius: 10px; background: {PANEL}; padding: 14px 16px; flex: 1; '
              f'display: flex; flex-direction: column;">'
              f'<div style="display: flex; align-items: baseline; gap: 10px;"><span style="font-size: 18px; font-weight: 500;">Defending</span>'
              f'<span style="color: {MU}; font-size: 12px;">held on {t["yes"]} of {t["n"]}: not reliable yet as a whole</span></div>'
              f'<div style="color: {MU2}; margin: 4px 0 8px;">Seeing their threats, and keeping your own pieces safe. {n_def_w} of its subgroups '
              f'held when two readers checked them.</div><div style="display: flex; align-items: center; gap: 12px; margin-bottom: 10px;">{cell}'
              f'<span style="color: {MU}; font-size: 12px; white-space: nowrap;">{esc(short_words)}</span></div>'
              f'{sub_rows("defending")}<div style="display: flex; gap: 6px; margin-top: 12px;">'
              f'{btn("Practise defending", primary=True)}{btn("Puzzles")}</div></section>')
    # the kept area, under the detail
    kt = []
    for a in kept["kept_areas"]:
        ta = kept["tally"][f"area:{a}"]
        said("count", f"held on {ta['yes']} of {ta['n']}", ta["yes"], ta["yes"] == sum(v == "yes" for v in ta["verdicts"]) and ta["pass"])
        fa = final[LB.AREA_NAMES[a]]
        _ca, wa = rating_cell(a, rating, you)
        kt.append(f'<section class="kept" style="border: 1px solid {B1}; border-radius: 10px; background: {PANEL}; padding: 14px 16px; '
                  f'margin-top: 16px;"><div style="display: flex; align-items: center;"><span style="font-weight: 500;">{esc(LB.AREA_NAMES[a])}</span>'
                  f'<span style="font-size: 11px; padding: 1px 7px; border-radius: 9px; background: #1E2A20; color: {GREEN}; margin-left: 8px;">'
                  f'kept</span><span style="flex: 1;"></span><span style="color: {MU}; font-size: 12px;">held on {ta["yes"]} of {ta["n"]}</span></div>'
                  f'<div style="color: {MU2}; margin-top: 4px;">Costly moves made with your clock low: {esc(share_words(fa["share"]))} of what '
                  f'you lose. {esc(wa[0].upper() + wa[1:])}.</div><div style="color: {MU}; font-size: 12px; margin-top: 8px;">Nothing in the '
                  f'app trains this yet.</div></section>')
    detail = f'<div style="display: flex; flex-direction: column; min-width: 0;">{detail}{"".join(kt)}</div>'
    # the strip: where the points go, in words
    other = final["other mistakes"]
    small = final["small losses"]
    kept_share = sum(f["share"] for c, f in final.items() if c not in ("other mistakes", "small losses"))
    what_held = " and ".join(x for x in (", ".join(LB.AREA_NAMES[a] for a in kept["kept_areas"]), f"{ns} subgroups") if x)
    said("count", what_held, na + ns, ns == len(kept["kept_subgroups"]) and all(LB.AREA_NAMES[a] in what_held for a in kept["kept_areas"]))
    cells = [("Costly moves with a label that held", share_words(kept_share) + " of what you lose", what_held + ", below"),
             ("Costly moves no label held for yet", share_words(other["share"]) + " of what you lose", "the next study's work"),
             ("Small losses (under a tenth of a game a move)", share_words(small["share"]) + " of what you lose", "spread over most moves")]
    strip = ""
    for i, (a, w, b) in enumerate(cells):
        bl = f"border-left: 1px solid {B1};" if i else ""
        strip += (f'<div style="padding: 12px 16px; {bl} display: flex; flex-direction: column; gap: 4px;"><div style="font-weight: 500;">'
                  f'{esc(a)}</div><div style="color: {MU2};">{esc(w)}</div><div style="color: {MU}; font-size: 12px;">{esc(b)}</div></div>')
    top = (f'<section style="border: 1px solid {B1}; border-radius: 10px; background: {PANEL};"><div style="padding: 12px 16px; border-bottom: '
           f'1px solid {B1}; display: flex; justify-content: space-between;"><span style="font-weight: 600;">Where your points go</span><span '
           f'style="color: {MU};">From all your games, every move of yours</span></div><div style="display: grid; '
           f'grid-template-columns: repeat(3, minmax(0, 1fr));">{strip}</div></section>')
    body = (f'{top}<div style="display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 16px; margin-top: 16px;">'
            f'{skills}{detail}</div>')
    header = (f'<header style="height: 48px; flex: none; box-sizing: border-box; display: flex; align-items: center; justify-content: space-between; '
              f'gap: 16px; padding: 0 16px 0 20px; border-bottom: 1px solid {B1};"><div style="display: flex; align-items: center; gap: 8px; '
              f'white-space: nowrap;"><span style="font-weight: 500;">Coach</span></div><div style="display: flex; align-items: center; gap: 6px;">'
              f'<span style="color: {MU};">Your skills, measured (SKILLS-0, a study: not in the app)</span></div></header>')
    nav = (Path(__file__).with_name("sidebar.html")).read_text()
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Coach: your skills (SKILLS-0)</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
            f'family=Geist:wght@400;500;600;700&amp;family=Noto+Sans+Symbols+2&amp;display=swap"><style>'
            f'body{{margin:0;background:#0B0C0E}}a{{color:{TX}}}button{{font:inherit;color:inherit;cursor:pointer}}</style></head><body>'
            f'<div id="page" style="width: 1440px; font-family: \'Geist\', system-ui, sans-serif; font-size: 13px; line-height: 1.45; color: {TX}; '
            f'font-variant-numeric: tabular-nums; background: #0B0C0E;"><div style="height: 960px; background: {BG}; display: flex; overflow: hidden;">'
            f'{nav}<main style="flex: 1; min-width: 0; display: flex; flex-direction: column;">{header}<div id="body" style="flex: 1; overflow: hidden; '
            f'padding: 22px 28px;">{body}</div></main></div></div></body></html>')


def main() -> int:
    page = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(page)
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "e_words.out").write_text("SKILLS-0 E: every phrase the page shows, its number, and S9's check (a share's phrase within "
                                            "20 % of its number; a rating equal to its figure rounded to 25)\n\n" + "\n".join(WORDS_LOG) + "\n")
    print(f"{OUT}: {len(page):,} bytes; {len(WORDS_LOG)} phrases, {sum('FAILS' in w for w in WORDS_LOG)} failing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
