"""DESIGN-1b C: every read page under tools/, built from made-up items into a temporary folder, for tools/read_pages/check.mjs to answer in a
browser (the gate's "reads" check). DESIGN-1's page had a script that did not parse, and nothing opened it before he did.

    python tools/read_pages/build.py OUT          # OUT/<name>.html per generator and OUT/pages.json; exit 1 when one is missing or does not build
    python tools/read_pages/build.py --one NAME OUT

The generators run in a COPY of the tracked tools/ and zugzwang/ (OUT/repo), with HOME there too, so nothing is written in the checkout or read from
the owner's folders. No engine, no database.

A NEW GENERATOR (any file under tools/ that writes a "Copy my answers" page) must be here, or the gate fails and names it. Either
  - give its module  check_page(out: Path) -> dict : write the page with a few made-up items to *out* and return its controls, as PAGES' values below
    (yes, no: two different answers, on two different items where the page has two; note: a text field, or None); or
  - add it to PAGES here."""
from __future__ import annotations

import gzip
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
E4E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
LINE = ["g1f3", "b8c6", "f1b5", "a7a6"]
TEXT = "A made-up sentence: it's \"quoted\", <b>marked</b> & long enough to wrap on a phone's screen."

RADIO = {"yes": "input[data-q=t][value=ok]", "no": "input[data-q=b][value=no]", "note": "textarea.note"}
OPEN = {"yes": ".verdict button[data-v=approve]", "no": ".verdict button[data-v=reject]", "note": None}


def repo() -> Path:
    return Path.cwd()


def reads() -> Path:
    p = repo() / ".work" / "design" / "reads"
    p.mkdir(parents=True, exist_ok=True)
    return p


def newest(before: set[Path]) -> Path:
    new = [p for p in reads().glob("*.html") if p not in before]
    assert len(new) == 1, f"one page expected, got {[p.name for p in new]}"
    return new[0]


def mod(name: str):
    return importlib.import_module(name)


def no_links(*names: str) -> None:
    for n in names:
        mod(n)._LINKS = {"_": ""}                  # a non-empty cache: link() then opens no database


# ── one function per generator: writes the page, returns its path ────────────────────────────────────────────────────
def design1(out: Path) -> Path:
    subprocess.run(["node", "tools/design1/read.mjs", str(repo())], check=True, stdout=subprocess.DEVNULL)      # its shots and recordings left out
    return reads() / "DESIGN-1-read.html"


def bundle_page(name: str):
    def run(out: Path) -> Path:
        p = reads() / f"{name}.html"
        subprocess.run([sys.executable, f"tools/{name}/review_page.py", "--out", str(p)], check=True, stdout=subprocess.DEVNULL)
        return p
    return run


def cost_item(i: int, kind: str) -> dict:
    return {"key": f"local-{i}", "ply": 3, "fen": E4E5, "uci": "g1f3", "label": "mistake", "phase": "opening", "kinds": [kind], "today": "Today's card.",
            "lines": {"punish": {"root": E4E5, "ucis": LINE}, "missed": {"root": E4E5, "ucis": ["f1c4", "g8f6"]}}}


def cost(name: str):
    def run(out: Path) -> Path:
        no_links("tools.cost1.read")
        rd = mod(f"tools.{name}.read")
        items = [("M", cost_item(i, "M")) for i in range(1, 5)]
        before = set(reads().glob("*.html"))
        sys.argv = ["read.py", "/dev/null", "/dev/null"]
        (repo() / "review/scratch/cost1").mkdir(parents=True, exist_ok=True)
        for f in ("marks", "marks2", "marks3", "read"):
            (repo() / f"review/scratch/cost1/{f}.set.txt").write_text("")       # cost2 leaves out what cost1's markers saw
        if name == "cost4":
            rd.draw = lambda: (items, {"games": 0, "items": 0})
        else:
            rd.draw = lambda pool, excl: items
        if name == "cost1":
            rd.CA.card = lambda it, k: TEXT
        else:
            rd.new_for = lambda k, it: TEXT
        rd.main()
        return newest(before)
    return run


