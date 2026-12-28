"""SHIP-3 C2 (EXPLANATIONS.md "SHIP-3", V3): fresh Lichess games of a month no run has used, and which of them to analyse.

    python tools/ship3/fresh.py extract [rate=4]            # fresh_2026-06.jsonl: the dump's first part, QUIET-1's filters; no engine
    python tools/ship3/fresh.py screen K/N [games=20000]    # screen.K.jsonl: where the rules would speak, from depth-14 lines at Lichess's own evaluation drops
    python tools/ship3/fresh.py analyse [workers=2]         # the games of pick.txt, as QUIET-1 analysed its own: lichess_jun_analysed.jsonl

The app's Stockfish 18, one thread; two processes at most; each waits while a gate runs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.ship3 import common as S  # noqa: E402

K = S.K
DROP = 0.08                                     # a mistake is 0.10 by the app's own searches; Lichess's differ a little


def old_ids() -> tuple[set[str], dict]:
    """Every Lichess game id in an earlier run's game files (any month: a check on the check by month)."""
    from pathlib import Path
    out, n = set(), {}
    for p in sorted({*S.K.C.MAIN.glob(".work/*/*.jsonl"), *S.XP.glob("*/*.jsonl"), *S.XP.glob("*/fresh/*.jsonl")}):
        if S.DATA in p.parents or not any(w in p.name for w in ("fresh", "li_", "lichess", "games")):
            continue
        k = 0
        with open(p) as f:
            for x in f:
                i = x.find('"id":')
                if 0 <= i < 40:
                    got = x[i + 5:i + 30].split('"')
                    if len(got) > 1:
                        out.add(got[1])
                        k += 1
        if k:
            n[str(Path(p).relative_to(S.K.C.MAIN / ".work"))] = k
    return out, n


