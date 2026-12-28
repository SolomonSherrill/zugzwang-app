"""EXPLAIN-FIX-2 D (tools/xfix/m5.py with the card's source read too): every sentence of COST-5's set M5, as the checkout in the working directory says it (the searches from COST-5's cache; no engine,
or with --search CACHE.jsonl one Stockfish 18 at COST-5's settings for those it lacks, kept in CACHE).

    cd <checkout> && python <this file> OUT.json [--games N]      # OUT: "key ply" -> the sentence or null; compare two checkouts' files
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.getcwd())


def main() -> int:
    out = Path(sys.argv[1]).resolve()
    n = int(sys.argv[sys.argv.index("--games") + 1]) if "--games" in sys.argv else 0
    from tools.cost5 import common as C
    from tools.cost5 import engine as E
    from tools.cost1 import population as PO
    from tools.why0 import common as W
    from zugzwang.core.cost import allowed as AL
    from zugzwang.core.cost import item as IT
    C.refuse_live(C.COPY)
    E.load_cache()
    own = Path(sys.argv[sys.argv.index("--search") + 1]).resolve() if "--search" in sys.argv else None
    if own is not None:
        import chess.engine
        if own.exists():
            E._CACHE.update((x["k"], x["v"]) for x in map(json.loads, own.read_text().splitlines()))
        E._ENGINE = chess.engine.SimpleEngine.popen_uci(str(C.STOCKFISH))
        E._ENGINE.configure({"Threads": 1, "Hash": C.HASH_MB})
        print(f"stockfish process {E._ENGINE.transport.get_pid()}, from {os.getpid()}", flush=True)
    runs = sorted(W.owner_runs(C.COPY), key=lambda r: str(r[2]))
    got: dict = {}
    miss = 0
    part = sys.argv[sys.argv.index("--part") + 1].split("/") if "--part" in sys.argv else None                # "2/5": every fifth game
    if part:
        runs = runs[int(part[0]) - 1::int(part[1])]
    only = json.loads(Path(sys.argv[sys.argv.index("--only") + 1]).read_text()) if "--only" in sys.argv else None   # "key ply", a list
    if only is not None:
        runs = [r for r in runs if str(r[2]) in {k.split()[0] for k in only}]
    for row in runs[:n] if n else runs:
        g = W.owner_game(row, C.COPY)
        by_ply = {m.ply: m for m in g.plies}
        for m in g.plies:
            if m.classification not in IT.BAD or (only is not None and f"{g.key} {m.ply}" not in only):
                continue
            it = IT.read_item(by_ply, m.ply, g.final_lines, g.player, *PO.today(g, g.rows, m))
            if it is None or "M5" not in it["sets"]:
                continue
            it["lines"], it["sets"], it["m5_said"] = {}, ["M5"], {}
            try:
                it["m5_said"] = AL.judge(it["m5"], E.search)
                got[f"{g.key} {m.ply}"] = IT.say(it)["sentence"]
            except Exception as e:  # noqa: BLE001  (a move new to the set: its searches are not in the cache)
                miss += 1
                got[f"{g.key} {m.ply}"] = f"(not in the cache: {type(e).__name__})"
    out.write_text(json.dumps(got, indent=0))
    if own is not None:
        with open(own, "a") as f:
            f.writelines(json.dumps(x) + "\n" for x in E.drain())
        print(E.STATS)
        E._ENGINE.quit()
    print(f"{len(runs)} games, {len(got)} moves in M5, {sum(v is not None for v in got.values())} with a sentence, {miss} not in the cache")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
