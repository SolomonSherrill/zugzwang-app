"""SKILLS-0 D (COACH.md "SKILLS-0", S8): the markers' items, their packets, and the tally.

    python tools/skills0/marks.py build       # review/scratch/skills0/d_items.set.txt; .work/skills0/marks/batch-*.md (the packets)
    python tools/skills0/marks.py tally       # review/scratch/skills0/d_tally.out from .work/skills0/marks/answers/*.json

Items: each area (S3) and each candidate subgroup with enough moves (S5 b; b_summary.json). Per item 20 costly moves of half B, one per
game, in sha1("skills0-marks:" + platform key + ":" + ply) order. A batch holds at most 6 items. No engine.
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.skills0 import areas as AR  # noqa: E402
from tools.skills0 import common as C  # noqa: E402
from tools.skills0 import labels as LB  # noqa: E402

N_ITEM = 20
BATCH = 6
BAR = 0.85
MARKS = C.DATA / "marks"
FENCE = "\x60\x60\x60"

#: S8: each label in a player's words with its definition, as the code decides it (labels.py, areas.py)
AREA_DEF = {
    "time": ("a time mistake", "his clock was low when he moved (at most 10 seconds, or a tenth of the game's starting time, "
             "whichever is more) and the move was costly: the clock is what went wrong."),
    "defending": ("a defending mistake", "his move let the opponent win material or mate by force (he allowed their threat, or "
                  "did not answer one), or left one of his own pieces where it could be taken for profit."),
    "tactics": ("a tactics mistake", "he had a winning shot: a forcing line (checks, captures, threats) that won material or mated, "
                "and he did not play it."),
    "openings": ("an opening mistake", "a costly move in the opening (a book move, or a move out of the book while the game was "
                 "still in its opening phase), and no tactic, threat or loose piece was involved (and the clock was not low)."),
    "endgames": ("an endgame mistake", "a costly move in the endgame, and no tactic, threat or loose piece was involved (and the "
                 "clock was not low)."),
    "converting": ("a mistake converting a won position", "he was winning (his winning chances 70 % or more before the move) and "
                   "the move gave a good part of it away, with no tactic, threat or loose piece involved, in the middlegame."),
    "worse": ("a mistake defending a worse position", "he was worse (his winning chances under 30 % before the move) and the move "
              "made it worse, with no tactic, threat or loose piece involved, in the middlegame."),
    "attacking": ("an attacking mistake", "the better move went at the opponent's king (a check, or bringing a second or further "
                  "piece to attack the squares around their king) and his move did not: he let the pressure on their king go."),
    "positional": ("a positional mistake", "a quiet costly move in a level middlegame: no forcing line for either side and no "
                   "loose piece; the better move was a better plan, placement or pawn move."),
}


def sub_def(area: str, split: str, name: str) -> tuple[str, str]:
    """S8: the subgroup's label and definition."""
    if area == "defending" and split == "part":
        if name == "their threats":
            return ("a defending mistake against their threat", "his move allowed (or did not answer) the opponent's forcing win: "
                    "after it, the opponent had a forcing line (checks, captures, threats) winning material or mating.")
        return ("a piece of his left loose", "after his move the opponent could simply take one of his pieces or pawns for profit "
                "(not as part of a longer forcing combination).")
    if area == "defending" and split == "threat theme":
        t = name.replace(" against you", "")
        what = {"hanging pieces": "the opponent could take a piece of his that was left hanging (undefended or worth more than its attacker)",
                "mates in one": "the opponent had a mate in one", "mates in two": "the opponent had a mate in two",
                "other mates": "the opponent had a forced mate (longer than two, or a back-rank or smothered mate)",
                "forks": "the opponent had a fork (one piece attacking two or more of his)",
                "discovered attacks": "the opponent had a discovered attack (or a double check)",
                "pins": "the opponent had a pin", "skewers": "the opponent had a skewer",
                "trapped pieces": "a piece of his was trapped"}.get(t, t)
        return (f"a defending mistake: {name}", f"his move allowed the opponent's forcing win, and the threat was this kind: {what}.")
    if area == "defending" and split == "piece":
        return (f"a piece left loose: {name}", f"after his move the opponent could take {name} of his for profit.")
    if area == "defending" and split == "how":
        what = {"moved it into a take": "the piece taken is the very piece he just moved (he moved it to a square where it could be taken)",
                "took away its guard": "his moved piece had been defending the square of the piece taken, and after the move it no longer did",
                "left it where it was": "the piece taken was already attacked and loose (or attacked by something cheaper) before his move, "
                                        "and his move did nothing about it",
                "opened a line to it": "none of the above: his move uncovered a line (a file, rank or diagonal) or otherwise exposed the piece"}[name]
        return (f"a piece left loose: {name}", f"after his move the opponent could take a piece or pawn of his for profit, and {what}.")
    if area == "tactics":
        what = {"loose pieces": "the shot won a loose piece (an undefended piece, or one worth more than its attacker)",
                "forks": "the shot was a fork", "mates in one": "the shot was a mate in one", "mates in two": "the shot was a mate in two",
                "other mates": "the shot was a forced mate", "discovered attacks": "the shot was a discovered attack",
                "pins": "the shot was a pin", "skewers": "the shot was a skewer", "trapped pieces": "the shot trapped a piece"}.get(name, name)
        return (f"a missed tactic: {name}", f"he had a winning shot and did not play it, and {what}.")
    if area == "openings" and split == "family":
        return (f"an opening mistake in the {name}", f"a costly move in the opening phase of a game whose opening is the {name}.")
    if area == "openings" and split == "since":
        what = {"in the book": "the move is a book move (the opening book's own move)",
                "1-4 moves after the book": "it came 1 to 4 of his moves after the game left the book",
                "5-8 moves after the book": "it came 5 to 8 of his moves after the game left the book",
                "9 or more after the book": "it came 9 or more of his moves after the game left the book (still the opening phase)"}[name]
        return (f"an opening mistake, {name}", f"a costly move in the opening, and {what}.")
    if area == "endgames":
        what = {"pawns only": "only kings and pawns", "rooks": "rooks (and pawns) only", "minor pieces": "knights and bishops only",
                "queens": "queens (and pawns) only", "rooks and minor pieces": "rooks and minor pieces"}.get(name, name)
        return (f"an endgame mistake: {name}", f"a costly move in an endgame whose pieces (kings and pawns aside) are {what}.")
    if area == "converting":
        what = {"a piece or more up": "he was 3 or more points of material up", "a pawn or two up": "he was 1 or 2 pawns up",
                "winning without extra material": "he was winning without extra material (level or less)"}[name]
        return (f"a mistake converting a won position, {name}", f"he was winning and gave a good part of it away, and {what}.")
    if area == "attacking":
        what = {"a check you didn't give": "the better move was a check",
                "a piece brought to their king": "the better move brought another piece to attack the squares around their king"}[name]
        return (f"an attacking mistake: {name}", f"he let the pressure on their king go, and {what}.")
    if area == "positional":
        what = {"mobility and scope": "the better move left his pieces more mobile and active (more squares, open diagonals and files)",
                "king safety": "the better move kept his king safer (pawn shield, fewer attackers near it, fewer open lines to it)",
                "threats and loose pieces": "the better move left fewer of his pieces loose or attacked (and more of theirs)",
                "pawn structure": "the better move kept a better pawn structure (fewer isolated, doubled or backward pawns, fewer islands)",
                "space and centre": "the better move gained or kept space and the centre",
                "piece placement": "the better move placed his pieces better", "outposts and weak squares": "the better move used "
                "outposts and the opponent's weak squares"}.get(name, name)
        return (f"a positional mistake: {name}", f"a quiet costly move in a level middlegame, and {what}.")
    return (name, name)


