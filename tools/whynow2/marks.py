"""WHY-NOW-2 D: the markers (EXPLANATIONS.md "WHY-NOW-2", Y6). No engine.

    python tools/whynow2/marks.py said                          # the sentences after C (stored mate given): .work/whynow2/said.jsonl
    python tools/whynow2/marks.py sample --round 1              # G 60 and C 30, half B, unseen games: review/scratch/whynow2/marks_{G,C}.set.txt
    python tools/whynow2/marks.py dossier --round 1             # review/scratch/whynow2/marks/r1.G.b1.md, r1.G.b2.md, r1.C.b1.md (30 each)
    python tools/whynow2/marks.py third --round 1               # the items where the two markers differ: r1.<set>.third.md
    python tools/whynow2/marks.py tally --round 1               # per set: the majority, the bar 0.90 true, "why it works now"

Each marker answers one line per item: "n<TAB>true|partly|false<TAB>yes|no<TAB>note", saved as
review/scratch/whynow2/marks/r<k>.<set>.m<j>.b<i>.tsv (m3: the third marker, one file over the split items of the set, b1).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import chess  # noqa: E402

from tools.whynow2 import common as C  # noqa: E402

MARKS = C.SCRATCH / "marks"
SAID = C.DATA / "said.jsonl"
N = {"G": 60, "C": 30}
BATCH = 30
OLD = C.MAIN / "review" / "scratch" / "whynow"
VERDICT_WORDS = {"illegal": "his move was not legal before their move (their move made it possible)",
                 "fails": "his move would have been a mistake or a blunder before their move",
                 "less": "his move would have won less (or been worse) before their move"}
def SQ(s) -> str:
    return s if isinstance(s, str) else chess.square_name(s)


def said(d_fixes: bool = False, path: Path = SAID) -> list[dict]:
    """C's sentences (the stored mate given), one per item where their move made his work; written to .work/whynow2/said.jsonl. F's read
    (tools/whynow2/read.py) asks for today's rules: `d_fixes=True`, its own file."""
    from tools.whynow2.corpus import stored_mate_of, stored_rows
    from tools.whynow2.replay import replay
    from zugzwang.core.why_now import rules
    from zugzwang.core.why_now import tactic as TC
    rules.D_FIXES = d_fixes         # the markers marked C's sentences (False); D's own fix (rules.D_FIXES) came after their answers (`tally`)
    items = [json.loads(x) for x in open(C.DATA / "items.jsonl")]
    made = [it for it in items if replay(it) is not None]
    rows = stored_rows(C.COPY, {(it["key"], it["ply"]) for it in made})
    out = []
    for it in made:
        x = {**it, "stored_mate": stored_mate_of(it, rows)}
        r = replay(x)
        if r.get("sentence"):
            out.append({**x, "sentence": r["sentence"], "named": r["named"], "won": r["won"], "change": r["change"],
                        "said_tactic": TC.to_json(r["tactic"]), "marks": r["marks"]})
    with open(path, "w") as f:
        for x in out:
            f.write(json.dumps(x) + "\n")
    return out


def load_said() -> list[dict]:
    return [json.loads(s) for s in open(SAID)]


def set_path(rnd: int, kind: str) -> Path:
    return C.SCRATCH / (f"marks_{kind}.set.txt" if rnd == 1 else f"marks{rnd}_{kind}.set.txt")


def keys_in(p: Path) -> set[str]:
    """The platform game ids a set file draws from ("n <game id> ply <ply> <kind>" lines)."""
    out = set()
    if p.exists():
        for line in p.read_text().splitlines():
            m = re.match(r"^\d+ (\S+) ply \d+ \w\b", line)        # checker D: read.set.txt's lines carry more words after the kind
            if m:
                out.add(m.group(1))
    return out


def checker_games(keys: set[str]) -> set[str]:
    """Every game id (of *keys*) a WHY-NOW-2 checker's answer or the B cases file names, as a whole word (checker D: not only ids of
    seven digits or more)."""
    text = " ".join(p.read_text() for p in list(C.SCRATCH.glob("check-*.md")) + [C.SCRATCH / "cases.md"] if p.exists())
    return {k for k in keys if re.search(r"(?<![\w:])" + re.escape(k) + r"(?![\w])", text)}


