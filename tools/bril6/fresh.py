"""BRIL-6 F (R12): M's fresh check on Lichess's May 2026 games, a month no earlier run used.

    python tools/bril6/fresh.py extract <part.pgn.zst>      # .work/xp/BRIL-6/fresh/games.jsonl: the games kept, in the seeded order
    python tools/bril6/fresh.py board                       # .../cands.jsonl: the moves the board alone lets through (R3; Q9's 2 to 4), no engine
    python tools/bril6/fresh.py engine                      # .../found.jsonl: M whole on them, two one-thread engines; stops at 36 firing or 3 engine-hours
    python tools/bril6/fresh.py list                        # his twelve, and the count of the mates threatened by kind

The part is the month's file from its start (a byte range), so its games are the month's first. Each move is run through the app's own review
loop (analysis.analyze_game_plies) from the position before it, over it and the two moves after it: the depth-14 searches the review makes
there, then the depth-22 ones M asks for."""
from __future__ import annotations

import json
import multiprocessing as mp
import re
import subprocess
import sys
import time
from collections import Counter

from kit import B5, D5, L, OUT, WORK, now

import chess
import chess.pgn

from zugzwang.core.analysis import analyze_game_plies

F = WORK / "fresh"
GAMES, CANDS, FOUND = F / "games.jsonl", F / "cands.jsonl", F / "found.jsonl"
MONTH = "2026-05"
CONTROLS = {"60+0", "180+0", "300+0", "600+0", "180+2", "120+1", "600+5", "900+10"}
BANDS = ((400, 999), (1000, 1299), (1300, 1600))
STOP_AT, STOP_S = 36, 3 * 3600
TOKEN = re.compile(r"\{[^}]*\}|\d+\.+|\S+")


def earlier_ids() -> set[str]:
    """Every eight-character Lichess id named in an earlier run's data (.work's .jsonl and .tsv files but this run's) or in review/."""
    main = B5.MAIN
    out: set[str] = set()
    cmd = ["rg", "-oINa", "--no-filename", "--no-ignore", "--hidden", "-g", "*.{jsonl,json,tsv,txt,out,md}", "-g", "!BRIL-6/**", "-g", "!web1-dl/**",
           "-g", "!wt_*/**", "-g", "!npm-store/**", "-g", "!node_modules/**",
           r"(?:\"(?:id|key|game|gid)\": ?\"(?:lichess:)?|lichess[:/ .]+(?:org/)?|^|[\t|(])([A-Za-z0-9]{8})(?:\"|[\t |,)/#])", "-r", "$1", str(main / ".work"), str(main / "review")]
    for ln in subprocess.run(cmd, stdout=subprocess.PIPE, text=True).stdout.splitlines():
        if len(ln) == 8:
            out.add(ln)
    return out


def extract(part: str) -> None:
    t0 = time.time()
    old = earlier_ids()
    proc = subprocess.Popen(["zstd", "-dc", part], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1 << 20)
    read = dropped = bots = 0
    kept, h, first, last = [], {}, None, None
    for raw in proc.stdout:
        if raw[:1] == b"[":
            line = raw.decode("utf-8", "replace").rstrip("\n")
            sp = line.find(" ")
            h[line[1:sp]] = line[sp + 2:-2]
            continue
        if not raw[:1].isdigit() or not raw.endswith(b"\n"):
            continue
        read += 1
        last = (h.get("UTCDate"), h.get("UTCTime"))
        first = first or last
        w, b = h.get("WhiteElo", "?"), h.get("BlackElo", "?")
        if h.get("TimeControl") in CONTROLS and w.isdigit() and b.isdigit() and 400 <= int(w) <= 1600 and 400 <= int(b) <= 1600 \
                and h.get("Variant", "Standard") == "Standard" and h.get("Event", "").startswith("Rated"):
            gid = h.get("Site", "").rsplit("/", 1)[-1]
            if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
                bots += 1
            elif gid in old:
                dropped += 1
            else:
                sans = [t.rstrip("?!") for t in TOKEN.findall(raw.decode("utf-8", "replace")) if t[0] != "{" and not t[0].isdigit() and t != "1/2-1/2" and t != "*"
                        or t.startswith("O-O")]
                kept.append((B5.order("bril6", gid), {"id": gid, "we": int(w), "be": int(b), "tc": h["TimeControl"], "san": sans}))
        h = {}
    proc.wait()
    kept.sort(key=lambda x: x[0])
    F.mkdir(parents=True, exist_ok=True)
    with GAMES.open("w") as fo:
        for _o, g in kept:
            fo.write(json.dumps(g, separators=(",", ":")) + "\n")
    say(f"extract ({now()}): Lichess {MONTH}, the first bytes of the month's file: {read:,} games read ({first} to {last} UTC), {len(kept):,} kept (rated, both 400 to 1600, "
        f"{sorted(CONTROLS)}), {bots} with a BOT dropped, {dropped} already named in an earlier run's data dropped ({len(old):,} ids checked); {time.time() - t0:.0f} s", "w")


