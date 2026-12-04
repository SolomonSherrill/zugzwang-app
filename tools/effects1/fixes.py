"""EFFECTS-1 B: the fixes to "what a move does" (EVAL.md "EFFECTS-1", "B: the fixes"). No engine.

    python tools/effects1/fixes.py model       # EVAL-0's tapered evaluator's weights into .work/effects1/tapered.npz (EVAL-0's venv)
    python tools/effects1/fixes.py effects     # every move's candidate effects with each fix's verdict: .work/effects1/effects.pkl
    python tools/effects1/fixes.py eval0 > review/scratch/effects1/eval0_items.out   # the fixes on EVAL-0's 240 marked items; also
                                               # writes the re-mark round's key (.work/effects1/remark.key.jsonl, built with F1-F10)
                                               # and its set (review/scratch/effects1/remark.set.txt), and each item's
                                               # class and sentence with every fix (.work/effects1/eval0_after.json)
    python tools/effects1/fixes.py remark > review/scratch/effects1/remark.out      # the re-mark's tally (review/scratch/effects1/remark/)
    python tools/effects1/fixes.py rates > review/scratch/effects1/fixes_rates.out  # effects on half B after the fixes

An effect of move y from P is a (concept, side) with |static delta| >= tau whose raw value moves, measured from the baseline P0 (F2: P
with the captured piece taken off for a capture; P otherwise): static delta = contribution(P + y) - contribution(P0), line delta =
contribution(end of the stored line) - contribution(P0), in the mover's view (pawn units). Each fix is a switch (FIXES) so each is
measured alone and all together:

F1 a cost is named only when it lasts in full (its raw value still moved the same way at the line's end, |line delta| >= tau);
F2 captures measured from P0 (the captured piece off); promotions silent; the capturing piece's own threat state on the square it
   took on (hanging, loose, attacked by a cheaper piece: the exchange) is not an effect, only the mover's other pieces count;
F3 the pawn-shield phrases only of a king behind a shield (castled, or on its first two ranks on files a-c / f-h with a shield of 2+);
F4 connected pawns: a witness on the board (a pawn in touch with another of its side: a neighbouring file, at most one rank away),
   the pawn named ("separates your h-pawn from your other pawns", "links your c-pawn with your other pawns");
F5 the evaluator's sign agrees with the concept's usual direction;
F6 a move that mates is silent;
F7 only the six families are named (never material, outposts and weak squares);
F8 threats and loose pieces silent where the ply's card says something (cards.py);
F9 (decided, from EVAL-0's markers E126, E139) a king's own move: the shield and open-file phrases about that king are silent (the king
   moved; no file opened or closed);
F10 (decided, from E127, E140) the king-zone phrases reworded to say what the count says ("leaves fewer squares around your king under
   fire", not "covers squares").
F11 (decided, from B's re-mark: R03, R09, R13, R17, R23) an exchange: a capture that the engine's line answers at once by taking on the
   same square is silent (the capturing piece's gains never stand; the material is the card's).
F12 (decided, from B's re-mark R41 and EVAL-0's E139, E140) a move after which the engine's line mates the mover is silent (the mistake's
   card speaks; a positional effect there misleads).

C's fixes (EFFECTS-1 C, decided from C's markers' false items on half A, before C's rule was chosen and before half B was drawn; B's
commands keep ALL = F1-F12, C and after use C_ALL = F1-F22):
F13 (W001, W036, W138; W010, W051, W057 were already silent with F11 or F12) the moved piece is taken on its square by one of the opponent's first two moves in the line,
    before it moves again: silent (F11 widened; the gains of a piece that is lost or traded at once never stand);
F14 (W008, W012, W083, W206) the threat phrases say "pawn" when every unit whose hanging state changed is a pawn, "piece" otherwise;
F15 (W021, W043) "leaves a pawn / piece of yours hanging" only when one of the opponent's first two moves in the line takes on a square
    the move left hanging (the cost happens);
F16 (W007, already silent with F12: kept as a class) "takes your king out of its castled spot" silent when the mover was in check;
F17 (W028, already silent with F11 or F12: kept as a class) the seventh-rank phrases silent on a king move (the king's square, not a rook, changed the count);
F18 (W203; W092 was already silent with F11) "leaves the rook off a half-open file" silent when the side's rooks on open files went up (the file opened fully);
F19 (W095, already silent with F11: kept as a class) "frees the backward pawn" silent when the side's isolated pawns went up (it became isolated);
F20 (W015) a bishop's own move: the scope phrases say "puts your bishop on longer / shorter diagonals", not "opens lines" / "blocks";
F21 (W210) F4's witness by file: a file's pawns count as one, in touch when any of them is (doubled pawns are not "separated");
F22 (from the markers' notes on W123 and W125, marked true: "pieces" said of one, "another" of the first; W051 was already silent
    with F11) the king-attack phrases say the count: "adds a piece to the attack on their king", "takes 2 pieces of theirs out of
    the attack on your king", not "another" or "their pieces".
"""
from __future__ import annotations