def seen_games(upto_round: int, keys: set[str]) -> set[str]:
    """Y6: games no WHY-NOW round (1, 2), his WHY-NOW read or an earlier WHY-NOW-2 draw came from; and none a checker named."""
    out = set()
    for p in (OLD / "marks.set.txt", OLD / "marks2.set.txt", OLD / "read.set.txt"):
        out |= keys_in(p)
    for k in range(1, upto_round):
        for kind in ("G", "C"):
            out |= keys_in(set_path(k, kind))
    rd = C.SCRATCH / "read.set.txt"
    out |= keys_in(rd)
    return out | checker_games(keys)


def sample(rnd: int, items: list[dict], kinds=("G", "C")) -> dict[str, list[dict]]:
    """Y6: said items of half B by item order, one per game, unseen games; a game G draws is not drawn again for C."""
    seen = seen_games(rnd, {x["key"] for x in items})
    games: set[str] = set()
    out = {}
    for kind in ("G", "C"):
        xs = []
        for it in sorted((x for x in items if x["kind"] == kind and x["half"] == 1),
                         key=lambda x: C.item_order(x["key"], x["ply"], x["kind"])):
            if it["key"] in seen or it["key"] in games:
                continue
            games.add(it["key"])
            xs.append(it)
            if len(xs) == N[kind]:
                break
        if kind in kinds:
            out[kind] = xs
    return out


def write_set(rnd: int, kind: str, xs: list[dict]) -> None:
    lines = [f"# WHY-NOW-2 D round {rnd}, set {kind}: the items marked (n, platform game id, ply, kind), Y6's order"]
    lines += [f"{i + 1} {it['key']} ply {it['ply']} {it['kind']}" for i, it in enumerate(xs)]
    set_path(rnd, kind).write_text("\n".join(lines) + "\n")


def read_set(rnd: int, kind: str, items: list[dict]) -> list[dict]:
    by = {(it["key"], it["ply"], it["kind"]): it for it in items}
    out = []
    for line in set_path(rnd, kind).read_text().splitlines():
        m = re.match(r"^(\d+) (\S+) ply (\d+) (\w)$", line)
        if m:
            out.append(by[(m.group(2), int(m.group(3)), m.group(4))])
    return out


def score(s: dict | None) -> str:
    if not s:
        return "?"
    if s.get("mate") is not None:
        return f"mate in {s['mate']}" if s["mate"] > 0 else f"mated in {-s['mate']}"
    return f"{s['cp'] / 100:+.2f}"


def numbered(b: chess.Board, m: chess.Move) -> str:
    n = b.fullmove_number
    return (f"{n}. " if b.turn == chess.WHITE else f"{n}... ") + b.san(m)


def sans(fen: str, ucis: list[str], n: int = 12) -> str:
    b = chess.Board(fen)
    out = []
    for u in ucis[:n]:
        mv = chess.Move.from_uci(u)
        if mv not in b.legal_moves:
            break
        num = f"{b.fullmove_number}. " if b.turn == chess.WHITE else (f"{b.fullmove_number}... " if not out else "")
        out.append(num + b.san(mv))
        b.push(mv)
    return " ".join(out)


def marks_text(it: dict) -> str:
    mk = it.get("marks") or {}
    parts = []
    if mk.get("their"):
        parts.append(f"their move as a grey arrow ({mk['their'][:2]} to {mk['their'][2:4]})")
    parts.append(f"his move as the card's arrow ({it['uci'][:2]} to {it['uci'][2:4]})")
    if mk.get("red"):
        parts.append("red squares (the pieces the tactic wins or forks) on " + ", ".join(SQ(s) for s in mk["red"]))
    if mk.get("yellow") is not None:
        parts.append(f"a yellow square (\"what changed\") on {SQ(mk['yellow'])}")
    return "; ".join(parts)


