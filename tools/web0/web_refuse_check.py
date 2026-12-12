"""WEB-0 B2 (checker's finding 3): a method that parks a thread on the web is refused with NOT_ON_THE_WEB; others answer as before.

    node tools/web0/pyodide_node.mjs <pyodide dir> <vendor dir> <scratch dir> tools/web0/web_refuse_check.py numpy,cryptography,...

Runs under Pyodide (the repository at /repo). Nothing leaves the process: start_sync's thread never runs (no network)."""
import json
import sys

sys.path.insert(0, "/repo/sidecar")
import web_entry  # noqa: E402

web_entry.prepare("/tmp/zrefuse")
srv = web_entry.build(None)
srv.take_output()
calls = [(1, "start_sync", {"lichess": "web0-check-nobody"}), (2, "list_games", {}), (3, "import_puzzles", {}),
         (4, "new_game", {"color": "black"})]
res = {}
for rid, method, params in calls:
    srv.handle(json.dumps({"id": rid, "method": method, "params": params}))
    replies = [json.loads(x) for x in srv.take_output()]
    mine = [r for r in replies if r.get("id") == rid]
    res[method] = mine[0] if mine else None
ok = (res["start_sync"] and res["start_sync"].get("error", {}).get("message") == web_entry.NOT_ON_THE_WEB
      and res["list_games"] and "result" in res["list_games"]
      and res["new_game"] and res["new_game"].get("error", {}).get("message") == web_entry.NOT_ON_THE_WEB)
print(json.dumps({"replies": {k: (v.get("error") or {"result_keys": sorted((v.get("result") or {}).keys())[:6]}) if v else None
                              for k, v in res.items()},
                  "refused": srv.web_web_status().get("refused"), "ok": bool(ok)}, indent=1))
