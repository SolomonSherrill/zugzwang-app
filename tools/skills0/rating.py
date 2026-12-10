"""SKILLS-0 C (COACH.md "SKILLS-0", S7.5-S7.8): a rating per area from the ladder pass (rating_pass.py's c_rows.jsonl.gz). No engine.

    python tools/skills0/rating.py        # review/scratch/skills0/c_rating.out, c_positions.set.txt.gz; .work/skills0/c_rating.json

Per area (S7.5, a position may be in several): his mean loss and the ladder's mean expected loss per rung; the Δ where they meet (the
first crossing scanning up from the lowest rung, linear between rungs; off the ladder: no number); the figure on the Chess.com blitz scale
(the mean over the area's positions of the Chess.com rating whose Lichess equivalent is his converted rating + Δ, the app's table read
backwards, extended linearly off its ends); the Lichess figure; a game bootstrap range; each half's Δ; the checks (S7.7).
"""
from __future__ import annotations

import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import numpy as np  # noqa: E402

from tools.skills0 import common as C  # noqa: E402
from tools.skills0.rating_pass import LADDER, THREAT  # noqa: E402

CHECK_MARGIN = 100        # S7.7 (i), Chess.com points
MAX_WIDTH = 300           # S7.7 (ii)
MIN_POSITIONS, MIN_GAMES = 150, 30
ROUND = 25                # S7.8
AREAS = ("all", "time", "tactics", "defending", "openings", "endgames", "converting", "worse", "attacking", "positional")
NAMES = {"all": "All his positions (the check)", "time": "Time", "tactics": "Tactics", "defending": "Defending", "openings": "Openings",
         "endgames": "Endgames", "converting": "Converting won positions", "worse": "Defending worse positions",
         "attacking": "Attacking", "positional": "Positional play"}


def in_area(r: dict, a: str) -> bool:
    """S7.5."""
    threat = r["check"] or (r["null_drop"] is not None and r["null_drop"] >= THREAT)
    if a == "all":
        return True
    if a == "time":
        return bool(r["time_low"])
    if a == "tactics":
        return bool(r["shot"])
    if a == "defending":
        return bool(threat)
    if a == "openings":
        return r["phase"] == "opening"
    if a == "endgames":
        return r["phase"] == "endgame"
    if a == "converting":
        return r["wp_stored"] >= 0.70
    if a == "worse":
        return r["wp_stored"] < 0.30
    if a == "attacking":
        return bool(r["at_king"])
    if a == "positional":
        return r["phase"] == "middlegame" and 0.30 <= r["wp_stored"] < 0.70 and not r["shot"] and not threat and not r["at_king"]
    raise ValueError(a)


def crossing(E: np.ndarray, his: float, ladder=LADDER) -> float | None:
    """S7.6: the Δ where the expected loss E (per rung, rising Δ) first falls to his loss, linear between rungs; None off the ladder."""
    if not np.isfinite(his) or E[0] <= his:
        return None
    for k in range(1, len(ladder)):
        if E[k] <= his:
            e0, e1 = E[k - 1], E[k]
            t = (e0 - his) / (e0 - e1) if e0 != e1 else 0.0
            return ladder[k - 1] + t * (ladder[k] - ladder[k - 1])
    return None


_ROWS = None


def table_rows() -> tuple[list[float], list[float]]:
    """The app's ChessGoals table, blitz: (Lichess, Chess.com), each rising."""
    global _ROWS
    if _ROWS is None:
        from zugzwang.core.friends.rating_compare import table
        rows = table()["rows"]
        _ROWS = ([r["lichess_blitz"] for r in rows], [r["chesscom_blitz"] for r in rows])
    return _ROWS


def to_chesscom(lichess: float) -> tuple[float, bool]:
    """S7.6: the Chess.com blitz rating whose Lichess equivalent is *lichess*: linear between the table's rows, extended linearly from
    the end rows off the table (the second value says so)."""
    xs, ys = table_rows()
    if lichess < xs[0]:
        return ys[0] + (lichess - xs[0]) * (ys[1] - ys[0]) / (xs[1] - xs[0]), True
    if lichess > xs[-1]:
        return ys[-1] + (lichess - xs[-1]) * (ys[-1] - ys[-2]) / (xs[-1] - xs[-2]), True
    return float(np.interp(lichess, xs, ys)), False


def rnd(x: float) -> int:
    return int(ROUND * round(x / ROUND))


