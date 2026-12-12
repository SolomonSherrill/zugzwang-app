"""WEB-0b X1: the full builds' identity against the app's engine.

    python tools/web0b/identity.py > review/scratch/web0b/identity.json

For the app's native Stockfish 18 (stockfish/, the release binary) and each web build in Node (tools/web0b/full_uci.cjs: single,
multi; lite for reference): the `id name`, the networks it names (EvalFile, EvalFileSmall), and the web bench (WEB-0's: three fixed
positions at depth 16, a fresh hash each, nodes summed) at Threads 1 and Hash 16, through the web's adapter (zugzwang/web/engine.py)
for the web builds and python-chess for the native one. Equal nodes on every position = the same search."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import chess  # noqa: E402
import chess.engine  # noqa: E402

from zugzwang.web.engine import LiteEngine  # noqa: E402
from zugzwang.web.uci_pipe import UciPipe  # noqa: E402

FENS = [chess.STARTING_FEN, "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
        "r2q1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP3PPP/R2QKB1R w KQ - 0 9"]
NATIVE = ROOT / "stockfish" / "stockfish-macos-m1-apple-silicon"
ENG = ROOT / "desktop" / "web" / "public" / "engine"


def bench(eng) -> dict:
    per = []
    t0 = time.perf_counter()
    for fen in FENS:
        info = eng.analyse(chess.Board(fen), chess.engine.Limit(depth=16), game=object())
        per.append(int(info.get("nodes") or 0))
    ms = (time.perf_counter() - t0) * 1000
    return {"nodes": per, "total": sum(per), "ms": round(ms, 1), "nps": round(sum(per) / ms * 1000)}


def nets(options) -> dict:
    return {k: options[k].default for k in ("EvalFile", "EvalFileSmall") if k in options}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    out = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), "threads": 1, "hash_mb": 16, "positions": FENS,
           "depth": 16}
    nat = chess.engine.SimpleEngine.popen_uci(str(NATIVE))
    nat.configure({"Threads": 1, "Hash": 16})
    out["native"] = {"path": "stockfish/" + NATIVE.name, "sha256": sha(NATIVE), "id": nat.id.get("name"),
                     "nets": nets(nat.options), "bench": bench(nat)}
    nat.quit()
    for kind, base in (("single", "stockfish-18-single"), ("multi", "stockfish-18"), ("lite", "stockfish-18-lite-single")):
        pipe = UciPipe(["node", str(ROOT / "tools" / "web0b" / "full_uci.cjs"), kind])
        eng = LiteEngine(pipe.run)
        eng.configure({"Threads": 1, "Hash": 16})
        out[kind] = {"files": {f: sha(ENG / f) for f in (base + ".js", base + ".wasm")}, "wasm_bytes": (ENG / (base + ".wasm")).stat().st_size,
                     "id": eng.id.get("name"), "nets": nets(eng.options),
                     "threads_max": eng.options["Threads"].max if "Threads" in eng.options else None,
                     "bench": bench(eng)}
        pipe.close()
    out["same_search_as_native"] = {k: out[k]["bench"]["nodes"] == out["native"]["bench"]["nodes"] for k in ("single", "multi", "lite")}
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
