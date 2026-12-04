"""Moved to `zugzwang/core/move_effects/phrases.py` (EFFECTS-3 B: the line ships in the app). This name stays so the tools
read the same module: importing it gives the core's module itself."""
import sys

from zugzwang.core.move_effects import phrases as _core

sys.modules[__name__] = _core
