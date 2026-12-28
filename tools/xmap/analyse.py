"""EXPLAIN-MAP B2-B6: the baseline, the strata, the ranked list and the coverage by family (EXPLANATIONS.md "EXPLAIN-MAP", E3-E12). No engine.

    python tools/xmap/analyse.py     # review/scratch/xmap/baseline.jsonl (+ .meta.json), b_map.out, b_map.json, b_games.set.txt

Every ranked figure and interval is half B's (E9): 1,000 game-bootstrap resamples, seed 20261225, 95 % percentiles.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.xmap import common as C  # noqa: E402

MIN_GAMES = 30         # E10
RANK_GAP = 5
GROUPS = (("his", "his", "his moves"), ("lichess", "mover", "Lichess's movers"), ("his", "opponent", "his opponents' moves"))


def shown(r: dict, why: str | None) -> tuple[list[str], list[str]]:
    """What MoveCard.svelte leaves on the screen: (families, texts). "Why it works now" takes the sentence's place, its grey line
    and the "what the move does" line; the descriptions stay wherever the sidecar sent no card."""
    fams, texts = [], []
    if why:
        fams.append("why_now")
        texts.append(why)
    elif r["card"]:
        fams.append(r["card"])
        texts += [t for t in (r["card_text"], r["grey"]) if t]
    if r["effects"] and not why:
        fams.append("effects")
        texts.append(r["effects"])
    if r["compared"]:
        fams.append("compared")
        texts += [t for _k, t in r["compared"]]
    return fams, texts


def cell(r: dict) -> tuple:
    return (r["label"], r["phase"], "tactical" if r["tactical"] else "quiet")


def baseline() -> list[dict]:
    decided = {(x["corpus"], x["key"], x["ply"]): x.get("sentence") for x in C.rows(C.DATA / "whynow_decided.jsonl")}
    tac = C.tactic()
    adj = {(x["corpus"], x["key"], x["ply"]): x["adjacent"] for x in C.rows(C.ADJACENT)}
    out = []
    for r in C.rows(C.SAID):
        w = r["why_now"]
        k = (r["corpus"], r["key"], r["ply"])
        why = None if not w else w["said"] if w["decided"] else decided[k]
        fams, texts = shown(r, why)
        out.append({"corpus": r["corpus"], "key": r["key"], "ply": r["ply"], "half": "AB"[r["half"]], "label": r["label"], "phase": r["phase"],
                    "whose": r["whose"], "colour": r["colour"], "tactical": bool(tac[k]), "tc": r["tc"], "band": r.get("band"),
                    "loss": r["loss"], "families": fams, "rule": r["rule"] if "rules" in fams else None, "silent": not fams,
                    "no_reason": not any(f in C.SENTENCE for f in fams), "text": C.text_hash(texts),
                    "adjacent": adj[k] if why else "not checkable" if r["card"] == "rules" and r["adjacent"] == "holds" and r["rule"] not in C.CHECKED_RULES
                    else r["adjacent"],
                    "website_adds": bool(r["cost"] and r["cost"]["how"] == "at once"),
                    "dev_adds": None if r["cost"] and r["cost"]["how"] == "not known" else bool(r["cost"]), "plan_would": bool(r["plan"])})
    return out


def boot(rows: list[dict], keyer, total_rows: list[dict]) -> dict:
    """Per stratum: the counts, the points, and the intervals by game. *total_rows*: the corpus's moves the shares are of."""
    import numpy as np
    games = {k: i for i, k in enumerate(sorted({r["key"] for r in total_rows}))}
    names = sorted({k for r in rows if (k := keyer(r)) is not None}, key=str)
    ix = {k: i for i, k in enumerate(names)}
    G, K = len(games), len(names)
    a = {f: np.zeros((G, K)) for f in ("n", "ns", "p", "ps", "pr")}
    T = np.zeros(G)
    for r in total_rows:
        T[games[r["key"]]] += r["loss"] or 0.0
    fam = defaultdict(Counter)
    pf = defaultdict(Counter)
    for r in rows:
        k = keyer(r)
        if k is None:
            continue
        g, c, p = games[r["key"]], ix[k], r["loss"] or 0.0
        a["n"][g, c] += 1
        a["p"][g, c] += p
        if r["silent"]:
            a["ns"][g, c] += 1
            a["ps"][g, c] += p
        if r["no_reason"]:
            a["pr"][g, c] += p
        for f in r["families"]:
            fam[k][f] += 1
            pf[k][f] += p
    rng = np.random.default_rng(C.SEED)
    W = rng.multinomial(G, np.full(G, 1 / G), size=C.N_BOOT).astype(float)
    s = {f: W @ v for f, v in a.items()}
    t = (W @ T)[:, None]

    def ci(num, den):
        with np.errstate(divide="ignore", invalid="ignore"):
            x = np.where(den > 0, num / den, np.nan)
        return [[round(float(v), 5) for v in np.nanpercentile(x[:, i], [2.5, 97.5])] if np.isfinite(x[:, i]).any() else [None, None] for i in range(K)]
    share, sm, sp = ci(s["ps"], np.broadcast_to(t, s["ps"].shape)), ci(s["ns"], s["n"]), ci(s["ps"], s["p"])
    allp = ci(s["p"], np.broadcast_to(t, s["p"].shape))
    out = {}
    for k in names:
        i = ix[k]
        n, ns, p, ps, pr = (float(a[f][:, i].sum()) for f in ("n", "ns", "p", "ps", "pr"))
        out[k] = {"moves": int(n), "games": int((a["n"][:, i] > 0).sum()), "points": round(p, 3), "points_share": round(p / T.sum(), 5), "points_share_ci": allp[i],
                  "silent_moves": int(ns), "silent_moves_share": round(ns / n, 5), "silent_moves_ci": sm[i], "silent_points": round(ps, 3),
                  "silent_points_share_of_cell": round(ps / p, 5) if p else None, "silent_points_ci": sp[i],
                  "silent_share_of_all": round(ps / T.sum(), 5), "silent_share_of_all_ci": share[i], "no_reason_points": round(pr, 3),
                  "no_reason_share_of_cell": round(pr / p, 5) if p else None,
                  "families": dict(fam[k].most_common()), "family_points": {f: round(v, 3) for f, v in pf[k].most_common()}}
    return out


