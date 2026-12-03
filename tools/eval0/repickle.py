"""EVAL-0: rewrite pickles saved while models.py ran as __main__ so that they name tools.eval0.models.<class>.

    python tools/eval0/repickle.py      # every .work/eval0/models/*.pkl
"""
import __main__
import pickle

from tools.eval0 import models as Mo

for name in ("Linear", "EBM", "GBM"):
    setattr(__main__, name, getattr(Mo, name))

if __name__ == "__main__":
    for p in sorted(Mo.OUT.glob("*.pkl")):
        raw = p.read_bytes()
        if b"__main__" in raw:
            p.write_bytes(pickle.dumps(pickle.loads(raw)))
            print("rewritten:", p.name)