def say(s: str, mode: str = "a") -> None:
    print(s, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "fresh.out").open(mode) as f:
        f.write(s + "\n")


def board_only(line: str):
    g = json.loads(line)
    b, out = chess.Board(), []
    try:
        for i, s in enumerate(g["san"]):
            m = b.parse_san(s)
            if i >= 6 and L.quiet_threat(b, m) and L.left_hanging(b, m) and L.threatens_mate(b, m):
                passed, mates = L.threatened_mates(b, m)
                kinds = [L.obvious_mate(passed, x) for x in mates]
                out.append({"id": g["id"], "ply": i, "fen": b.fen(), "uci": m.uci(), "tc": g["tc"], "ratings": [g["we"], g["be"]],
                            "next": g["san"][i + 1:i + 3], "mates": [passed.san(x) for x in mates], "kinds": kinds})
            b.push(m)
    except ValueError:
        return None
    return out


def board() -> None:
    t0, games, bad, n = time.time(), 0, 0, 0
    obvious: Counter = Counter()
    want = 600                                      # about one game in 200 has such a move, and on his games M fired on about one in five
    with CANDS.open("w") as fo, mp.get_context("spawn").Pool(4) as pool, GAMES.open() as fi:
        for got in pool.imap(board_only, fi, chunksize=50):
            games += 1
            if got is None:
                bad += 1
                continue
            for c in got:
                if any(c["kinds"]):
                    obvious.update({k for k in c["kinds"] if k})
                    continue
                fo.write(json.dumps({**c, "game_no": games}) + "\n")
                n += 1
            if n >= want:
                pool.terminate()
                break
    say(f"board ({now()}): {games:,} games in the seeded order, {bad} unreadable; {n:,} moves pass R3 and Q9's 2 to 4 on the board; "
        f"left out for an obvious mate: {dict(obvious)}; {time.time() - t0:.0f} s, no engine")


_E: dict = {}


def whole(line: str):
    c = json.loads(line)
    if "e" not in _E:
        _E["e"] = B5.engine()
    b = chess.Board(c["fen"])
    game = chess.pgn.Game()
    game.setup(b)
    node = game.add_variation(chess.Move.from_uci(c["uci"]))
    b.push(chess.Move.from_uci(c["uci"]))
    for s in c["next"]:
        m = b.parse_san(s)
        node = node.add_variation(m)
        b.push(m)
    t = time.monotonic()
    plies, final = {}, []
    for ev in analyze_game_plies(_E["e"], str(game), 14, ratings=tuple(c["ratings"])):
        if ev[0] == "ply":
            plies[ev[3].ply] = ev[3]
        elif ev[0] == "done":
            final = ev[2]
        elif ev[0] in ("error", "engine_died"):
            return {**c, "error": str(ev), "s": time.monotonic() - t}
    dt = time.monotonic() - t
    rows = [plies[k] for k in sorted(plies)]
    ma = rows[0]
    path = L.brilliant_path(ma, L.after_score(rows, 0, final)[:2], rating=c["ratings"][0 if " w " in c["fen"] else 1], verify=L.stored_verify,
                            declined=lambda m, _c: L.stored_declined(m), deep=L.deep_for(ma, L.stored_verify, L.stored_search))
    out = {**c, "label": ma.classification, "path": path, "s": round(dt, 2), "cp": ma.score_before_cp, "mate": ma.score_before_mate, "best": ma.best_uci}
    if path == "threat":
        bd, mv = chess.Board(c["fen"]), chess.Move.from_uci(c["uci"])
        deep = json.loads(ma.deep_json or "{}")
        out["hanging"] = []
        for cap in L.left_hanging(bd, mv):
            fen = L._fen_after(c["fen"], c["uci"], cap.uci())
            a = chess.Board(fen)
            mate1 = next(L._mates_in_one(a), None)
            row = {"capture": cap.uci(), "score": deep.get(fen), "fails": L.taking_fails(ma, cap, L.deep_for(ma, L.stored_verify, L.stored_search))}
            row["line"] = [mate1.uci()] if mate1 else pv(fen)
            out["hanging"].append(row)
    return out


def pv(fen: str) -> list[str]:
    """What happens if it is taken: the depth-22 line, for the list only."""
    r = B5.search(_E["e"], fen)
    return r["pv"][:8]


def close(_):
    if "e" in _E:
        _E["e"].quit()
    time.sleep(0.5)


