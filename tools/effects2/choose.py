"""EFFECTS-2B D: the selectors, scored on his held-back ticks (EVAL.md "EFFECTS-2, part two", "D"). No engine.

    .work/eval0/venv/bin/python tools/effects2/choose.py run [labels]   # tune on half A, score on his 105 held-back moves -> choose.out
                                                                         # labels: "bulk" (C2's) or "teaching" (his 25 teaching moves)

Each selector turns a move's effects (B's, effects2b.pkl) into its line: which to include (at most three), the main one first.
1. The hand order (B's: M, N4, N3, N1, N5 and "saves", N6, N2, P, K, T, L, S, A; within a rank the larger size; costs last, at most one):
   the first effect unless its rank is worse than R0 (then nothing), the next ones while their rank is at most R1.
2. A small model (logistic regression or histogram gradient-boosted trees, depth 3) on the effect's kind, size, capture, check, the
   engine's score change (the stored label's ordinal and the stored line's material), phase and moved piece: included when p >= t.
3. EVAL-0's contribution order: every effect's evaluator contribution in pawns; included when at least s, the largest first.
Thresholds are chosen on half A's labels (C2's, else his teaching ticks); nothing is tuned on his held-back ticks. Scored on the page's
effects as he saw them, B's changes applied (an effect B silences or merges counts as not included; B1's merged "saves" stands for the
page's "saves a hanging ..." one); M is not on the page and is not scored.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import numpy as np  # noqa: E402

from tools.effects1 import fixes as X  # noqa: E402
from tools.effects2 import board as G  # noqa: E402
from tools.effects2 import common as E  # noqa: E402
from tools.effects2 import effects as EF  # noqa: E402
from tools.effects2 import labels as L  # noqa: E402
from tools.eval0 import concepts as K  # noqa: E402
from zugzwang.core.move_effects.effects import hand as core_hand  # noqa: E402

LABEL_ORD = {"best": 0, "excellent": 1, "great": 1, "brilliant": 1, "book": 1, "good": 2, "inaccuracy": 3, "mistake": 4,
             "blunder": 5, "miss": 4}
TAGS = ("M", "N1", "N2", "N3", "N4", "N5", "N6", "P", "K", "T", "L", "S", "A")
PHASES = ("opening", "middlegame", "endgame")
PIECES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
MOBN = {chess.KNIGHT: "knight_mob", chess.BISHOP: "bishop_mob", chess.ROOK: "rook_mob", chess.QUEEN: "queen_mob"}
THREAT = ("hanging", "loose", "attacked_by_lesser")
MAP = {   # a new effect's evaluator contribution: (baseline, [(concept, own or None, up or None)])
    "N4": ("P", [(c, False, False) for c in ("pawns", "knights", "bishops", "rooks", "queens")]),
    "N1": ("P0", [(c, False, True) for c in THREAT]),
    "N3": ("P0", [("king_attackers", False, True), ("zone_attacked", False, True)]),
    "M": ("P0", [("king_attackers", False, True), ("zone_attacked", False, True)]),
    "N5": ("P0", [(c, True, False) for c in THREAT]),
    "N2": ("P0", [("developed", True, True)]),
    "N6": ("P0", [("queen_mob", None, None), ("rook_mob", None, None)]),   # narrowed to the moved piece's kind in contrib
}
MAX = 3


# ---------------------------------------------------------------- data

class Data:
    def __init__(self):
        t0 = time.time()
        self.ef = X.Effects()
        self.d2b = EF.load2b()
        self.d1 = EF.load()
        self.pos2b = {tuple(k): n for n, k in enumerate(self.d2b["keys"])}
        self.pos1 = {tuple(k): n for n, k in enumerate(self.d1["keys"])}
        print(f"loaded in {time.time() - t0:.0f}s")

    def move(self, key):
        i = self.ef.index[tuple(key)]
        return i, self.ef.items[i], self.d2b["effects"][self.pos2b[tuple(key)]]

    def contrib(self, i: int, tag: str, moved_pt) -> float:
        base, spec = MAP[tag]
        D = self.ef.d[base]
        mw = self.ef.sign[i] > 0
        tot = 0.0
        extra = [(MOBN[moved_pt], True, True)] if tag == "N2" and moved_pt in MOBN else []
        if tag == "N6":                       # the like piece's mobility, both sides (D's checker, round 1: not every heavy piece's)
            spec = [(MOBN[moved_pt], None, None)] if moved_pt in MOBN else spec
        for n in self.ef._by[base].get(i, []):
            j = int(D["j"][n])
            c = K.NAMES[j // 2]
            own = (j % 2 == 0) == mw
            up = bool(D["raw"][n] > 0)
            for cc, o, u in spec + extra:
                if cc == c and (o is None or o == own) and (u is None or u == up):
                    tot += abs(float(D["ds"][n]))
        return tot

    def effect_rows(self, key) -> tuple[list[dict], dict]:
        """B's effects of a move with their size and features; and the move's facts."""
        i, it, effs = self.move(key)
        b = chess.Board(it["fen"])
        y = chess.Move.from_uci(it["uci"])
        a = b.copy(stack=False)
        a.push(y)
        moved = b.piece_type_at(y.from_square)
        e_end = X.end_board(a, it["stored_after"])
        mv = {"capture": b.is_capture(y), "check": a.is_check(), "label": LABEL_ORD.get(it.get("label"), 2),
              "line_mat": G.material(e_end, b.turn) - G.material(b, b.turn), "phase": self.d2b["phase"][self.pos2b[tuple(key)]],
              "piece": moved, "game": key[0]}
        rows = []
        for e in effs:
            rows.append({**e, "size2": self.size_of(i, e, moved)})
        return rows, mv

    def size_of(self, i: int, e: dict, moved) -> float:
        """Selector 3's size: EFFECTS-1's |static delta|; a new effect, and B1's "saves" (as N5: the plan, D's checker round 1), the sum
        of |static delta| over the concepts it stands for."""
        if "saves" in e:
            return float(self.contrib(i, "N5", moved))
        return float(e["size"] if e.get("size") is not None else self.contrib(i, e["tag"], moved))


def features(rows: list[dict], mv: dict) -> np.ndarray:
    out = []
    for e in rows:
        kind = [0.0] * (2 * len(TAGS))
        kind[TAGS.index(e["tag"]) * 2 + (0 if e["good"] else 1)] = 1.0
        ph = [1.0 if mv["phase"] == p else 0.0 for p in PHASES]
        pc = [1.0 if mv["piece"] == p else 0.0 for p in PIECES]
        out.append(kind + [e["size2"], float(mv["capture"]), float(mv["check"]), float(mv["label"]),
                           float(np.clip(mv["line_mat"], -9, 9))] + ph + pc)
    return np.array(out, dtype=float)


# ---------------------------------------------------------------- the selectors (each: rows -> (included indices, main index))

def hand(rows, R0, R1):
    """The hand order: the core's (EFFECTS-3 B moved it to `zugzwang/core/move_effects/effects.py`)."""
    return core_hand(rows, R0, R1)


