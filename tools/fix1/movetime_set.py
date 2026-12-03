"""FIX-1 C3: the keyed set of the move-time fit (house rule: the set each measurement drew). From movetime_maia.py's output:
one line per Lichess game of MAIA-0's held-out month (public games, not the owner's): its id, the half it is judged in
(movetime_fit.py's split), the number of positions and the plies they cover.

    python tools/fix1/movetime_set.py positions.jsonl > review/scratch/fix1/c_movetime.set.txt
"""
import hashlib
import json
import sys
from collections import defaultdict

games = defaultdict(list)
half = {}
for line in open(sys.argv[1]):
    r = json.loads(line)
    if r.get("think") is None or r["think"] < 0 or r["before"] <= 0:
        continue                                   # movetime_fit.py's filter
    games[r["g"]].append(r["ply"])
print("# FIX-1 C3: the move-time fit's games (Lichess id, half A/B, positions, first ply, last ply)")
for g in sorted(games):
    p = games[g]
    h = "AB"[hashlib.sha1(g.encode()).digest()[0] & 1]
    print(f"{g} {h} {len(p)} {min(p)} {max(p)}")
