#!/usr/bin/env python3
"""WEB-1 E (WEB.md Y10): the website's curated-moment candidates, computed by the app's full pipeline, for the owner to pick.

Sources: public Lichess games (CC0), found through Lichess's puzzle file (each puzzle names its game and ply), spread over the
site's audience's ratings and a few themes, plus three classics. Each game is imported into a throwaway sidecar (temp
database; the data folder given, so Maia's model is downloaded once into it), reviewed at depth 14 with the desktop's Stockfish
18, and the puzzle's solving move read: its label, the why-now sentence (config.WHY_NOW_SETS only: the kinds that passed his
reads; a move without one is dropped), the engine's line, the swing, and Maia's share of players at 1100, 1500 and 1900 who
play it. Names are left out of everything the site would ship (the shipped file holds no game id either).

  .venv/bin/python tools/web1/moments.py --puzzles <lichess_db_puzzle.csv.zst> --data <scratch data dir> --out <dir>
Writes <dir>/moments_candidates.json (each with its Lichess game id and ply: the measurement house rule) and
review/reads/WEB-1-moments-<n>.md (20 a page).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

import chess
import chess.pgn

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "sidecar"))
from smoke_test import Client  # noqa: E402

BANDS = [(1000, 1300), (1300, 1600), (1600, 1900), (1900, 2200)]
THEMES = ["fork", "pin", "discoveredAttack", "sacrifice", "deflection", "skewer", "hangingPiece", "mateIn2"]
PER_BAND = 25
MAIA_ELOS = (1100, 1500, 1900)

CLASSICS = [
    {"id": "opera-1858", "source": "The Opera Game, Paris 1858", "mover": "white", "uci": "b3b8",
     "pgn": "1. e4 e5 2. Nf3 d6 3. d4 Bg4 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 "
            "11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7 14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0"},
    {"id": "immortal-1851", "source": "The Immortal Game, London 1851", "mover": "white", "uci": "f3f6",
     "pgn": "1. e4 e5 2. f4 exf4 3. Bc4 Qh4+ 4. Kf1 b5 5. Bxb5 Nf6 6. Nf3 Qh6 7. d3 Nh5 8. Nh4 Qg5 9. Nf5 c6 10. g4 Nf6 "
            "11. Rg1 cxb5 12. h4 Qg6 13. h5 Qg5 14. Qf3 Ng8 15. Bxf4 Qf6 16. Nc3 Bc5 17. Nd5 Qxb2 18. Bd6 Bxg1 19. e5 Qxa1+ "
            "20. Ke2 Na6 21. Nxg7+ Kd8 22. Qf6+ Nxf6 23. Be7# 1-0"},
    {"id": "vienna-1910", "source": "A queen sacrifice, Vienna 1910", "mover": "white", "uci": "d3d8",
     "pgn": "1. e4 c6 2. d4 d5 3. Nc3 dxe4 4. Nxe4 Nf6 5. Qd3 e5 6. dxe5 Qa5+ 7. Bd2 Qxe5 8. O-O-O Nxe4 9. Qd8+ Kxd8 "
            "10. Bg5+ Kc7 11. Bd8# 1-0"},
]


def read_puzzles(path: Path):
    try:
        from compression import zstd  # Python 3.14+
        raw = zstd.open(path, "rb")
    except ImportError:
        import zstandard
        raw = zstandard.ZstdDecompressor().stream_reader(open(path, "rb"))
    yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8"))


def pick_puzzles(path: Path, per_band: int = PER_BAND, skip: frozenset = frozenset()) -> list[dict]:
    """PER_BAND puzzles a band (about one in four moves has a why-now sentence, so a hundred games give the page its thirty), each
    of a different theme where it can, popular and much played, from real games; the
    first that qualify in the file's order (so a re-run picks the same)."""
    want = {b: [] for b in BANDS}
    seen_themes = {b: set() for b in BANDS}
    for row in read_puzzles(path):
        try:
            r, pop, plays = int(row["Rating"]), int(row["Popularity"]), int(row["NbPlays"])
        except (KeyError, ValueError):
            continue
        if pop < 90 or plays < 2000 or "lichess.org/" not in row.get("GameUrl", ""):
            continue
        band = next((b for b in BANDS if b[0] <= r < b[1]), None)
        if band is None or len(want[band]) >= per_band or row["PuzzleId"] in skip:
            continue
        themes = row["Themes"].split()
        # a theme not yet taken in the band first; once each has one, any of them
        theme = next((t for t in THEMES if t in themes and t not in seen_themes[band]), None)
        if theme is None and len(seen_themes[band]) >= len(THEMES):
            theme = next((t for t in THEMES if t in themes), None)
        if theme is None:
            continue
        seen_themes[band].add(theme)
        want[band].append({**row, "theme": theme})
        if all(len(v) >= per_band for v in want.values()):
            break
    return [p for b in BANDS for p in want[b]]


