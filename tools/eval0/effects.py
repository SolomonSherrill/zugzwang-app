"""EVAL-0 E: what a move does (EVAL.md "E").

    python tools/eval0/effects.py moves     # the moves (WHY-0's population, his moves on the copy) and their boards' inputs
    python tools/eval0/effects.py measure   # tau on half A, the effects and the sentences on half B (effects.out)
    python tools/eval0/effects.py marks build | tally

The moves: every item of WHY-0's population (not already explained; played and best forms), his games and Lichess, read from
WHY-0's files (copied to .work/eval0/); and every move he played in his games on EVAL-0's copy. For each: the boards before the
move (P), after it (P + y), and at the end of the stored line after it.
"""
from __future__ import annotations

import json
import os
import pickle
import random
import shutil
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool

import chess
import numpy as np

from tools.eval0 import common as C
from tools.eval0 import concepts as K
from tools.eval0 import phrases as PH

WHY0 = C.MAIN / ".work" / "why0"
POPS = ("population_owner.jsonl", "population_lichess.jsonl")
GRID = (0.05, 0.10, 0.15, 0.20, 0.30)
TAU_SAMPLE = None          # every half-A population move (the plan); was 5000 before checker E's round 1


def why0_half(key: str) -> int:
    import hashlib
    return hashlib.sha1(("why0:" + key).encode()).digest()[0] & 1


def end_board(b: chess.Board, line: list[str]) -> tuple[chess.Board, int]:
    e = b.copy(stack=False)
    n = 0
    for u in line:
        try:
            m = chess.Move.from_uci(u)
        except ValueError:
            break
        if m not in e.legal_moves:
            break
        e.push(m)
        n += 1
    return e, n


def his_moves():
    """Every move he played in his games on the copy: (key, ply, fen, uci, label, the stored line after it)."""
    sys.path.insert(0, str(C.ROOT))
    from tools.why0.common import owner_runs, stored_after, Game
    from zugzwang.core.database import Database
    copy = C.DATA / "copy.db"
    db = Database(copy, read_only=True)
    out = []
    for run_id, game_id, ext, source, colour in owner_runs(copy):
        key = f"friends:{ext}" if source == "friends" else str(ext)
        plies = db.load_move_analyses(run_id)
        run = db.load_review_run(game_id, run_id)
        g = Game(key, "owner", why0_half(key), plies, run.final_lines or [], run.depth)
        for m in plies:
            b = chess.Board(m.fen_before)
            if colour not in ("white", "black") or (b.turn == chess.WHITE) != (colour == "white") or not m.played_uci:
                continue
            out.append({"key": key, "source": "his", "half": g.half, "ply": m.ply, "fen": m.fen_before, "uci": m.played_uci,
                        "form": "his", "label": m.classification, "book": bool(m.is_book),
                        "stored_after": stored_after(g, m.ply, "played")})
    return out


def _boards(it):
    b = chess.Board(it["fen"])
    y = chess.Move.from_uci(it["uci"])
    san = b.san(y)
    num = f"{b.fullmove_number}{'.' if b.turn == chess.WHITE else '...'}{san}"
    a = b.copy(stack=False)
    a.push(y)
    e, n = end_board(a, it["stored_after"])
    return K.vector(b), K.vector(a), K.vector(e), num, n, K.board_phase(b)


def cmd_moves(workers: int = 4):
    t0 = time.time()
    items = []
    for name in POPS:
        dst = C.DATA / name
        if not dst.exists():
            shutil.copyfile(WHY0 / name, dst)
        for line in open(dst):
            it = json.loads(line)
            if it["explained"] is None:
                items.append(it)
    n_pop = len(items)
    his = his_moves()
    items += his
    print(f"WHY-0's population (not already explained): {n_pop} items; his moves on the copy: {len(his)}; "
          f"{time.time() - t0:.0f}s", flush=True)
    with Pool(workers, initializer=os.nice, initargs=(5,)) as pool:
        res = pool.map(_boards, items, chunksize=256)
    Xb = np.array([r[0] for r in res], dtype=np.float32)
    Xa = np.array([r[1] for r in res], dtype=np.float32)
    Xe = np.array([r[2] for r in res], dtype=np.float32)
    for it, r in zip(items, res):
        it["san"], it["line_len"], it["bphase"] = r[3], r[4], r[5]
    np.savez_compressed(C.DATA / "moves_X.npz", before=Xb, after=Xa, end=Xe)
    with open(C.DATA / "moves.jsonl", "w") as f:
        for it in items:
            f.write(json.dumps(it) + "\n")
    print(f"moves: {len(items)}, boards computed in {time.time() - t0:.0f}s ({workers} workers), load {os.getloadavg()}", flush=True)