import json
import os
import pickle
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import chess  # noqa: E402
import numpy as np  # noqa: E402

from tools.effects1 import common as E  # noqa: E402
from tools.eval0 import concepts as K  # noqa: E402
from tools.eval0 import phrases as PH  # noqa: E402

from zugzwang.core.move_effects.fixes import (  # noqa: E402,F401  EFFECTS-3 B: moved to the core, imported here unchanged
    ALL, C_ALL, C_FIXES, FIXES, NC, NONE, REWORD, SIX, Tapered, _captured_square, _replies, baseline, behind_shield, bishop_scope_phrase,
    connected_phrase, connected_set, connected_witness, count_phrase, count_up, end_board, filter_effects, hanging_change,
    hanging_phrase, king_attackers_phrase, phrase, takes_on, taken_in_line, threat_beyond_capturer,
)

REMARK_FIXES = ALL - {"F11", "F12"}     # the fixes B's re-mark round was built with (F11, F12 came from its answers)
FAMILY_NAMES = {f: K.FAMILY_NAMES[f] for f in SIX}
PAWN_UNIT = None  # set on load (EVAL-0's: 100 * _WP_K)


def load_model() -> Tapered:
    global PAWN_UNIT
    from zugzwang.core.classification import _WP_K
    PAWN_UNIT = 100 * _WP_K
    return Tapered(np.load(E.DATA / "tapered.npz"))


def cmd_model():
    """Run in EVAL-0's venv (the pickle holds its EBM and gradient boosting too)."""
    sys.path.insert(0, str(E.ROOT))
    from tools.eval0 import data as D
    main_ = pickle.load(open(E.EVAL0 / "models" / "main.pkl", "rb"))
    assert main_["choice"]["effects_model"] == "tapered"
    m = main_["models"]["tapered"]
    np.savez(E.DATA / "tapered.npz", b=m.b, w=m.w, mu=m.mu, sd=m.sd, cols=np.array(D.CONCEPT_COLS), phase=D.PHASE, stm=D.STM)
    # the check: the same contributions as EVAL-0's object on EVAL-0's first 2000 moves
    z = np.load(E.EVAL0 / "moves_X.npz")
    X = z["before"][:2000].astype(np.float64)
    t = Tapered(np.load(E.DATA / "tapered.npz"))
    diff = np.abs(t.contrib(X) - m.contrib(X)[:, :78]).max()
    print(f"tapered weights saved; max |contribution difference| against EVAL-0's object on 2000 boards: {diff:.2e}")


# ---------------------------------------------------------------- every move's candidate effects

def _move_boards(it):
    """For one move: the baseline's inputs when it differs from P (a capture), and the board facts the fixes read."""
    b = chess.Board(it["fen"])
    y = chess.Move.from_uci(it["uci"])
    cap = b.is_capture(y)
    p0 = baseline(b, y)
    a = b.copy(stack=False)
    a.push(y)
    e = end_board(a, it["stored_after"])
    first = it["stored_after"][0] if it["stored_after"] else None
    facts = {"capture": cap, "promotion": y.promotion is not None, "mate": a.is_checkmate(),
             "exchange": bool(cap and first and len(first) >= 4 and first[2:4] == chess.square_name(y.to_square)
                              and a.is_legal(chess.Move.from_uci(first)) and a.is_capture(chess.Move.from_uci(first))),
             "mated_in_line": e.is_checkmate() and e.turn == b.turn,
             "king_move": b.piece_type_at(y.from_square) == chess.KING, "in_check": b.is_check(),
             "legal": b.legal_moves.count(),
             "shield": [behind_shield(b, chess.WHITE), behind_shield(b, chess.BLACK)]}
    vec = K.vector(p0) if cap else None
    return vec, facts


