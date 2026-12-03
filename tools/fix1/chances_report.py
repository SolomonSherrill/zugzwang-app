"""FIX-1 C2: the measurement before the build. Reads chances.py's output (one line per position of his games, the coach to
move: every move searched, its loss, Maia's probability at 1700 and 1900, the chance themes it would leave him) and prints,
per label: how often a chance move exists (a position, a game, per item), and what aiming at one costs the coach's
strength (mean loss a move) at a range of rates. Keyed: every position by platform game id + ply (the set file).

A **chance move** at a label: Maia's probability >= spar.CUTOFF at that label, a mistake (loss > spar.BUDGET) and a proven
tactic for him (chance themes non-empty; gate P, the trade guard in it). The coach's ordinary move (C1, no cap): Maia's
sample over the searched moves, renormalised (moves under the cut-off are not searched; their mass is printed). Aiming at
rate r: where a chance move exists, with probability r the coach plays one (by Maia's probability), otherwise its
ordinary move. Mean loss a move = the mean over every position of the expected loss.

    python tools/fix1/chances_report.py chances_full_0.jsonl chances_full_1.jsonl ... > review/scratch/fix1/c_chances.out
(chances.py ran over every position of COACH-3 B's set, review/scratch/coach3/b_positions.set.txt, in three shards: EVERY 1.)
Writes review/scratch/fix1/c_chances.set.txt: every position with a chance move at 1700, platform game id + ply, its moves.
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from zugzwang.core import coach as CO      # noqa: E402
from zugzwang.core import spar as S        # noqa: E402

LABELS = ("1700", "1900")
RATES = (0.0, 0.05, 0.1, 0.2, 0.3, 0.5, 1.0)
recs = []
for f in sys.argv[1:]:
    for line in open(f):
        recs.append(json.loads(line))
recs.sort(key=lambda r: (r["key"], r["ply"]))
games = sorted({r["key"] for r in recs})
print(f"positions: {len(recs)} (the coach to move) in {len(games)} games; CUTOFF {S.CUTOFF}, BUDGET {S.BUDGET}")
for lab in LABELS:
    print(f"\n== label {lab} ==")
    with_chance = 0
    keyed = []
    per_game = Counter()
    per_item_pos = Counter()
    per_item_game = defaultdict(set)
    base_sum = 0.0
    chance_loss_sum = 0.0
    unsearched = 0.0
    nat_rate = 0.0               # Maia's own chance of playing a chance move (no aiming)
    extra = {r: 0.0 for r in RATES}
    for r in recs:
        ms = [m for m in r["moves"] if m["p"].get(lab, 0.0) > 0]
        tot = sum(m["p"][lab] for m in ms)
        unsearched += max(0.0, 1.0 - tot)
        base = sum(m["p"][lab] * m["loss"] for m in ms) / tot if tot else 0.0
        base_sum += base
        ch = [m for m in r["moves"] if m["chance"] and m["p"].get(lab, 0.0) >= S.CUTOFF and m["loss"] > S.BUDGET]
        if not ch:
            continue
        with_chance += 1
        keyed.append(f"{r['key']} {r['ply']} " + ",".join(f"{m['m']}:{CO.primary(m['chance'])}" for m in ch))
        per_game[r["key"]] += 1
        items = {CO.primary(m["chance"]) for m in ch} - {None}
        for it in items:
            per_item_pos[it] += 1
            per_item_game[it].add(r["key"])
        pt = sum(m["p"][lab] for m in ch)
        closs = sum(m["p"][lab] * m["loss"] for m in ch) / pt
        chance_loss_sum += closs
        nat_rate += pt / tot if tot else 0.0
        for rate in RATES:
            extra[rate] += rate * (closs - base)
    n = len(recs)
    print(f"  Maia's mass on unsearched moves (under the cut-off), mean a position: {unsearched / n:.4f}")
    print(f"  positions with a chance move: {with_chance} of {n} ({with_chance / n:.4f})")
    print(f"  games with one or more: {len(per_game)} of {len(games)} ({len(per_game) / len(games):.4f}); "
          f"mean such positions a game: {with_chance / len(games):.3f}")
    print(f"  played by Maia unaided (no aiming), expected a game: {nat_rate / len(games):.3f}")
    print(f"  mean loss of a chance move: {chance_loss_sum / max(1, with_chance):.4f}")
    print("  per item (primary theme): positions, games")
    for it, c in per_item_pos.most_common():
        print(f"     chance:{it:<22} {c:5d}  {len(per_item_game[it]):4d}")
    print("  aiming rate r: mean loss a move (C1's ordinary move: Maia over every move, no cap), aimed chances a game")
    for rate in RATES:
        ml = (base_sum + extra[rate]) / n
        print(f"     r={rate:<5} mean loss {ml:.4f}   aimed chances a game {rate * with_chance / len(games):.3f}")
    if lab == "1700":
        out = ROOT / "review" / "scratch" / "fix1" / "c_chances.set.txt"
        out.write_text("# FIX-1 C2: positions with a chance move at label 1700 (platform game id, ply, move:primary theme)\n"
                       + "\n".join(keyed) + "\n")
