"""EVAL-0 E: the fixed phrases of "what a move does" (EVAL.md "E"), written before any sentence was produced.

For each concept: (own up, own down, their up, their down), each a verb phrase in the third person that follows the move
("Nf3 gives your knights more safe squares"). "own" is the mover's side, "their" the opponent's; up / down is the raw value's
direction. None marks a change the board cannot make from one move (it is counted, never said). CONVENTION is +1 when more of
the concept is good for the side that has it, -1 when it is bad: used only to count where the model's sign disagrees.
"""
PHRASES = {
    "pawns": (None, "gives up a pawn", None, "takes a pawn"),
    "knights": ("gets a new knight", "gives up a knight", None, "takes a knight"),
    "bishops": ("gets a new bishop", "gives up a bishop", None, "takes a bishop"),
    "rooks": ("gets a new rook", "gives up a rook", None, "takes a rook"),
    "queens": ("makes a new queen", "gives up the queen", None, "takes their queen"),
    "passed": ("creates a passed pawn for you", "loses one of your passed pawns", "gives them a passed pawn",
               "removes one of their passed pawns"),
    "passed_rank": ("pushes your passed pawn closer to queening", "leaves your passed pawns further from queening",
                    "lets their passed pawns get closer to queening", "sets back their passed pawns"),
    "protected_passed": ("gives you a protected passed pawn", "leaves your passed pawn without a pawn to protect it",
                         "gives them a protected passed pawn", "takes the pawn protection from their passed pawn"),
    "isolated": ("leaves you with an isolated pawn", "fixes one of your isolated pawns", "leaves them with an isolated pawn",
                 "lets them repair an isolated pawn"),
    "doubled": ("doubles your pawns", "undoubles your pawns", "doubles their pawns", "undoubles their pawns"),
    "backward": ("leaves you a backward pawn", "frees your backward pawn", "leaves them a backward pawn",
                 "frees their backward pawn"),
    "connected": ("connects your pawns", "splits your pawns apart", "connects their pawns", "splits their pawns apart"),
    "islands": ("splits your pawns into more islands", "joins your pawn islands", "splits their pawns into more islands",
                "joins their pawn islands"),
    "knight_mob": ("gives your knights more safe squares", "takes safe squares from your knights",
                   "gives their knights more safe squares", "takes safe squares from their knights"),
    "bishop_mob": ("gives your bishops more safe squares", "takes safe squares from your bishops",
                   "gives their bishops more safe squares", "takes safe squares from their bishops"),
    "rook_mob": ("gives your rooks more safe squares", "takes safe squares from your rooks",
                 "gives their rooks more safe squares", "takes safe squares from their rooks"),
    "queen_mob": ("gives your queen more safe squares", "takes safe squares from your queen",
                  "gives their queen more safe squares", "takes safe squares from their queen"),
    "bishop_scope": ("opens lines for your bishop", "blocks your bishop's diagonals", "opens lines for their bishop",
                     "blocks their bishop's diagonals"),
    "rook_open": ("puts your rook on an open file", "leaves your rook off an open file", "lets their rook onto an open file",
                  "leaves their rook off an open file"),
    "rook_half_open": ("puts your rook on a half-open file", "leaves your rook off a half-open file",
                       "lets their rook onto a half-open file", "leaves their rook off a half-open file"),
    "bishop_pair": ("gives you the bishop pair", "gives up your bishop pair", "gives them the bishop pair",
                    "takes their bishop pair"),
    "bad_bishop": ("hems your bishop in behind your own pawns", "frees your bishop from behind your pawns",
                   "hems their bishop in behind their own pawns", "frees their bishop from behind their pawns"),
    "rook_seventh": ("puts your rook on the seventh rank", "takes your rook off the seventh rank",
                     "lets their rook onto your second rank", "takes their rook off your second rank"),
    "developed": ("develops a piece", "brings a piece back to its starting square", None,
                  "removes one of their developed pieces"),
    "restricted": ("leaves one of your pieces with almost no safe squares", "frees one of your hemmed-in pieces",
                   "leaves one of their pieces with almost no safe squares", "frees one of their hemmed-in pieces"),
    "shield": ("strengthens your king's pawn shield", "loosens your king's pawn shield",
               "strengthens their king's pawn shield", "loosens their king's pawn shield"),
    "king_open_files": ("opens a file next to your king", "closes a file next to your king",
                        "opens a file next to their king", "closes a file next to their king"),
    "king_attackers": ("lets more of their pieces aim at your king", "takes their pieces out of the attack on your king",
                       "brings another piece into the attack on their king", "takes a piece out of the attack on their king"),
    "zone_attacked": ("puts more squares around your king under fire", "covers squares around your king",
                      "attacks more squares around their king", "lets go of squares around their king"),
    "king_free": ("gives your king more room", "takes room from your king", "gives their king more room",
                  "takes squares from their king"),
    "castled": ("castles your king", "takes your king out of its castled spot", "lets their king reach a castled spot",
                "takes their king out of its castled spot"),
    "king_stuck": ("leaves your king stuck in the centre", "gets your king out of the centre",
                   "leaves their king stuck in the centre", "lets their king out of the centre"),
    "space": ("gains space", "gives up space", "gives them space", "takes space from them"),
    "centre": ("adds control of the centre", "gives up control of the centre", "gives them more of the centre",
               "takes central control from them"),
    "loose": ("leaves one of your pieces undefended", "defends a loose piece of yours", "leaves one of their pieces undefended",
              "lets them defend a loose piece"),
    "hanging": ("leaves something of yours hanging", "saves a hanging piece of yours", "attacks an undefended piece of theirs",
                "lets them off with a hanging piece"),
    "attacked_by_lesser": ("lets a cheaper piece attack one of yours", "takes a piece of yours away from a cheaper attacker",
                           "attacks one of their pieces with a cheaper one", "lets one of their pieces escape a cheaper attacker"),
    "outposts": ("puts a piece on an outpost", "takes a piece off its outpost", "lets them post a piece on an outpost",
                 "removes their piece from its outpost"),
    "holes": ("creates a hole in your camp", "covers a hole in your camp", "creates a hole in their camp",
              "lets them cover a hole in their camp"),
}