def by_score(scores, thr):
    order = sorted(range(len(scores)), key=lambda k: -scores[k])
    inc = [k for k in order if scores[k] >= thr][:MAX]
    return inc, (inc[0] if inc else None)


def contribution(rows, s):
    return by_score([e["size2"] for e in rows], s)


# ---------------------------------------------------------------- labels

def map_page(page_effs: list[dict], effs1: list[dict], rows: list[dict]) -> list[int | None]:
    """Each page effect (as he saw it) -> the index of B's effect that says it, or None (silenced or merged: not included)."""
    by_phrase = {e["phrase"]: e for e in effs1}
    out = []
    for pe in page_effs:
        e1 = by_phrase.get(pe["phrase"], {})
        hit = None
        for k, e in enumerate(rows):
            if pe["tag"].startswith("N"):
                if e["tag"] == pe["tag"]:
                    hit = k
                    break
                continue
            c, own, up = e1.get("concept"), e1.get("own"), e1.get("up")
            if c is None:
                break
            if e.get("concept") == c and e.get("own") == own and e.get("up") == up:
                if "saves" in e and c == "attacked_by_lesser" and "hanging" in e.get("concepts", []):
                    break                       # the plan: the merged "saves" stands for the page's hanging one
                hit = k
                break
            if c in e.get("concepts", []) and "saves" in e and c == "hanging":
                hit = k
                break
        out.append(hit)
    return out