def pct(x, d=1):
    return "-" if x is None else f"{100 * x:.{d}f}"


def rng(ci, d=1):
    return "[-]" if ci is None or ci[0] is None else f"[{100 * ci[0]:.{d}f}, {100 * ci[1]:.{d}f}]"


def table(title: str, d: dict, order=None, top: int | None = None) -> list[str]:
    ks = order or sorted(d, key=lambda k: -d[k]["silent_points"])
    out = ["", f"-- {title}", "stratum | moves | games | points | % of all points | silent moves % [95 %] | silent points | % of its points silent [95 %] | "
           "% of ALL points lost here while silent [95 %] | no reason, % of its points | who speaks (moves)"]
    for k in ks[:top]:
        x = d[k]
        name = " / ".join(k) if isinstance(k, tuple) else str(k)
        out.append(f"{name} | {x['moves']} | {x['games']}{' (under 30)' if x['games'] < MIN_GAMES else ''} | {x['points']:.1f} | {pct(x['points_share'])} | "
                   f"{pct(x['silent_moves_share'])} {rng(x['silent_moves_ci'])} | {x['silent_points']:.1f} | {pct(x['silent_points_share_of_cell'])} "
                   f"{rng(x['silent_points_ci'])} | {pct(x['silent_share_of_all'], 2)} {rng(x['silent_share_of_all_ci'], 2)} | {pct(x['no_reason_share_of_cell'])} | "
                   + ", ".join(f"{f} {n}" for f, n in x["families"].items()))
    return out


def ranks(d: dict) -> dict:
    ks = sorted((k for k in d if k[0] != "book" and d[k]["games"] >= MIN_GAMES), key=lambda k: -d[k]["silent_points"])
    return {k: i for i, k in enumerate(ks, 1)}


def left_out() -> str:
    """E1: the copy's games with no run to read (say.py's query never sees them)."""
    import sqlite3

    from tools.xmap import say
    con = sqlite3.connect(f"file:{C.COPY}?mode=ro&immutable=1", uri=True)
    n = con.execute("SELECT count(*) FROM games").fetchone()[0]
    none = con.execute("SELECT count(*) FROM games g WHERE NOT EXISTS (SELECT 1 FROM analysis_runs r WHERE r.game_id = g.id AND r.completed_at IS NOT NULL)").fetchone()[0]
    con.close()
    seen = len(say.his_runs())
    return f"his games in the copy: {n}; left out with no complete run {none}, with only a non-standard run {n - seen - none}, and what b_say.out counts"