def items(summary: dict) -> list[dict]:
    out = []
    for a in LB.AREAS:
        if a in summary["areas"]:
            lab, d = AREA_DEF[a]
            out.append({"id": f"area:{a}", "area": a, "split": None, "name": LB.AREA_NAMES[a], "label": lab, "def": d})
    for k, s in summary["subgroups"].items():
        if s["enough"]:
            lab, d = sub_def(s["area"], s["split"], s["name"])
            out.append({"id": f"sub:{k}", "area": s["area"], "split": s["split"], "name": s["name"], "label": lab, "def": d})
    return out


def san_line(fen: str, ucis: list[str], n: int = 6) -> str:
    import chess
    b = chess.Board(fen)
    out = []
    for u in ucis[:n]:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        num = f"{b.fullmove_number}." if b.turn == chess.WHITE else (f"{b.fullmove_number}..." if not out else "")
        out.append(f"{num}{b.san(m)}" if num else b.san(m))
        b.push(m)
    return " ".join(out)


def diagram(fen: str) -> str:
    import chess
    b = chess.Board(fen)
    rows = []
    for r in range(7, -1, -1):
        rows.append(f"{r + 1} " + " ".join((b.piece_at(chess.square(f, r)).symbol() if b.piece_at(chess.square(f, r)) else ".")
                                          for f in range(8)))
    rows.append("  a b c d e f g h")
    return "\n".join(rows)