def candidate_effects(ds, raw):
    """The (row, column) pairs with |static delta| >= tau and a raw change (EVAL-0's rule), every family."""
    return np.argwhere((np.abs(ds) >= E.TAU) & (raw != 0))


def cmd_effects():
    t0 = time.time()
    model = load_model()
    items = [json.loads(l) for l in open(E.EVAL0 / "moves.jsonl")]
    z = np.load(E.EVAL0 / "moves_X.npz")
    Xb, Xa, Xe = (z[k].astype(np.float64) for k in ("before", "after", "end"))
    cards = {}
    for l in open(E.DATA / "cards.jsonl"):
        r = json.loads(l)
        cards[(r["key"], r["ply"])] = r
    with Pool(E.WORKERS, initializer=os.nice, initargs=(5,)) as pool:
        res = pool.map(_move_boards, items, chunksize=512)
    X0 = Xb.copy()
    for i, (vec, _) in enumerate(res):
        if vec is not None:
            X0[i] = vec
    sign = np.array([1.0 if chess.Board(it["fen"]).turn == chess.WHITE else -1.0 for it in items])
    cb, cb0, ca, ce = (model.contrib(X) / PAWN_UNIT for X in (Xb, X0, Xa, Xe))
    out = {"n": len(items), "facts": [r[1] for r in res], "sign": sign, "keys": [(it["key"], it["ply"], it["form"]) for it in items]}
    for tag, base, Cb in (("P", Xb, cb), ("P0", X0, cb0)):
        ds = (ca - Cb) * sign[:, None]
        dl = (ce - Cb) * sign[:, None]
        raw = Xa[:, :78] - base[:, :78]
        raw_end = Xe[:, :78] - base[:, :78]
        ij = candidate_effects(ds, raw)
        r_, c_ = ij[:, 0], ij[:, 1]
        out[tag] = {"i": r_.astype(np.int32), "j": c_.astype(np.int16), "ds": ds[r_, c_].astype(np.float32),
                    "dl": dl[r_, c_].astype(np.float32), "raw": raw[r_, c_].astype(np.float32),
                    "raw_end": raw_end[r_, c_].astype(np.float32)}
        print(f"baseline {tag}: {len(r_)} candidate (move, input) effects over {len(items)} moves")
    # the card at each move's ply (F8); his moves and WHY-0's items alike
    out["card"] = [(cards.get((it["key"], it["ply"])) or {}).get("card") for it in items]
    out["card_found"] = np.array([(it["key"], it["ply"]) in cards for it in items])
    out["prev_capture_on"] = [(cards.get((it["key"], it["ply"])) or {}).get("prev_capture_on") for it in items]
    pickle.dump(out, open(E.DATA / "effects.pkl", "wb"), protocol=5)
    print(f"cards found for {out['card_found'].sum()} of {len(items)} moves; a card at {sum(c is not None for c in out['card'])}")
    print(f"effects computed in {time.time() - t0:.0f}s ({E.WORKERS} workers), load {E.load_avg()}")


# ---------------------------------------------------------------- applying the fixes

class Effects:
    """Every move's candidate effects (effects.pkl) with the fixes applied on demand."""

    def __init__(self):
        self.items = [json.loads(l) for l in open(E.EVAL0 / "moves.jsonl")]
        self.d = pickle.load(open(E.DATA / "effects.pkl", "rb"))
        self.facts = self.d["facts"]
        self.sign = self.d["sign"]
        self._by = {}
        for tag in ("P", "P0"):
            by = defaultdict(list)
            for n, i in enumerate(self.d[tag]["i"]):
                by[int(i)].append(n)
            self._by[tag] = by
        self.index = {k: i for i, k in enumerate(self.d["keys"])}
        self._boards = {}

    def boards(self, i):
        if i not in self._boards:
            it = self.items[i]
            b = chess.Board(it["fen"])
            y = chess.Move.from_uci(it["uci"])
            a = b.copy(stack=False)
            a.push(y)
            self._boards[i] = (b, y, baseline(b, y), a)
            if len(self._boards) > 4096:
                self._boards.pop(next(iter(self._boards)))
        return self._boards[i]

    def effects(self, i: int, fixes=ALL) -> list[dict]:
        """Move i's effects that the fixes let through: the core's `filter_effects` (EFFECTS-3 B moved this method's body there) on
        the stored candidates."""
        tag = "P0" if "F2" in fixes else "P"
        D = self.d[tag]
        cands = [(int(D["j"][n]), float(D["ds"][n]), float(D["dl"][n]), float(D["raw"][n]), float(D["raw_end"][n]))
                 for n in self._by[tag].get(i, [])]
        return filter_effects(cands, self.facts[i], lambda: self.boards(i), self.items[i]["stored_after"],
                              self.d["card"][i] is not None, self.sign[i] > 0, fixes)

