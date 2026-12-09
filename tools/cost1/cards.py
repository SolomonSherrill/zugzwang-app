"""COST-1's sentences: moved to `zugzwang/core/cost/cards1.py` (COST-3 B, EXPLANATIONS.md "COST-3"); this name is that module (the
tools and tests import it here unchanged, and a constant set here is set there)."""
import sys

from zugzwang.core.cost import cards1 as _module

sys.modules[__name__] = _module