#: D, round 2 (D's checker round 1, items 2 and 5): items re-marked by two fresh markers. Their cards are "blind": no line states
#: the fact the label is decided on (material, phase, opening name, book); an opening family item gets the game's moves instead
#: (the marker reads the opening off them). Their definitions follow S3's rule as the code applies it (REDEF).
REMARK = ("area:time", "area:attacking", "area:positional",
          *(f"sub:openings|family|{f}" for f in ("Ruy Lopez", "Sicilian Defense", "Modern Defense", "Scandinavian Defense",
                                                  "King's Pawn Game", "Italian Game", "Queen's Pawn Game", "Englund Gambit")),
          *(f"sub:endgames|material|{m}" for m in ("rooks and minor pieces", "rooks", "minor pieces")),
          *(f"sub:converting|lead|{x}" for x in ("winning without extra material", "a pawn or two up", "a piece or more up")))
_QUIET = ("no forcing line for either side (no threat he allowed, no shot he missed), no piece of his left loose, and his clock "
          "not low")
REDEF = {
    "area:time": "his clock was low when he moved (at most 10 seconds, or a tenth of the game's starting time, whichever is more) and "
                 "the move was costly.",
    "area:attacking": f"a costly move in a level middlegame (his winning chances 30 to 70 %) with {_QUIET}, where the better move went "
                      "at the opponent's king (a check, or bringing a second or further piece to attack the squares around their king) "
                      "and his move did not.",
    "area:positional": f"a costly move in a level middlegame (his winning chances 30 to 70 %) with {_QUIET}, and the better move not "
                       "aimed at the opponent's king.",
}


def redef(item: dict) -> str:
    if item["id"] in REDEF:
        return REDEF[item["id"]]
    if item["split"] == "family":
        return (f"a costly move in the opening (a book move, or a move out of the book while the game was still in its opening phase), "
                f"with {_QUIET}, in a game whose opening is the {item['name']}.")
    return item["def"]


def game_moves(mv: dict) -> str:
    """The game's moves (SAN) from the start up to the position before his move."""
    import io
    import sqlite3

    import chess
    import chess.pgn
    if not hasattr(game_moves, "gids"):
        game_moves.gids = {g["key"]: g["gid"] for g in AR.load()[0]}
    gid = game_moves.gids[mv["key"]]
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro", uri=True)
    pgn = con.execute("SELECT pgn FROM games WHERE id = ?", (gid,)).fetchone()[0]
    con.close()
    g = chess.pgn.read_game(io.StringIO(pgn))
    b = g.board()
    target = " ".join(mv["fen"].split()[:4])
    sans = []
    for m in g.mainline_moves():
        if " ".join(b.fen().split()[:4]) == target:
            break
        sans.append((f"{b.fullmove_number}. " if b.turn == chess.WHITE else "") + b.san(m))
        b.push(m)
    return " ".join(sans)