def cost5(out: Path) -> Path:
    no_links("tools.whynow.read")
    rd = mod("tools.cost5.read")
    its = [{"fen": E4E5, "uci": "g1f3", "after": LINE[1:], "pv": LINE, "key": f"local-{i}", "ply": 3, "label": "mistake", "today": None,
            "r": {"sentence": TEXT, "marks": {"check": [["f1", "b5"]], "red": ["e5"], "yellow": None}}} for i in range(1, 5)]
    out.write_text(rd.page(list(enumerate(its, 1))))
    return out


def whynow_item(i: int) -> dict:
    return {"prev_fen": E4, "prev_uci": "e7e5", "fen": E4E5, "uci": "g1f3", "line": LINE, "kind": "G", "verdict": "illegal", "label": "best", "phase": "opening",
            "key": f"local-{i}", "ply": 3, "sentence": TEXT, "marks": {"their": "e7e5", "check": [], "red": [], "yellow": None}, "change": {"kind": "square"}}


def whynow2(out: Path) -> Path:
    no_links("tools.whynow.read")
    out.write_text(mod("tools.whynow2.read").page([(i, whynow_item(i)) for i in range(1, 5)]))
    return out


def whynow(out: Path) -> Path:
    no_links("tools.whynow.read")
    rd = mod("tools.whynow.read")
    its = [whynow_item(i) for i in range(1, 5)]
    rd.MK.load_items = lambda *a, **k: its
    rd.draw = lambda *a, **k: its
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py"]
    rd.main()
    return newest(before)


def bril4(out: Path) -> Path:
    rd = mod("tools.bril4.read")
    s, f, last = rd.walk(E4E5, LINE)
    its = [{"n": n, "move": "2.Nf3", "rules": ["1"], "flipped": False, "you": True, "url": "", "key": f"local-{n}", "mover": "white", "rating": 1500, "opp": 1500, "date": "2026-01-01",
            "ply": 3, "phase": "opening", "before": "+0.3", "off": "0.1", "lines": [{"name": "The game", "played": True, "sans": s, "fens": f, "last": last, "score": "+0.3"}]} for n in range(0, 4)]
    rd.HTML = out
    rd.write_html(its, {"1": 1, "2": 1})
    return out


def bril5(out: Path) -> Path:
    sys.path.insert(0, str(repo() / "tools" / "bril5"))
    rd = mod("tools.bril5.read")
    s, f, last = mod("tools.bril4.read").walk(E4E5, LINE)
    lines = [{"name": "The game", "played": True, "sans": s, "fens": f, "last": last, "score": "+0.3"}]
    its = [{"n": f"D{i}", "rule": "D", "move": "2.Nf3", "old": "great", "new": "brilliant", "who": "you", "mover": "white", "rating": 1500, "phase": "opening",
            "before": "+0.3", "after": "+0.3", "deep": "+0.3", "flipped": False, "marks": [], "lines": lines} for i in range(1, 4)]
    out.write_text(rd.page(its, "".join(rd.card(it) for it in its), {"D": 3, "M": 0, "X": 0}))
    return out


def effect_item(i: int) -> dict:
    return {"id": f"x{i}", "key": f"local-{i}", "ply": 3, "form": "played", "fen": E4E5, "uci": "g1f3", "san": "Nf3", "sentence": "Nf3 attacks the pawn on e5.", "phase": "opening",
            "stored_after": LINE[1:], "family": "A", "source": "his", "role": "teaching", "effects": [{"tag": "attack", "phrase": "attacks the pawn on e5"}, {"tag": "develop", "phrase": "develops the knight"}]}


def effects2b(out: Path) -> Path:
    no_links("tools.effects1.read")
    return Path(mod("tools.effects2.read2b").write_page([effect_item(i) for i in range(1, 5)]))


def ticks(out: Path) -> Path:
    no_links("tools.effects1.read")
    before = set(reads().glob("*.html"))
    mod("tools.effects2.ticks").write_page([effect_item(i) for i in range(1, 5)])
    return newest(before)


def effects1(out: Path) -> Path:
    no_links("tools.effects1.read")
    rd = mod("tools.effects1.read")
    (rd.E.DATA).mkdir(parents=True, exist_ok=True)
    (rd.E.DATA / "judge.key.jsonl").write_text("")
    rd.E.SCRATCH.mkdir(parents=True, exist_ok=True)
    rd.J.half_b_lines = lambda *a, **k: ([effect_item(i) for i in range(1, 5)], "x")
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py", "A"]
    rd.main()
    return newest(before)