def to_page(sel, mp: list[int | None], order_hint: list[int]):
    """A selector's choice on B's effects -> the page's include set (1-based) and main (or None)."""
    inc_b, main_b = sel
    inc = {k + 1 for k, m in enumerate(mp) if m is not None and m in inc_b}
    main = None
    for b_ in ([main_b] if main_b is not None else []) + [x for x in order_hint if x != main_b]:
        hits = [k + 1 for k, m in enumerate(mp) if m == b_]
        if hits and b_ in inc_b:
            main = hits[0]
            break
    return inc, main


class Labelled:
    """A labelled move: its key, B's rows and features, and per B effect a label (1/0/None) and the labelled main (B index)."""

    def __init__(self, key, rows, mv, y, main):
        self.key, self.rows, self.mv, self.y, self.main = key, rows, mv, y, main
        self.X = features(rows, mv) if rows else np.zeros((0, 2 * len(TAGS) + 5 + 3 + 6))


def teaching_labels(data: Data, ids: list[str]) -> list[Labelled]:
    ticks = L.parse_ticks()
    page = L.page_items()
    out = []
    for t in ids:
        r = page[t]
        key = (r["key"], r["ply"], r["form"])
        rows, mv = data.effect_rows(key)
        effs1 = data.d1["effects"][data.pos1[key]]
        mp = map_page(r["effects"], effs1, rows)
        y = [None] * len(rows)
        for k, m in enumerate(mp):
            if m is not None:
                y[m] = 1 if (k + 1) in ticks[t]["inc"] else (y[m] or 0)
        main = mp[ticks[t]["main"] - 1] if ticks[t]["main"] else None
        out.append(Labelled(key, rows, mv, y, main))
    return out


def bulk_labels(data: Data) -> list[Labelled]:
    key = [json.loads(l) for l in open(E.DATA / "bulk.key.jsonl")]
    labs = L.read_labels("bulk")
    out = []
    for s in key:
        k = (s["key"], s["ply"], s["form"])
        rows, mv = data.effect_rows(k)
        shown = s["shown"]                        # indices of B's effects shown to the labellers, in their order
        got = labs.get(s["id"], {})
        if not got:
            continue
        if len(got) >= 3:
            inc, main = L.majority(got, len(shown))
        else:
            inc, main = next(iter(got.values()))
        y = [None] * len(rows)
        for j, b_ in enumerate(shown, 1):
            y[b_] = 1 if j in inc else 0
        out.append(Labelled(k, rows, mv, y, shown[main - 1] if main else None))
    return out


def agree_on(lab: list[Labelled], pick) -> tuple[int, int, int, int]:
    """Agreement per labelled (move, effect) and the main match, a selector against the labels on B's effects."""
    a = n = m = mv = 0
    for x in lab:
        inc, main = pick(x)
        for k, yy in enumerate(x.y):
            if yy is None:
                continue
            n += 1
            a += (yy == 1) == (k in inc)
        mv += 1
        m += (main == x.main) if (x.main is None or x.y[x.main] is not None) else 0
    return a, n, m, mv


# ---------------------------------------------------------------- the run