def card(mv: dict, item: dict, idx: str) -> str:
    import chess
    if item["id"] in REMARK:
        return blind_card(mv, item, idx)
    b = chess.Board(mv["fen"])
    side = "White" if b.turn == chess.WHITE else "Black"
    after = b.copy()
    after.push_uci(mv["played"])
    played = san_line(mv["fen"], [mv["played"]], 1)
    reply = san_line(after.fen(), mv.get("reply") or [], 6)
    best = san_line(mv["fen"], mv.get("pv") or ([mv["best"]] if mv.get("best") else []), 6)
    lines = [f"### {idx}", f"He plays {side} (uppercase = White, lowercase = Black). Position before his move (FEN {mv['fen']}):", FENCE,
             diagram(mv["fen"]), FENCE,
             f"His move: {played}. The opponent's best reply line after it: {reply or '(none stored)'}.",
             f"The better line (the engine's best): {best or '(none stored)'}.",
             f"His winning chances before the move (with the best move): {100 * mv['wp']:.0f} %; the move cost {100 * mv['L']:.0f} % "
             f"of a game. Material before the move, his minus theirs: {mv['lead']:+d}. Phase: {mv['phase']}."]
    if item["area"] == "time":
        lines.append(f"His clock before the move: {mv['clock_before']:.1f} s (the game's starting time {mv['base']} s).")
    if item["area"] == "openings":
        lines.append(f"Opening: {mv['family'] or 'unknown'}; " + ("a book move." if mv["book"] else
                                                                 f"his move number {mv['since']} since the game left the book."))
    return "\n".join(lines)


def blind_card(mv: dict, item: dict, idx: str) -> str:
    import chess
    b = chess.Board(mv["fen"])
    side = "White" if b.turn == chess.WHITE else "Black"
    after = b.copy()
    after.push_uci(mv["played"])
    played = san_line(mv["fen"], [mv["played"]], 1)
    reply = san_line(after.fen(), mv.get("reply") or [], 6)
    best = san_line(mv["fen"], mv.get("pv") or ([mv["best"]] if mv.get("best") else []), 6)
    lines = [f"### {idx}", f"He plays {side} (uppercase = White, lowercase = Black). Position before his move (FEN {mv['fen']}):", FENCE,
             diagram(mv["fen"]), FENCE]
    if item["split"] == "family":
        lines.append(f"The game's moves up to here: {game_moves(mv)}")
    lines += [f"His move: {played}. The opponent's best reply line after it: {reply or '(none stored)'}.",
              f"The better line (the engine's best): {best or '(none stored)'}.",
              f"His winning chances before the move (with the best move): {100 * mv['wp']:.0f} %; the move cost {100 * mv['L']:.0f} % "
              f"of a game."]
    if item["area"] == "time":
        lines.append(f"His clock before the move: {mv['clock_before']:.1f} s (the game's starting time {mv['base']} s).")
    return "\n".join(lines)