# ---------------------------------------------------------------- measuring

def load_moves():
    items = [json.loads(line) for line in open(C.DATA / "moves.jsonl")]
    z = np.load(C.DATA / "moves_X.npz")
    return items, z["before"].astype(np.float64), z["after"].astype(np.float64), z["end"].astype(np.float64)


def mover_sign(items):
    return np.array([1.0 if chess.Board(it["fen"]).turn == chess.WHITE else -1.0 for it in items])


def contrib(model, X):
    return model.contrib(X)[:, :78] / C.PAWN_UNIT


def deltas(model, Xb, Xa, Xe, sign):
    cb = contrib(model, Xb)
    return (contrib(model, Xa) - cb) * sign[:, None], (contrib(model, Xe) - cb) * sign[:, None]


def own_mask(sign):
    """(n, 78): True where the input is the mover's side (even columns are White's)."""
    white = np.zeros(78, bool)
    white[0::2] = True
    return np.where(sign[:, None] > 0, white[None, :], ~white[None, :])


def effects_of(i, ds, dl, raw, own, tau):
    """The effects of move i: (concept, own, up, delta, lasting), largest |delta| first; raw changes of 0 are left out."""
    out = []
    for j in np.where(np.abs(ds[i]) >= tau)[0]:
        if raw[i, j] == 0:
            continue
        lasting = dl[i, j] != 0 and np.sign(dl[i, j]) == np.sign(ds[i, j])
        out.append((K.NAMES[j // 2], bool(own[i, j]), bool(raw[i, j] > 0), float(ds[i, j]), bool(lasting)))
    out.sort(key=lambda e: -abs(e[3]))
    return out


def cmd_measure():
    t0 = time.time()
    main_ = pickle.load(open(C.DATA / "models" / "main.pkl", "rb"))
    kind = main_["choice"]["effects_model"]
    other = "tapered" if kind == "ebm" else "ebm"
    model = main_["models"][kind]
    items, Xb, Xa, Xe = load_moves()
    sign = mover_sign(items)
    half = np.array([it["half"] for it in items])
    src = np.array([it["source"] for it in items])
    print(f"# EVAL-0 E (2026-12-02): the evaluator for E is model {kind} (chosen on half A's validation quarter); "
          f"moves {len(items)} (WHY-0's population {np.sum(src != 'his')}, his moves {np.sum(src == 'his')})")
    # tau on half A
    A = [i for i in np.where((half == 0) & (src != "his"))[0]]
    A.sort(key=lambda i: C.sha(f"eval0-tau:{items[i]['key']}:{items[i]['ply']}:{items[i]['form']}"))
    A = np.array(A[:TAU_SAMPLE])
    dsA, _ = deltas(model, Xb[A], Xa[A], Xe[A], sign[A])
    diffs = []
    for b in range(10 if kind == "ebm" else 20):
        r = pickle.load(open(C.DATA / "models" / f"refit_{kind}_{b}.pkl", "rb"))
        dr, _ = deltas(r, Xb[A], Xa[A], Xe[A], sign[A])
        nz = dsA != 0
        diffs.append(np.abs(dr - dsA)[nz])
    diffs = np.concatenate(diffs)
    p90 = np.percentile(diffs, 90)
    tau = next((g for g in GRID if g >= p90), GRID[-1])
    print(f"tau on half A: {len(A)} moves, {len(diffs)} (move, input, refit) differences; their 90th percentile "
          f"{p90:.4f} pawns (median {np.median(diffs):.4f}); tau = {tau} {'(above the grid: its largest)' if p90 > GRID[-1] else ''}")
    # half B
    Bi = np.where(half == 1)[0]
    ds, dl = deltas(model, Xb[Bi], Xa[Bi], Xe[Bi], sign[Bi])
    raw = (Xa[Bi][:, :78] - Xb[Bi][:, :78])
    own = own_mask(sign[Bi])
    eff = [effects_of(i, ds, dl, raw, own, tau) for i in range(len(Bi))]
    srcB = src[Bi]
    print(f"\n## Effects on half B ({len(Bi)} moves: WHY-0 his {np.sum(srcB == 'owner')}, WHY-0 Lichess "
          f"{np.sum(srcB == 'lichess')}, his moves {np.sum(srcB == 'his')}); an effect is |static delta| >= {tau} pawns")
    unf = (np.abs(ds) >= tau).sum(1)
    unf_l = ((np.abs(ds) >= tau) & (np.sign(dl) == np.sign(ds)) & (dl != 0)).sum(1)
    print(f"(an effect here also needs the concept's raw value to change, which the plan does not say: the evaluator's "
          f"contributions also move with the phase. By the plan's definition alone, |static delta| >= tau: with an effect "
          f"{np.mean(unf > 0):.3f}, lasting {np.mean(unf_l > 0):.3f}; effects per move {unf.mean():.2f}, lasting "
          f"{unf_l.mean():.2f}; {int(unf.sum())} (move, input) effects, of which {int(unf.sum()) - sum(len(e) for e in eff)} "
          f"have no raw change. Below, the filtered counts: a sentence needs a raw direction.)")
    for name, m in (("all", np.ones(len(Bi), bool)), ("WHY-0 population, his games", srcB == "owner"),
                    ("WHY-0 population, Lichess", srcB == "lichess"), ("his moves on the copy", srcB == "his")):
        ix = np.where(m)[0]
        n_st = np.array([len(eff[i]) for i in ix])
        n_la = np.array([sum(e[4] for e in eff[i]) for i in ix])
        print(f"{name}: n {len(ix)}; with an effect (static) {np.mean(n_st > 0):.3f}, lasting {np.mean(n_la > 0):.3f}; "
              f"effects per move (static): mean {n_st.mean():.2f}, " +
              ", ".join(f"{k}: {np.mean(n_st == k) if k < 5 else np.mean(n_st >= 5):.3f}" for k in range(6)).replace("5:", "5+:") +
              f"; lasting: mean {n_la.mean():.2f}")
    for col, title in (("label", "label"), ("bphase", "phase (board)")):
        vals = np.array([items[i].get(col) for i in Bi])
        print(f"by {title}: " + "; ".join(
            f"{v} n {np.sum(vals == v)}, effect {np.mean([len(eff[i]) > 0 for i in np.where(vals == v)[0]]):.3f}, lasting "
            f"{np.mean([any(e[4] for e in eff[i]) for i in np.where(vals == v)[0]]):.3f}"
            for v, _ in Counter(vals).most_common(8)))
    cnt = Counter()
    cnt_l = Counter()
    disagree = Counter()
    for e_list in eff:
        for c, o, up, dv, la in e_list:
            k = (c, "own" if o else "their", "up" if up else "down")
            cnt[k] += 1
            cnt_l[k] += la
            conv = PH.CONVENTION[c] * (1 if up else -1) * (1 if o else -1)
            if np.sign(conv) != np.sign(dv):
                disagree[c] += 1
    print("\nwhich effects fire (static count, lasting count), the most common 40:")
    for k, v in cnt.most_common(40):
        print(f"  {k[0]} {k[1]} {k[2]}: {v}, lasting {cnt_l[k]}")
    print("by family (static): " + ", ".join(f"{K.FAMILY_NAMES[f]} {sum(v for k, v in cnt.items() if K.FAMILY[k[0]] == f)}"
                                              for f in K.FAMILY_NAMES))
    print("effects whose good/bad sign (the model's) disagrees with the concept's usual direction: " +
          (", ".join(f"{c} {v}" for c, v in disagree.most_common()) or "none"))
    # the other model beside it
    mo = main_["models"][other]
    ds2, _ = deltas(mo, Xb[Bi], Xa[Bi], Xe[Bi], sign[Bi])
    eff2 = [(np.abs(ds2[i]) >= tau) & (raw[i] != 0) for i in range(len(Bi))]
    print(f"\nbeside it, model {other} at the same tau: with an effect {np.mean([e.any() for e in eff2]):.3f}, "
          f"effects per move {np.mean([e.sum() for e in eff2]):.2f}")
    # sentences
    sent = []
    for i, e_list in enumerate(eff):
        la = [(c, o, up, dv) for c, o, up, dv, l_ in e_list if l_]
        s = PH.sentence(items[Bi[i]]["san"], la)
        sent.append(s)
    has = np.array([s is not None for s in sent])
    fam = Counter(K.FAMILY[s[1][0][0]] for s in sent if s)
    form = Counter(("trade-off" if " but " in s[0] else ("two" if " and " in s[0] else "one")) for s in sent if s)
    print(f"\n## Sentences: {has.sum()} of {len(Bi)} half-B moves have one ({has.mean():.3f}); forms {dict(form)}; "
          f"by the family of the first-named effect: " + ", ".join(f"{K.FAMILY_NAMES[f]} {v}" for f, v in fam.most_common()))
    out = []
    for i, s in enumerate(sent):
        if s:
            it = items[Bi[i]]
            out.append({"key": it["key"], "ply": it["ply"], "form": it["form"], "source": it["source"], "fen": it["fen"],
                        "uci": it["uci"], "san": it["san"], "sentence": s[0],
                        "named": [[c, o, up, round(dv, 4)] for c, o, up, dv in s[1]], "family": K.FAMILY[s[1][0][0]],
                        "stored_after": it["stored_after"], "label": it.get("label")})
    with open(C.DATA / "sentences_B.jsonl", "w") as f:
        for o in out:
            f.write(json.dumps(o) + "\n")
    rnd = random.Random(C.SEED)
    print("ten sentences at random (seed 20261202):")
    for o in rnd.sample(out, min(10, len(out))):
        print(f"  {o['key']} ply {o['ply']} ({o['form']}): {o['sentence']}")
    print(f"\nE measured in {time.time() - t0:.0f}s; load {os.getloadavg()}")
    json.dump({"tau": tau, "model": kind}, open(C.DATA / "effects_choice.json", "w"))


# ---------------------------------------------------------------- the markers' round

def numbered_line(fen, ucis):
    b = chess.Board(fen)
    parts = []
    for u in ucis:
        m = chess.Move.from_uci(u)
        if m not in b.legal_moves:
            break
        parts.append((f"{b.fullmove_number}." if b.turn == chess.WHITE else
                      (f"{b.fullmove_number}..." if not parts else "")) + b.san(m))
        b.push(m)
    return " ".join(parts)


def cmd_marks_build():
    from tools.eval0.concept_marks import board_text
    sents = [json.loads(line) for line in open(C.DATA / "sentences_B.jsonl")]
    sents.sort(key=lambda s: C.sha(f"eval0-marks:{s['key']}:{s['ply']}:{s['form']}"))
    per = defaultdict(list)
    used = set()
    for s in sents:
        if s["key"] in used or len(per[s["family"]]) >= 30:
            continue
        per[s["family"]].append(s)
        used.add(s["key"])
    chosen = [s for f in K.FAMILY_NAMES for s in per[f]]
    for i, s in enumerate(chosen, 1):
        s["id"] = f"E{i:03d}"
    with open(C.DATA / "effect_marks.key.jsonl", "w") as f:
        for s in chosen:
            f.write(json.dumps(s) + "\n")
    (C.SCRATCH / "effect_marks.set.txt").write_text("".join(
        f"{s['id']}\t{s['key']}\t{s['ply']}\t{s['form']}\t{s['uci']}\t{s['family']}\n" for s in chosen))
    parts = [chosen[i:i + 30] for i in range(0, len(chosen), 30)]
    for p, chunk in enumerate(parts, 1):
        txt = [f"EVAL-0 E, the markers' round, part {p} of {len(parts)}: {len(chunk)} items.\n"]
        for s in chunk:
            b = chess.Board(s["fen"])
            line = numbered_line(s["fen"], [s["uci"]] + s["stored_after"])
            txt.append(f"=== {s['id']}\nFEN: {s['fen']} ({'White' if b.turn else 'Black'} to move)\n{board_text(b)}\n"
                       f"The move: {s['san']}\nThe sentence: {s['sentence']}\n"
                       f"The engine's line from the move: {line}\n")
        (C.DATA / f"effect_marks.part{p}.txt").write_text("\n".join(txt))
    print(f"built: {len(chosen)} items in {len(parts)} parts; per family: " +
          ", ".join(f"{K.FAMILY_NAMES[f]} {len(per[f])}" for f in K.FAMILY_NAMES))


def cmd_marks_tally():
    from tools.eval0.concept_marks import wilson
    key = {json.loads(l)["id"]: json.loads(l) for l in open(C.DATA / "effect_marks.key.jsonl")}
    marks = defaultdict(dict)          # id -> marker -> (true, worth)
    for path in sorted(C.SCRATCH.glob("effect_marks/m*.p*.tsv")):
        mk = path.name.split(".")[0]
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and p[0].startswith("E"):
                marks[p[0]][mk] = (p[1].strip().lower(), p[2].strip().lower())
    print(f"marked items {len(marks)} of {len(key)}")
    fams = defaultdict(list)
    for i, s in key.items():
        fams[s["family"]].append(i)
    tot = [0, 0, 0, 0]
    for f in K.FAMILY_NAMES:
        ids = [i for i in fams.get(f, []) if len(marks[i]) >= 3]
        if not fams.get(f):
            continue
        t = sum(1 for i in ids if sum(v[0] == "yes" for v in marks[i].values()) >= 2)
        w = sum(1 for i in ids if sum(v[1] == "yes" for v in marks[i].values()) >= 2)
        ut = sum(1 for i in ids if all(v[0] == "yes" for v in marks[i].values()))
        uw = sum(1 for i in ids if all(v[1] == "yes" for v in marks[i].values()))
        wp = sum(1 for i in ids if sum(v[1] in ("yes", "partly") for v in marks[i].values()) >= 2)
        pm = defaultdict(lambda: [0, 0])
        for i in ids:
            for mk, v in marks[i].items():
                pm[mk][0] += v[0] == "yes"
                pm[mk][1] += v[1] == "yes"
        n = len(ids)
        tot[0] += n
        tot[1] += t
        tot[2] += w
        tot[3] += wp
        lt, ht = wilson(t, n)
        lw, hw = wilson(w, n)
        lp, hp = wilson(wp, n)
        print(f"{K.FAMILY_NAMES[f]:28s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{max(lt, 0):.3f}, {ht:.3f}] "
              f"(point {'>=' if t / n >= 0.90 else '<'} 0.90; lower bound {'>=' if lt >= 0.90 else '<'} 0.90)  "
              f"worth saying {w}/{n} = {w / n:.3f} [{max(lw, 0):.3f}, {hw:.3f}], yes or partly {wp}/{n} = {wp / n:.3f} "
              f"[{max(lp, 0):.3f}, {hp:.3f}]  unanimous true {ut}, worth {uw}  per marker true "
              f"{[pm[m][0] for m in sorted(pm)]} worth {[pm[m][1] for m in sorted(pm)]}")
    n, t, w, wp = tot
    lt, ht = wilson(t, n)
    lw, hw = wilson(w, n)
    lp, hp = wilson(wp, n)
    print(f"{'all':28s} n {n:3d}  true {t}/{n} = {t / n:.3f} [{lt:.3f}, {ht:.3f}]  worth saying {w}/{n} = {w / n:.3f} "
          f"[{lw:.3f}, {hw:.3f}], yes or partly {wp}/{n} = {wp / n:.3f} [{lp:.3f}, {hp:.3f}]")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "marks":
        {"build": cmd_marks_build, "tally": cmd_marks_tally}[a[1]]()
    else:
        {"moves": cmd_moves, "measure": cmd_measure}[a[0]](*(int(x) for x in a[1:]))