def block(n: int, it: dict) -> str:
    b0 = chess.Board(it["prev_fen"])
    u = chess.Move.from_uci(it["prev_uci"])
    p_now = chess.Board(it["fen"])
    m = chess.Move.from_uci(it["uci"])
    side = "White" if p_now.turn == chess.WHITE else "Black"
    out = [f"## Item {n}", ""]
    out.append(f"He plays {side}. Kind: " + ("his good move" if it["kind"] == "G" else
                                            f"a chance he missed (their move before it was labelled {it['prev_label']})"))
    out += ["", f"Board before their move (they to move): {b0.fen()}", "", "```", str(b0), "```", "",
            f"Their move: {numbered(b0, u)}", "", f"Board after their move (he to move): {p_now.fen()}", "", "```", str(p_now), "```", ""]
    if it["kind"] == "G":
        out.append(f"His move: {numbered(p_now, m)} (labelled {it['label']})")
    else:
        played = chess.Move.from_uci(it["played"])
        out.append(f"The move he missed: {numbered(p_now, m)} (he played {numbered(p_now, played)}, labelled {it['label']})")
    out.append(f"The engine's stored line from here, that move first: {sans(it['fen'], it['line'])}")
    out += ["", "The test (Stockfish 18 at depth 14, run by the study; scores from his side, in pawns):"]
    nb, nm = it["now"]["best"], it["now"]["m"]
    out.append(f"- now (after their move): the best move {sans(it['fen'], nb['pv'], 1)} scores {score(nb)}; that move scores {score(nm)}.")
    if it["verdict"] == "illegal":
        out.append("- before their move (their move taken back, he to move): " + VERDICT_WORDS["illegal"] + ".")
    else:
        bb, bm = it["before"]["best"], it["before"]["m"]
        fb = it["before"]["fen"]
        out.append(f"- before their move (their move taken back, he to move; board {fb}): the best move {sans(fb, bb['pv'], 1)} scores "
                   f"{score(bb)}; that move scores {score(bm)}; the line after it there: {sans(fb, bm['pv'])}.")
        out.append(f"- the study's reading: {VERDICT_WORDS[it['verdict']]}.")
    if it.get("stored_mate"):
        out.append(f"- the game's stored analysis (deeper): mate in {it['stored_mate']} for him.")
    ch = it.get("change") or {}
    out += ["", f"The change the study names (its kind): {ch.get('kind', '?')}", "",
            f"The sentence: \"{it['sentence']}\"", "", f"The card draws: {marks_text(it)}.", ""]
    return "\n".join(out)


def dossier(rnd: int, kind: str, xs: list[dict], name: str, first: int = 1) -> Path:
    MARKS.mkdir(parents=True, exist_ok=True)
    p = MARKS / name
    p.write_text(f"# WHY-NOW-2 markers, round {rnd}, set {kind}: {name}\n\n" + "\n".join(block(first + i, it) for i, it in enumerate(xs)))
    return p


def read_tsv(p: Path) -> dict[int, tuple[str, str, str]]:
    out = {}
    for line in p.read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 3 and parts[0].strip().isdigit():
            t, w = parts[1].strip().lower(), parts[2].strip().lower()
            if t in ("true", "partly", "false") and w in ("yes", "no"):
                out[int(parts[0])] = (t, w, parts[3].strip() if len(parts) > 3 else "")
    return out


def answers(rnd: int, kind: str, j: int) -> dict[int, tuple[str, str, str]]:
    out = {}
    for p in sorted(MARKS.glob(f"r{rnd}.{kind}.m{j}.b*.tsv")):
        out.update(read_tsv(p))
    return out


def splits(rnd: int, kind: str) -> list[int]:
    a, b = answers(rnd, kind, 1), answers(rnd, kind, 2)
    return sorted(n for n in a if n in b and (a[n][0] != b[n][0] or a[n][1] != b[n][1]))