def remark() -> int:
    """D round 2: the REMARK items' definitions updated in batch-*.json (REDEF), and their moves in blind packets remark-*.md
    (at most BATCH items each) for two fresh markers; their answers go in answers/r2-<packet>-m<k>.json and replace the earlier ones."""
    games, by = AR.load()
    game_moves.gids = {g["key"]: g["gid"] for g in games}
    mv_of = {(mv["key"], mv["ply"]): mv for mvs in by.values() for mv in mvs}
    its = []
    for bp in sorted(MARKS.glob("batch-*.json")):
        batch = json.loads(bp.read_text())
        for it in batch:
            if it["id"] in REMARK:
                it["def_round1"] = it.get("def_round1", it["def"])
                it["def"] = redef({**it, "def": it["def_round1"]})
                its.append(it)
        bp.write_text(json.dumps(batch, indent=1))
    for p in MARKS.glob("remark-*.md"):
        p.unlink()
    for k in range(0, len(its), BATCH):
        parts = []
        for it in its[k:k + BATCH]:
            parts.append(f"## Item {it['id']}\n\n**The label:** {it['label']}. **Its definition:** {it['def']}\n\n"
                         f"For each move below answer: is this {it['label']}? (yes / partly / no)\n")
            for j, (key, ply) in enumerate(it["moves"], 1):
                parts.append(card(mv_of[(key, ply)], it, f"{it['id']} #{j}"))
        (MARKS / f"remark-{k // BATCH + 1:02d}.md").write_text("\n\n".join(parts) + "\n")
    print(f"{len(its)} items re-marked in {(len(its) + BATCH - 1) // BATCH} packets; moves {sum(len(i['moves']) for i in its)}")
    return 0


def sample(item, by_key, games_half, top_fams) -> list[dict]:
    cands = []
    for key, mvs in by_key.items():
        if games_half.get(key) != 1:
            continue
        for mv in mvs:
            if "area" not in mv or mv["area"] != item["area"]:
                continue
            if item["split"] and AR.subgroup(mv, item["split"], top_fams) != item["name"]:
                continue
            cands.append(mv)
    cands.sort(key=lambda mv: C.order("marks", mv["key"], mv["ply"]))
    out, seen = [], set()
    for mv in cands:
        if mv["key"] in seen:
            continue
        seen.add(mv["key"])
        out.append(mv)
        if len(out) == N_ITEM:
            break
    return out


def build() -> int:
    summary = json.loads((C.DATA / "b_summary.json").read_text())
    games, by = AR.load()
    halves = {g["key"]: g["half"] for g in games}
    fam_count = Counter(mv["family"] for g in games for mv in by[g["key"]] if mv.get("area") == "openings")
    top_fams = {f for f, _ in fam_count.most_common(AR.TOP_FAMILIES) if f}
    its = items(summary)
    MARKS.mkdir(parents=True, exist_ok=True)
    rows = ["# SKILLS-0 D: the markers' items and their moves (S8): item id, n, then per move: platform key:ply:L"]
    batches = [its[i:i + BATCH] for i in range(0, len(its), BATCH)]
    for bi, batch in enumerate(batches, 1):
        parts = []
        for item in batch:
            mvs = sample(item, by, halves, top_fams)
            item["moves"] = [[mv["key"], mv["ply"]] for mv in mvs]
            rows.append(f"{item['id']}\t{len(mvs)}\t" + " ".join(f"{mv['key']}:{mv['ply']}:{mv['L']:.4f}" for mv in mvs))
            parts.append(f"## Item {item['id']}\n\n**The label:** {item['label']}. **Its definition:** {item['def']}\n\n"
                         f"For each move below answer: is this {item['label']}? (yes / partly / no)\n")
            for j, mv in enumerate(mvs, 1):
                parts.append(card(mv, item, f"{item['id']} #{j}"))
        (MARKS / f"batch-{bi:02d}.md").write_text("\n\n".join(parts) + "\n")
        (MARKS / f"batch-{bi:02d}.json").write_text(json.dumps(batch, indent=1))
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "d_items.set.txt").write_text("\n".join(rows) + "\n")
    print(f"{len(its)} items in {len(batches)} batches; moves {sum(len(i['moves']) for b in batches for i in b)}")
    return 0


def verdict(answers: list[str]) -> str:
    """S8: the two agree, else the third decides by majority; three different: partly; two that differ and no third: split."""
    a = [x for x in answers if x]
    if len(a) >= 2 and a[0] == a[1]:
        return a[0]
    if len(a) < 3:
        return "split"
    c = Counter(a[:3]).most_common()
    return c[0][0] if c[0][1] >= 2 else "partly"


