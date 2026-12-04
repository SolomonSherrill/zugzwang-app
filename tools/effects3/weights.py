"""EFFECTS-3 B: EVAL-0's tapered evaluator's weights (EFFECTS-1's `.work/effects1/tapered.npz`) written out as a Python module,
`zugzwang/core/move_effects/weights.py`, so the app needs no data file. No engine.

    .work/eval0/venv/bin/python tools/effects3/weights.py      # rewrites the module; the check: the same arrays read back
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = Path.home() / "zugzwang" / ".work" / "effects1" / "tapered.npz"
OUT = ROOT / "zugzwang" / "core" / "move_effects" / "weights.py"


def fl(a) -> str:
    return "[" + ", ".join(repr(float(x)) for x in a) + "]"


def main() -> int:
    t = np.load(SRC)
    lines = ['"""EVAL-0\'s tapered evaluator, its weights: written by `tools/effects3/weights.py` from EFFECTS-1\'s `tapered.npz`',
             '(EFFECTS-3 B), each float as Python prints it (exact). B the intercept; W, MU, SD per column of the design (each concept',
             'times the phase, each concept times one less the phase, the side to move); COLS the concept inputs; PHASE, STM their indices."""',
             "", f"B = {float(t['b'])!r}"]
    for k in ("w", "mu", "sd"):
        lines.append(f"{k.upper()} = {fl(t[k])}")
    lines += [f"COLS = {[int(x) for x in t['cols']]}", f"PHASE = {int(t['phase'])}", f"STM = {int(t['stm'])}"]
    OUT.write_text("\n".join(lines) + "\n")
    sys.path.insert(0, str(ROOT))
    import importlib

    from zugzwang.core.move_effects import weights as W
    importlib.reload(W)
    same = all(np.array_equal(np.array(getattr(W, k.upper())), t[k]) for k in ("w", "mu", "sd")) and W.B == float(t["b"])
    print(f"weights written to {OUT.relative_to(ROOT)}: {len(W.W)} weights; read back identical: {same}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