def eval0_sentence(san: str, effs: list[dict]) -> tuple[str, list[dict]] | None:
    """EVAL-0's sentence shape on the lasting effects: a trade-off when a gain and a cost exist (the largest of each), else the one
    or two largest."""
    la = [e for e in effs if e["lasting"]]
    if not la:
        return None
    good = [e for e in la if e["ds"] > 0]
    bad = [e for e in la if e["ds"] < 0]
    if good and bad:
        return f"{san} {good[0]['phrase']} but {bad[0]['phrase']}.", [good[0], bad[0]]
    if len(la) >= 2:
        return f"{san} {la[0]['phrase']} and {la[1]['phrase']}.", la[:2]
    return f"{san} {la[0]['phrase']}.", la[:1]


# ---------------------------------------------------------------- B's test on EVAL-0's marked items

def eval0_marked():
    """EVAL-0's 240 marked items: id -> (the key row, true by 2 of 3)."""
    key = {json.loads(l)["id"]: json.loads(l) for l in open(E.EVAL0 / "effect_marks.key.jsonl")}
    marks = defaultdict(dict)
    for p in sorted((E.ROOT / "review" / "scratch" / "eval0" / "effect_marks").glob("m*.p*.tsv")):
        for line in open(p):
            f = line.rstrip("\n").split("\t")
            if len(f) >= 3 and f[0].startswith("E"):
                marks[f[0]][p.name.split(".")[0]] = f[1].strip().lower()
    return {i: (k, sum(v == "yes" for v in marks[i].values()) >= 2) for i, k in key.items()}


def phrases_of(sentence: str, san: str) -> list[str]:
    body = sentence[len(san) + 1:].rstrip(".")
    for sep in (" but ", " and "):
        if sep in body:
            return body.split(sep, 1)
    return [body]


def classify(old: str, new: str | None, san: str) -> str:
    if new is None:
        return "silent"
    if new == old:
        return "same"
    return "part" if set(phrases_of(new, san)) <= set(phrases_of(old, san)) else "new"


