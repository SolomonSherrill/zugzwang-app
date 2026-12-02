"""MAIA-1B E: one prediction from a frozen sidecar (the one inside a built app), with a temporary home folder.

    python tools/maia1/frozen_check.py --sidecar <exe> --models <dir with maia3-23m.npz>

Starts the sidecar as the app does (`--app`), its home folder (HOME; on Windows USERPROFILE, LOCALAPPDATA, APPDATA) a new
temporary one (DF1) and Maia's switch on (ZUGZWANG_MAIA=1). Checks: with the switch on, maia_status lists both models and
neither installed; the 23M file copied into the data folder's maia/ reads as installed; maia_predict on the start
position and after 1. e4 answers every legal move with probabilities summing to 1 (the 23M model loaded from the file,
its sha256 checked by the sidecar against the manifest); maia_unload frees it. Prints each check and the predictions'
three most likely moves; exits 1 on any failure.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.maia1.speed import Client, temp_env  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sidecar", required=True)
    ap.add_argument("--models", required=True)
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="zugzwang-maia-frozen-"))
    home = tmp / "home"
    c = Client([a.sidecar, "--app"], temp_env(home, 1))
    fails = 0

    def check(ok: bool, what: str) -> None:
        nonlocal fails
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {what}", flush=True)
    try:
        ready = c.wait_ready()
        print(f"ready: {ready}")
        info = c.request("app_info")
        data = Path(info["dataDir"]).resolve()
        check(home.resolve() in data.parents, f"the data folder is inside the temporary home ({data})")
        check(bool(info.get("frozen")), "the sidecar is frozen")
        if home.resolve() not in data.parents:
            return 1
        st = c.request("maia_status")
        check(st.get("enabled") is True and [m["id"] for m in st["models"]] == ["23m", "79m"]
              and not any(m["installed"] for m in st["models"]), "maia_status: on, two models, none installed")
        (data / "maia").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(a.models) / "maia3-23m.npz", data / "maia" / "maia3-23m.npz")
        st = c.request("maia_status")
        check([m["installed"] for m in st["models"]] == [True, False], "23M reads as installed")
        for moves in ([], ["e2e4"]):
            res = c.request("maia_predict", {"moves": moves, "white_elo": 1500, "black_elo": 1500}, timeout=120)
            pos = res["positions"][0]
            total = sum(p for _, p in pos["moves"])
            check(res["model"] == "23m" and len(pos["moves"]) == 20 and abs(total - 1) < 1e-5,
                  f"maia_predict after {moves or 'the start'}: {len(pos['moves'])} moves, sum {total:.6f}; "
                  f"top three {[(u, round(p, 4)) for u, p in pos['moves'][:3]]}")
        rt = c.request("maia_status")["runtime"]
        check(rt["loaded"] == "23m", f"23M in memory (loaded in {rt['loadSeconds']} s, {rt['threads']} thread)")
        check(c.request("maia_unload")["unloaded"] is True and c.request("maia_status")["runtime"]["loaded"] is None,
              "maia_unload frees it")
    except Exception as exc:
        fails += 1
        print(f"FAIL  {exc}", flush=True)
        log = next(iter(home.rglob("sidecar.log")), None)
        if log is not None:
            print("the sidecar's log (last 60 lines):\n    " + "\n    ".join(
                log.read_text(errors="replace").splitlines()[-60:]), flush=True)
    finally:
        c.close()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