def effects3(out: Path) -> Path:
    no_links("tools.effects1.read")
    rd = mod("tools.effects3.read")
    rd.DATA.mkdir(parents=True, exist_ok=True)
    (rd.DATA / "read.key.jsonl").write_text("".join(json.dumps(effect_item(i)) + "\n" for i in range(1, 5)))
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py"]
    rd.main()
    return newest(before)


def concepts0(out: Path) -> Path:
    rd = mod("tools.concepts0.read")
    its = [{"key": f"local-{i}", "ply": 3, "fen": E4E5, "phase": "opening", "side": "white", "a": ["a2a3", "b8c6"], "b": ["g1f3", "b8c6"], "y": 0.1,
            "r": {"concept": "majority", "side": "white", "claim": TEXT, "lead": 1, "share": 0.5, "first": [0, "x"], "second": [0, "y"]}} for i in range(1, 5)]
    rd.pick = lambda n=20: its
    rd.C.SCRATCH.mkdir(parents=True, exist_ok=True)
    before = set(reads().glob("*.html"))
    rd.page()
    return newest(before)


def why0(out: Path) -> Path:
    rd = mod("tools.why0.read")
    its = [{"key": f"local-{i}", "ply": 3, "form": "played", "source": "owner", "fen": E4E5, "uci": "g1f3", "line": LINE, "label": "best", "sentence": "Nf3 attacks e5.", "evidence": "made up",
            "main": ["k", "x"]} for i in range(1, 5)]
    d = Path.home() / "zugzwang/.work/why0"
    d.mkdir(parents=True, exist_ok=True)
    (d / "points_B.jsonl").write_text("".join(json.dumps(x) + "\n" for x in its))
    s = repo() / "review/scratch/why0"
    s.mkdir(parents=True, exist_ok=True)
    (s / "marks.items.tsv").write_text("")
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py", "k"]
    rd.main()
    return newest(before)


def points_move(i: int) -> dict:
    return {"key": f"local-{i}", "ply": 3, "fen": E4E5, "played": "g1f3", "reply": [], "pv": [], "best": "g1f3", "p_best": None, "label": "mistake", "L": 0.2, "wp": 0.5, "phase": "opening",
            "kind": "other", "area": "x"}


def points0(out: Path) -> Path:
    no_links("tools.points0.read")
    rd = mod("tools.points0.read")
    rd.C.DATA.mkdir(parents=True, exist_ok=True)
    ms = [points_move(i) for i in range(1, 5)]
    with gzip.open(rd.C.MOVES, "wt") as f:
        f.write("".join(json.dumps(m) + "\n" for m in ms))
    with gzip.open(rd.C.GAMES, "wt") as f:
        f.write("".join(json.dumps({"key": m["key"], "family": "x", "speed": "blitz", "colour": "white", "played_at": "2026-01-01"}) + "\n" for m in ms))
    s = rd.C.SCRATCH
    s.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "review/scratch/points0").glob("*.json"):
        shutil.copyfile(f, s / f.name)
    rd.draw_moves = lambda *a, **k: ([ms[0]], "x")
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py"]
    rd.main()
    return newest(before)


def xmap(out: Path) -> Path:
    rd = mod("tools.xmap.read")
    rs = [{"key": f"local-{i}", "ply": 3, "colour": "white", "label": "mistake", "phase": "opening", "loss": 0.2, "silent": True} for i in range(1, 5)]
    rd.pick = lambda: [(i, "x", r) for i, r in enumerate(rs, 1)]
    rd.links = lambda keys: {}
    rd.C.rows = lambda *a, **k: [{"corpus": "his", "key": r["key"], "ply": 3, "card": None, "effects": None, "compared": None, "fen": E4E5, "played": "g1f3", "after": LINE[1:],
                                  "pv": LINE, "best": "g1f3", "cost": None} for r in rs]
    rd.C.SCRATCH.mkdir(parents=True, exist_ok=True)
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py"]
    try:
        rd.main()
    except AssertionError:
        pass                                        # its own count of the study's items, asserted after the page is written
    return newest(before)