def cmd_run(source: str = "bulk"):
    t0 = time.time()
    data = Data()
    ticks = L.parse_ticks()
    page = L.page_items()
    held = [t for t in sorted(ticks) if ticks[t]["role"] == "H"]
    teach = [t for t in sorted(ticks) if ticks[t]["role"] == "T"]
    train = bulk_labels(data) if source == "bulk" else teaching_labels(data, teach)
    print(f"# EFFECTS-2B D (2026-12-04): the three selectors, tuned on half A ({source}: {len(train)} moves, "
          f"{sum(y is not None for x in train for y in x.y)} labelled effects), scored on his {len(held)} held-back moves")
    ranks = sorted(set(EF.RANK.values()))
    # 1. the hand order
    best = None
    for R1 in ranks:
        for R0 in ranks:
            a, n, m, _ = agree_on(train, lambda x: hand(x.rows, R0, R1))
            sc = (a, -R1, m, R0)              # the plan: a tie goes to the smaller R1 (D's checker, round 1)
            if best is None or sc > best[0]:
                best = (sc, R0, R1, a, n, m)
    _, R0, R1, a, n, m = best
    print(f"\n1. the hand order: chosen on half A R0 {R0}, R1 {R1} (agreement there {a}/{n} = {a / n:.3f}, main {m}/{len(train)})")
    sels = {"hand order": (lambda rows, X_: hand(rows, R0, R1))}
    # 3. EVAL-0's contribution order
    sizes = sorted({round(e["size2"], 3) for x in train for e in x.rows})
    grid = [0.0] + [float(q) for q in np.quantile(sizes, np.linspace(0.02, 0.98, 49))] if sizes else [0.0]
    best = None
    for s in grid:
        a, n, m, _ = agree_on(train, lambda x: contribution(x.rows, s))
        if best is None or (a, m, s) > best[0]:
            best = ((a, m, s), s, a, n, m)
    _, S, a, n, m = best
    print(f"3. EVAL-0's contribution order: chosen on half A s {S:.4f} pawns (agreement there {a}/{n} = {a / n:.3f}, main {m}/{len(train)})")
    sels["EVAL-0's contribution order"] = (lambda rows, X_: contribution(rows, S))
    # 2. the small model
    sels["the small model"], desc = fit_model(train)
    print(f"2. the small model: {desc}")
    # score on his held-back ticks
    print("\non his held-back moves (the page's effects, B's changes applied):")
    results = {}
    for name, sel in sels.items():
        pred = {}
        for t in held:
            r = page[t]
            key = (r["key"], r["ply"], r["form"])
            rows, mv = data.effect_rows(key)
            mp = map_page(r["effects"], data.d1["effects"][data.pos1[key]], rows)
            ch = sel(rows, features(rows, mv) if rows else None)
            hint = ch[0]
            pred[t] = to_page(ch, mp, hint)
        s = L.score(ticks, pred, held)
        results[name] = (s, pred)
        print(f"  {name:28s} {L.fmt(s)}")
        for nm, drop in (("without T105's third", L.T105), ("without king safety and mobility",
                                                              lambda t, k, tag: L.KS(t, k, tag) or L.MOBILITY(t, k, tag))):
            print(f"      {nm}: {L.fmt(L.score(ticks, pred, held, drop))}")
    simple = ["hand order", "EVAL-0's contribution order", "the small model"]
    top = max(results.values(), key=lambda v: v[0]["agree"])[0]["agree"]
    tied = [k for k in simple if results[k][0]["agree"] >= top - 2]
    mtop = max(results[k][0]["mains"] for k in tied)
    tied = [k for k in tied if results[k][0]["mains"] == mtop]
    kept = tied[0]
    print(f"\nkept: {kept} (the highest agreement {top}; within 2 pairs: the better main match; still tied: the simplest)")
    json.dump({"kept": kept, "R0": R0, "R1": R1, "s": S, "source": source}, open(E.DATA / "select.json", "w"))
    pickle.dump({"model": MODEL}, open(E.DATA / "select_model.pkl", "wb"))
    print("\nT130 (his: 'the main point of t130 is threatening mate in 1'): each selector's line on B's effects:")
    r = page["T130"]
    key = (r["key"], r["ply"], r["form"])
    rows, mv = data.effect_rows(key)
    for name, sel in sels.items():
        inc, main = sel(rows, features(rows, mv))
        print(f"  {name:28s} {EF.say([rows[k] for k in inc])}")
    print(f"\n{time.time() - t0:.0f}s, one process; load {E.load_avg()}")


MODEL = {}


def fit_model(train: list[Labelled]):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    Xs, ys, gs, owner = [], [], [], []
    for m_, x in enumerate(train):
        for k, yy in enumerate(x.y):
            if yy is None:
                continue
            Xs.append(x.X[k])
            ys.append(yy)
            gs.append(x.key[0])
            owner.append((m_, k))
    Xa, ya = np.array(Xs), np.array(ys)
    makers = {"logistic regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)),
              "boosted trees": lambda: HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.1)}
    folds = min(5, len(set(gs)))
    gkf = GroupKFold(n_splits=folds)
    report = []
    best = None
    for name, mk in makers.items():
        p = np.zeros(len(ya))
        for tr, te in gkf.split(Xa, ya, gs):
            if len(set(ya[tr])) < 2:
                p[te] = ya[tr].mean()
                continue
            mdl = mk().fit(Xa[tr], ya[tr])
            p[te] = mdl.predict_proba(Xa[te])[:, 1]
        prob = defaultdict(dict)
        for (m_, k), pp in zip(owner, p):
            prob[m_][k] = pp
        for thr in np.linspace(0.05, 0.95, 19):
            a, n, mm, _ = agree_on(train, lambda x, thr=thr: by_score(
                [prob[train.index(x)].get(k, 0.0) for k in range(len(x.rows))], thr))
            if best is None or (a, mm) > best[0]:
                best = ((a, mm), name, float(thr), a, n, mm)
        report.append(name)
    _, name, thr, a, n, mm = best
    mdl = makers[name]().fit(Xa, ya)
    MODEL.update({"name": name, "thr": thr, "model": mdl})
    desc = (f"{name} kept by 5-fold agreement on half A (folds by game; logistic regression and boosted trees compared): "
            f"{a}/{n} = {a / n:.3f}, main {mm}/{len(train)}; threshold t {thr:.2f}; {len(ya)} labelled effects, "
            f"{int(ya.sum())} included")

    def sel(rows, X_):
        if not rows:
            return [], None
        return by_score(list(mdl.predict_proba(X_)[:, 1]), thr)
    return sel, desc


