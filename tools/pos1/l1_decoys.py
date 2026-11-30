"""POS-1 B2: the markers' own check (planted errors). No engine.

    python tools/pos1/l1_decoys.py <positions_li.tsv> <out dir> <li jsonl ...>

All 840 round-1 items were marked correct, so the markers' sensitivity is measured: a fresh seeded half-B sample of 3 items per
feature, and for each feature (seeded) one or two of them with one named thing replaced by a thing the feature does not name
in that position (another square, file, pair or move), so that the claim is false under the definition. A fresh marker,
told only that some claims may be wrong, marks them. Writes l1_items_qc.tsv (with a column planted = 1 for a planted error)
and l1_dossiers_qc.txt.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

from tools.pos1 import l1_sample as S  # noqa: E402
from zugzwang.positional import features as Fe  # noqa: E402


def mutate(rng: random.Random, n: str, b: chess.Board, c: bool, its: list) -> list:
    out = list(its)
    k = rng.randrange(len(out))
    if n in ("open_file_held", "half_open_file_held", "king_shield", "king_open_files"):
        out[k] = rng.choice([f for f in range(8) if f not in its])
    elif n == "pawn_islands":
        isl = out[k]
        out[k] = tuple(f + 1 for f in isl) if isl[-1] < 7 else tuple(f - 1 for f in isl)
    elif n == "hanging_pawns":
        a, bb = out[k]
        out[k] = (a + 8 if a < 56 else a - 8, bb)
    elif n == "mobility":
        a, _ = out[k]
        bad = [d for d in chess.SQUARES if (a, d) not in its and d != a]
        out.append((a, rng.choice(bad)))
    else:
        out[k] = rng.choice([s for s in chess.SQUARES if s not in its])
    return out


def main() -> int:
    pos, out_dir, jsonls = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
    import subprocess
    tmp = out_dir / "_qc_raw"
    subprocess.run([sys.executable, str(ROOT / "tools/pos1/l1_sample.py"), pos, str(tmp), *jsonls, "--seed",
                    str(20261130 * 100 + 1), "--tag", "qcraw"], check=True, capture_output=True)
    rng = random.Random(20261130 * 100 + 2)
    rows = [line.rstrip("\n").split("\t") for line in open(tmp / "l1_items_qcraw.tsv")][1:]
    by = {}
    for r in rows:
        by.setdefault(r[1], []).append(r)
    items = []
    for n in Fe.FEATURES:
        rs = by.get(n, [])[:3]
        k_bad = rng.choice((1, 2))
        bad = set(rng.sample(range(len(rs)), min(k_bad, len(rs))))
        for j, r in enumerate(rs):
            _, f, key, ply, side, fen, claim = r
            b = chess.Board(fen)
            c = side == "white"
            its = Fe.FUNCS[f](b, c)
            planted = j in bad
            if f == "mobility":
                pc = chess.parse_square(claim.split(" on ")[1].split(":")[0])
                its = [(a, d) for a, d in its if a == pc]
                if planted:
                    its = mutate(rng, f, b, c, its) if its else [(pc, rng.choice([s for s in chess.SQUARES if s != pc]))]
                claim = (claim.split(":")[0] + ": counted moves to " + (", ".join(chess.square_name(d) for _, d in its) or
                                                                       "none") + f" ({len(its)})")
            elif planted:
                its = mutate(rng, f, b, c, its)
                claim = f"{side.capitalize()}'s {f}: {Fe.name_items(f, its)}"
            items.append({"feature": f, "key": key, "ply": int(ply), "side": side, "fen": fen, "claim": claim,
                          "board": b, "planted": int(planted)})
    rng.shuffle(items)
    with open(out_dir / "l1_items_qc.tsv", "w") as fo:
        fo.write("item\tfeature\tkey\tply\tside\tfen\tclaim\tplanted\n")
        for i, it in enumerate(items, 1):
            fo.write(f"{i}\t{it['feature']}\t{it['key']}\t{it['ply']}\t{it['side']}\t{it['fen']}\t{it['claim']}\t"
                     f"{it['planted']}\n")
    head = open(tmp / "l1_dossiers_qcraw.txt").read().split("\n# The items\n")[0]
    with open(out_dir / "l1_dossiers_qc.txt", "w") as fo:
        fo.write(head + "\n# The items\n")
        for i, it in enumerate(items, 1):
            b = it["board"]
            fo.write(f"\n## item {i} — {it['feature']} — {it['side']}\n")
            fo.write(f"position: lichess game {it['key']}, before ply {it['ply']} ({'White' if b.turn else 'Black'} to move)\n")
            fo.write(f"FEN: {b.fen()}\n{S.board_text(b)}\n{S.pieces_text(b)}\nclaim: {it['claim']}\n")
    for p in tmp.iterdir():
        p.unlink()
    tmp.rmdir()
    print(f"{len(items)} items, {sum(it['planted'] for it in items)} planted errors -> {out_dir}/l1_items_qc.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