def cmd_eval0():
    t0 = time.time()
    ef = Effects()
    marked = eval0_marked()
    rows = []
    for mid, (k, ok) in sorted(marked.items()):
        i = ef.index[(k["key"], k["ply"], k["form"])]
        san = k["san"]
        s0 = eval0_sentence(san, ef.effects(i, NONE))
        rows.append((mid, k, ok, i, san, s0))
    same0 = sum(1 for r in rows if r[5] and r[5][0] == r[1]["sentence"])
    print(f"# EFFECTS-1 B (2026-12-03): the fixes on EVAL-0's 240 marked items (review/scratch/eval0/effect_marks/; true when 2 of 3 "
          f"markers said yes: {sum(r[2] for r in rows)} true, {sum(not r[2] for r in rows)} false)")
    print(f"with no fix the code reproduces EVAL-0's sentence on {same0} of {len(rows)} items")
    print("\nper fix (alone, then all together): EVAL-0's false items -> silent / same / a part of it / a new sentence; its true items "
          "-> same / a part / silent / new")
    out = {}
    for name, fx in [(f, frozenset([f])) for f in FIXES] + [("all", ALL)]:
        cf, ct = Counter(), Counter()
        for mid, k, ok, i, san, s0 in rows:
            s = eval0_sentence(san, ef.effects(i, fx))
            c = classify(k["sentence"], s[0] if s else None, san)
            (ct if ok else cf)[c] += 1
            if name == "all":
                out[mid] = (c, s[0] if s else None)
        print(f"  {name:4s} false: silent {cf['silent']}, same {cf['same']}, part {cf['part']}, new {cf['new']}   "
              f"true: same {ct['same']}, part {ct['part']}, silent {ct['silent']}, new {ct['new']}")
    print("\nby EVAL-0's family (all fixes): false items silent / changed / same; true items same or part / silent / new")
    for fam in K.FAMILY_NAMES:
        fr = [r for r in rows if r[1]["family"] == fam]
        f_ = Counter(out[r[0]][0] for r in fr if not r[2])
        t_ = Counter(out[r[0]][0] for r in fr if r[2])
        print(f"  {K.FAMILY_NAMES[fam]:26s} false {sum(f_.values())}: silent {f_['silent']}, part or new {f_['part'] + f_['new']}, "
              f"same {f_['same']};  true {sum(t_.values())}: same or part {t_['same'] + t_['part']}, silent {t_['silent']}, new {t_['new']}")
    # the items to mark again: every changed, not silent sentence of a false item, and every new sentence of a true one
    again = [(mid, k, ok, out[mid][1]) for mid, k, ok, i, san, s0 in rows
             if out[mid][0] in ("part", "new") and (not ok or out[mid][0] == "new")]
    print(f"\nchanged with every fix (a false item's changed sentence, or a true item's new one): {len(again)}")
    for mid, k, ok, s in again:
        print(f"  {mid} ({'true' if ok else 'false'} in EVAL-0) {k['sentence']}  ->  {s}")
    E.DATA.mkdir(parents=True, exist_ok=True)
    # the round that was marked was built with F1-F10 (F11, F12 came from its answers): its key is rebuilt from those fixes
    again = []
    for mid, k, ok, i, san, s0 in rows:
        s = eval0_sentence(san, ef.effects(i, REMARK_FIXES))
        c = classify(k["sentence"], s[0] if s else None, san)
        if c in ("part", "new") and (not ok or c == "new"):
            again.append((mid, k, ok, s[0]))
    E.SCRATCH.mkdir(parents=True, exist_ok=True)
    (E.SCRATCH / "remark.set.txt").write_text("# id\tEVAL-0 id\tplatform game id\tply\tform\tmove\n" + "".join(
        f"R{n:02d}\t{mid}\t{k['key']}\t{k['ply']}\t{k['form']}\t{k['uci']}\n" for n, (mid, k, ok, s) in enumerate(again, 1)))
    with open(E.DATA / "remark.key.jsonl", "w") as f:
        for n, (mid, k, ok, s) in enumerate(again, 1):
            f.write(json.dumps({"id": f"R{n:02d}", "eval0_id": mid, "key": k["key"], "ply": k["ply"], "form": k["form"], "fen": k["fen"],
                                "uci": k["uci"], "san": k["san"], "sentence": s, "old": k["sentence"], "old_true": ok,
                                "stored_after": k["stored_after"]}) + "\n")
    json.dump({m: v for m, v in out.items()}, open(E.DATA / "eval0_after.json", "w"))
    print(f"\n{time.time() - t0:.0f}s, load {E.load_avg()}")


