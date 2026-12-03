"""EVAL-0 E: which phrases the markers' false items carry (from the marks and the key), to name the failure classes.

    python tools/eval0/effect_phrases.py > review/scratch/eval0/effect_phrases.out
"""
import json
from collections import Counter, defaultdict

from tools.eval0 import common as C
from tools.eval0 import phrases as PH

key = {json.loads(l)["id"]: json.loads(l) for l in open(C.DATA / "effect_marks.key.jsonl")}
marks = defaultdict(dict)
for path in sorted(C.SCRATCH.glob("effect_marks/m*.p*.tsv")):
    for line in open(path):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 3 and p[0].startswith("E"):
            marks[p[0]][path.name.split(".")[0]] = p[1].strip().lower()
seen, false = Counter(), Counter()
forms = Counter()
false_forms = Counter()
capture = Counter()
for i, k in key.items():
    ok = sum(v == "yes" for v in marks[i].values()) >= 2
    form = "trade-off" if " but " in k["sentence"] else ("two" if " and " in k["sentence"] else "one")
    forms[form] += 1
    false_forms[form] += not ok
    cap = "x" in k["san"]
    capture[(cap, ok)] += 1
    for c, o, up, dv in k["named"]:
        ph = PH.phrase(c, o, up)
        seen[ph] += 1
        false[ph] += not ok
print("items by form (false / all):", {f: f"{false_forms[f]}/{n}" for f, n in forms.items()})
print("captures (the move takes something): false / all", f"{capture[(True, False)]}/{capture[(True, False)] + capture[(True, True)]}",
      "; other moves:", f"{capture[(False, False)]}/{capture[(False, False)] + capture[(False, True)]}")
print("phrases named, with the items they were in that the markers found false (false / all), most often false first:")
for ph, n in sorted(seen.items(), key=lambda kv: (-false[kv[0]], -kv[1])):
    print(f"  {false[ph]}/{n}  {ph}")
