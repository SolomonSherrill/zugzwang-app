"""MAIA-0 (MAIA.md "the analysis plan"): the measurement's shared pieces, standard library and python-chess only,
so the repository's own suite can test them (tests/maia0). Nothing here loads Maia or an engine.

Halves and samples are keyed by the platform's own id (a Lichess game or puzzle id, a Chess.com game id), never by a
database row id, so a re-run draws exactly the same set (CLAUDE.md, "Measurement house rule").
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Callable, Iterable, Sequence

import chess

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zugzwang.core.classification import win_prob  # noqa: E402  (the app's Lichess formula)

SEED = 20261201
CHESSGOALS = ROOT / "zugzwang" / "assets" / "ratings" / "chessgoals_rating_comparison.json"


# ── samples and halves ────────────────────────────────────────────────────────────────────────────

def half(key: str) -> int:
    """0 = half A (development, fits, thresholds), 1 = half B (every reported figure)."""
    return hashlib.sha1(("maia0:" + key).encode()).digest()[0] & 1


def picked(key: str, rate: int) -> bool:
    """The one-pass sample: sha1("maia0-sample:" + id)'s first two bytes divisible by rate."""
    d = hashlib.sha1(("maia0-sample:" + key).encode()).digest()
    return int.from_bytes(d[:2], "big") % rate == 0


def hash_order(key: str) -> str:
    """The order games are taken in within a cell (the same every run)."""
    return hashlib.sha1(("maia0-order:" + key).encode()).hexdigest()


def speed_of(base_s: float, inc_s: float) -> str:
    """Lichess's speed rule: estimated duration base + 40 x increment."""
    est = base_s + 40 * inc_s
    if est < 30:
        return "ultrabullet"
    if est < 180:
        return "bullet"
    if est < 480:
        return "blitz"
    if est < 1500:
        return "rapid"
    return "classical"


def parse_tc(tc: str) -> tuple[float, float] | None:
    if not tc or tc == "-":
        return None
    base, _, inc = tc.partition("+")
    try:
        return float(base), float(inc or 0)
    except ValueError:
        return None


BAND_EDGES = list(range(600, 2601, 200))   # 600, 800, ..., 2600


