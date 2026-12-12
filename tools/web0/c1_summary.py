"""WEB-0 C1: a pyodide_tests.mjs result summarised by cause (WEB.md W3). python tools/web0/c1_summary.py <result.json>"""
import collections
import json
import sys

CAUSES = [("can't start new thread", "threads (none in Pyodide; the web runs jobs in steps)"),
          ("does not support processes", "processes (none in the browser)"),
          ('near "ORDER"', "SQLite 3.39 in Pyodide: aggregate ORDER BY needs 3.44 (core/bulk.py fetch_rows)"),
          ("pinned to", "requirements pins (checks the desktop venv's versions)")]


def cause(m: str) -> str:
    for needle, name in CAUSES:
        if needle in m:
            return name
    return "other: " + m[:140]


d = json.load(open(sys.argv[1]))
r = d["results"]
tot = collections.Counter()
causes = collections.Counter()
files = collections.defaultdict(set)
for k, v in r.items():
    for x in ("tests", "failures", "errors", "skipped"):
        tot[x] += v.get(x) or 0
    for f in v.get("failed", []):
        c = cause(f["message"])
        causes[c] += 1
        files[c].add(k)
out = {"pyodide": d["pyodide"], "files": len(r), "seconds": round(d["seconds"]), "totals": dict(tot),
       "passed": tot["tests"] - tot["failures"] - tot["errors"] - tot["skipped"],
       "crashed": {k: (v.get("tail") or "")[-160:].strip() for k, v in r.items() if v.get("status") == "crash"},
       "timeouts": [k for k, v in r.items() if v.get("status") == "timeout"],
       "files_failing": sum(1 for v in r.values() if v.get("failures") or v.get("errors")),
       "causes": causes.most_common(), "files_by_cause": {c: sorted(f) for c, f in files.items()}}
print(json.dumps(out, indent=1))
