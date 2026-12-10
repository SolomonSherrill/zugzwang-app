"""WHY-NOW-2 (EXPLANATIONS.md "WHY-NOW-2", Y2): "why it works now": what the opponent's last move changed that made his move work.

Moved in from the study's `tools/whynow/` (WHY-NOW, round 2's rules) with WHY-NOW-2's fixes (Y3, `rules.FIXES`):
- `tactic`: the tactic that wins on a line, by the app's detectors (`core/themes.py` through `core/cost/tactics.py`); no engine.
- `verdict`: the move tried in the position before their move (their move taken back, a null move); the verdict from four searches.
- `change`: the change their move made, named from the two boards; no engine.
- `sentence`: the sentence, and the marks the card draws for it.
- `run`: one item end to end (`judge`), with a caller's search.

Shown in the app only for the sets in `config.WHY_NOW_SETS` (good moves and missed chances in every build since SHIP-1 Z4).
"""