# ---------------------------------------------------------------- the kept selector's lines (E, F) and their cost (G)

def kept_selector():
    """The selector D kept, with the thresholds chosen on half A (select.json; the model from select_model.pkl)."""
    cfg = json.load(open(E.DATA / "select.json"))
    if cfg["kept"] == "hand order":
        return lambda rows, X_: hand(rows, cfg["R0"], cfg["R1"])
    if cfg["kept"] == "EVAL-0's contribution order":
        return lambda rows, X_: contribution(rows, cfg["s"])
    m = pickle.load(open(E.DATA / "select_model.pkl", "rb"))["model"]
    return lambda rows, X_: by_score(list(m["model"].predict_proba(X_)[:, 1]), m["thr"]) if rows else ([], None)


def line_of(data: "Data", key, sel) -> tuple[str, list[dict]]:
    """The line as it would read in Review (without the move): the kept selector's effects, the main first, joined by EF.say."""
    rows, mv = data.effect_rows(key)
    if not rows:
        return "", []
    inc, _ = sel(rows, features(rows, mv))
    named = [rows[k] for k in inc]
    return EF.say(named), named


def draw_lines(rnd: str, n: int, owner_only: bool):
    """n lines of the kept selector on half B, one per game, games no earlier round, labeller or page used, at least one effect,
    in the order of sha1("effects2b-{rnd}:" + key + ":" + ply + ":" + form)."""
    from tools.effects2 import marks3 as M3
    data = Data()
    sel = kept_selector()
    seen = M3.seen_games(exclude=(("read2b" if rnd == "read" else rnd) + ".key.jsonl",))
    items = M3.moves_by_key()
    cand = []
    for k, key in enumerate(data.d2b["keys"]):
        if data.d2b["half"][k] != 1 or key[0] in seen or not data.d2b["effects"][k]:
            continue
        if owner_only and data.d2b["source"][k] not in ("owner", "his"):
            continue
        cand.append((E.sha(f"effects2b-{rnd}:{key[0]}:{key[1]}:{key[2]}"), tuple(key)))
    cand.sort()
    chosen, games = [], set()
    for _, key in cand:
        if len(chosen) >= n:
            break
        if key[0] in games:
            continue
        text, named = line_of(data, key, sel)
        if not named:
            continue
        games.add(key[0])
        it = items[key]
        chosen.append(M3.item(it, f"{it['san']} {text}.", named, set="line", line=text, n_effects=len(named)))
    return chosen, len(cand)


def cmd_lines_draw(rnd: str = "lines"):
    """E: 60 lines for the markers (marks3.py build/tally read the round)."""
    from tools.effects2 import marks3 as M3
    chosen, avail = draw_lines(rnd, 60, False)
    M3.write_round(rnd, chosen, "E" if rnd == "lines" else "G")
    print(f"# EFFECTS-2B E (2026-12-04): round {rnd}, the kept selector's lines on half B, one per game, unseen games: drawn "
          f"{len(chosen)} of {avail} moves with an effect; by length: "
          + ", ".join(f"{k} effects {sum(c['n_effects'] == k for c in chosen)}" for k in (1, 2, 3)))