def engine() -> None:
    t0, spent, n, fired, games = time.time(), 0.0, 0, 0, 0
    paths: Counter = Counter()
    with FOUND.open("w") as fo, mp.get_context("spawn").Pool(2) as pool, CANDS.open() as fi:
        for r in pool.imap(whole, fi, chunksize=1):
            n += 1
            spent += r["s"]
            games = r["game_no"]
            paths[r.get("path") if "error" not in r else "error"] += 1
            fo.write(json.dumps(r) + "\n")
            fo.flush()
            fired += r.get("path") == "threat"
            if n % 200 == 0:
                print(f"{n} moves, {fired} firing, {spent:.0f} engine s", flush=True)
            if fired >= STOP_AT or spent >= STOP_S:
                break
        stopped = "36 firing" if fired >= STOP_AT else "3 engine-hours" if spent >= STOP_S else "the moves ran out"
        say(f"engine ({now()}): {n:,} moves run whole, over the first {games:,} games; M fires on {fired}; paths {dict(paths)}; {spent:.0f} engine seconds, "
            f"{time.time() - t0:.0f} s, two engines; stopped at: {stopped}")
        pool.terminate()
    subprocess.run(["pkill", "-P", str(mp.current_process().pid)])


def band(r) -> int:
    x = r["ratings"][0 if " w " in r["fen"] else 1]
    return next(i for i, (lo, hi) in enumerate(BANDS) if lo <= x <= hi)


def list_() -> None:
    found = [r for r in map(json.loads, FOUND.read_text().splitlines()) if r.get("path") == "threat"]
    pick = []
    for k in range(3):
        pick += [r for r in found if band(r) == k][:4]
    pick += [r for r in found if r not in pick][:12 - len(pick)]
    pick.sort(key=lambda r: B5.order("bril6-list", r["id"], r["ply"]))
    text = []
    for i, r in enumerate(pick, 1):
        b = chess.Board(r["fen"])
        mv = chess.Move.from_uci(r["uci"])
        me = r["ratings"][0 if b.turn else 1]
        san = D5.san(r["fen"], r["uci"])
        a = b.copy()
        a.push(mv)
        host = "https://lichess.org"                    # joined below: the public scan reads host/word as a game link
        url = host + "/analysis/" + r["fen"].replace(" ", "_") + ("" if b.turn else "?color=black")
        text += [f"**{i}.** {url}", f"{san}, played by a {me}."]
        for h in r["hanging"]:
            cap = chess.Move.from_uci(h["capture"])
            piece = chess.piece_name(a.piece_type_at(cap.to_square))
            s = h["score"]
            val = "" if s is None else f" ({D5.show(s[0], s[1])})"
            text.append(f"Left hanging: the {piece} on {chess.square_name(cap.to_square)}. If it is taken: {D5.san(a.fen(), h['capture'])} {D5.line_san(after(a, cap), h['line'], 6)}{val}"
                        + ("" if h["fails"] else " (taking it is fine)"))
        text.append("Threatens: " + " or ".join(r["mates"]))
        text.append("")
    kinds = Counter(mate_kind(r) for r in found)
    (OUT / "fresh.list.md").write_text("\n".join(text))
    (OUT / "fresh.set.txt").write_text("".join(f"lichess:{r['id']} ply {r['ply']}\t{D5.san(r['fen'], r['uci'])}\t{r['ratings']}\t{r['mates']}\t{'listed' if r in pick else ''}\n" for r in found))
    say(f"list ({now()}): {len(pick)} of {len(found)}; by band (400-999, 1000-1299, 1300-1600) found {[sum(band(r) == k for r in found) for k in range(3)]}, listed "
        f"{[sum(band(r) == k for r in pick) for k in range(3)]}; mates threatened by kind over every move found: {dict(kinds)}")
    print("\n".join(text))


def after(a: chess.Board, m: chess.Move) -> str:
    b = a.copy()
    b.push(m)
    return b.fen()


def mate_kind(r) -> str:
    """The mating piece, whether it captures, and whether it lands next to the king."""
    b = chess.Board(r["fen"])
    b.push(chess.Move.from_uci(r["uci"]))
    b.push(chess.Move.null())
    out = set()
    for s in r["mates"]:
        m = b.parse_san(s)
        near = chess.square_distance(b.king(not b.turn), m.to_square) == 1
        out.add(f"{chess.piece_name(b.piece_type_at(m.from_square))}{' takes' if b.is_capture(m) else ''}{' beside the king' if near else ' from afar'}")
    return " / ".join(sorted(out))


if __name__ == "__main__":
    {"extract": lambda: extract(sys.argv[2]), "board": board, "engine": engine, "list": list_}[sys.argv[1]]()