def fetch_game(game_id: str) -> str:
    req = urllib.request.Request(f"https://lichess.org/game/export/{game_id}?clocks=false&evals=false&literate=false",
                                 headers={"Accept": "application/x-chess-pgn", "User-Agent": "zugzwang-tools"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def anonymous(pgn: str) -> tuple[str, chess.pgn.Game]:
    """The game with its players' names, links and ids left out (the ratings kept)."""
    g = chess.pgn.read_game(io.StringIO(pgn))
    for k in ("White", "Black"):
        g.headers[k] = k
    for k in ("Site", "GameId", "WhiteTitle", "BlackTitle", "Annotator", "Link"):
        g.headers.pop(k, None)
    g.headers["Event"] = "Public Lichess game"
    return str(g), g


def solving_ply(game: chess.pgn.Game, puzzle: dict) -> tuple[int, str] | None:
    """The ply (1-based half-move number) of the puzzle's first solving move in *game*, and its UCI."""
    fen, moves = puzzle["FEN"], puzzle["Moves"].split()
    b = game.board()
    for i, mv in enumerate(game.mainline_moves(), start=1):
        if b.fen() == fen and mv.uci() == moves[0]:
            nb = b.copy()
            nb.push(mv)
            sol = chess.Move.from_uci(moves[1])
            if sol in nb.legal_moves:
                return i + 1, moves[1]
        b.push(mv)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--puzzles", required=True)
    ap.add_argument("--data", required=True, help="a scratch data folder (Maia's model is downloaded into it once)")
    ap.add_argument("--out", default=str(REPO / "review" / "scratch" / "web1" / "e"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--per-band", type=int, default=PER_BAND)
    ap.add_argument("--append", action="store_true",
                    help="add to the candidates file's results: its puzzles are skipped and the classics not run again")
    a = ap.parse_args()
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = Path(a.data)
    data.mkdir(parents=True, exist_ok=True)
    db = data / "moments.db"
    for p in (db, Path(str(db) + "-wal"), Path(str(db) + "-shm")):
        p.unlink(missing_ok=True)

    earlier: list[dict] = []
    cand = out_dir / "moments_candidates.json"
    if a.append and cand.exists():
        earlier = json.loads(cand.read_text())["results"]
    done = frozenset(r["puzzle"] for r in earlier if r.get("puzzle"))
    games = []
    for p in pick_puzzles(Path(a.puzzles), a.per_band, done):
        url = p["GameUrl"].split("lichess.org/")[1].removeprefix("game/")
        gid = url.split("/")[0].split("#")[0].split("?")[0][:8]
        games.append({"kind": "lichess", "gameId": gid, "puzzle": p["PuzzleId"], "rating": int(p["Rating"]), "theme": p["theme"],
                      "fen": p["FEN"], "moves": p["Moves"]})
    if a.limit:
        games = games[:a.limit]
    print(f"{len(games)} Lichess candidates and {len(CLASSICS)} classics", flush=True)

    c = Client(db)
    maia_ok = False
    try:
        st = c.request("maia_status")
        if st.get("enabled"):
            if not any(m.get("installed") for m in st.get("models", [])):
                c.request("maia_download", {})
                c.wait_event("maia_done", timeout=1800)
            maia_ok = True
    except Exception as exc:                                      # recorded, never guessed
        print(f"Maia unavailable: {exc}", flush=True)

    results = []
    todo = ([] if earlier else [("classic", x) for x in CLASSICS]) + [("lichess", x) for x in games]
    for kind, x in todo:
        rec = {"kind": kind}
        try:
            if kind == "classic":
                g = chess.pgn.read_game(io.StringIO(x["pgn"]))
                pgn = str(g)
                b = g.board()
                ply = None
                for i, mv in enumerate(g.mainline_moves(), start=1):
                    if mv.uci() == x["uci"] and ("white" if b.turn else "black") == x["mover"]:
                        ply = i
                        break
                    b.push(mv)
                uci, side = x["uci"], x["mover"]
                rec.update(id=x["id"], source=x["source"])
            else:
                time.sleep(1.5)                                    # Lichess's rate limit
                rec["lichessGame"] = x["gameId"]
                pgn, g = anonymous(fetch_game(x["gameId"]))
                hit = solving_ply(g, {"FEN": x["fen"], "Moves": x["moves"]})
                if hit is None:
                    raise RuntimeError("the puzzle's position is not in the game")
                ply, uci = hit
                side = "white" if ply % 2 == 1 else "black"
                elo = g.headers.get("WhiteElo" if side == "white" else "BlackElo")
                rec.update(id=f"lichess-{x['puzzle']}", lichessGame=x["gameId"], puzzle=x["puzzle"], theme=x["theme"],
                           puzzleRating=x["rating"],
                           source=f"A public Lichess game, the mover rated {elo}" if elo and elo.isdigit() else "A public Lichess game")
            rec.update(ply=ply, uci=uci, side=side)
            imp = c.request("import_pgn", {"pgn": pgn, "mine": True, "side": side}, timeout=60)
            gid = imp.get("gameId") or (imp.get("gameIds") or [None])[0]
            c.request("analyze_game", {"game_id": gid, "depth": 14}, timeout=60)
            t0 = time.monotonic()
            while True:
                ev = c.wait_event("analysis_done", timeout=900)
                if ev.get("gameId") == gid:
                    break
            rec["reviewSeconds"] = round(time.monotonic() - t0, 1)
            game = c.request("get_game", {"game_id": gid}, timeout=60)
            plies = game.get("plies") or []
            mas = (game.get("analysis") or {}).get("moves") or []
            # the stored row of the move: its index in the game is ply - 1 (plies are numbered as the store numbers them)
            ma = mas[ply - 1] if 0 < ply <= len(mas) else None
            if ma is None or ma.get("playedUci") != uci:
                ma = next((m for i, m in enumerate(mas) if m.get("playedUci") == uci and abs(i - (ply - 1)) <= 1), None)
            if ma is None:
                raise RuntimeError("the game's move is not the puzzle's solution (the player missed it)")
            sply = ma["ply"]
            idx = mas.index(ma)
            nxt = mas[idx + 1] if idx + 1 < len(mas) else None
            fen_before = plies[idx - 1]["fen"] if idx >= 1 else chess.STARTING_FEN
            fen_after = plies[idx]["fen"]
            rec["storedPly"] = sply
            rec["label"] = ma.get("classification")
            rec["san"] = plies[idx]["san"]
            rec["fenBefore"] = fen_before
            rec["fenAfter"] = fen_after

            rec["scoreBefore"] = {"cp": ma.get("scoreBeforeCp"), "mate": ma.get("scoreBeforeMate")}
            rec["scoreAfter"] = {"cp": ma.get("scoreAfterCp"), "mate": ma.get("scoreAfterMate")}
            line = []
            if nxt and nxt.get("pvUci"):
                b = chess.Board(fen_after)
                for u in (nxt["pvUci"] if isinstance(nxt["pvUci"], list) else str(nxt["pvUci"]).split())[:6]:
                    mv = chess.Move.from_uci(u)
                    if mv not in b.legal_moves:
                        break
                    line.append(b.san(mv))
                    b.push(mv)
            rec["line"] = line
            rep = c.request("game_report", {"game_id": gid}, timeout=120)
            shown = {m.get("ply"): m.get("label") for m in ((rep.get("moments") or {}).get("shown") or [])}
            rec["reportLabel"] = shown.get(sply)
            w = c.request("move_why_now", {"gameId": gid, "ply": sply, "key": f"m{gid}"}, timeout=60)
            if w.get("pending"):
                while True:
                    ev = c.wait_event("move_why_now", timeout=600)
                    if ev.get("key") == f"m{gid}":
                        w = ev
                        break
            rec["sentence"] = w.get("sentence")
            rec["sentenceKind"] = w.get("kind")
            if maia_ok:
                moves = [m.uci() for m in chess.pgn.read_game(io.StringIO(pgn)).mainline_moves()]
                find = {}
                for elo in MAIA_ELOS:
                    r = c.request("maia_predict", {"moves": moves, "plies": [idx], "white_elo": elo, "black_elo": elo},
                                  timeout=300)
                    probs = dict((m, pr) for m, pr in r["positions"][0]["moves"])
                    find[str(elo)] = round(float(probs.get(uci, 0.0)), 3)
                rec["find"] = find
        except Exception as exc:
            rec["error"] = str(exc)[:300]
        results.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("id", "label", "sentence", "error")}), flush=True)
    c.close()
    results = earlier + results

    kept = [r for r in results if r.get("sentence") and not r.get("error")]
    (out_dir / "moments_candidates.json").write_text(json.dumps({"when": time.strftime("%Y-%m-%d"), "maia": maia_ok,
                                                                  "results": results}, indent=1))
    reads = REPO / "review" / "reads"
    reads.mkdir(parents=True, exist_ok=True)
    for n in range(0, len(kept), 20):
        page = kept[n:n + 20]
        lines = [f"# WEB-1: the first screen's moments, page {n // 20 + 1} ({time.strftime('%Y-%m-%d')})", "",
                 "Pick the ones the website's first screen may show (it shows none until you have). Each is the app's full review",
                 "of the move (desktop Stockfish 18, depth 14), its why-now sentence from the kinds that passed your reads, and",
                 "Maia's share of players at three ratings who play it. Mark each **keep** or **drop**.", ""]
        for i, r in enumerate(page, start=n + 1):
            find = ", ".join(f"{k}: {round(v * 100)} in 100" for k, v in (r.get("find") or {}).items()) or "no Maia figure"
            lines += [f"## {i}. {r['source']}: {r.get('san')} ({r.get('label')})", "",
                      f"- **Sentence:** {r['sentence']}",
                      f"- **The position before:** `{r.get('fenBefore')}`",
                      f"- **Score before / after (stored):** {r.get('scoreBefore')} / {r.get('scoreAfter')}; **the engine's line after it:** {' '.join(r.get('line') or []) or 'none stored'}",
                      f"- **Who finds it (Maia):** {find}",
                      f"- **Key:** {r.get('lichessGame', r['id'])} ply {r['ply']}" + (f", puzzle {r['puzzle']} ({r['theme']}, rated {r['puzzleRating']})" if r.get('puzzle') else ""),
                      "- **Your mark:** ", ""]
        (reads / f"WEB-1-moments-{n // 20 + 1}.md").write_text("\n".join(lines))
    print(json.dumps({"candidates": len(results), "withSentence": len(kept), "maia": maia_ok}))


if __name__ == "__main__":
    main()