def load_answers() -> dict:
    """answers/<batch>-m<k>.json: [{"item", "n", "answer"}]; markers m1 and m2 first, m3 (the third) last."""
    ans = defaultdict(lambda: defaultdict(list))
    files = sorted((MARKS / "answers").glob("*.json"), key=lambda p: (p.stem.endswith("m3"), p.stem))
    for p in files:
        for r in json.loads(p.read_text()):
            if (r["item"] in REMARK) != p.stem.startswith("r2"):     # round 2's items: only round 2's answers
                continue
            ans[r["item"]][int(r["n"])].append(r["answer"].strip().lower())
    return ans


def splits() -> list[tuple[str, int]]:
    ans = load_answers()
    out = []
    for bp in sorted(MARKS.glob("batch-*.json")):
        for item in json.loads(bp.read_text()):
            for j in range(1, len(item["moves"]) + 1):
                if verdict(ans.get(item["id"], {}).get(j, [])) == "split":
                    out.append((item["id"], j))
    return out


def third() -> int:
    """S8: the moves the two markers split on, for a third marker: packets third-*.md of at most THIRD moves each."""
    games, by = AR.load()
    halves = {g["key"]: g["half"] for g in games}
    fam_count = Counter(mv["family"] for g in games for mv in by[g["key"]] if mv.get("area") == "openings")
    top_fams = {f for f, _ in fam_count.most_common(AR.TOP_FAMILIES) if f}
    want = defaultdict(set)
    for item_id, j in splits():
        want[item_id].add(j)
    parts, n_moves, k = [], 0, 1
    items_by_id = {it["id"]: it for bp in sorted(MARKS.glob("batch-*.json")) for it in json.loads(bp.read_text())}

    def flush():
        nonlocal parts, n_moves, k
        if parts:
            (MARKS / f"third-{k:02d}.md").write_text("\n\n".join(parts) + "\n")
            k += 1
        parts, n_moves = [], 0
    for item_id, js in want.items():
        item = items_by_id[item_id]
        mvs = sample(item, by, halves, top_fams)
        head = (f"## Item {item['id']}\n\n**The label:** {item['label']}. **Its definition:** {item['def']}\n\n"
                f"For each move below answer: is this {item['label']}? (yes / partly / no)\n")
        sel = sorted(js)
        if n_moves + len(sel) > THIRD:
            flush()
        parts.append(head)
        for j in sel:
            parts.append(card(mvs[j - 1], item, f"{item['id']} #{j}"))
        n_moves += len(sel)
    flush()
    print(f"{sum(len(v) for v in want.values())} split moves in {k - 1} packets")
    return 0


THIRD = 45
V1 = C.DATA / "marks_v1"          # round 1 (before B's checker regrouped the themes): batches and answers