def cmd_remark_tally():
    """The re-mark of EVAL-0's changed sentences (remark.key.jsonl), by what EVAL-0's markers said of the old sentence."""
    from tools.effects1 import marks as MK
    key = [json.loads(l) for l in open(E.DATA / "remark.key.jsonl")]
    marks = MK.read_marks("remark")
    rows = [(k, MK.verdicts(marks[k["id"]])) for k in key if len(marks.get(k["id"], {})) >= 3]
    ef = Effects()
    print(f"# EFFECTS-1 B (2026-12-03): EVAL-0's changed sentences marked again, three markers each ({len(rows)} of {len(key)} marked; "
          f"true when 2 of 3 say yes)")
    for old in (False, True):
        sub = [(k, v) for k, v in rows if k["old_true"] == old]
        t = sum(v["true"] for _, v in sub)
        lo, hi = MK.wilson(t, len(sub))
        print(f"EVAL-0 {'true' if old else 'false'} items with a changed sentence: {len(sub)}; now true {t} ({t / max(len(sub), 1):.3f} "
              f"[{lo:.3f}, {hi:.3f}]); worth saying yes {sum(v['worth'] for _, v in sub)}, yes or partly {sum(v['worth_yp'] for _, v in sub)}")
    t = sum(v["true"] for _, v in rows)
    print(f"all: {t}/{len(rows)} true; per marker true {[sum(v['per_marker_true'].get(m, False) for _, v in rows) for m in ('m1', 'm2', 'm3')]}")
    # F11 and F12 were added after this round (from its false items): what they do to the marked sentences
    now = {}
    for k, v in rows:
        i = ef.index[(k["key"], k["ply"], k["form"])]
        s = eval0_sentence(k["san"], ef.effects(i, ALL))
        now[k["id"]] = "silent" if s is None else ("same" if s[0] == k["sentence"] else "changed")
    c = Counter(now.values())
    kept = [(k, v) for k, v in rows if now[k["id"]] == "same"]
    print(f"\nwith F11 and F12 (added after this round, from its false items): silent {c['silent']} (of them false here "
          f"{sum(1 for k, v in rows if now[k['id']] == 'silent' and not v['true'])}), the same sentence {c['same']}, changed again "
          f"{c['changed']} (unmarked); of the same, true {sum(v['true'] for _, v in kept)}/{len(kept)}")
    for old in (False, True):
        sub = [(k, v) for k, v in kept if k["old_true"] == old]
        t = sum(v["true"] for _, v in sub)
        lo, hi = MK.wilson(t, len(sub))
        print(f"  EVAL-0 {'true' if old else 'false'} items, the same sentence after F11-F12: {len(sub)}; true {t} "
              f"({t / max(len(sub), 1):.3f} [{lo:.3f}, {hi:.3f}])")
    print("\nthe ones false in this round (2 of 3 said no), with the markers' notes and what F11-F12 do:")
    for k, v in rows:
        if not v["true"]:
            notes = " | ".join(f"{m}: {x[2][:160]}" for m, x in sorted(marks[k["id"]].items()) if x[0] == "no")
            print(f"  {k['id']} ({k['eval0_id']}) [{now[k['id']]} after F11-F12] {k['sentence']}\n      {notes}")


def cmd_rates():
    """Half B after the fixes (all together), beside the same code with none (EVAL-0's rule)."""
    t0 = time.time()
    ef = Effects()
    B = [i for i, it in enumerate(ef.items) if it["half"] == 1]
    print(f"# EFFECTS-1 B (2026-12-03): effects on half B ({len(B)} moves) after the fixes; an effect is |static delta| >= {E.TAU} "
          f"with a raw change, lasting when its line delta has the same sign (EVAL-0's rule)")
    for name, fx in (("no fix (EVAL-0's rule, every family)", NONE), ("all fixes", ALL)):
        n_eff, n_la, fam, has, has_la, sent = [], [], Counter(), 0, 0, 0
        for i in B:
            es = ef.effects(i, fx)
            la = [e for e in es if e["lasting"]]
            n_eff.append(len(es))
            n_la.append(len(la))
            has += bool(es)
            has_la += bool(la)
            for e in es:
                fam[e["family"]] += 1
            sent += eval0_sentence("x", es) is not None
        print(f"{name}: with an effect {has / len(B):.3f}, lasting {has_la / len(B):.3f}; effects per move {np.mean(n_eff):.2f}, "
              f"lasting {np.mean(n_la):.2f}; a sentence (EVAL-0's shape) {sent} ({sent / len(B):.3f}); effects by family: "
              + ", ".join(f"{K.FAMILY_NAMES[f]} {fam[f]}" for f in K.FAMILY_NAMES))
    print("\neach fix alone, against no fix: moves with a lasting effect, and lasting effects")
    base = None
    for name, fx in [("none", NONE)] + [(f, frozenset([f])) for f in FIXES]:
        tot = sum(sum(e["lasting"] for e in ef.effects(i, fx)) for i in B)
        mv = sum(any(e["lasting"] for e in ef.effects(i, fx)) for i in B)
        if base is None:
            base = (tot, mv)
        print(f"  {name:4s} moves {mv} ({mv - base[1]:+d}), lasting effects {tot} ({tot - base[0]:+d})")
    print(f"\n{time.time() - t0:.0f}s, load {E.load_avg()}")


if __name__ == "__main__":
    a = sys.argv[1:]
    {"model": cmd_model, "effects": cmd_effects, "eval0": cmd_eval0, "rates": cmd_rates, "remark": cmd_remark_tally}[a[0]]()