def skills0(out: Path) -> Path:
    no_links("tools.points0.read")
    rd = mod("tools.skills0.read")
    rd.C.DATA.mkdir(parents=True, exist_ok=True)
    (rd.C.DATA / "d_kept.json").write_text(json.dumps({"kept_areas": [], "kept_subgroups": []}))
    (rd.C.DATA / "b_summary.json").write_text("{}")
    for f in ("d_items.set.txt", "d_marks/round1/d_items_v1.set.txt"):
        p = rd.C.SCRATCH / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# made up\n")
    ms = [points_move(i) for i in range(1, 5)]
    rd.AR.load = lambda: ([{"key": m["key"], "family": "x", "speed": "blitz", "colour": "white", "played_at": "2026-01-01"} for m in ms], {m["key"]: [m] for m in ms})
    for m in ms:
        m["family"] = "x"
    rd.cards = lambda kept, summ: [{"id": f"area:{i}", "area": "x", "split": None, "name": None, "title": f"Area {i}", "label": "a label", "def": "what it is", "fig": "a figure"} for i in range(4)]
    rd.draw = lambda *a, **k: ([ms[0], ms[1]], "x")
    rd.PG.build = lambda: "<p>the skills page</p>"
    before = set(reads().glob("*.html"))
    sys.argv = ["read.py"]
    rd.main()
    return newest(before)


def ship2(out: Path) -> Path:
    rd = mod("tools.ship2.read_page")
    lines = [{"name": "After the move", **rd.sans(E4E5, LINE)}, {"name": "The better move", **rd.sans(E4E5, ["f1c4", "g8f6"])}]
    data = [{"n": f"B{i}", "move": lines[0]["sans"][0], "flipped": False, "lines": lines, "arrows": [["b8", "c6", "red", 0]], "squares": [["e5", "red"]]} for i in range(1, 4)]
    out.write_text(rd.page(data, [rd.card_html(d["n"], d["move"], "mistake", TEXT, None, [x["name"] for x in lines]) for d in data]))
    return out


PAGES = {
    "tools/design1/read.mjs": (design1, {"yes": ".ans button[data-a=yes]", "no": ".ans button[data-a=no]", "note": ".item textarea"}),
    "tools/open3/review_page.py": (bundle_page("open3"), OPEN),
    "tools/open5/review_page.py": (bundle_page("open5"), OPEN),
    "tools/cost1/read.py": (cost("cost1"), RADIO),
    "tools/cost2/read.py": (cost("cost2"), RADIO),
    "tools/cost4/read.py": (cost("cost4"), RADIO),
    "tools/cost5/read.py": (cost5, RADIO),
    "tools/whynow/read.py": (whynow, RADIO),
    "tools/whynow2/read.py": (whynow2, RADIO),
    "tools/bril4/read.py": (bril4, {"yes": ".verdict button[data-v=brilliant]", "no": ".verdict button[data-v=not]", "note": ".verdict input[type=text]"}),
    "tools/bril5/read.py": (bril5, {"yes": ".verdict button[data-v=yes]", "no": ".verdict button[data-v=no]", "note": ".verdict input[type=text]"}),
    "tools/effects1/read.py": (effects1, {"yes": "button[data-g=v][data-v=ok]", "no": "button[data-g=w][data-v=no]", "note": ".verdict input"}),
    "tools/effects2/read2b.py": (effects2b, {"yes": "input[data-q=t][value=ok]", "no": "input[data-q=w][value=no]", "note": "textarea.note"}),
    "tools/effects2/ticks.py": (ticks, {"yes": "input.tick", "no": "input.nonebox", "note": None}),
    "tools/effects3/read.py": (effects3, {"yes": "input[data-q=t][value=ok]", "no": "input[data-q=w][value=no]", "note": "textarea.note"}),
    "tools/concepts0/read.py": (concepts0, {"yes": "[data-q=t][value=yes]", "no": "[data-q=b][value=no]", "note": "textarea.note"}),
    "tools/why0/read.py": (why0, {"yes": ".verdict button[data-v=ok]", "no": ".verdict button[data-v=wrong]", "note": ".verdict input"}),
    "tools/points0/read.py": (points0, {"yes": "[data-q=t][value=yes]", "no": "[data-q=b][value=no]", "note": "textarea.note"}),
    "tools/xmap/read.py": (xmap, {"yes": "input[data-q=t][value=yes]", "no": "input[data-q=t][value=no]", "note": "textarea.note"}),
    "tools/skills0/read.py": (skills0, {"yes": "[data-q=t][value=yes]", "no": "[data-q=b][value=no]", "note": ".ans textarea.note"}),
    "tools/ship2/read_page.py": (ship2, {"yes": '.verdict button[data-v="show it"]', "no": ".verdict button[data-v=wrong]", "note": ".verdict input[type=text]"}),
}