CONVENTION = {
    "pawns": 1, "knights": 1, "bishops": 1, "rooks": 1, "queens": 1, "passed": 1, "passed_rank": 1, "protected_passed": 1,
    "isolated": -1, "doubled": -1, "backward": -1, "connected": 1, "islands": -1, "knight_mob": 1, "bishop_mob": 1,
    "rook_mob": 1, "queen_mob": 1, "bishop_scope": 1, "rook_open": 1, "rook_half_open": 1, "bishop_pair": 1,
    "bad_bishop": -1, "rook_seventh": 1, "developed": 1, "restricted": -1, "shield": 1, "king_open_files": -1,
    "king_attackers": -1, "zone_attacked": -1, "king_free": 1, "castled": 1, "king_stuck": -1, "space": 1, "centre": 1,
    "loose": -1, "hanging": -1, "attacked_by_lesser": -1, "outposts": 1, "holes": -1,
}


def phrase(concept: str, own: bool, up: bool) -> str | None:
    return PHRASES[concept][(0 if own else 2) + (0 if up else 1)]


def sentence(move_san: str, effects: list[tuple[str, bool, bool, float]]) -> tuple[str, list] | None:
    """effects: (concept, own, up, delta for the mover), lasting ones only, largest first by |delta|. The trade-off form when
    both a good and a bad effect exist (the largest of each); else the one or two largest. None when no effect can be said."""
    sayable = [e for e in effects if phrase(e[0], e[1], e[2])]
    if not sayable:
        return None
    good = [e for e in sayable if e[3] > 0]
    bad = [e for e in sayable if e[3] < 0]
    if good and bad:
        named = [good[0], bad[0]]
        return f"{move_san} {phrase(*good[0][:3])} but {phrase(*bad[0][:3])}.", named
    if len(sayable) >= 2:
        named = sayable[:2]
        return f"{move_san} {phrase(*named[0][:3])} and {phrase(*named[1][:3])}.", named
    return f"{move_san} {phrase(*sayable[0][:3])}.", sayable[:1]