def majority(vals: list[str]) -> str:
    v, k = Counter(vals).most_common(1)[0]
    return v if k >= 2 else "partly"            # three different answers count as partly (Y6)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def tally(rnd: int, kind: str, xs: list[dict]) -> None:
    a, b, c = answers(rnd, kind, 1), answers(rnd, kind, 2), answers(rnd, kind, 3)
    rows = []
    for n, it in enumerate(xs, 1):
        if n not in a or n not in b:
            print(f"  item {n}: an answer is missing")
            continue
        t, w = [a[n][0], b[n][0]], [a[n][1], b[n][1]]
        if t[0] != t[1] or w[0] != w[1]:
            if n not in c:
                print(f"  item {n}: split, no third answer")
                continue
            t.append(c[n][0])
            w.append(c[n][1])
        rows.append((n, it, majority(t) if len(t) == 3 else t[0], majority(w) if len(w) == 3 else w[0], len(t) == 3))
    k = len(rows)
    if not k:
        print(f"WHY-NOW-2 D, round {rnd}, set {kind}: no answers")
        return
    nt = sum(1 for r in rows if r[2] == "true")
    np_ = sum(1 for r in rows if r[2] == "partly")
    nf = sum(1 for r in rows if r[2] == "false")
    ny = sum(1 for r in rows if r[3] == "yes")
    lo, hi = wilson(nt, k)
    wl, wh = wilson(ny, k)
    print(f"WHY-NOW-2 D, round {rnd}, set {kind}: {k} items marked of {len(xs)}, {sum(1 for r in rows if r[4])} with a third marker")
    print(f"  true {nt}/{k} = {nt / k:.3f} [{lo:.3f}, {hi:.3f}]  partly {np_}  false {nf}  "
          f"{'MEETS' if k == len(xs) and nt / k >= 0.90 else 'BELOW'} the bar (0.90 true)")
    print(f"  why it works now: yes {ny}/{k} = {ny / k:.3f} [{wl:.3f}, {wh:.3f}]")
    for label, f in (("by change", lambda it: (it.get("change") or {}).get("kind", "?")), ("by verdict", lambda it: it["verdict"]),
                     ("by what is named", lambda it: it.get("named") or "?")):
        print(f"  {label}:")
        groups = Counter(f(r[1]) for r in rows)
        for g in sorted(groups):
            rs = [r for r in rows if f(r[1]) == g]
            print(f"    {g:16} n {len(rs):3}  true {sum(1 for r in rs if r[2] == 'true'):3}  why-now yes "
                  f"{sum(1 for r in rs if r[3] == 'yes'):3}")
    from tools.whynow2.replay import replay
    from zugzwang.core.why_now import rules
    rules.D_FIXES = True
    gone = [r for r in rows if "sentence" not in (replay(r[1]) or {})]
    kept = [r for r in rows if r not in gone]
    kt = sum(1 for r in kept if r[2] == "true")
    print(f"  after D's fix (rules.D_FIXES: a plain gain with something given back, or a promotion on the line, not said): "
          f"{len(gone)} marked items silent ({', '.join(f'{r[0]} {r[2]}' for r in gone) or 'none'}); "
          f"of the {len(kept)} still said, true {kt}/{len(kept)} = {kt / len(kept):.3f} [{wilson(kt, len(kept))[0]:.3f}, "
          f"{wilson(kt, len(kept))[1]:.3f}]")
    both = [n for n in a if n in b]
    print(f"  agreement of the two markers: true/partly/false {sum(1 for n in both if a[n][0] == b[n][0])}/{len(both)}, why-now "
          f"{sum(1 for n in both if a[n][1] == b[n][1])}/{len(both)}")
    print("  items not true, or not why it works now (n, game id, ply, kind, verdict, the notes):")
    for n, it, t, w, _ in rows:
        if t != "true" or w != "yes":
            notes = " | ".join(x[n][2] for x in (a, b, c) if n in x and x[n][2])
            print(f"    {n} {it['key']} ply {it['ply']} {it['kind']} {t} / why-now {w}: {it['sentence']}  NOTES: {notes}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("said", "sample", "dossier", "third", "tally"))
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--sets", default="G,C", help="the sets (G, C) a command acts on")
    a = ap.parse_args()
    kinds = tuple(a.sets.split(","))
    if a.cmd == "said":
        xs = said()
        print(f"said: {len(xs)} sentences, " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(x['kind'] for x in xs).items()))
              + f", half B {sum(1 for x in xs if x['half'] == 1)}")
        return 0
    items = load_said()
    if a.cmd == "sample":
        got = sample(a.round, items, kinds)
        for kind, xs in got.items():
            write_set(a.round, kind, xs)
            print(f"round {a.round}, set {kind}: {len(xs)} items from {len({x['key'] for x in xs})} games")
        return 0
    for kind in kinds:
        xs = read_set(a.round, kind, items)
        if a.cmd == "dossier":
            for i in range(0, len(xs), BATCH):
                print(dossier(a.round, kind, xs[i:i + BATCH], f"r{a.round}.{kind}.b{i // BATCH + 1}.md", first=i + 1))
        elif a.cmd == "third":
            sp = splits(a.round, kind)
            MARKS.mkdir(parents=True, exist_ok=True)
            p = MARKS / f"r{a.round}.{kind}.third.md"
            p.write_text(f"# WHY-NOW-2 markers, round {a.round}, set {kind}: the third marker's items\n\n"
                         + "\n".join(block(n, xs[n - 1]) for n in sp))
            print(p, len(sp), "items:", sp)
        else:
            tally(a.round, kind, xs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
