"""Moved to `zugzwang/core/move_effects/features.py` (EFFECTS-3 B: the shipped line reads POS-1's board features, and the app
never imports the study, POS-1). This name stays for the study's modules and tools: importing it gives the core's module itself."""
import sys

from zugzwang.core.move_effects import features as _core

sys.modules[__name__] = _core