def carry() -> int:
    """After B's checker round 1 (the themes regrouped by coach.primary): rebuild the items and samples; a move still in its item's
    sample keeps the answers it had (the same label and definition); the rest go to fresh packets (fresh-*.md) for two new markers."""
    old = defaultdict(list)                       # (item id, key, ply) -> answers in marker order
    old_items = {it["id"]: it for bp in sorted(V1.glob("batch-*.json")) for it in json.loads(bp.read_text())}
    files = sorted((V1 / "answers").glob("*.json"), key=lambda p: (p.stem.endswith("m3"), p.stem))
    for p in files:
        for r in json.loads(p.read_text()):
            it = old_items[r["item"]]
            k, ply = it["moves"][int(r["n"]) - 1]
            old[(r["item"], k, ply)].append(r["answer"].strip().lower())
    for p in list(MARKS.glob("batch-*")) + list(MARKS.glob("third-*")) + list((MARKS / "answers").glob("*.json")):
        p.unlink()
    build()
    games, by = AR.load()
    mv_of = {(mv["key"], mv["ply"]): mv for mvs in by.values() for mv in mvs}
    carried = {1: [], 2: [], 3: []}
    fresh, n_carried, n_fresh = defaultdict(list), 0, 0
    for bp in sorted(MARKS.glob("batch-*.json")):
        for it in json.loads(bp.read_text()):
            same_def = it["id"] in old_items and old_items[it["id"]]["def"] == it["def"]
            for j, (k, ply) in enumerate(it["moves"], 1):
                got = old.get((it["id"], k, ply)) if same_def else None
                if got:
                    n_carried += 1
                    for m, a in enumerate(got[:3], 1):
                        carried[m].append({"item": it["id"], "n": j, "answer": a, "why": "carried from round 1"})
                else:
                    n_fresh += 1
                    fresh[it["id"]].append((j, it, mv_of[(k, ply)]))
    (MARKS / "answers").mkdir(parents=True, exist_ok=True)
    for m, rows in carried.items():
        (MARKS / "answers" / f"carried-m{m}.json").write_text(json.dumps(rows, indent=1))
    parts, n, k = [], 0, 1
    for item_id, lst in fresh.items():
        it = lst[0][1]
        head = (f"## Item {it['id']}\n\n**The label:** {it['label']}. **Its definition:** {it['def']}\n\n"
                f"For each move below answer: is this {it['label']}? (yes / partly / no)\n")
        if n + len(lst) > 60 and parts:
            (MARKS / f"fresh-{k:02d}.md").write_text("\n\n".join(parts) + "\n")
            parts, n, k = [], 0, k + 1
        parts.append(head)
        for j, _it, mv in lst:
            parts.append(card(mv, it, f"{it['id']} #{j}"))
        n += len(lst)
    if parts:
        (MARKS / f"fresh-{k:02d}.md").write_text("\n\n".join(parts) + "\n")
    print(f"carried {n_carried} moves' answers; {n_fresh} moves to mark afresh in {k if parts else 0} packets: "
          + ", ".join(f"{i} {len(v)}" for i, v in fresh.items()))
    return 0


def tally() -> int:
    ans = load_answers()
    out = [f"SKILLS-0 D: the markers' tally (S8): per item, the moves' verdicts (two markers; a third where they split), the rate of "
           f"yes verdicts, the bar {BAR}.", ""]
    res = {}
    for bp in sorted(MARKS.glob("batch-*.json")):
        for item in json.loads(bp.read_text()):
            per = ans.get(item["id"], {})
            vs, agree, n2 = [], 0, 0
            for j in range(1, len(item["moves"]) + 1):
                got = per.get(j, [])
                vs.append(verdict(got))
                if len(got) >= 2:
                    n2 += 1
                    agree += got[0] == got[1]
            n = len(item["moves"])
            yes = vs.count("yes")
            rate = yes / N_ITEM            # S8: yes verdicts of 20 (an item short of 20 moves counts the missing ones as not yes)
            passed = rate >= BAR and "split" not in vs
            res[item["id"]] = {"rate": rate, "yes": yes, "n": n, "pass": passed, "verdicts": vs,
                               "partly": vs.count("partly"), "no": vs.count("no"), "split": vs.count("split"),
                               "agree": agree, "pairs": n2}
            out.append(f"{item['id']:62s} yes {yes:2d} of {n:2d} moves, {rate:.2f} of 20  partly {vs.count('partly'):2d}  no {vs.count('no'):2d}"
                       f"  open {vs.count('split'):2d}  (two markers agreed on {agree} of {n2})  {'PASS' if passed else 'below the bar'}")
    (C.SCRATCH / "d_tally.out").write_text("\n".join(out) + "\n")
    (C.DATA / "d_tally.json").write_text(json.dumps(res, indent=1))
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit({"build": build, "tally": tally, "third": third, "carry": carry, "remark": remark}[sys.argv[1]]())