def cmd_read_draw():
    """F: 20 lines of his half-B games for the final read (.work/effects2/read2b.key.jsonl; read2b.py writes the page)."""
    chosen, avail = draw_lines("read", 20, True)
    for m, s in enumerate(chosen, 1):
        s["id"] = f"R{m:02d}"
    with open(E.DATA / "read2b.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    (E.SCRATCH / "read2b.set.txt").write_text("# id\tsource\tplatform game id\tply\tform\tmove\tline\n" + "".join(
        f"{s['id']}\t{s['source']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{s['sentence']}\n" for s in chosen))
    print(f"# EFFECTS-2B F (2026-12-04): the final read, 20 lines of his half-B games (one per game, unseen games): drawn {len(chosen)} "
          f"of {avail} moves with an effect; by length: " + ", ".join(f"{k} effects {sum(c['n_effects'] == k for c in chosen)}"
                                                                    for k in (1, 2, 3)))


def cmd_cost(n: int = 400):
    """G: the cost of a line with the kept selector, one process, n half-B moves in sha order: EVAL-0's concepts on the boards EFFECTS-1's
    deltas need (before, after, the end of the stored line; the baseline too on a capture, inside the facts), the move's facts (the
    end of the stored line replayed), EFFECTS-1's effects from the deltas, B's effects on the board, the selector and the sentence.
    Not counted: the engine's analysis (stored; the app has it) and the evaluator's weighted sum over the concept deltas (read here from
    EVAL-0's stored arrays)."""
    data = Data()
    sel = kept_selector()
    keys = sorted((E.sha(f"effects2b-cost:{k[0]}:{k[1]}:{k[2]}"), tuple(k)) for h, k in zip(data.d2b["half"], data.d2b["keys"]) if h == 1)
    keys = [k for _, k in keys[:n]]
    ef = data.ef
    t = {"concepts": 0.0, "facts": 0.0, "old": 0.0, "new": 0.0, "sel": 0.0}
    for key in keys:
        i = ef.index[key]
        it = ef.items[i]
        b0 = chess.Board(it["fen"])
        y0 = chess.Move.from_uci(it["uci"])
        a0 = b0.copy(stack=False)
        a0.push(y0)
        t0 = time.perf_counter()
        for bb in (b0, a0, X.end_board(a0, it["stored_after"])):
            K.vector(bb)
        t1 = time.perf_counter()
        X._move_boards(it)
        t2 = time.perf_counter()
        old = [e for e in ef.effects(i, X.C_ALL) if e["lasting"]]
        t3 = time.perf_counter()
        effs = EF.move_effects(it, old, ef.facts[i], ef.d["prev_capture_on"][i], EF.ALL)
        t4 = time.perf_counter()
        moved = b0.piece_type_at(y0.from_square)
        rows = [{**e, "size2": data.size_of(i, e, moved)} for e in effs]
        if rows:
            inc, _ = sel(rows, None)
            EF.say([rows[k] for k in inc])
        t5 = time.perf_counter()
        for k_, d_ in zip(t, (t1 - t0, t2 - t1, t3 - t2, t4 - t3, t5 - t4)):
            t[k_] += d_
    per = sum(t.values()) / len(keys)
    ms = {k_: v / len(keys) * 1000 for k_, v in t.items()}
    print(f"# EFFECTS-2B G (2026-12-04): the cost of a line, kept selector, one process, {len(keys)} half-B moves; load {E.load_avg()}")
    print(f"  per move: {per * 1000:.1f} ms (EVAL-0's concepts on the boards before, after and at the end of the stored line "
          f"{ms['concepts']:.1f} ms, the move's facts {ms['facts']:.1f} ms, EFFECTS-1's effects from the deltas {ms['old']:.1f} ms, B's "
          f"effects on the board {ms['new']:.1f} ms, the selector and the sentence {ms['sel']:.2f} ms)")
    print(f"  per 80-ply game: {per * 80:.2f} s (not counted: the engine's analysis, stored, which the app already has; the evaluator's "
          f"weighted sum over the concept deltas, read from EVAL-0's stored arrays)")


if __name__ == "__main__":
    a = sys.argv[1:]
    {"run": lambda: cmd_run(a[1] if len(a) > 1 else "bulk"), "lines": lambda: cmd_lines_draw(a[1] if len(a) > 1 else "lines"),
     "read": cmd_read_draw, "cost": lambda: cmd_cost(int(a[1]) if len(a) > 1 else 400)}[a[0]]()