def main() -> int:
    C.as_packaged()
    from zugzwang import config
    head = subprocess.run(["git", "-C", str(C.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    say = (C.SCRATCH / "b_say.out").read_text().splitlines()
    measured = say[0].split("commit ")[1].rstrip(")")
    rows = baseline()
    C.SCRATCH.mkdir(parents=True, exist_ok=True)
    with open(C.BASELINE, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    sha = hashlib.sha256(C.BASELINE.read_bytes()).hexdigest()
    copy = json.loads(C.COPY_JSON.read_text())
    meta = {"copy_sha256": copy["sha256"], "lichess_sha256": hashlib.sha256(C.LICHESS.read_bytes()).hexdigest(), "code": measured, "tool_commit": head[:12], "tools_changed_since": subprocess.run(["git", "-C", str(C.ROOT), "status", "--porcelain", "--", "tools/xmap"],
                                                                      capture_output=True, text=True).stdout.split(),
            "switches": {**json.loads(say[2].split(": ", 1)[1]), "ONLY_MOVE_AVOIDS_MATE": config.ONLY_MOVE_AVOIDS_MATE}, "made_at": time.strftime("%Y-%m-%d %H:%M"), "rows": len(rows), "sha256": sha}
    C.BASELINE.with_suffix(".meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    out = [f"== EXPLAIN-MAP B: the map ({meta['made_at']}); what is said measured at commit {measured}; {len(rows)} moves; baseline sha256 {sha}", left_out(),
           "\"tactical\" is E8 as changed once: the markers agreed with it on 25 of 30, one short of the bar of 26 (b_tac_r2.out); b_shape.out has the ranking under both definitions"]
    js: dict = {"meta": meta}
    ranked: dict = {}
    for corpus, whose, name in GROUPS:
        for part, keep in (("half B", lambda r: r["half"] == "B"), ("both halves", lambda r: True)):
            sub = [r for r in rows if r["corpus"] == corpus and r["whose"] == whose and keep(r)]
            nl = sum(1 for r in sub if r["loss"] is None)
            al = boot(sub, lambda r: "all moves", sub)
            nb = boot(sub, lambda r: "without book moves" if not r["label"] == "book" else None, sub)
            out += [f"", f"######## {name}, {part}: {len(sub)} moves, {len({r['key'] for r in sub})} games, {nl} with no loss (a score missing)"]
            out += table("all", {**al, **nb})
            if part == "both halves":
                js.setdefault(name, {})["all, both halves"] = al["all moves"]
                continue
            cells = boot(sub, cell, sub)
            rk = ranks(cells)
            ranked[name] = (cells, rk)
            out += table("RANKED cells: label / phase / tactical or quiet, by points lost while silent (book apart)", cells, sorted(rk, key=rk.get))
            out += table("cells under 30 games, not ranked, and the book", cells, [k for k in sorted(cells) if k not in rk])
            cuts = {"label": lambda r: r["label"], "phase": lambda r: r["phase"], "tactical or quiet": lambda r: "tactical" if r["tactical"] else "quiet",
                    "label x tactical or quiet": lambda r: (r["label"], "tactical" if r["tactical"] else "quiet"),
                    "time control": lambda r: r["tc"], "colour of the mover": lambda r: r["colour"], "rating band": lambda r: r["band"],
                    "phase x tactical or quiet": lambda r: (r["phase"], "tactical" if r["tactical"] else "quiet")}
            j = js.setdefault(name, {})
            j["all"], j["without book"] = al["all moves"], nb["without book moves"]
            j["cells"] = {" / ".join(k): {**v, "rank": rk.get(k)} for k, v in cells.items()}
            for cn, fn in cuts.items():
                got = boot(sub, fn, sub)
                if got:
                    out += table(cn, got)
                    j[cn] = {" / ".join(k) if isinstance(k, tuple) else k: v for k, v in got.items()}
            fams = Counter(f for r in sub for f in r["families"])
            fp = Counter()
            for r in sub:
                for f in r["families"]:
                    fp[f] += r["loss"] or 0
            rules = Counter(r["rule"] for r in sub if r["rule"])
            T = sum(r["loss"] or 0 for r in sub)
            out += ["", f"-- coverage by family ({name}, half B): family | moves | % of moves | points lost on them | % of all points"]
            out += [f"{f} | {n} | {pct(n / len(sub), 2)} | {fp[f]:.1f} | {pct(fp[f] / T, 2)}" for f, n in fams.most_common()]
            out += ["rules, by kind: " + ", ".join(f"{k} {n}" for k, n in rules.most_common())]
            j["families"] = {f: {"moves": n, "points": round(fp[f], 3)} for f, n in fams.items()}
            j["rules"] = dict(rules)
            apart = {"website adds a cost text at once": [r for r in sub if r["website_adds"]], "a dev build adds a cost text (stored reads)": [r for r in sub if r["dev_adds"]],
                     "a dev build may add one (not known)": [r for r in sub if r["dev_adds"] is None], "the plan line would speak (POS_PLANS)": [r for r in sub if r["plan_would"]]}
            out += ["", "-- apart (E4): what | moves | of them silent today | points lost on those silent ones"]
            for k, v in apart.items():
                si = [r for r in v if r["silent"]]
                out.append(f"{k} | {len(v)} | {len(si)} | {sum(r['loss'] or 0 for r in si):.1f}")
                j.setdefault("apart", {})[k] = [len(v), len(si), round(sum(r["loss"] or 0 for r in si), 3)]
    (hc, hr), (lc, lr) = ranked["his moves"], ranked["Lichess's movers"]
    out += ["", "######## His moves and Lichess's movers side by side (half B): cell | his rank | his % of all points, silent [95 %] | silent per 100 moves | "
            "Lichess rank | its % [95 %] | silent per 100 moves | disagree"]
    out += ["disagree (E10): the intervals of the share of ALL lost points lost here while silent do not overlap; \"whole cell\": the same for the cell's whole share, spoken or silent; "
            "a rank gap of 5 or more, ranked again over the cells ranked on both sides (the rank columns are each side's own). A cell under 30 games on a side is not compared."]
    both = [k for k in hr if k in lr]
    hb, lb = ({k: i for i, k in enumerate(sorted(both, key=x.get), 1)} for x in (hr, lr))
    nh, nl = js["his moves"]["all"]["moves"], js["Lichess's movers"]["all"]["moves"]
    js["side"] = []
    for k in sorted(set(hr) | set(lr), key=lambda k: hr.get(k, 999)):
        h, li = hc.get(k), lc.get(k)
        why = []
        if k in hb:
            for f, name in (("silent_share_of_all_ci", "intervals apart"), ("points_share_ci", "whole cell's intervals apart")):
                a, b = h[f], li[f]
                if a[0] > b[1] or b[0] > a[1]:
                    why.append(name)
            if abs(hb[k] - lb[k]) >= RANK_GAP:
                why.append(f"rank {hb[k]} against {lb[k]} of the {len(both)} shared")
        elif h and li:
            why.append(f"not compared: {h['games']} games against {li['games']}")
        out.append(f"{' / '.join(k)} | {hr.get(k, '-')} | {pct(h['silent_share_of_all'], 2) if h else '-'} {rng(h['silent_share_of_all_ci'], 2) if h else ''} | "
                   f"{100 * h['silent_points'] / nh if h else 0:.3f} | {lr.get(k, '-')} | {pct(li['silent_share_of_all'], 2) if li else '-'} "
                   f"{rng(li['silent_share_of_all_ci'], 2) if li else ''} | {100 * li['silent_points'] / nl if li else 0:.3f} | {'; '.join(why)}")
        js["side"].append({"cell": " / ".join(k), "his": hr.get(k), "lichess": lr.get(k), "disagree": why})
    out += ["", "######## The adjacent-ply check (E11), both halves: corpus | family | said | holds | contradicted | not checkable",
            "Tested: a rule sentence naming a capture (hangs_piece, ignored_threat), and the opponent's first reply in a shown line that starts with the move played. "
            "For the rules 0 contradicted is so by construction: the app drops a contradicted finding with this same test before it is shown. "
            "Where the shown reply is the next move's own stored best (nearly all of why_now and engine_line: check-B.md, round 2) the test cannot fail either: "
            "read \"holds\" as \"nothing stored contradicts it\", not as evidence; the markers (b_true.out) are the evidence."]
    adj: dict = defaultdict(Counter)
    for r in rows:
        for f in r["families"]:
            v = r["adjacent"] if f in C.SENTENCE else "not checkable"
            adj[(r["corpus"], f)][v if v in ("holds", "not checkable") else "contradicted"] += 1
    js["adjacent"] = {}
    for k in sorted(adj):
        c = adj[k]
        out.append(f"{k[0]} | {k[1]} | {sum(c.values())} | {c['holds']} | {c['contradicted']} | {c['not checkable']}")
        js["adjacent"][" / ".join(k)] = dict(c)
    bad = [r for r in rows if r["adjacent"] not in (None, "holds", "not checkable")]
    out += [f"  contradicted: {r['corpus']} {r['key']} ply {r['ply']} {r['families'][0]}: {r['adjacent']}" for r in bad[:60]]
    (C.SCRATCH / "b_map.out").write_text("\n".join(out) + "\n")
    (C.SCRATCH / "b_map.json").write_text(json.dumps(js, indent=1) + "\n")
    (C.SCRATCH / "b_games.set.txt").write_text("".join(f"{c}\t{k}\t{h}\n" for c, k, h in sorted({(r["corpus"], r["key"], r["half"]) for r in rows})))
    print("\n".join(out[:60]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
