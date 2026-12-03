"""CLEAN-1 C: patch a name the sidecar's code looks up, wherever it is bound.

sidecar/main.py was split into sidecar/features/*.py (one module per feature); a name main.py used to hold for every
method (`_emit`, `find_stockfish`, `OpeningsBook`, `time`, ...) is now looked up in the module of the code that uses it.
A test that patched it on main.py patches it here instead: on main.py when main.py still has it, and on every feature
module that binds the same object (or binds the name at all, when main.py no longer has it). So the patch reaches the
same code it reached before the split.
"""
import sys

_MISSING = object()


def feature_modules():
    return [m for k, m in sorted(sys.modules.items()) if m is not None and (k == "features" or k.startswith("features."))]


def patch_sidecar(monkeypatch, sidecar, name, value, raising=True):
    """`monkeypatch.setattr(sidecar, name, value)`, also on every feature module where *name* is the same thing."""
    here = getattr(sidecar, name, _MISSING)
    hit = False
    if here is not _MISSING:
        monkeypatch.setattr(sidecar, name, value)
        hit = True
    for mod in feature_modules():
        there = getattr(mod, name, _MISSING)
        if there is _MISSING or (here is not _MISSING and there is not here):
            continue
        monkeypatch.setattr(mod, name, value)
        hit = True
    if raising and not hit:
        raise AttributeError(f"neither sidecar/main.py nor a feature module has {name!r}")