def band200(rating: float) -> str:
    """The reporting band of a rating: "<600", "600-799", ..., "2400-2599", ">=2600"."""
    if rating < 600:
        return "<600"
    if rating >= 2600:
        return ">=2600"
    lo = 600 + 200 * int((rating - 600) // 200)
    return f"{lo}-{lo + 199}"


BANDS = ["<600"] + [f"{lo}-{lo + 199}" for lo in range(600, 2600, 200)] + [">=2600"]


# ── scores ───────────────────────────────────────────────────────────────────────────────────────

def parse_eval(s: str | None) -> tuple[int | None, int | None]:
    """A Lichess [%eval] value (White's view, pawns, or "#n") as (cp, mate)."""
    if s is None or s == "":
        return None, None
    if s.startswith("#"):
        return None, int(s[1:])
    return int(round(float(s) * 100)), None


def win_pct(cp: int | None, mate: int | None) -> float:
    """Win probability in percent for the side the score is from (the app's formula)."""
    return 100.0 * win_prob(cp, mate)


def mover_win_pct_from_white(cp: int | None, mate: int | None, white_to_move: bool) -> float:
    """[%eval] is from White's side; the mover's percent."""
    if cp is None and mate is None:
        raise ValueError("no score")
    if not white_to_move:
        cp = None if cp is None else -cp
        mate = None if mate is None else -mate
    return win_pct(cp, mate)


# ── the forcing order (E's baseline "the move's rank") ───────────────────────────────────────────

PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def forcing_key(board: chess.Board, move: chess.Move) -> tuple[int, int]:
    """Checks first, then captures by captured value (higher first), then the rest. Lower key = earlier."""
    if board.gives_check(move):
        return (0, 0)
    if board.is_capture(move):
        if board.is_en_passant(move):
            v = 1
        else:
            p = board.piece_at(move.to_square)
            v = PIECE_VALUE[p.piece_type] if p else 0
        return (1, -v)
    return (2, 0)


def forcing_rank(board: chess.Board, move: chess.Move) -> int:
    """1 + the number of legal moves strictly ahead of the move in the forcing order."""
    k = forcing_key(board, move)
    return 1 + sum(1 for m in board.legal_moves if forcing_key(board, m) < k)


def is_forcing(board: chess.Board, move: chess.Move) -> bool:
    return board.gives_check(move) or board.is_capture(move)


# ── Chess.com to Lichess (the ChessGoals table the app ships) ────────────────────────────────────

CHESSCOM_TO_LICHESS = {"bullet": ("chesscom_bullet", "lichess_bullet"),
                       "blitz": ("chesscom_blitz", "lichess_blitz"),
                       "rapid": ("chesscom_rapid", "lichess_rapid")}


def _table(path: Path = CHESSGOALS) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["rows"]


def chesscom_to_lichess(rating: float | None, speed: str, rows: list[dict] | None = None) -> int | None:
    """The Lichess rating of the same speed, linear between the table's rows (the inverse of
    zugzwang/core/friends/rating_compare.py's direction); None off the table or for another speed."""
    if rating is None or speed not in CHESSCOM_TO_LICHESS:
        return None
    src, dst = CHESSCOM_TO_LICHESS[speed]
    rows = rows if rows is not None else _table()
    pts = sorted((r[src], r[dst]) for r in rows if r.get(src) is not None and r.get(dst) is not None)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    if rating < xs[0] or rating > xs[-1]:
        return None
    i = bisect.bisect_left(xs, rating)
    if xs[i] == rating:
        return int(ys[i])
    x0, x1, y0, y1 = xs[i - 1], xs[i], ys[i - 1], ys[i]
    return int(round(y0 + (y1 - y0) * (rating - x0) / (x1 - x0)))


# ── statistics ───────────────────────────────────────────────────────────────────────────────────

def auc(scores: Sequence[float], labels: Sequence[int]) -> float | None:
    """Area under the ROC curve (Mann-Whitney, ties counted half); None without both classes."""
    pairs = sorted(zip(scores, labels))
    n_pos = sum(labels)
    n_neg = len(labels) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    rank_sum = 0.0
    i = 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0          # ranks i+1 .. j
        rank_sum += avg_rank * sum(lab for _, lab in pairs[i:j])
        i = j
    return (rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def ece(pred: Sequence[float], obs: Sequence[int], edges: Sequence[float]) -> tuple[float, list[dict]]:
    """Expected calibration error over fixed bins (weighted by count), and the bins."""
    bins = [{"lo": edges[k], "hi": edges[k + 1], "n": 0, "p": 0.0, "o": 0} for k in range(len(edges) - 1)]
    for p, o in zip(pred, obs):
        k = min(bisect.bisect_right(edges, p) - 1, len(bins) - 1)
        k = max(k, 0)
        b = bins[k]
        b["n"] += 1
        b["p"] += p
        b["o"] += o
    total = sum(b["n"] for b in bins)
    err = 0.0
    for b in bins:
        if b["n"]:
            b["mean_p"] = b["p"] / b["n"]
            b["rate"] = b["o"] / b["n"]
            err += b["n"] / total * abs(b["mean_p"] - b["rate"])
    return (err if total else float("nan")), bins


def equal_count_edges(pred: Sequence[float], k: int = 10) -> list[float]:
    s = sorted(pred)
    if not s:
        return [0.0, 1.0]
    edges = [0.0] + [s[int(len(s) * q / k)] for q in range(1, k)] + [1.0 + 1e-12]
    out = [edges[0]]
    for e in edges[1:]:
        if e > out[-1]:
            out.append(e)
    return out


def cluster_bootstrap(clusters: dict[str, list], stat: Callable[[list], float | None],
                      reps: int = 2000, seed: int = SEED) -> tuple[float | None, float | None, float | None]:
    """The statistic on all items, and its 95% percentile interval resampling whole clusters (games)."""
    keys = sorted(clusters)
    allitems = [it for k in keys for it in clusters[k]]
    point = stat(allitems)
    if not keys:
        return point, None, None
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        items: list = []
        for _k in range(len(keys)):
            items.extend(clusters[keys[rng.randrange(len(keys))]])
        v = stat(items)
        if v is not None and not (isinstance(v, float) and math.isnan(v)):
            vals.append(v)
    if not vals:
        return point, None, None
    vals.sort()
    lo = vals[int(0.025 * (len(vals) - 1))]
    hi = vals[int(math.ceil(0.975 * (len(vals) - 1)))]
    return point, lo, hi


def mean(xs: Iterable[float]) -> float | None:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j < len(order) and v[order[j]] == v[order[i]]:
                j += 1
            for t in range(i, j):
                r[order[t]] = (i + j - 1) / 2.0
            i = j
        return r
    if len(x) < 3:
        return None
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else None