def extract(rate: int) -> int:
    from tools.pos1.extract_lichess import keep, parse_moves
    t0 = time.time()
    old, files = old_ids()
    proc = subprocess.Popen(["zstd", "-dcq", str(S.DUMP)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    n, dates, h = Counter(), set(), {}
    with open(S.FRESH, "w") as fo:
        for raw in proc.stdout:
            if not raw.endswith(b"\n"):
                break
            if raw[:1] == b"[":
                line = raw.decode("utf-8", "replace").rstrip("\n")
                sp = line.find(" ")
                h[line[1:sp]] = line[sp + 2:-2]
                continue
            if not raw[:1].isdigit():
                continue
            n["read"] += 1
            gid = h.get("Site", "").rsplit("/", 1)[-1]
            if b"%eval" in raw[:200] and int(K.order("ship3-sample", gid)[:6], 16) % rate == 0:
                sans, evs, clks = parse_moves(raw.decode("utf-8", "replace").rstrip("\n"))
                if keep(h, sans, evs, clks):
                    d = h.get("UTCDate", "")
                    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                        n["a BOT"] += 1
                    elif d[:7] != S.MONTH.replace("-", "."):
                        n["not of the month"] += 1
                    elif gid in old:
                        n["in an earlier run's file"] += 1
                    else:
                        dates.add(d)
                        n["kept"] += 1
                        # no account names: nothing here needs them
                        fo.write(json.dumps({"id": gid, "month": S.MONTH, "we": int(h["WhiteElo"]), "be": int(h["BlackElo"]), "tc": h["TimeControl"], "res": h.get("Result"),
                                             "term": h.get("Termination"), "san": sans, "ev": evs, "half": S.K.C.half(gid)}, separators=(",", ":")) + "\n")
            h = {}
    proc.kill()
    msg = (f"lichess {S.MONTH}, the dump's first {S.DUMP.stat().st_size / 2**20:.0f} MiB, {time.strftime('%F %T')}: {dict(n)}, 1 in {rate} by hash, played {min(dates)} to {max(dates)}; "
           f"{len(old):,} ids of {len(files)} earlier game files checked; {time.time() - t0:.0f} s")
    print(msg)
    S.SCRATCH.mkdir(parents=True, exist_ok=True)
    (S.SCRATCH / "extract.out").write_text(msg + "\n")
    return 0


def _wp(ev: str | None) -> float | None:
    from zugzwang.core.classification import win_prob
    if ev is None:
        return None
    if ev.startswith("#"):
        return win_prob(None, int(ev[1:])) if ev not in ("#0", "#-0") else None
    return win_prob(round(float(ev) * 100), None)


def screen(shard: str, limit: int) -> int:
    import chess

    from zugzwang.core.chain import item as IT
    from zugzwang.core.chain import prove as PR
    k, m = map(int, shard.split("/"))
    gs = sorted(S.rows(S.FRESH), key=lambda g: K.order("ship3-pick", g["id"]))[:limit]
    out = S.DATA / f"screen.{k}.jsonl"
    done = {r["id"] for r in S.rows(out)}
    eng, c, t0 = K.Engine(f"screen.{k}"), Counter(), time.time()
    eng.kept.clear()                              # (this shard's searches repeat nobody's)
    many = lambda b, q: eng.multi(b, q, PR.DEPTH)  # noqa: E731
    real = PR.Proof.held, PR.Proof.kept
    _doing[0] = PR.his_doing
    with open(out, "a") as f:
        for i, g in enumerate(gs):
            if i % m != k or g["id"] in done:
                continue
            S.wait_for_gate()
            b, boards, ucis = chess.Board(), [], []
            for s in g["san"]:
                boards.append(b.copy(stack=False))
                ucis.append(b.push_san(s).uci())
            wp = [0.5, *map(_wp, g["ev"])]
            hits = []
            for p, u in enumerate(ucis):
                if wp[p] is None or wp[p + 1] is None or p + 1 >= len(ucis) or (wp[p] - wp[p + 1]) * (1 if boards[p].turn else -1) < DROP:
                    continue
                c["drops"] += 1
                rest = [boards[p - 1].fen(), ucis[p - 1]] if p else None, ucis[p + 1], ucis[p + 2] if p + 2 < len(ucis) else None
                ds = _drafts(IT, boards[p], u, boards[p + 1], rest, lambda q: _look(eng, q))
                # (a loose piece and a fork on the first move are common: one game in three gives enough)
                # (from 18:39 on 2026-12-27 the near kinds had enough: only a chain, or one of the three rare near kinds, is looked at)
                if not ds or all(d["span"] == "near" and d["kind"] in ("takes", "fork", "skewer", "trap") for d in ds):
                    continue
                c["looks"] += 1
                x, y = eng.test(boards[p]), eng.test(boards[p + 1])
                if not x["pv"] or not y["pv"]:
                    continue
                it = {"fen": boards[p].fen(), "uci": u, "best": x["pv"][0], "pv": x["pv"], "after": y["pv"], "sb": [x["cp"], x["mate"]],
                      "sa": [None if y["cp"] is None else -y["cp"], None if y["mate"] is None else -y["mate"]], "prev": [boards[p - 1].fen(), ucis[p - 1]] if p else None,
                      "reply": ucis[p + 1], "reply_label": None, "reply_best": y["pv"][0], "next": ucis[p + 2] if p + 2 < len(ucis) else None}
                if not IT.drafts(it):
                    continue
                c["drafts"] += 1
                for way in ("now", "hold"):
                    if way == "hold":
                        _hold(PR)
                    o = IT.judge(it, many, eng.test)
                    PR.Proof.held, PR.Proof.kept = real
                    PR.his_doing = _doing[0]
                    if "sentence" in o:
                        hits.append([p, way, o["span"], o["kind"], o["role"], o["sentence"]])
                        c[way, o["span"], o["kind"]] += 1
                        break
            f.write(json.dumps({"id": g["id"], "hits": hits}) + "\n")
            f.flush()
            c["games"] += 1
            if c["games"] % 500 == 0:
                print(time.strftime("%T"), c["games"], f"{time.time() - t0:.0f} s", {str(q): v for q, v in c.items()}, flush=True)
            if len(eng.kept) > 20000:
                eng.kept.clear()
    eng.close()
    print(f"screen {shard}, {time.strftime('%F %T')}: { {str(q): v for q, v in c.items()} }; {eng.n} searches, {eng.seconds:.0f} s of engine, {time.time() - t0:.0f} s in all")
    return 0


def _look(eng, b) -> dict:
    s = (info := eng._go(b, 10, 5.0))["score"].relative
    return {"cp": s.score(), "mate": s.mate(), "pv": [q.uci() for q in info.get("pv", [])]}


def _drafts(IT, b, u, b1, rest, search) -> list[dict]:
    x, y = search(b), search(b1)
    if not x["pv"] or not y["pv"]:
        return []
    return IT.drafts({"fen": b.fen(), "uci": u, "best": x["pv"][0], "pv": x["pv"], "after": y["pv"], "sb": [x["cp"], x["mate"]],
                      "sa": [None if y["cp"] is None else -y["cp"], None if y["mate"] is None else -y["mate"]],
                      "prev": rest[0], "reply": rest[1], "reply_label": None, "reply_best": y["pv"][0], "next": rest[2]})


_doing: list = [None]


def _hold(PR) -> None:
    """The proof as review/scratch/chain1/hold_not_applied.patch has it (C3), for the screen alone."""
    import chess
    n = 12

    def held(self, b, ucis, need):
        return min(PR.settled(b, ucis[:1], self.x), PR.settled(b, ucis[:n], self.x)) - self.base >= need

    def kept(self, b, need):
        if b.is_game_over():
            return b.is_checkmate()
        for a in self.many(b, PR.ANSWERS):
            if a["mate"] is not None and a["mate"] < 0:
                continue
            if PR.settled(b, a["pv"][:n], self.x) - self.base < need:
                self.why = f"it comes back after {b.san(chess.Move.from_uci(a['pv'][0]))}"
                return False
        return True

    def doing(fen, uci, best, r, piece, upto, test, margin=None, itself=False):
        if not itself:
            return _doing[0](fen, uci, best, r, piece, upto, test, margin, itself)
        real, PR.V.null_board = PR.V.null_board, lambda _fen: None
        try:
            return _doing[0](fen, uci, best, r, piece, upto, test, margin, itself)
        finally:
            PR.V.null_board = real
    PR.Proof.held, PR.Proof.kept, PR.his_doing = held, kept, doing


def _init() -> None:
    from tools.concepts0 import analyse_lichess as A
    A._init()
    S.pid("fresh.py analyse stockfish", A.ENGINE.transport.get_pid())


def _one(g: dict) -> str:
    from tools.concepts0 import analyse_lichess as A
    S.wait_for_gate()
    return A.one(g)


def analyse(workers: int) -> int:
    from concurrent.futures import ProcessPoolExecutor
    want = set((S.DATA / "pick.txt").read_text().split())
    done = {r["id"] for r in S.rows(S.GAMES)}
    todo = [g for g in S.rows(S.FRESH) if g["id"] in want - done]
    print(f"{len(want)} games picked, {len(want & done)} done, {len(todo)} to analyse", flush=True)
    t0, err = time.time(), 0
    ex = ProcessPoolExecutor(min(2, workers), initializer=_init)
    with open(S.GAMES, "a") as f:
        for k, line in enumerate(ex.map(_one, todo, chunksize=1), 1):
            err += '"error"' in line[:60]
            f.write(line + "\n")
            f.flush()
            if k % 25 == 0 or k == len(todo):
                print(f"  {k}/{len(todo)} games, {time.time() - t0:.0f} s, {err} errors", flush=True)
    from tools.why0.common import finish
    finish(ex)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    raise SystemExit(extract(int(a[1]) if len(a) > 1 else 4) if a[0] == "extract" else screen(a[1], int(a[2]) if len(a) > 2 else 20000) if a[0] == "screen"
                     else analyse(int(a[1]) if len(a) > 1 else 2))
