"""WHY-NOW-2's switch for its fixes (EXPLANATIONS.md "WHY-NOW-2", Y3 and Y4): True gives Y3's rules; False gives WHY-NOW round 2's
sentences exactly (tested), so each fix can be read against what the owner read."""
FIXES = True

#: WHY-NOW-2 C (the corpus check): with it on, a discovered attack is said only where it is on the board after his move
#: (`sentence.uncovered`); off, as B built it (the corpus's "before" pass). The mate's length is C's other fix (`run.mate_length`).
C_FIXES = True

#: WHY-NOW-2 D (the markers: plain gains 0 of 4 true, each with "for …" or a promotion on the line): a plain gain is said only where
#: nothing is given back on the window and no pawn promotes anywhere on the stored line (`sentence.promotes`); off, as C left it.
D_FIXES = True
