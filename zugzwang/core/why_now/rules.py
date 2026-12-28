"""WHY-NOW-2's switch for its fixes (EXPLANATIONS.md "WHY-NOW-2", Y3 and Y4): True gives Y3's rules; False gives WHY-NOW round 2's
sentences exactly (tested), so each fix can be read against what the owner read."""
FIXES = True

#: WHY-NOW-2 C (the corpus check): with it on, a discovered attack is said only where it is on the board after his move
#: (`sentence.uncovered`); off, as B built it (the corpus's "before" pass). The mate's length is C's other fix (`run.mate_length`).
C_FIXES = True

#: WHY-NOW-2 D (the markers: plain gains 0 of 4 true, each with "for …" or a promotion on the line): a plain gain is said only where
#: nothing is given back on the window and no pawn promotes anywhere on the stored line (`sentence.promotes`); off, as C left it.
D_FIXES = True

#: SHIP-1 Z1 (his WHY-NOW-2 read, #7: "it doesn't hit the rook on f1, it hits the bishop on b2"; EXPLANATIONS.md "SHIP-1"): a piece
#: his capture "hits" is named only if it can be won there, by the static exchange on its square (`sentence.exchange`); off, as
#: WHY-NOW-2 left it (worth more than the piece taken, whether or not it can be won).
HITS_WON = True
#: SHIP-1 Z1, decided for the owner: a piece worth the same as the one taken is not named (fix 4's "worth more" kept; his #7's bishop on
#: b2 is a bishop for a bishop): on, it is named where it can be won, and 20 more sentences change, each to "takes the <piece> … and
#: hits the <piece of the same worth> …": 11 of fix 7's "put the <piece> where … wins it" (his #8, #20's form), 4 "left … unprotected,
#: … now wins it", 5 "… now wins the <piece>" (21 changes against the shipped rules, #7 among them: `review/scratch/ship1/c_changed_undo.out`).
HITS_EQUAL = False

#: SHIP-1 Z2 (his #6, "i mean the grey arrow is obvious"): their last move's grey arrow is left out where their move ended on the square
#: his move takes on, or on a square the card already marks (`sentence.marks`); off, drawn on every card as WHY-NOW-2 E drew it.
GREY_ONLY_NEW = True

#: EXPLAIN-FIX F9 (2026-12-26; EXPLANATIONS.md "EXPLAIN-FIX"): a mate's sentence names the change its line needs (`claim_truth.mate_change`:
#: their piece put back), or is silent; off, the first change that touches a square of the line (`change.name`).
MATE_NEEDS = True

#: EXPLAIN-FIX F2, F3 and F8: a gain is said only where the whole stored line keeps it, wins nothing bigger, and the move played did not
#: take the same piece (`run.untrue`); off, as SHIP-1 left it.
LINE_KEEPS = True