def main() -> int:
    rows = [json.loads(line) for line in gzip.open(C.DATA / "c_rows.jsonl.gz", "rt")]
    games = sorted({r["key"] for r in rows})
    gi = {k: i for i, k in enumerate(games)}
    nG, nR = len(games), len(LADDER)
    me_l = np.zeros(nG)
    me_raw = np.zeros(nG)
    half = np.zeros(nG, dtype=int)
    for r in rows:
        me_l[gi[r["key"]]], me_raw[gi[r["key"]]], half[gi[r["key"]]] = r["me_l"], r["me_raw"], r["half"]
    rng = np.random.default_rng(C.SEED)
    W = np.zeros((C.N_BOOT, nG))
    for b in range(C.N_BOOT):
        W[b] = np.bincount(rng.integers(0, nG, nG), minlength=nG)
    unc = np.array([[1 - m for m in r["mass"]] for r in rows])
    out = [f"SKILLS-0 C: a rating per area (S7). Sample: {nG:,} of his Chess.com blitz games since 2026-06-09 (the pass ran S7.9's "
           f"budget of games; those with no move of his out of the book give no position), {len(rows):,} positions (his moves not in the book). Ladder (Lichess points added to his converted rating): {', '.join(f'{d:+d}' for d in LADDER)}. "
           f"Maia's probability left uncovered by the candidates, mean per rung: "
           + ", ".join(f"{x:.3f}" for x in unc.mean(axis=0)) + f"; at most {unc.max():.3f}.",
           f"Bootstrap: {C.N_BOOT} resamples of games, seed {C.SEED}. His Chess.com blitz rating in these games: mean over positions "
           f"{np.mean([r['me_raw'] for r in rows]):.1f} (games' range {int(me_raw.min())} to {int(me_raw.max())}).", ""]
    res = {}
    ladder_lines = ["The ladder: the mean expected loss per rung, and his mean loss, per area (positions / games):"]
    for a in AREAS:
        sel = [r for r in rows if in_area(r, a)]
        n_pos = len(sel)
        gset = sorted({r["key"] for r in sel})
        Sh = np.zeros(nG)
        SE = np.zeros((nG, nR))
        N = np.zeros(nG)
        for r in sel:
            i = gi[r["key"]]
            Sh[i] += r["his_loss"]
            SE[i] += np.array([e if e is not None else np.nan for e in r["exp"]])
            N[i] += 1
        his = Sh.sum() / max(1, N.sum())
        if a == "all":
            NALL = N.copy()
        E = SE.sum(axis=0) / max(1, N.sum())
        ladder_lines.append(f"  {NAMES[a]:32s} ({n_pos:5d} / {len(gset):4d}) his {his:.4f}  E: " + " ".join(f"{e:.4f}" for e in E))
        d = crossing(E, his)

        def figure(delta, w=None):
            if delta is None:
                return None
            ww = N if w is None else N * w
            if ww.sum() == 0:
                return None
            vals = np.array([to_chesscom(me_l[i] + delta)[0] for i in range(nG)])
            return float((vals * ww).sum() / ww.sum())
        fig = figure(d)
        lich = float((me_l * N).sum() / N.sum() + d) if d is not None and N.sum() else None
        real = float((me_raw * N).sum() / N.sum()) if N.sum() else None
        off_table = sum(1 for r in sel if d is not None and to_chesscom(r["me_l"] + d)[1])
        bd, bf = [], []
        for b in range(C.N_BOOT):
            w = W[b]
            nn = (N * w).sum()
            if nn == 0:
                continue
            hb = (Sh * w).sum() / nn
            Eb = (SE * w[:, None]).sum(axis=0) / nn
            db = crossing(Eb, hb)
            bd.append(np.nan if db is None else db)
            bf.append(np.nan if db is None else figure(db, w))
        bd, bf = np.array(bd), np.array(bf)
        off = np.isnan(bd).mean() if len(bd) else 1.0
        lo = float(np.nanpercentile(bf, 2.5)) if np.isfinite(bf).any() else None
        hi = float(np.nanpercentile(bf, 97.5)) if np.isfinite(bf).any() else None
        halves = {}
        for h in (0, 1):
            m = (half == h).astype(float)
            nn = (N * m).sum()
            halves[h] = crossing((SE * m[:, None]).sum(axis=0) / nn, (Sh * m).sum() / nn) if nn else None
        res[a] = {"name": NAMES[a], "positions": n_pos, "games": len(gset), "his": his, "E": E.tolist(), "delta": d, "figure": fig,
                  "lichess": lich, "real": real, "lo": lo, "hi": hi, "off_ladder_resamples": float(off), "half_A": halves[0],
                  "half_B": halves[1], "off_table": off_table, "_bd": bd, "boot_delta": [float(np.nanpercentile(bd, 2.5)) if np.isfinite(bd).any() else None,
                                                                              float(np.nanpercentile(bd, 97.5)) if np.isfinite(bd).any() else None]}
    # S7.7 the checks
    al = res["all"]
    check_ok = al["figure"] is not None and abs(al["figure"] - al["real"]) <= CHECK_MARGIN
    out.append(f"S7.7 (i), the check: over all {al['positions']:,} positions the method gives Δ = "
               + (f"{al['delta']:+.1f} Lichess points, the figure {al['figure']:.1f} on the Chess.com blitz scale" if al["delta"] is not None
                  else "no crossing (off the ladder)")
               + f", against his real rating {al['real']:.1f} (mean over the same positions): "
               + (f"a difference of {al['figure'] - al['real']:+.1f}, " if al["figure"] is not None else "")
               + f"margin {CHECK_MARGIN}: {'PASSES' if check_ok else 'FAILS'}.")
    out.append("")
    # S7.7: when the check fails, an area's offset is its Δ̂ less the all-positions Δ̂, in Chess.com points at his rating's place on
    # the table (the slope there: his converted Lichess rating, the mean over all positions); its range from the same resamples, paired
    his_l = float((me_l * NALL).sum() / NALL.sum())
    slope = (to_chesscom(his_l + 0.5)[0] - to_chesscom(his_l - 0.5)[0])
    out.append(f"S7.7, the offsets (used when the check fails): Chess.com points per Lichess point at his place on the table (Lichess "
               f"{his_l:.1f}): {slope:.4f}.")
    out.append("")
    out.append(f"{'area':32s} {'positions':>9s} {'games':>6s} {'his loss':>8s} {'Δ':>8s} {'Chess.com [95 %]':>26s} {'Lichess':>8s} "
               f"{'half A Δ':>9s} {'half B Δ':>9s} {'off':>5s}  {'offset [95 %]':>22s}  shown")
    for a in AREAS:
        r = res[a]
        width = (r["hi"] - r["lo"]) if r["lo"] is not None and r["hi"] is not None else None
        owidth = None
        if a != "all" and r["delta"] is not None and res["all"]["delta"] is not None:
            r["offset_cc"] = (r["delta"] - res["all"]["delta"]) * slope
            ob = (r["_bd"] - res["all"]["_bd"]) * slope
            if np.isfinite(ob).any():
                r["off_lo"], r["off_hi"] = float(np.nanpercentile(ob, 2.5)), float(np.nanpercentile(ob, 97.5))
                owidth = r["off_hi"] - r["off_lo"]
        reason = None
        if r["positions"] < MIN_POSITIONS or r["games"] < MIN_GAMES:
            reason = f"fewer than {MIN_POSITIONS} positions or {MIN_GAMES} games"
        elif r["delta"] is None:
            reason = "off the ladder"
        elif r["off_ladder_resamples"] > 0.025 or width is None:
            reason = f"the range runs off the ladder ({100 * r['off_ladder_resamples']:.1f} % of resamples)"
        elif width > MAX_WIDTH:
            reason = f"the range is {width:.0f} wide (over {MAX_WIDTH})"
        elif not check_ok and a != "all" and (owidth is None or owidth > MAX_WIDTH):
            # S7.7′: when the check fails, both the area's range (S7.6) and its offset's own must be within 300
            reason = f"the offset's range is {owidth:.0f} wide (over {MAX_WIDTH})" if owidth is not None else "no offset range"
        r["shown"] = reason is None
        r["why_not"] = reason
        if check_ok:
            r["say"] = (f"plays like ≈{rnd(r['figure'])}, between {rnd(r['lo'])} and {rnd(r['hi'])}" if reason is None
                        else "not enough of your games yet")
        else:
            if reason is None and a != "all":
                r["offset"] = r["offset_cc"]
            r["say"] = (f"{abs(rnd(r['offset']))} {'above' if r['offset'] >= 0 else 'below'} your overall level (range "
                        f"{rnd(r['off_lo']):+d} to {rnd(r['off_hi']):+d})" if r.get("offset") is not None
                        else "his overall level: the check failed, so no area's figure is shown as a rating" if a == "all"
                        else "not enough of your games yet")
        fmt = (lambda v: f"{v:+.1f}" if v is not None else "  none")
        rng_s = f"{r['figure']:.1f} [{r['lo']:.1f}, {r['hi']:.1f}]" if r["figure"] is not None and r["lo"] is not None else "none"
        off_s = (f"{r['offset_cc']:+.1f} [{r['off_lo']:+.1f}, {r['off_hi']:+.1f}]" if r.get("off_lo") is not None else "")
        out.append(f"{r['name']:32s} {r['positions']:9d} {r['games']:6d} {r['his']:8.4f} {fmt(r['delta']):>8s} {rng_s:>26s} "
                   f"{(f'{r[chr(108) + 'ichess']:.0f}' if r['lichess'] is not None else 'none'):>8s} {fmt(r['half_A']):>9s} {fmt(r['half_B']):>9s} "
                   f"{100 * r['off_ladder_resamples']:4.1f}%  {off_s:>22s}  {('yes: ' + r['say']) if reason is None else 'no: ' + reason}")
    out += ["", *ladder_lines, "",
            "(Δ: Lichess points added to his converted rating where the players Maia models lose what he loses; 'off': the share of "
            "bootstrap resamples with no crossing on the ladder; positions whose figure needed the table extended: "
            + ", ".join(f"{a} {res[a]['off_table']}" for a in AREAS) + ".)"]
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    (C.SCRATCH / "c_rating.out").write_text("\n".join(out) + "\n")
    with gzip.open(C.SCRATCH / "c_positions.set.txt.gz", "wt") as f:
        f.write("# platform key, ply, his loss, the areas (S7.5)\n")
        for r in rows:
            f.write(f"{r['key']}\t{r['ply']}\t{r['his_loss']:.6f}\t{','.join(a for a in AREAS[1:] if in_area(r, a))}\n")
    for r in res.values():
        r.pop("_bd", None)
    (C.DATA / "c_rating.json").write_text(json.dumps({"check_ok": check_ok, "areas": res, "ladder": list(LADDER)}, indent=1,
                                                      default=float))
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