# files that name a read page and make none
NOT_PAGES = {
    "tools/skills0/page.py": "the skills page itself, no answers on it",
    "tools/open3/apply_review.py": "reads the answers he pastes back",
    "tools/realfix/page/realfix.js": "the website's decimals test page; the render check runs it",
    "tools/read_pages/build.py": "this file",
    "tools/read_pages/check.mjs": "the check",
}
NAMES_A_READ = re.compile(r"Copy my answers|Copy results|<!doctype html", re.I)


def generators() -> list[str]:
    """Every tracked or new file under tools/ that holds an answer page: its own <!doctype html>, or the copy button's words."""
    fs = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "tools"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    out = []
    for f in fs:
        if f.endswith((".py", ".mjs", ".js", ".ts")) and "_check." not in f and f not in NOT_PAGES and (ROOT / f).is_file():
            t = (ROOT / f).read_text(errors="ignore")
            if NAMES_A_READ.search(t) and re.search(r"Copy my answers|Copy results", t):
                out.append(f)
    return out


def one(name: str, out: Path) -> int:
    """In a process of its own, in the copy."""
    sys.path.insert(0, str(repo()))
    (repo() / "review" / "reads").mkdir(parents=True, exist_ok=True)
    if name in PAGES:
        f, ctl = PAGES[name]
        p = f(out)
    else:
        ctl = mod(name[:-3].replace("/", ".")).check_page(out)
        p = out
    if Path(p) != out:
        shutil.copyfile(p, out)
    assert out.stat().st_size > 500, "an empty page"
    out.with_suffix(".json").write_text(json.dumps({"generator": name, "page": out.name, **ctl}))
    return 0


def build(out: Path) -> int:
    out = out.resolve()
    shutil.rmtree(out, ignore_errors=True)
    copy = out / "repo"
    copy.mkdir(parents=True)
    fs = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "tools", "zugzwang"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for f in filter(None, fs):
        if (ROOT / f).is_file():
            (copy / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, copy / f)
    names = sorted(set(PAGES) | set(generators()))
    bad: list[str] = []
    todo = []
    for n in names:
        if not (ROOT / n).is_file():
            bad.append(f"{n}: listed in tools/read_pages/build.py and gone")
        elif n not in PAGES and "def check_page(" not in (ROOT / n).read_text():
            bad.append(f"{n}: a read page with no check: give it check_page(out) or a line in tools/read_pages/build.py's PAGES (its docstring says how)")
        else:
            todo.append(n)

    def run(n: str) -> str | None:
        # a home and a data folder of its own: nothing here can read or write the owner's
        slug = re.sub(r"^tools-|\.\w+$", "", n.replace("/", "-"))
        own = out / "run" / slug
        shutil.copytree(copy, own / "zugzwang")
        env = {**{k: v for k, v in os.environ.items() if not k.endswith("_MAIN")}, "HOME": str(own), "ZUGZWANG_DB": str(own / "none.db"), "ZUGZWANG_DATA_DIR": str(own / "data"),
               "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--one", n, str(out / f"{slug}.html")], cwd=own / "zugzwang", env=env, capture_output=True, text=True, timeout=300)
        return None if r.returncode == 0 else f"{n}: did not build: " + (r.stderr.strip().splitlines() or ["exit " + str(r.returncode)])[-1] + ("\n" + r.stderr if os.environ.get("READS_VERBOSE") else "")

    with ThreadPoolExecutor(4) as ex:
        bad += [b for b in ex.map(run, todo) if b]
    pages = [json.loads(p.read_text()) for p in sorted(out.glob("*.json"))]
    (out / "pages.json").write_text(json.dumps({"pages": pages, "bad": bad}, indent=1))
    for b in bad:
        print("BAD", b)
    print(f"{len(pages)} pages built of {len(names)} generators")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1] == "--one":
        raise SystemExit(one(sys.argv[2], Path(sys.argv[3])))
    raise SystemExit(build(Path(sys.argv[1])))
