"""COST-1's events: moved to `zugzwang/core/cost/events1.py` (COST-3 B, EXPLANATIONS.md "COST-3"); this name is that module (the
tools and tests import it here unchanged, and a constant set here is set there)."""
import sys

from zugzwang.core.cost import events1 as _module

sys.modules[__name__] = _module
