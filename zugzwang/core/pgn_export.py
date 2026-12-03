"""FIX-1 D (APPROVED 2026-12-02, owner: "a nice thing to have would be the ability to share games as a pgn"): a stored game
as a PGN to share, from Review's header and a Games row (Copy PGN, Save as .pgn).

The game is its stored PGN: its headers and its clocks (`[%clk]`) as stored. Two options:
- **labels**: the app's move labels as the standard symbols (NAGs): brilliant !! ($3), great ! ($1), inaccuracy ?! ($6),
  mistake ? ($2), miss ? ($2), blunder ?? ($4); the other labels (best, excellent, good, book) have no standard symbol and
  add none.
- **explanations**: each explained move's sentence (the one Review's card shows) as the move's comment, after its clock.
Neither changes a move or a header: the stored header lines are kept as they are (python-chess's export would add the
roster's placeholders, Site "?" and the like), the movetext re-written with the symbols and comments; python-chess reads the
result back to the same moves.
"""
from __future__ import annotations

import io
import re
from typing import Mapping

import chess.pgn

#: the app's labels with a standard symbol (PGN's numeric annotation glyphs)
LABEL_NAGS = {"brilliant": chess.pgn.NAG_BRILLIANT_MOVE, "great": chess.pgn.NAG_GOOD_MOVE,
              "inaccuracy": chess.pgn.NAG_DUBIOUS_MOVE, "mistake": chess.pgn.NAG_MISTAKE, "miss": chess.pgn.NAG_MISTAKE,
              "blunder": chess.pgn.NAG_BLUNDER}


def export(pgn: str, labels: Mapping[int, str] | None = None, comments: Mapping[int, str] | None = None) -> str:
    """The stored PGN *pgn* with *labels* (ply -> the app's label) as symbols and *comments* (ply -> text) as comments
    (ply 0 is the first move). With neither, the stored text itself."""
    if not labels and not comments:
        return pgn.strip() + "\n"
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        raise ValueError("the stored PGN could not be read")
    for i, node in enumerate(game.mainline()):
        lab = (labels or {}).get(i)
        if lab in LABEL_NAGS:
            node.nags = {n for n in node.nags if n not in LABEL_NAGS.values()} | {LABEL_NAGS[lab]}
        text = (comments or {}).get(i)
        if text:
            text = text.replace("{", "(").replace("}", ")").strip()
            node.comment = f"{node.comment.strip()} {text}".strip() if node.comment else text
    moves = game.accept(chess.pgn.StringExporter(headers=False, variations=True, comments=True)).strip()
    head = _header_lines(pgn)
    return (head + "\n\n" + moves if head else moves) + "\n"


def _header_lines(pgn: str) -> str:
    """The stored PGN's tag pairs, as stored (the lines before the movetext)."""
    out = []
    for line in pgn.lstrip("\ufeff").splitlines():
        s = line.strip()
        if not s:
            if out:
                break
            continue
        if not s.startswith("["):
            break
        out.append(s)
    return "\n".join(out)


def filename(headers: Mapping[str, str]) -> str:
    """"White vs Black, 2026.12.02.pgn", the characters a file name cannot hold dropped."""
    def name(v: str | None, side: str) -> str:
        return v if v and v.strip("? ") else side
    w, b = name(headers.get("White"), "White"), name(headers.get("Black"), "Black")
    d = headers.get("UTCDate") or headers.get("Date") or ""
    name = f"{w} vs {b}" + (f", {d}" if d and "?" not in d else "")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name).strip() or "game"
    return name[:120] + ".pgn"
